import logging
from http.cookies import SimpleCookie

from bson import ObjectId
from channels.db import database_sync_to_async
from channels.middleware import BaseMiddleware
from django.contrib.auth.models import AnonymousUser
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from rest_framework_simplejwt.tokens import AccessToken

from quizmaster.mongo_client import users_collection

logger = logging.getLogger(__name__)


@database_sync_to_async
def get_user(user_id):
    try:
        user = users_collection.find_one({"_id": ObjectId(user_id)})
        if user:
            user["_id"] = str(user["_id"])

            class User:
                is_authenticated = True
                id = user["_id"]
                username = user.get("username")
                email = user.get("email")
                is_staff = user.get("is_staff", False)

            return User()
        return None
    except Exception:
        logger.exception("Failed to fetch user %s for WebSocket auth", user_id)
        return None


def _extract_cookie(headers, name):
    # Join all Cookie headers so HTTP/2 proxies sending multiple headers don't drop tokens
    raw_cookies = [
        value.decode("latin-1")
        for key, value in headers
        if key.lower() == b"cookie"
    ]
    if not raw_cookies:
        return None

    cookie = SimpleCookie()
    for header_value in raw_cookies:
        # Parse each header independently so one malformed cookie doesn't break the rest
        try:
            cookie.load(header_value)
        except Exception:
            for part in header_value.split(";"):
                part = part.strip()
                if part.startswith(f"{name}="):
                    return part.split("=", 1)[1].strip('"')

    morsel = cookie.get(name)
    return morsel.value if morsel else None


class JwtAuthMiddleware(BaseMiddleware):
    async def __call__(self, scope, receive, send):
        headers = scope.get("headers", [])
        access_token = _extract_cookie(headers, "access_token")

        if access_token:
            try:
                token = AccessToken(access_token)
                user_id = token["user_id"]
                user = await get_user(user_id)
                scope["user"] = user if user else AnonymousUser()
            except (InvalidToken, TokenError, KeyError) as exc:
                logger.warning("WebSocket JWT validation failed: %s", exc)
                scope["user"] = AnonymousUser()
        else:
            scope["user"] = AnonymousUser()

        return await super().__call__(scope, receive, send)
