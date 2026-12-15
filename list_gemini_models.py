
import os
import json
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from dotenv import load_dotenv

load_dotenv(override=True)

api_key = (
    os.getenv("GOOGLE_API_KEY")
    or os.getenv("GEMINI_API_KEY")
)

if not api_key:
    raise RuntimeError("Google API key is missing.")

url = "https://generativelanguage.googleapis.com/v1beta/models"

request = Request(
    url,
    headers={"x-goog-api-key": api_key}
)

try:
    with urlopen(request, timeout=30) as response:
        data = json.load(response)

    print("=" * 50)
    print("Available Gemini Models")
    print("=" * 50)

    for model in data.get("models", []):
        methods = model.get(
            "supportedGenerationMethods", []
        )

        if "generateContent" in methods:
            print(model["name"])

except HTTPError as exc:
    print(f"Google API Error: HTTP {exc.code}")
    print(exc.reason)
