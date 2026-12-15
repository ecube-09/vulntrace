"""Static index fixture. The standalone ownership control is independent of HTTP auth."""
import os

from fastapi import FastAPI, HTTPException, Request
from starlette.middleware.sessions import SessionMiddleware
from starlette.responses import JSONResponse

protected = FastAPI()


@protected.middleware("http")
async def authenticate(request: Request, call_next):
    if not request.session.get("subject"):
        return JSONResponse({"detail": "sign in required"}, status_code=401)
    return await call_next(request)


protected.add_middleware(SessionMiddleware, secret_key=os.environ["SESSION_KEY"])


@protected.get("/account")
def account():
    return {"page": "account"}


@protected.get("/settings")
def settings():
    return {"page": "settings"}


def require_owner(subject: str, owner: str):
    if subject != owner:
        raise HTTPException(status_code=403)
