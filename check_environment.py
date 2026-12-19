"""Local-only checks. This script never prints API keys or calls a data provider."""
import importlib.metadata
import json
import os
import platform
import sys
from urllib.error import URLError
from urllib.request import urlopen


def main():
    print(f"Python: {platform.python_version()} | {sys.executable}")
    failed = not ((3, 10) <= sys.version_info[:2] < (3, 14))
    for name in ("crewai", "streamlit", "pandas", "plotly", "requests", "litellm"):
        try:
            print(f"{name}: {importlib.metadata.version(name)}")
        except importlib.metadata.PackageNotFoundError:
            print(f"{name}: CHUA CAI")
            failed = True
    try:
        with urlopen("http://127.0.0.1:11434/api/tags", timeout=5) as response:
            models = [item["name"] for item in json.load(response).get("models", [])]
        expected = os.getenv("OLLAMA_MODEL", "qwen3:1.7b")
        print(f"Ollama: OK | Models: {models}")
        if expected not in models:
            print(f"CHUA TAI MODEL: {expected}")
            failed = True
    except (URLError, TimeoutError, OSError) as exc:
        print(f"Ollama: CHUA SAN SANG ({type(exc).__name__})")
        failed = True
    print("Nguon truc tuyen: dung check_vnstock_access.py de kiem tra tai khoan va nguon da chon.")
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
