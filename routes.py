from __future__ import annotations

import httpx
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import RedirectResponse

from handler import connect_youtube_handler, youtube_callback_handler

router = APIRouter(prefix="/youtube", tags=["youtube"])

YOUTUBE_API_BASE_URL = "https://www.googleapis.com/youtube/v3"


# ---------------------------
# Dependencies
# ---------------------------

def get_current_user() -> Dict[str, Any]:
    return {"id": 1, "email": "user@example.com"}


def get_user_youtube_tokens(
    user: Dict[str, Any] = Depends(get_current_user)
) -> Dict[str, Any]:
    # TODO: fetch from DB
    return {
        "access_token": "mock_access_token",
        "refresh_token": "mock_refresh_token",
    }


# ---------------------------
# HTTP CLIENT (REUSABLE CORE)
# ---------------------------

async def youtube_get(
    endpoint: str,
    access_token: str,
    params: Dict[str, Any],
) -> Dict[str, Any]:

    if not access_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing access token",
        )

    url = f"{YOUTUBE_API_BASE_URL}/{endpoint}"

    async with httpx.AsyncClient(timeout=15) as client:
        try:
            # API call with auth header
            response = await client.get(
                url,
                params=params,
                headers={"Authorization": f"Bearer {access_token}"},
            )

            # central HTTP error handling
            response.raise_for_status()
            return response.json()

        except httpx.HTTPStatusError as exc:
            detail = "YouTube API error"
            try:
                data = exc.response.json()
                detail = data.get("error", {}).get("message", detail)
            except Exception:
                pass

            raise HTTPException(
                status_code=exc.response.status_code,
                detail=detail,
            )

        except httpx.RequestError as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Network error: {str(exc)}",
            )

# ---------------------------
# OAuth flow
# ---------------------------

def connect_youtube_service(user: Dict[str, Any]) -> RedirectResponse:
    result = connect_youtube_handler(user)

    if result.get("type") != "redirect":
        raise HTTPException(status_code=500, detail="Invalid handler response")

    return RedirectResponse(
        url=result["url"],
        status_code=result.get("status", 302),
    )


def youtube_callback_service(request: Request, user: Dict[str, Any]) -> Dict[str, Any]:
    result = youtube_callback_handler(request, user)

    if result.get("type") != "json":
        raise HTTPException(status_code=500, detail="Invalid callback response")

    if result.get("status", 200) >= 400:
        raise HTTPException(
            status_code=result["status"],
            detail=result.get("body", {}).get("error", "OAuth failed"),
        )

    return result["body"]


# ---------------------------
# ROUTES
# ---------------------------

@router.get("/connect")
async def connect_youtube_endpoint(user=Depends(get_current_user)):
    return connect_youtube_service(user)


@router.get("/callback")
async def youtube_callback_endpoint(request: Request, user=Depends(get_current_user)):
    return youtube_callback_service(request, user)


@router.get("/channel")
async def get_channel_endpoint(
    user=Depends(get_current_user),
    tokens=Depends(get_user_youtube_tokens),
):
    payload = await youtube_get(
        endpoint="channels",
        access_token=tokens["access_token"],
        params={
            "part": "id,snippet,contentDetails",
            "mine": "true",
        },
    )

    return {"success": True, "data": payload}


@router.get("/videos")
async def list_videos_endpoint(
    limit: int = 10,
    user=Depends(get_current_user),
    tokens=Depends(get_user_youtube_tokens),
):
    playlist_id = "TODO_UPLOADS_PLAYLIST_ID"

    payload = await youtube_get(
        endpoint="playlistItems",
        access_token=tokens["access_token"],
        params={
            "part": "snippet,contentDetails",
            "playlistId": playlist_id,
            "maxResults": limit,
        },
    )

    return {"success": True, "data": payload}


@router.get("/videos/{video_id}/comments")
async def list_comments_endpoint(
    video_id: str,
    limit: int = 20,
    user=Depends(get_current_user),
    tokens=Depends(get_user_youtube_tokens),
):
    payload = await youtube_get(
        endpoint="commentThreads",
        access_token=tokens["access_token"],
        params={
            "part": "snippet,replies",
            "videoId": video_id,
            "maxResults": limit,
            "textFormat": "plainText",
        },
    )

    return {"success": True, "data": payload}