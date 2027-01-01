"""HTTP addresses, one module per page. Each has `blueprint(services)`; add its name to PAGES."""
from __future__ import annotations

from importlib import import_module

from flask import request

PAGES = ("chat", "search", "data", "graph", "evaluation", "metrics", "documents", "flows", "export")


def register(app, services) -> None:
    for name in PAGES:
        app.register_blueprint(import_module(f"{__name__}.{name}").blueprint(services))


def number(name: str, default: int, low: int = 0, high: int | None = None) -> int:
    """A whole number from the address, kept inside its limits."""
    n = max(low, request.args.get(name, default, type=int))
    return n if high is None else min(n, high)


def paging(view: dict) -> tuple[str, int, int]:
    """(words to look for, offset, page size)"""
    n = view["limits"]
    return request.args.get("q", "").strip()[:n["query_chars"]], number("offset", 0), number("limit", n["page_size"], 1, n["page_size_max"])
