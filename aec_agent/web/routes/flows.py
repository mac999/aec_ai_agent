"""Pipeline flows: edit, save, run and watch."""
from flask import Blueprint, jsonify, request

from ...flows import DEFAULT, FlowError
from . import number


def blueprint(s):
    bp, may = Blueprint("flows", __name__), s.view["flow"]

    def body() -> dict:
        d = request.get_json(silent=True)
        if not isinstance(d, dict):
            raise FlowError("flow.format")
        return d

    def described(name: str, flow: dict) -> dict:
        return {"name": name, "flow": flow, "problems": s.flows.problems(flow), "status": s.flows.status(name, flow)}

    @bp.before_request
    def allowed():
        need = {"flows.save": "edit", "flows.delete": "edit", "flows.run": "run", "flows.cancel": "run"}.get(request.endpoint)
        if need and not may[need]:
            return jsonify(error="flow.locked"), 403

    @bp.get("/api/flows")
    def index():
        return jsonify(flows=s.flows.names(), default=DEFAULT, catalog=s.flows.catalog())

    @bp.get("/api/flows/<name>")
    def show(name):
        return jsonify(described(name, s.flows.load(name)))

    @bp.post("/api/flows/<name>")
    def save(name):
        return jsonify(described(name, s.flows.save(name, body())))

    @bp.post("/api/flows/<name>/check")
    def check(name):
        """The same answer as saving, with nothing written."""
        return jsonify(described(name, s.flows.clean(body())))

    @bp.post("/api/flows/<name>/delete")
    def delete(name):
        run = s.runner.latest()
        if run and run["status"] == "running" and run["flow"] == name:
            raise FlowError("flow.busy", name=name)
        s.flows.delete(name)
        return jsonify(ok=True)

    @bp.post("/api/flow-runs")
    def run():
        d = body()
        only = d.get("only") or None
        if only is not None and not (isinstance(only, list) and all(isinstance(x, str) for x in only)):
            raise FlowError("flow.format")
        return jsonify(s.runner.start(str(d.get("name") or ""), only, bool(d.get("force"))))

    @bp.post("/api/flow-runs/stop")
    def cancel():
        s.runner.cancel()
        return jsonify(ok=True)

    @bp.get("/api/flow-runs/latest")
    def latest():
        run = s.runner.latest()
        if not run:
            return jsonify(run=None, log="", next=0)
        after = number("after", 0) if request.args.get("run") == run["id"] else 0
        text, at = s.runner.log(run["id"], after)
        return jsonify(run={k: v for k, v in run.items() if k != "pid"}, log=text, next=at)
    return bp
