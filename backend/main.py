from dotenv import load_dotenv
load_dotenv()

import asyncio
import mimetypes
import os
import tempfile
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, File, Form, UploadFile, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from input_router import process_text, process_image_bytes, process_url, _extract_frames
from claude_client import estimate_nutrition
from usda import lookup_food

app = FastAPI(title="Calorie Estimator API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

STATIC_DIR = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/")
def index():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/analyze")
async def analyze(
    text: Optional[str] = Form(None),
    url: Optional[str] = Form(None),
    file: Optional[UploadFile] = File(None),
):
    if not any([text, url, file]):
        raise HTTPException(status_code=400, detail="Provide text, url, or file.")

    try:
        if file:
            data = await file.read()
            media_type = file.content_type or mimetypes.guess_type(file.filename or "")[0] or "image/jpeg"

            if media_type.startswith("video/"):
                suffix = "." + (file.filename or "video.mp4").rsplit(".", 1)[-1]
                with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
                    tmp.write(data)
                    tmp_path = tmp.name
                try:
                    frames = _extract_frames(tmp_path)
                    processed = {"type": "image", "images": [{"data": f, "media_type": "image/jpeg"} for f in frames]}
                finally:
                    os.unlink(tmp_path)
            else:
                processed = await process_image_bytes(data, media_type)

        elif url:
            processed = await process_url(url)

        else:
            processed = await process_text(text)

        result = estimate_nutrition(processed)
        result = await _refine_with_usda(result)
        return result

    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Analysis failed: {str(e)}")


async def _refine_with_usda(result: dict) -> dict:
    """Replace Claude's nutrition estimates with USDA data where a match is found."""
    foods = result.get("foods", [])
    usda_results = await asyncio.gather(*[lookup_food(f["name"]) for f in foods])

    macro_keys = ["calories", "protein_g", "carbs_g", "fat_g", "fiber_g"]
    usda_map = {
        "calories": "calories_per_100g",
        "protein_g": "protein_per_100g",
        "carbs_g": "carbs_per_100g",
        "fat_g": "fat_per_100g",
        "fiber_g": "fiber_per_100g",
    }

    for food, usda in zip(foods, usda_results):
        if not usda:
            continue
        weight = food.get("weight_g") or 100
        scale = weight / 100
        for key in macro_keys:
            per_100g = usda.get(usda_map[key], 0) or 0
            food[key] = round(per_100g * scale, 1)
        food["source"] = "USDA"

    totals = {k: 0 for k in macro_keys}
    for food in foods:
        for k in macro_keys:
            totals[k] = round(totals[k] + food.get(k, 0), 1)
    result["totals"] = totals
    return result
