"""The first page, and questions put to the agent."""
import json

from flask import Blueprint, Response, jsonify, render_template, request

from ...vision import ImageError, load_images
from ..conversation import read_context
from ..followup import read_history


def blueprint(s):
    bp, vision = Blueprint("chat", __name__), s.cfg["vision"]

    @bp.get("/")
    def index():
        return render_template("index.html", documents=sum(d["current"] for d in s.catalog.documents()),
                               model=s.cfg.at("llm.model"), max_files=vision["max_pages"], **s.page())

    @bp.get("/api/ready")
    def ready():
        return jsonify(s.readiness.state())

    @bp.post("/api/ask")
    def ask():
        """JSON, or a multipart form when pictures come along. Pictures are not kept."""
        form = request.form if request.files else request.get_json(silent=True) or {}
        question = str(form.get("question") or "").strip()[:s.view["limits"]["question_chars"]]
        most = vision["max_pages"]
        try:
            images = [i for f in request.files.getlist("image")[:most] for i in load_images(f.read(), vision["max_long_edge"], most)][:most]
        except ImageError as e:
            return jsonify(error=str(e)), 400
        if not question and not images:
            return jsonify(error="error.empty"), 400

        history = form.get("history")
        if isinstance(history, str):        # a multipart form carries it as text
            try:
                history = json.loads(history)
            except ValueError:
                history = None
        history = read_history(history, s.view["limits"])

        def stream():
            for kind, data in s.conversation.events(question, images, read_context(form.get("context")), str(form.get("lang")), history):
                yield f"event: {kind}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n" if kind else ": keep-alive\n\n"
        return Response(stream(), mimetype="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
    return bp
