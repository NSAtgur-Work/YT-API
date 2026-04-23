from __future__ import annotations
from typing import Any, Dict, Literal, Optional, TypedDict
from urllib.parse import urlencode
import httpx


# TODO: use dotenv to load these from environment variables in production. 
GOOGLE_OAUTH_CLIENT_ID = "your-google-client-id"
GOOGLE_OAUTH_REDIRECT_URI = "https://your-backend.com/youtube/callback"
GOOGLE_OAUTH_SCOPE = "https://www.googleapis.com/auth/youtube.readonly"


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


def build_google_oauth_url() -> str:
	"""Build Google OAuth authorization URL for YouTube access."""
	base_url = "https://accounts.google.com/o/oauth2/v2/auth"
	params = {
		"client_id": GOOGLE_OAUTH_CLIENT_ID,
		"redirect_uri": GOOGLE_OAUTH_REDIRECT_URI,
		"response_type": "code",
		"scope": GOOGLE_OAUTH_SCOPE,
		"access_type": "offline",
		"include_granted_scopes": "true",
		"prompt": "consent",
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
		# TODO: move to env
		"client_secret": "your-google-client-secret",
		"redirect_uri": GOOGLE_OAUTH_REDIRECT_URI,
		"grant_type": "authorization_code",
	}

	try:
		with httpx.Client(timeout=15) as client:
			response = client.post(token_url, data=data)
			response.raise_for_status()
			return response.json()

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
	# TODO: Store encrypted tokens in db linked to user_id.
	# This is a placeholder no-op implementation.
	_ = (user_id, tokens)


def _redirect_response(url: str, status: int = 302) -> RedirectResponse:
	"""Create a consistent redirect response."""
	return {
		"type": "redirect",
		"status": status,
		"url": url,
	}


def _json_response(body: ResponseBody, status: int) -> JsonResponse:
	"""Create a consistent JSON response."""
	return {
		"type": "json",
		"status": status,
		"body": body,
	}


def connect_youtube_handler(user: Any) -> RedirectResponse:
	"""Return a redirect-style response to the Google OAuth URL."""
	oauth_url = build_google_oauth_url()
	return _redirect_response(oauth_url, status=302)


def youtube_callback_handler(request: Any, user: Any) -> JsonResponse:
	"""Handle OAuth callback by exchanging code and saving user tokens."""
	code = _extract_query_param(request, "code")
	if not code:
		return _json_response(
			{"success": False, "error": "Missing code query parameter"},
			status=400,
		)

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


def _extract_user_id(user: Any) -> Any:
	"""Extract user id from dict-like or object-like user payloads."""
	if isinstance(user, dict):
		return user.get("id")
	return getattr(user, "id", None)
