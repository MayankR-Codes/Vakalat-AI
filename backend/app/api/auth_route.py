from fastapi import HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute


class AuthRoute(APIRoute):
    def get_route_handler(self):
        handle = super().get_route_handler()

        async def protected_handler(request):
            try:
                response = await handle(request)
            except RequestValidationError:
                # FastAPI's default validation response includes raw input values.
                raise HTTPException(422, "Invalid authentication request.") from None
            response.headers["Cache-Control"] = "no-store"
            return response

        return protected_handler
