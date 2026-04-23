from __future__ import annotations
from typing import Any, Dict, Literal, Optional, TypedDict, Union
from urllib.parse import urlencode
import httpx
import os
import secrets


# Load from environment variables
GOOGLE_OAUTH_CLIENT_ID = os.getenv("GOOGLE_OAUTH_CLIENT_ID")
GOOGLE_OAUTH_CLIENT_SECRET = os.getenv("GOOGLE_OAUTH_CLIENT_SECRET")
GOOGLE_OAUTH_REDIRECT_URI = os.getenv("GOOGLE_OAUTH_REDIRECT_URI", "https://your-backend.com/youtube/callback")
GOOGLE_OAUTH_SCOPE = "https://www.googleapis.com/auth/youtube.readonly"


# Temporary in-memory store for state (replace with Redis/DB in production)
STATE_STORE: set[str] = set()


class TokenPayload(TypedDict):
    """Token payload returned after a successful OAuth token exchange."""
    access_token: str
    refresh_token: str
    token_type: str
    expires_in: int


class ResponseBody(TypedDict, total=False):
    """JSON body shape for API responses."""
    success: bool
    message: str
    error: str


class RedirectResponse(TypedDict):
    """Redirect-style response shape."""
    type: Literal["redirect"]
    status: int
    url: str


class JsonResponse(TypedDict):
    """JSON-style response shape."""
    type: Literal["json"]
    status: int
    body: ResponseBody


UserType = Union[Dict[str, Any], object]


def build_google_oauth_url() -> str:
    """Build Google OAuth authorization URL for YouTube access with CSRF protection."""
    base_url = "https://accounts.google.com/o/oauth2/v2/auth"

    state = secrets.token_urlsafe(16)
    STATE_STORE.add(state)  # store for later validation

    params = {
        "client_id": GOOGLE_OAUTH_CLIENT_ID,
        "redirect_uri": GOOGLE_OAUTH_REDIRECT_URI,
        "response_type": "code",
        "scope": GOOGLE_OAUTH_SCOPE,
        "access_type": "offline",  # ensures refresh_token
        "include_granted_scopes": "true",
        "prompt": "consent",
        "state": state,
    }

    return f"{base_url}?{urlencode(params)}"


def exchange_code_for_tokens(code: str) -> Optional[TokenPayload]:
    """Exchange OAuth authorization code for access/refresh tokens."""

    if not code:
        return None

    token_url = "https://oauth2.googleapis.com/token"

    data = {
        "code": code,
        "client_id": GOOGLE_OAUTH_CLIENT_ID,
        "client_secret": GOOGLE_OAUTH_CLIENT_SECRET,
        "redirect_uri": GOOGLE_OAUTH_REDIRECT_URI,
        "grant_type": "authorization_code",
    }

    try:
        with httpx.Client(timeout=15) as client:
            response = client.post(token_url, data=data)
            response.raise_for_status()

            token_data = response.json()

            # Basic validation
            if "access_token" not in token_data:
                print("Invalid token response:", token_data)
                return None

            return token_data

    except httpx.HTTPStatusError as exc:
        try:
            err = exc.response.json()
            print("Token exchange error:", err)
        except Exception:
            pass
        return None

    except httpx.RequestError as exc:
        print("Network error during token exchange:", str(exc))
        return None


def save_tokens(user_id: Any, tokens: Dict[str, Any]) -> None:
    """Persist tokens for a user."""
    # TODO: Store encrypted tokens in DB linked to user_id.
    # TODO: Implement refresh token flow when access_token expires.
    _ = (user_id, tokens)


def _redirect_response(url: str, status: int = 302) -> RedirectResponse:
    return {
        "type": "redirect",
        "status": status,
        "url": url,
    }


def _json_response(body: ResponseBody, status: int) -> JsonResponse:
    return {
        "type": "json",
        "status": status,
        "body": body,
    }


def connect_youtube_handler(user: UserType) -> RedirectResponse:
    """Return a redirect-style response to the Google OAuth URL."""
    oauth_url = build_google_oauth_url()
    return _redirect_response(oauth_url, status=302)


def youtube_callback_handler(request: Any, user: UserType) -> JsonResponse:
    """Handle OAuth callback by validating state, exchanging code, and saving tokens."""

    code = _extract_query_param(request, "code")
    state = _extract_query_param(request, "state")

    if not code:
        return _json_response(
            {"success": False, "error": "Missing code query parameter"},
            status=400,
        )

    # Validate state (CSRF protection)
    if not state or state not in STATE_STORE:
        return _json_response(
            {"success": False, "error": "Invalid or missing state parameter"},
            status=400,
        )

    STATE_STORE.discard(state)  # remove after validation

    tokens = exchange_code_for_tokens(code)
    if not tokens:
        return _json_response(
            {"success": False, "error": "Failed to exchange code for tokens"},
            status=502,
        )

    user_id = _extract_user_id(user)
    save_tokens(user_id, tokens)

    return _json_response(
        {"success": True, "message": "YouTube account connected"},
        status=200,
    )


def _extract_query_param(request: Any, key: str) -> Optional[str]:
    """Extract a query parameter from common request object shapes."""
    if request is None:
        return None

    if isinstance(request, dict):
        value = request.get(key)
        return str(value) if value is not None else None

    query_params = getattr(request, "query_params", None)
    if query_params is not None:
        value = query_params.get(key)
        return str(value) if value is not None else None

    args = getattr(request, "args", None)
    if args is not None:
        value = args.get(key)
        return str(value) if value is not None else None

    return None


def _extract_user_id(user: UserType) -> Any:
    """Extract user id from dict-like or object-like user payloads."""
    if isinstance(user, dict):
        return user.get("id")
    return getattr(user, "id", None)