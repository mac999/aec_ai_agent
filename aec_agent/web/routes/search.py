from flask import Blueprint, jsonify, request


def blueprint(s):
    bp = Blueprint("search", __name__)

    @bp.get("/api/search")
    def search():
        q = request.args.get("q", "").strip()[:s.view["limits"]["question_chars"]]
        return jsonify(s.linked(s.agent.finder.search(q, s.view["limits"]["search_results"])) if q else [])
    return bp
