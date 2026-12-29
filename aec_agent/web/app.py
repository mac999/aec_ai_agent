"""Flask application: puts services and routes together, and holds rules every request follows."""
from __future__ import annotations

from urllib.parse import urlparse

from flask import Flask, jsonify, request

from ..agent import build_agent
from ..config import Config
from ..flows import FlowError
from ..queries import NotFound
from . import access, routes
from .services import Services


def create_app(cfg: Config, agent=None) -> Flask:
    app = Flask(__name__)
    app.json.ensure_ascii = False
    most = cfg.at("vision.max_upload_mb")
    app.config["MAX_CONTENT_LENGTH"] = most << 20
    access.guard(app, cfg["web"]["access"])
    routes.register(app, Services(cfg, agent or build_agent(cfg)))

    @app.before_request
    def same_origin():
        """A page on another site must not drive the agent through the browser."""
        origin = request.headers.get("Origin")
        if request.method == "POST" and origin and urlparse(origin).netloc != request.host:
            return jsonify(error="cross-origin request refused"), 403

    @app.errorhandler(FlowError)
    def refused(e):
        return jsonify(error=e.code, info=e.info), 409 if e.code in ("flow.busy", "flow.idle") else 400

    @app.errorhandler(NotFound)
    def missing(_):
        return jsonify(error="not found"), 404

    @app.errorhandler(413)
    def too_large(_):
        return jsonify(error="error.too_large", vars={"n": most}), 413
    return app
