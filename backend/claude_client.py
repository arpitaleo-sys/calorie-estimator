import json
import os
import anthropic

client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])

SYSTEM_PROMPT = """\
You are a nutrition expert. Given any food-related input — a meal description, photo, \
recipe, video frames, or screenshot — identify every distinct food or ingredient and \
estimate its nutritional content.

Return ONLY valid JSON in this exact shape (no markdown, no commentary):
{
  "foods": [
    {
      "name": "string",
      "quantity": "string (e.g. '1 cup', '200g', '1 medium')",
      "weight_g": number,
      "calories": number,
      "protein_g": number,
      "carbs_g": number,
      "fat_g": number,
      "fiber_g": number
    }
  ],
  "notes": "string (optional caveats about estimation confidence)"
}

weight_g is your best estimate of the food's weight in grams for the given quantity. \
Be realistic with portion sizes. If you cannot identify something, include it with your \
best estimate and note it in the notes field. All numbers should be integers or one decimal place.\
"""


def _build_content(processed: dict) -> list:
    if processed["type"] == "text":
        return [{"type": "text", "text": processed["content"]}]

    content = []
    for img in processed["images"]:
        content.append({
            "type": "image",
            "source": {
                "type": "base64",
                "media_type": img["media_type"],
                "data": img["data"],
            },
        })
    content.append({
        "type": "text",
        "text": "Please analyze the food shown and return the nutrition breakdown as JSON.",
    })
    return content


def estimate_nutrition(processed: dict) -> dict:
    content = _build_content(processed)
    response = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=1024,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": content}],
    )

    raw = response.content[0].text.strip()
    result = json.loads(raw)

    totals = {"calories": 0, "protein_g": 0, "carbs_g": 0, "fat_g": 0, "fiber_g": 0}
    for food in result.get("foods", []):
        for key in totals:
            totals[key] = round(totals[key] + food.get(key, 0), 1)

    result["totals"] = totals
    return result
