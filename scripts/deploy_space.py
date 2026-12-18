"""Publish the game to a free Hugging Face Space.

    hf auth login                      # once, with a token that has write access
    python scripts/deploy_space.py     # creates or updates <your user>/sirr-al-balad

Only the game's files are uploaded (never .env). The Gemini key from .env is stored as a
private Space secret, which visitors cannot see.
"""

from __future__ import annotations

import argparse
import os
import pathlib
import shutil
import tempfile

from dotenv import dotenv_values
from huggingface_hub import HfApi

ROOT = pathlib.Path(__file__).resolve().parent.parent
UPLOAD = ["app.py", "requirements.txt", "LICENSE", "cases", "mystery"]
SETTINGS = {"LLM_PROVIDER": "gemini", "GOSSIP_EVERY": "4", "QUESTION_LIMIT": "20"}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--space", help="user/name (default: <your user>/sirr-al-balad)")
    args = ap.parse_args()

    api = HfApi()
    user = api.whoami()["name"]
    space = args.space or f"{user}/sirr-al-balad"
    url = f"https://huggingface.co/spaces/{space}"
    api.create_repo(space, repo_type="space", space_sdk="gradio", exist_ok=True)

    env = {**dotenv_values(ROOT / ".env"), **os.environ}
    if not env.get("GEMINI_API_KEY"):
        raise SystemExit("No GEMINI_API_KEY in .env")
    api.add_space_secret(space, "GEMINI_API_KEY", env["GEMINI_API_KEY"])
    if env.get("GROQ_API_KEY"):
        api.add_space_secret(space, "GROQ_API_KEY", env["GROQ_API_KEY"])
    for key, value in {**SETTINGS, "PUBLIC_URL": url}.items():
        api.add_space_variable(space, key, value)

    with tempfile.TemporaryDirectory() as tmp:
        stage = pathlib.Path(tmp)
        for name in UPLOAD:
            src = ROOT / name
            if src.is_dir():
                shutil.copytree(src, stage / name, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
            else:
                shutil.copy2(src, stage / name)
        shutil.copy2(ROOT / "space" / "README.md", stage / "README.md")
        api.upload_folder(folder_path=stage, repo_id=space, repo_type="space",
                          commit_message="Deploy the game from github.com/randnasser1/sirr-al-balad")
    print(f"Deployed: {url}\nIt builds for a minute or two; then anyone with the link can play.")


if __name__ == "__main__":
    main()
