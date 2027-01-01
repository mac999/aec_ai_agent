"""Files made from reviews: one answer as a report, and many values from a spreadsheet."""
import json
from urllib.parse import quote

from flask import Blueprint, Response, jsonify, request

from ..batch import BatchError, judge_all, read_table, to_xlsx
from ..report import FORMATS, read_turn


def _file(data: bytes, mime: str, name: str) -> Response:
    return Response(data, mimetype=mime, headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}"})


def blueprint(s):
    bp, limits = Blueprint("export", __name__), s.view["limits"]

    def words(lang: str, group: str) -> dict:
        text = s.packs.get(lang, s.packs[s.view["language"]])["text"]
        return {k.split(".", 1)[1]: v for k, v in text.items() if k.startswith(group + ".")}

    @bp.post("/api/report")
    def report():
        body = request.get_json(silent=True) or {}
        fmt = str(body.get("format"))
        if fmt not in FORMATS:
            return jsonify(error="error.request"), 400
        turn = read_turn(body.get("turn"), limits)
        if not turn["question"] and not turn["answer"]:
            return jsonify(error="error.empty"), 400
        make, mime = FORMATS[fmt]
        return _file(make(turn, words(str(body.get("lang")), "report")), mime, f"review.{fmt}")

    @bp.post("/api/batch")
    def batch():
        f = request.files.get("table")
        if not f:
            return jsonify(error="error.batch_file"), 400
        try:
            rows = read_table(f.filename or "", f.read(), limits["batch_rows"])
        except BatchError as e:
            return jsonify(error=str(e)), 400

        def stream():
            yield f"event: rows\ndata: {json.dumps([r['question'] for r in rows], ensure_ascii=False)}\n\n"
            for i, r in judge_all(s.agent, rows, min(limits["batch_workers"], s.cfg.at("llm.max_concurrent"))):
                yield f"event: row\ndata: {json.dumps({'i': i, **r}, ensure_ascii=False)}\n\n"
            yield "event: done\ndata: {}\n\n"
        return Response(stream(), mimetype="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    @bp.post("/api/batch/xlsx")
    def batch_xlsx():
        body = request.get_json(silent=True) or {}
        rows = [r for r in body.get("rows") or [] if isinstance(r, dict)][:limits["batch_rows"]]
        w = words(str(body.get("lang")), "batch")
        heads = [w["no"], w["question"], w["item"], w["value"], w["result"], w["reason"], w["clause"]]
        return _file(to_xlsx(rows, heads), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "batch_review.xlsx")
    return bp
