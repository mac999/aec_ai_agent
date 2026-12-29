"""Pipeline state, dataset records and vector search."""
from flask import Blueprint, jsonify, request

from . import paging


def blueprint(s):
    bp = Blueprint("data", __name__)

    def linked(found):
        known = s.library.by_id
        return jsonify({**found, "rows": [{**r, "links": s.links(known[r["id"]])} if r["id"] in known else r for r in found["rows"]]})

    @bp.get("/api/data")
    def overview():
        return jsonify(s.catalog.overview())

    @bp.get("/api/datasets")
    def datasets():
        return jsonify(s.datasets.summary())

    @bp.get("/api/datasets/<kind>/<part>")
    def rows(kind, part):
        return linked(s.datasets.rows(kind, part, *paging(s.view)))

    @bp.get("/api/vectors/nearest")
    def nearest():
        q, row = paging(s.view)[0], request.args.get("row", type=int)
        if row is None and not q:
            return jsonify(error="q or row is needed"), 400
        return linked(s.datasets.nearest(q, row))
    return bp
