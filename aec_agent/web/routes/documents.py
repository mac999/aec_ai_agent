"""A document opened at the clause that was cited."""
from flask import Blueprint, Response, jsonify, render_template, request, send_file

from ...queries import NotFound


def blueprint(s):
    bp, lib = Blueprint("documents", __name__), s.library

    def asked():
        return request.args.get("id", "")

    @bp.get("/document")
    def document():
        hit = lib.passage(asked(), request.args.get("chunk", ""))
        return render_template("document.html", doc=hit, links=s.links(hit), pages=lib.page_count(hit["doc_id"]),
                               number=lib.page_number(hit), has_file=bool(lib.file(hit["doc_id"])), **s.page())

    @bp.get("/api/document")
    def sections():
        return jsonify(lib.sections(asked()))

    @bp.get("/api/document/page")
    def page():
        return Response(lib.page_image(asked(), request.args.get("n", 0, type=int)), mimetype="image/png",
                        headers={"Cache-Control": "private, max-age=3600"})

    @bp.get("/original")
    def original():
        path = lib.file(asked())
        if not path:
            raise NotFound(asked())
        return send_file(path, as_attachment=path.suffix != ".pdf", download_name=path.name, conditional=True)
    return bp
