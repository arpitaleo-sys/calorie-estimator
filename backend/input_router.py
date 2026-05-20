import base64
import re
import tempfile
import os
from pathlib import Path
from typing import Optional

import cv2
import httpx
from bs4 import BeautifulSoup


SOCIAL_MEDIA_PATTERNS = [
    r"instagram\.com",
    r"tiktok\.com",
    r"reels?/",
]


def is_social_media_url(url: str) -> bool:
    return any(re.search(p, url) for p in SOCIAL_MEDIA_PATTERNS)


def _encode_image_file(path: str) -> str:
    with open(path, "rb") as f:
        return base64.standard_b64encode(f.read()).decode("utf-8")


def _extract_frames(video_path: str, max_frames: int = 6) -> list[str]:
    """Extract evenly spaced frames from video, return as base64 JPEG strings."""
    cap = cv2.VideoCapture(video_path)
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    indices = [int(i * total / max_frames) for i in range(max_frames)]

    frames = []
    for idx in indices:
        cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
        ret, frame = cap.read()
        if not ret:
            continue
        _, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
        frames.append(base64.standard_b64encode(buf.tobytes()).decode("utf-8"))

    cap.release()
    return frames


async def process_text(text: str) -> dict:
    return {"type": "text", "content": text}


async def process_image_bytes(data: bytes, media_type: str) -> dict:
    b64 = base64.standard_b64encode(data).decode("utf-8")
    return {"type": "image", "images": [{"data": b64, "media_type": media_type}]}


async def process_url(url: str) -> dict:
    if is_social_media_url(url):
        return await _process_social_video(url)
    return await _process_blog_url(url)


async def _process_blog_url(url: str) -> dict:
    async with httpx.AsyncClient(follow_redirects=True, timeout=15) as client:
        resp = await client.get(url, headers={"User-Agent": "Mozilla/5.0"})
        resp.raise_for_status()

    soup = BeautifulSoup(resp.text, "html.parser")
    for tag in soup(["script", "style", "nav", "footer", "header", "aside"]):
        tag.decompose()

    text = soup.get_text(separator="\n", strip=True)
    # Trim to avoid huge payloads
    text = "\n".join(line for line in text.splitlines() if line.strip())[:6000]
    return {"type": "text", "content": f"Recipe page content:\n\n{text}"}


async def _process_social_video(url: str) -> dict:
    import yt_dlp

    with tempfile.TemporaryDirectory() as tmpdir:
        output_path = os.path.join(tmpdir, "video.%(ext)s")
        ydl_opts = {
            "format": "mp4/bestvideo[ext=mp4]",
            "outtmpl": output_path,
            "quiet": True,
            "no_warnings": True,
        }
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            ydl.download([url])

        # Find the downloaded file
        files = list(Path(tmpdir).glob("video.*"))
        if not files:
            raise ValueError("Could not download video from URL")

        frames = _extract_frames(str(files[0]))

    if not frames:
        raise ValueError("Could not extract frames from video")

    return {
        "type": "image",
        "images": [{"data": f, "media_type": "image/jpeg"} for f in frames],
    }
