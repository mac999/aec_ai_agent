"""Scores, and the answer keys beside every answer."""
from flask import Blueprint, jsonify, request, send_file


def blueprint(s):
    bp = Blueprint("evaluation", __name__)

    @bp.get("/api/evaluation")
    def scores():
        return jsonify(s.catalog.evaluation())

    @bp.get("/api/evaluation/items")
    def items():
        return jsonify(s.review.rows(request.args.get("usecase", "all")))

    @bp.get("/api/evaluation/item")
    def item():
        d = s.review.detail(request.args.get("id", ""))
        return jsonify({**d, "source": s.brief(d["source"], "text") if d["source"] else None,
                        "answers": [{**a, "sources": [s.brief(c) for c in a["sources"]]} for a in d["answers"]]})

    @bp.get("/api/evaluation/image")
    def image():
        return send_file(s.review.image(request.args.get("id", "")), conditional=True)
    return bp
