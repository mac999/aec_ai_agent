"""One shared password for a web view that is open to the internet (HTTP Basic, any user name)."""
from __future__ import annotations

import hmac
import os

from flask import Flask, Response, request

MIN_LENGTH = 12


def guard(app: Flask, cfg: dict) -> None:
    password = os.environ.get(cfg["password_env"], "")
    if cfg["required"] and len(password) < MIN_LENGTH:
        raise RuntimeError(f"{cfg['password_env']} must be set to at least {MIN_LENGTH} characters")

    @app.get("/healthz")
    def health():
        return "ok"

    @app.before_request
    def check():
        if not password or request.endpoint == "health":
            return None
        given = request.authorization
        if given and given.type == "basic" and hmac.compare_digest((given.password or "").encode(), password.encode()):
            return None
        return Response("Password required", 401, {"WWW-Authenticate": 'Basic realm="Standards review", charset="UTF-8"'})
