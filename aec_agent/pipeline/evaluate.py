"""Before/after comparison of every configured system on the answer keys."""
from ..evaluation import Evaluator
from . import STAGES, Stage


@STAGES.register("evaluate")
class Evaluate(Stage):
    needs = ("benchmark", "index", "graph")
    settings = ("evaluation", "agent", "retrieval", "llm", "vision")
    files = ("aec_agent/agent/*.py", "aec_agent/usecases/graders.py", "aec_agent/checker.py")

    def outputs(self):
        return [self.out / "evaluation" / "summary.json"]

    def run(self):
        out = Evaluator(self.cfg).run()
        return {c["system"]: c["accuracy"] for c in out["table"] if c["usecase"] == "all"}
