import os
import time
import secrets
import unittest
from unittest.mock import MagicMock, patch
from urllib.parse import parse_qs, urlsplit

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.app.api.v1 import google_auth as google
from backend.app.api.v1.auth import auth_router
from backend.app.db.database import Base, get_db
from backend.app.models.user import User


class GoogleTests(unittest.TestCase):
    origin = "http://localhost:3000"
    redirect = "https://vakalat-backend.onrender.com/api/v1/auth/google/callback"

    def setUp(self):
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        self.addCleanup(self.engine.dispose)
        Base.metadata.create_all(self.engine)
        self.session = sessionmaker(bind=self.engine)
        def database():
            with self.session() as db:
                yield db
        app = FastAPI()
        app.include_router(auth_router, prefix="/api/v1/auth")
        app.dependency_overrides[get_db] = database
        self.client = TestClient(app, base_url="https://vakalat-backend.onrender.com", follow_redirects=False)
        self.addCleanup(self.client.close)
        settings = patch.multiple(google.config, GOOGLE_CLIENT_ID="client", GOOGLE_CLIENT_SECRET="test-secret",
                                  GOOGLE_REDIRECT_URI=self.redirect, GOOGLE_FRONTEND_ORIGIN=self.origin)
        settings.start()
        self.addCleanup(settings.stop)
        self.verifier = secrets.token_urlsafe(32)

    def start(self):
        res = self.client.post("/api/v1/auth/google/start",
                               json={"origin": self.origin, "challenge": google._challenge(self.verifier)})
        self.assertEqual(res.status_code, 200)
        url = urlsplit(res.json()["url"])
        self.assertEqual(url.netloc, "accounts.google.com")
        args = {k: v[0] for k, v in parse_qs(url.query).items()}
        self.assertEqual(args["redirect_uri"], self.redirect)
        self.assertEqual(args["scope"], "openid email profile")
        self.assertEqual(args["code_challenge_method"], "S256")
        return args

    def callback(self, **overrides):
        params = self.start()
        claims = dict(sub="google-123", email="reader@example.org", email_verified=True,
                      nonce=params["nonce"], name="Reader")
        claims.update(overrides)
        tokens = MagicMock()
        tokens.json.return_value = {"id_token": "test-token"}
        data = {"code": "google-code", "state": params["state"]}
        with patch.object(google.requests, "post", return_value=tokens) as post, \
             patch.object(google, "verify_oauth2_token", return_value=claims) as verify:
            result = self.client.get(self.redirect, params=data)
            self.assertEqual(result.status_code, 303)
            self.assertEqual(verify.call_args.kwargs["audience"], "client")
            payload = post.call_args.kwargs["data"]
            self.assertEqual(google._challenge(payload["code_verifier"]), params["code_challenge"])
            self.assertEqual(payload["redirect_uri"], self.redirect)
            replay = self.client.get(self.redirect, params=data)
            self.assertIn("error=expired", replay.headers["location"])
            post.assert_called_once()
        url = result.headers["location"]
        self.assertTrue(url.startswith(self.origin + "/api/auth/google/finish?"))
        self.assertNotIn("access_token", url)
        return {k:v[0] for k,v in parse_qs(urlsplit(url).query).items()}

    def exchange(self, ticket, token=None, verifier=None):
        return self.client.post("/api/v1/auth/google/exchange",
                                json={"code": ticket, "verifier": verifier or self.verifier},
                                headers={"Authorization": "Bearer " + token} if token else {})

    def test_sign_up_sign_in_and_replay(self):
        ticket = self.callback()["code"]
        self.assertEqual(self.exchange(ticket, verifier=secrets.token_urlsafe(32)).status_code, 401)
        first = self.exchange(ticket)
        self.assertEqual(first.status_code, 200)
        self.assertEqual(self.exchange(ticket).status_code, 401)
        again = self.exchange(self.callback()["code"])
        self.assertEqual(again.json()["user"]["id"], first.json()["user"]["id"])
        profile = self.client.get("/api/v1/auth/me", headers={"Authorization":"Bearer " + again.json()["access_token"]})
        self.assertTrue(profile.json()["google_linked"])
        with self.session() as db:
            db.query(User).one().is_active = False
            db.commit()
        self.assertEqual(self.exchange(self.callback()["code"]).status_code, 403)

    @patch.dict(os.environ, {"REGISTRATION_KEY": "test-only-key"})
    def test_password_user_approves_link(self):
        body = {"email":"reader@example.org", "password":"A-test-password1", "full_name":"Reader"}
        password = self.client.post("/api/v1/auth/register", json=body, headers={"X-Registration-Key": "test-only-key"}).json()
        token = password["access_token"]
        self.assertEqual(self.exchange(self.callback()["code"]).status_code, 409)
        self.assertEqual(self.exchange(self.callback(email="other@example.org")["code"], token).status_code, 409)
        linked = self.exchange(self.callback()["code"], token)
        self.assertEqual(linked.json()["user"]["id"], password["user"]["id"])
        again = self.exchange(self.callback()["code"])
        self.assertEqual(again.json()["user"]["id"], password["user"]["id"])
        self.assertEqual(self.client.post("/api/v1/auth/login", json=body).status_code, 200)

    def test_reject_invalid_identity_and_state(self):
        for claims in ({"email_verified":False}, {"nonce":"wrong"}, {"sub":""}):
            self.assertEqual(self.callback(**claims), {"error":"failed"})
        res = self.client.get(self.redirect, params={"code":"unused", "state":"unknown"})
        self.assertIn("error=expired", res.headers["location"])
        state = self.start()["state"]
        res = self.client.get(self.redirect, params={"state":state, "error":"access_denied"})
        self.assertIn("error=cancelled", res.headers["location"])
        with self.session() as db:
            self.assertEqual(db.query(User).count(), 0)

    @patch.dict(os.environ, {"REGISTRATION_KEY": "test-only-key"})
    def test_verified_registration_and_password_recovery(self):
        prefix = "/api/v1/auth/"
        headers = {"X-Registration-Key": "test-only-key"}
        body = {"email": "reader@example.org", "full_name": "Reader", "password": "Strong1!"}
        register = prefix + "register"
        reset = prefix + "reset-password"
        self.assertEqual(self.client.post(register, json=body).status_code, 403)
        for password in ("weak", "lowercase1!", "A1!" + "é" * 36):
            self.assertEqual(self.client.post(register, json={**body, "password": password}, headers=headers).status_code, 422)
        registered = self.client.post(register, json=body, headers=headers)
        self.assertEqual(registered.status_code, 201)
        self.assertEqual(self.client.post(register, json=body, headers=headers).status_code, 409)
        invalid = self.client.post(reset, json={"password": "secret-marker"}, headers=headers)
        self.assertEqual(invalid.status_code, 422)
        self.assertNotIn("secret-marker", invalid.text)
        self.assertEqual(self.client.post(register, json=body, headers={"X-Registration-Key": "wrong"}).status_code, 403)
        old_session = {"Authorization": "Bearer " + registered.json()["access_token"]}
        approval = {"email": body["email"], "password": "NewPass2!", "verified_at_ms": time.time_ns() // 1000000}
        self.assertEqual(self.client.post(reset, json=approval).status_code, 403)
        for offset in (-601000, 60000):
            stale = {**approval, "verified_at_ms": approval["verified_at_ms"] + offset}
            self.assertEqual(self.client.post(reset, json=stale, headers=headers).status_code, 403)
        self.assertEqual(self.client.post(reset, json=approval, headers=headers).status_code, 200)
        self.assertEqual(self.client.post(reset, json=approval, headers=headers).status_code, 403)
        self.assertEqual(self.client.get(prefix + "me", headers=old_session).status_code, 401)
        self.assertEqual(self.client.post(prefix + "login", json=body).status_code, 401)
        login = self.client.post(prefix + "login", json=approval)
        self.assertEqual(login.status_code, 200)
        fresh = {"Authorization": "Bearer " + login.json()["access_token"]}
        self.assertEqual(self.client.get(prefix + "me", headers=fresh).status_code, 200)

    def test_config_and_expiry(self):
        data = {"origin":"https://wrong.example", "challenge":google._challenge(self.verifier)}
        self.assertEqual(self.client.post("/api/v1/auth/google/start", json=data).status_code, 400)
        with patch.object(google.config, "GOOGLE_CLIENT_SECRET", ""):
            self.assertEqual(self.client.post("/api/v1/auth/google/start", json=data).status_code, 503)
        ticket = self.callback()["code"]
        with self.session() as db:
            db.query(google.GoogleFlow).update({"expires": 0})
            db.commit()
        self.assertEqual(self.exchange(ticket).status_code, 401)
