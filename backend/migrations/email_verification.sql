-- Apply to the application database before switching traffic.
BEGIN;
CREATE TABLE IF NOT EXISTS public.password_reset_state (
  user_id integer PRIMARY KEY REFERENCES public.users(id) ON DELETE CASCADE,
  changed_ms bigint NOT NULL
);
CREATE TABLE IF NOT EXISTS public.email_verification_codes (
  recipient_key text PRIMARY KEY,
  code_hash text NOT NULL,
  challenge_id uuid NOT NULL,
  expires_at timestamptz NOT NULL,
  sent_at timestamptz NOT NULL,
  window_start timestamptz NOT NULL,
  sends integer NOT NULL,
  attempts integer NOT NULL DEFAULT 0,
  consumed boolean NOT NULL DEFAULT false
);
CREATE TABLE IF NOT EXISTS public.email_verification_budget (budget_day date PRIMARY KEY, sends integer NOT NULL);
ALTER TABLE public.email_verification_codes ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.email_verification_budget ENABLE ROW LEVEL SECURITY;

COMMIT;
