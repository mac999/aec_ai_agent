from flask import Blueprint, jsonify


def blueprint(s):
    bp = Blueprint("metrics", __name__)

    @bp.get("/api/metrics")
    def metrics():
        return jsonify(s.catalog.metrics())
    return bp
