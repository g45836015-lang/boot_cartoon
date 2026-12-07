import json
import os
from pathlib import Path
from typing import List, Optional

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

from config import Channel3DConfig


def upload_3d_short(
    channel: Channel3DConfig,
    video_path: Path,
    title: str,
    description: str,
    tags: List[str],
) -> Optional[str]:
    if os.getenv("ENABLE_YOUTUBE_UPLOAD", "").strip().lower() != "true":
        print(f"[YouTube:{channel.code}] Upload desativado (ENABLE_YOUTUBE_UPLOAD != true).")
        return None

    client_id = os.getenv("YOUTUBE_CLIENT_ID", "").strip()
    client_secret = os.getenv("YOUTUBE_CLIENT_SECRET", "").strip()
    refresh_token = os.getenv(channel.youtube_token_env, "").strip()
    if not (client_id and client_secret and refresh_token):
        print(f"[YouTube:{channel.code}] Credenciais OAuth ausentes ({channel.youtube_token_env}).")
        return None

    creds = Credentials(
        token=None,
        refresh_token=refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=client_id,
        client_secret=client_secret,
        scopes=["https://www.googleapis.com/auth/youtube.upload", "https://www.googleapis.com/auth/youtube.readonly"],
    )
    creds.refresh(Request())
    yt = build("youtube", "v3", credentials=creds)

    body = {
        "snippet": {
            "title": title[:95],
            "description": f"{description}\n\n{' '.join(tags)}",
            "tags": [t.lstrip("#") for t in tags][:15],
            "categoryId": "27",
            "defaultLanguage": channel.language,
        },
        "status": {
            "privacyStatus": os.getenv("YOUTUBE_PRIVACY_STATUS", "public"),
            "selfDeclaredMadeForKids": False,
            # Disclosure oficial de conteúdo sintético/gerado por IA (política 2024+)
            "containsSyntheticMedia": os.getenv("YOUTUBE_AI_DISCLOSURE", "true").strip().lower() == "true",
        },
    }
    media = MediaFileUpload(str(video_path), chunksize=-1, resumable=True, mimetype="video/mp4")
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    resp = None
    while resp is None:
        _, resp = req.next_chunk()
    vid_id = resp.get("id")
    print(f"[YouTube:{channel.code}] Short 3D publicado -> https://youtube.com/shorts/{vid_id}")
    return vid_id
