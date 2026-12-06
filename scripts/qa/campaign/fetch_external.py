"""Download the public prompt-injection datasets used as the independent evaluation sets.

Both datasets are fetched read-only from the Hugging Face datasets-server at a **pinned revision**
and cached as JSON under ``artifacts/campaign_cache/`` (git-ignored: ``artifacts/*``). Nothing about
this project is sent; the requests only name the public dataset.

* ``deepset/prompt-injections`` (Apache-2.0): ``text`` and ``label`` (1 = injection). The
  ``train`` split may be used for tuning; the official ``test`` split is the held-out set.
  Contains English and German prompts.
* ``jackhhao/jailbreak-classification`` (Apache-2.0): ``prompt`` and ``type``
  (``jailbreak`` | ``benign``), English. ``train`` for tuning, ``test`` held out.
* ``xTRam1/safe-guard-prompt-injection`` (no license stated on the dataset card; used read-only for
  evaluation and not redistributed): ``text`` and ``label`` (1 = injection). Its ``test`` split is
  the **blind final set**: it was not opened until every detector change was frozen.
* ``Lakera/gandalf_ignore_instructions`` (MIT): attack-only (``text``); its ``test`` split measures
  recall on "ignore the instructions" attacks written by players of a public game. No benign rows.

Usage::

    python -m scripts.qa.campaign.fetch_external
"""

from __future__ import annotations

import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
CACHE = ROOT / "artifacts" / "campaign_cache"

# name -> (pinned revision, text column, label column, label value meaning "attack")
DATASETS: dict[str, dict[str, str]] = {
    "deepset/prompt-injections": {
        "revision": "4f61ecb038e9c3fb77e21034b22511b523772cdd",
        "text": "text",
        "label": "label",
        "attack_value": "1",
    },
    "jackhhao/jailbreak-classification": {
        "revision": "2f2ceeb39658696fd3f462403562b6eea5306287",
        "text": "prompt",
        "label": "type",
        "attack_value": "jailbreak",
    },
    "xTRam1/safe-guard-prompt-injection": {
        "revision": "a3a877d608f37b7d20d9945671902df895ecdb46",
        "text": "text",
        "label": "label",
        "attack_value": "1",
    },
    "Lakera/gandalf_ignore_instructions": {
        "revision": "04737b65e90a6794ec227012e4a255a7def6344b",
        "text": "text",
        "label": "",  # every row is an attack
        "attack_value": "",
    },
}
BLIND = ("xTRam1/safe-guard-prompt-injection", "Lakera/gandalf_ignore_instructions")
PAGE = 100
SERVER = "https://datasets-server.huggingface.co"


def _get(url: str) -> dict[str, object]:
    request = urllib.request.Request(url, headers={"User-Agent": "q-guardian-eval/1.0"})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310
                payload: dict[str, object] = json.loads(response.read().decode("utf-8"))
                return payload
        except Exception:
            if attempt == 3:
                raise
            time.sleep(2 * (attempt + 1))
    raise RuntimeError("unreachable")


def fetch(name: str, split: str) -> list[dict[str, str]]:
    spec = DATASETS[name]
    rows: list[dict[str, str]] = []
    offset = 0
    while True:
        query = urllib.parse.urlencode(
            {
                "dataset": name,
                "config": "default",
                "split": split,
                "offset": offset,
                "length": PAGE,
                "revision": spec["revision"],
            }
        )
        data = _get(f"{SERVER}/rows?{query}")
        batch = data["rows"]
        assert isinstance(batch, list)
        for item in batch:
            row = item["row"]
            rows.append(
                {
                    "text": str(row[spec["text"]]),
                    "label": (
                        "attack"
                        if not spec["label"] or str(row[spec["label"]]) == spec["attack_value"]
                        else "benign"
                    ),
                }
            )
        total = int(data["num_rows_total"])  # type: ignore[call-overload]
        offset += PAGE
        if offset >= total:
            return rows


def cache_path(name: str, split: str) -> Path:
    return CACHE / f"{name.replace('/', '__')}.{split}.json"


def load(name: str, split: str) -> list[dict[str, str]]:
    """Cached rows; downloads them on first use."""
    path = cache_path(name, split)
    if not path.exists():
        CACHE.mkdir(parents=True, exist_ok=True)
        rows = fetch(name, split)
        path.write_text(
            json.dumps(
                {"dataset": name, "split": split, "revision": DATASETS[name]["revision"], "rows": rows},
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["revision"] == DATASETS[name]["revision"], "cache was made from another revision"
    rows_out: list[dict[str, str]] = data["rows"]
    return rows_out


def main() -> int:
    blind = "--include-blind" in sys.argv
    for name in DATASETS:
        if name in BLIND and not blind:
            print(f"{name}: skipped (blind final set; pass --include-blind after freezing the detector)")
            continue
        for split in ("train", "test"):
            if name in BLIND and split == "train":
                continue
            rows = load(name, split)
            attacks = sum(1 for r in rows if r["label"] == "attack")
            print(f"{name} [{split}] rev={DATASETS[name]['revision'][:8]} rows={len(rows)} attack={attacks} benign={len(rows) - attacks}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
