"""Secure interactive launcher for the Groq-backed local demo."""
import argparse
import getpass
import subprocess
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import httpx


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--clipboard", action="store_true",
                        help="Read the API key from the Windows clipboard without displaying it")
    args = parser.parse_args()
    if args.clipboard:
        try:
            result = subprocess.run(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", "Get-Clipboard -Raw"],
                capture_output=True, text=True, check=True, timeout=10,
            )
            key = result.stdout.strip()
        except (OSError, subprocess.SubprocessError):
            print("Could not read the clipboard. Copy the key and retry, or use the hidden prompt.")
            return 1
    else:
        key = getpass.getpass("Paste your Groq API key, then press Enter (hidden): ").strip()
    key = key.strip("\"'").strip()
    if not key:
        print("No key received. Copy the key and run with --clipboard.")
        return 1
    if not key.startswith("gsk_"):
        print("Expected a Groq key starting with gsk_. Get it from https://console.groq.com/keys")
        return 1
    try:
        response = httpx.get(
            "https://api.groq.com/openai/v1/models",
            headers={"Authorization": "Bearer " + key},
            timeout=20,
        )
    except httpx.HTTPError:
        print("Could not reach Groq. Check your connection and retry.")
        return 1
    if response.status_code != 200:
        print(f"Groq rejected the connection (HTTP {response.status_code}). The server was not started.")
        return 1
    model = "openai/gpt-oss-120b"
    if model not in {item["id"] for item in response.json().get("data", [])}:
        print("The configured model is not available to this Groq account.")
        return 1
    os.environ.update(
        LLM_API_KEY=key,
        LLM_BASE_URL="https://api.groq.com/openai/v1",
        LLM_MODEL=model,
        PORT="8021",
        HOST="127.0.0.1",
    )
    print("Groq key accepted. Starting Genie at http://127.0.0.1:8021")
    from twiggy.serve import main as serve
    serve()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
