from flask import Blueprint, jsonify, request

from . import number, paging


def blueprint(s):
    bp, store, view = Blueprint("graph", __name__), s.agent.finder.graph, s.view["map"]

    @bp.get("/api/graph")
    def cited():
        return jsonify(s.graph.cited(request.args.getlist("id")))

    @bp.get("/api/graph/nodes")
    def nodes():
        return jsonify(store.find(request.args.get("label", ""), *paging(s.view)))

    @bp.get("/api/graph/relations")
    def relations():
        return jsonify(store.relations(request.args.get("rel", ""), *paging(s.view)))

    @bp.get("/api/graph/network")
    def network():
        rels = [r for r in request.args.get("rels", "").split(",") if r]
        return jsonify(s.graph.network(request.args.get("id", ""), number("hops", view["hops"], 1, view["max_hops"]),
                                       number("per", view["neighbours"], 1, view["max_neighbours"]), rels))

    @bp.get("/api/graph/schema")
    def schema():
        return jsonify(s.graph.schema())

    @bp.get("/api/graph/node")
    def node():
        got = s.graph.node(request.args.get("id", ""))
        if passage := got.pop("passage"):
            got.update(passage=passage["text"], source=s.links(passage))
        return jsonify(got)
    return bp
