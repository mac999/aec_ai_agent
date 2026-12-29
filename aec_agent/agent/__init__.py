"""Agent assembly: one place that wires the parts named in the config."""
from __future__ import annotations

from ..config import Config


def build_agent(cfg: Config, llm=None, graph=None, vision=None):
    from ..checker import RuleChecker
    from ..graph import GRAPHS
    from ..llm import make_chat
    from ..ontology import Ontology
    from ..vision import ImageReader
    from .evidence import EvidenceFinder
    from .workflow import Agent
    onto = Ontology(cfg["ontology"])
    graph = graph or GRAPHS.create(cfg.at("graph.backend"), cfg["graph"])
    return Agent(cfg, onto, RuleChecker(onto), EvidenceFinder(cfg, graph), llm or make_chat(cfg["llm"]),
                 ImageReader(vision or make_chat(cfg["vision"]), cfg.at("profile.prompts.documents")))
