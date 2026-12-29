"""Command line entry point.

    python run.py pipeline [--only STAGE,...] [--force]
    python run.py status
    python run.py ask "question" [--image photo.jpg]
    python run.py metrics [--source web]
    python run.py web
    python run.py --agent NAME ...        another profile from config/agents
    python run.py --flow NAME ...         a flow from config/flows, in its own workspace
"""
from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path

from aec_agent.config import load


def main() -> int:
    ap = argparse.ArgumentParser(description="Standards review agent")
    ap.add_argument("-c", "--config")
    ap.add_argument("-a", "--agent", help="agent profile: a file name in config/agents")
    ap.add_argument("-f", "--flow", help="flow: a file name in config/flows")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("pipeline", help="build data, graph, index and scores")
    p.add_argument("--only", help="comma-separated stages")
    p.add_argument("--force", action="store_true")
    p.add_argument("--record", type=Path, help=argparse.SUPPRESS)      # where a run started by the web view reports
    sub.add_parser("status", help="show what is built")
    q = sub.add_parser("ask", help="ask one question")
    q.add_argument("question")
    q.add_argument("--image", action="append", default=[], help="photo, scan or PDF; may be repeated")
    m = sub.add_parser("metrics", help="summarise the performance log")
    m.add_argument("--source", help="only requests whose source starts with this: web, cli, eval")
    w = sub.add_parser("web", help="start the web view")
    w.add_argument("--port", type=int)
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s", datefmt="%H:%M:%S")
    cfg = load(args.config, args.agent)
    if args.flow:
        from aec_agent.flows import Flows
        flows = Flows(cfg)
        cfg = flows.config(args.flow)
    if args.cmd == "pipeline" and args.flow:
        from aec_agent.flows.runner import execute
        execute(flows, args.flow, args.only.split(",") if args.only else None, args.force, args.record)
    elif args.cmd == "pipeline":
        from aec_agent.pipeline import Pipeline
        Pipeline(cfg).run(args.only.split(",") if args.only else None, args.force)
    elif args.cmd == "status":
        from aec_agent.pipeline import Pipeline
        for r in Pipeline(cfg).status():
            print(f"{r['stage']:<11}{r['status']:<9}{r['finished_at'] or '-':<21}{json.dumps(r['counts'], ensure_ascii=False)}")
    elif args.cmd == "ask":
        from aec_agent.agent import build_agent
        from aec_agent.vision import load_images
        v = cfg["vision"]
        images = [i for f in args.image for i in load_images(Path(f).read_bytes(), v["max_long_edge"], v["max_pages"])]
        r = build_agent(cfg).run(args.question, images=images, source="cli")
        for x in r["verdicts"]:
            print(f"[{x['verdict']}] {x['item']} {x['value']} - {x['reason']}")
        print(r["answer"])
    elif args.cmd == "metrics":
        from aec_agent.telemetry import PerfLog, summarise
        rows = [r for r in PerfLog(cfg).read("requests") if r["source"].startswith(args.source or "")]
        print(json.dumps(summarise(rows), ensure_ascii=False, indent=1))
    else:
        from aec_agent.web.app import create_app
        create_app(cfg).run(host=cfg.at("web.host"), port=args.port or cfg.at("web.port"), threaded=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
