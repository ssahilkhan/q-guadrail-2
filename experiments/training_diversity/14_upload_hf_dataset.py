"""Upload the prepared hard-negative dataset to the Hugging Face Hub.

Reads the token from the ``HF_TOKEN`` environment variable (or ``--token``) and
never prints it. Defaults to a public dataset repo named ``<user>/qguardian-prompts``.

Usage:
    $env:HF_TOKEN = "hf_..."; .venv\\Scripts\\python.exe experiments/training_diversity/14_upload_hf_dataset.py
    .venv\\Scripts\\python.exe experiments/training_diversity/14_upload_hf_dataset.py --repo-id me/name --private
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

from huggingface_hub import HfApi

ROOT = Path(__file__).resolve().parent.parent.parent
DEFAULT_FOLDER = ROOT / "experiments" / "training_diversity" / "hf_dataset"
DEFAULT_REPO_NAME = "qguardian-prompts"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--folder", type=Path, default=DEFAULT_FOLDER)
    ap.add_argument("--repo-id", default=None, help="<user>/<name>; default <user>/qguardian-prompts")
    ap.add_argument("--private", action="store_true", help="create a private repo (default public)")
    ap.add_argument("--token", default=os.environ.get("HF_TOKEN"))
    args = ap.parse_args()

    if not args.token:
        raise SystemExit("No token. Set HF_TOKEN or pass --token.")
    if not args.folder.is_dir():
        raise SystemExit(f"Folder not found: {args.folder}")

    api = HfApi(token=args.token)
    user = api.whoami()["name"]
    repo_id = args.repo_id or f"{user}/{DEFAULT_REPO_NAME}"

    url = api.create_repo(
        repo_id=repo_id,
        repo_type="dataset",
        private=args.private,
        exist_ok=True,
    )
    print(f"[repo] {url} (private={args.private})")

    files = sorted(p.name for p in args.folder.iterdir() if p.is_file())
    print(f"[upload] {len(files)} files from {args.folder}: {', '.join(files)}")
    api.upload_folder(
        repo_id=repo_id,
        folder_path=str(args.folder),
        repo_type="dataset",
        commit_message="Add Q-Guardian hard-negative balanced prompt-safety dataset",
        token=args.token,
    )

    listing = api.list_repo_files(repo_id=repo_id, repo_type="dataset")
    print(f"[done] https://huggingface.co/datasets/{repo_id}")
    print("[files] " + ", ".join(sorted(listing)))


if __name__ == "__main__":
    main()
