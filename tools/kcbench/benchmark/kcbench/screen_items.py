#!/usr/bin/env python3
"""
Screen a mined answer key with a frontier model and drop the items it rejects.

    python cb.py screen --dry-run                 # how many items, and the first prompt
    python cb.py screen --limit 20                # smoke test
    python cb.py screen                           # judge every item, change no track
    python cb.py screen --apply                   # ... and drop the rejected ones
    python cb.py screen --provider openai --tracks uc1_safety,uc6_verdict_v2

The key is mined by rule, so no model writes a question or an answer, and this
stage keeps it that way: it only takes items out. The model sees what a reviewer
sees -- question, keyed answer, source excerpt -- and rejects an item whose
condition was mined as a requirement, whose subject is a fragment, or whose
answer does not follow.

Verdicts are kept in <out-dir>/ai_screen.json by item id and content digest, so
a rebuild pays only for new or changed items. An expert verdict in reviews.json
always wins: an item a person confirmed stays whatever the model says. Dropped
rows go to <out-dir>/ai_screen_dropped.jsonl with the reason.

Provider, model and key come from "auto_review" in the config; which tracks and
which verdicts drop an item from "screen". With "screen": {"enabled": true},
`cb.py build` runs this after the use-case tracks.

A screened key leans towards items the screening model finds sound. Name the
model when reporting scores, and read a score of its own family with that in mind.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Tuple

from kcbench.auto_review import (PROVIDERS, SYSTEM, VERDICTS, item_prompt, judge_rows,
                                 make_reviewer, settings_for)
from kcbench.common import (TRACKS_HELP, add_common_args, log, read_jsonl, resolve_config,
                            resolve_tracks, track_files, utc_now, write_json, write_jsonl)

LOG = log("screen")

STORE, DROPPED = "ai_screen.json", "ai_screen_dropped.jsonl"

SETTINGS_DEFAULTS: Dict[str, Any] = {
    "enabled": False,
    "tracks": "sft,probe,uc",
    "drop": ["broken", "ambiguous"],
}


def screen_settings(cfg: Dict[str, Any]) -> Dict[str, Any]:
    s = {**SETTINGS_DEFAULTS, **(cfg.get("screen") or {})}
    unknown = [v for v in s["drop"] if v not in VERDICTS or v == "ok"]
    if unknown:
        raise SystemExit(f"screen.drop: {unknown} is not one of broken, ambiguous")
    return s


def review_row(item: Dict[str, Any]) -> Dict[str, Any]:
    """The item as the reviewer prompt expects it."""
    return {**{k: item.get(k) for k in ("id", "question_ko", "question_en", "answer", "eval_type",
                                        "clause", "threshold", "context", "cite")},
            "scenario": item.get("scenario_ko"),
            "document": item.get("doc"),
            "source_question": item.get("subject") if item.get("eval_type") == "verdict" else None}


def verdict_key(item: Dict[str, Any]) -> str:
    """
    The id and a digest of what the model is shown. The id alone is not enough:
    uc6_verdict and uc6_verdict_v2 give one id to two wordings of a question.
    """
    shown = SYSTEM + item_prompt(review_row(item))
    return f"{item['id']}#{hashlib.sha256(shown.encode('utf-8')).hexdigest()[:12]}"


def load_json(path: Path) -> Dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def split_rows(rows: List[dict], verdicts: Dict[str, dict], human: Dict[str, dict],
               drop: List[str]) -> Tuple[List[dict], List[dict]]:
    """(kept, dropped). An expert verdict overrides the model's."""
    kept, dropped = [], []
    for r in rows:
        ai = verdicts.get(verdict_key(r)) or {}
        judged = (human.get(r["id"]) or {}).get("verdict")
        (dropped if not judged and ai.get("verdict") in drop else kept).append(r)
    return kept, dropped


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Screen a mined answer key with a frontier model",
        formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    add_common_args(ap)
    ap.add_argument("--tracks", help=f"override screen.tracks. {TRACKS_HELP}")
    ap.add_argument("--provider", choices=sorted(PROVIDERS),
                    help="override auto_review.provider")
    ap.add_argument("--model", help="override the provider's model")
    ap.add_argument("--limit", type=int, help="judge at most this many items")
    ap.add_argument("--redo", action="store_true", help="judge again items already on file")
    ap.add_argument("--secrets", metavar="FILE", help="override auto_review.secrets_file")
    ap.add_argument("--apply", action="store_true",
                    help="rewrite the track files without the rejected items")
    ap.add_argument("--dry-run", action="store_true",
                    help="count the items and print the first prompt; no API call")
    args = ap.parse_args()
    cfg = resolve_config(args)
    sc = screen_settings(cfg)
    s = settings_for(cfg, args.provider, args.model)
    for name in ("httpx", "httpx2"):
        logging.getLogger(name).setLevel(logging.WARNING)

    out = Path(cfg["out_dir"])
    files = track_files(cfg)
    wanted = resolve_tracks(args.tracks or sc["tracks"], cfg)
    unknown = [t for t in wanted if t not in files]
    if unknown:
        LOG.error("unknown track(s) %s; known: %s", unknown, sorted(files))
        return 2

    tracks: Dict[str, List[dict]] = {}
    for t in wanted:
        path = out / files[t]
        if not path.is_file():
            LOG.warning("%s not built - skipping", path.name)
            continue
        tracks[files[t]] = read_jsonl(path)

    human = load_json(out / "reviews.json").get("items") or {}
    store = load_json(out / STORE)
    verdicts: Dict[str, dict] = store.get("items") or {}

    todo, wanted_keys = [], set()
    for rows in tracks.values():
        for item in rows:
            # an image item has no excerpt to judge the answer against
            if not item.get("context") or item["id"] in human:
                continue
            key = verdict_key(item)
            if key not in wanted_keys and (key not in verdicts or args.redo):
                todo.append({**review_row(item), "id": key})
            wanted_keys.add(key)
    total = sum(len(r) for r in tracks.values())
    LOG.info("%d item(s) in %d track(s): %d to judge with %s %s", total, len(tracks),
             len(todo), s["provider"], s["opts"].get("model"))
    if args.limit:
        todo = todo[:args.limit]
    if args.dry_run:
        chars = sum(len(SYSTEM) + len(item_prompt(r)) for r in todo)
        LOG.info("%d request(s), %d characters of input", len(todo), chars)
        if todo:
            print("--- user (" + todo[0]["id"] + ") ---\n" + item_prompt(todo[0]))
        return 0

    failed: List[str] = []

    def save(done: Dict[str, dict]) -> None:
        verdicts.update(done)
        write_json(out / STORE, {"updated_at": utc_now(), "items": verdicts})

    if todo:
        _, failed = judge_rows(make_reviewer(s, args.secrets or ""), todo, s, save)

    unjudged = len(wanted_keys - set(verdicts))
    dropped_rows: List[dict] = []
    rewritten: Dict[str, List[dict]] = {}
    for name, rows in tracks.items():
        kept, dropped = split_rows(rows, verdicts, human, sc["drop"])
        counts = Counter((verdicts.get(verdict_key(r)) or {}).get("verdict") for r in rows)
        LOG.info("%-26s %4d item(s): %s; %d rejected, %d kept", name, len(rows),
                 ", ".join(f"{v} {counts[v]}" for v in VERDICTS), len(dropped), len(kept))
        if args.apply and dropped:
            rewritten[name] = kept
            dropped_rows += [{**r, "track_file": name, "ai_screen": verdicts[verdict_key(r)]}
                             for r in dropped]
    if failed or unjudged:
        LOG.warning("%d item(s) have no verdict and were kept; run again to judge them",
                    unjudged)
    if dropped_rows:
        path = out / DROPPED
        fresh = {(r["track_file"], r["id"]) for r in dropped_rows}
        before = [r for r in read_jsonl(path)
                  if (r["track_file"], r["id"]) not in fresh] if path.is_file() else []
        write_jsonl(path, before + dropped_rows)
        for name, kept in rewritten.items():
            write_jsonl(out / name, kept)
        LOG.info("dropped %d item(s); they are in %s", len(dropped_rows), path.name)
    elif not args.apply:
        LOG.info("no track was changed; --apply drops the rejected items")
    return 1 if failed and len(failed) == len(todo) else 0


if __name__ == "__main__":
    raise SystemExit(main())
