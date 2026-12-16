import os
from dotenv import load_dotenv
from google import genai

load_dotenv()
raw_tokens = os.getenv("GEMINI_TOKENS") or os.getenv("GEMINI_TOKEN") or ""
tokens = [t.strip() for t in raw_tokens.split(",") if t.strip()]

if not tokens:
    raise ValueError("GEMINI_TOKENS or GEMINI_TOKEN is missing in .env file.")

for i, token in enumerate(tokens):
    print(f"\n--- Checking Token {i} ---")
    try:
        client = genai.Client(api_key=token)
        for m in client.models.list():
            actions = getattr(m, "supported_actions", None) or []
            if "generateContent" in actions:
                print(f"Name: {m.name} | Display Name: {m.display_name}")
    except Exception as e:
        print(f"Error for token {i}: {e}")
