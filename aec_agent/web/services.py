"""Everything the routes use, built once. Routes get data here and only shape the response."""
from __future__ import annotations

from urllib.parse import urlencode

from ..config import Config
from ..flows import Flows
from ..flows.runner import Runner
from ..queries.catalog import Catalog
from ..queries.datasets import Datasets
from ..queries.graph import GraphQueries
from ..queries.library import Library
from ..queries.reviews import Review
from .conversation import Conversation
from .language import load_packs
from .readiness import Readiness


def _plain(x):
    """Settings without the notes (keys starting with _) written for whoever edits them."""
    return {k: _plain(v) for k, v in x.items() if not k.startswith("_")} if isinstance(x, dict) else x


BRIEF = ("id", "title", "clause", "clause_title")


class Services:
    def __init__(self, cfg: Config, agent):
        self.cfg, self.agent, self.view = cfg, agent, cfg["web"]
        self.packs = load_packs(cfg["profile"])
        self.library = Library(cfg, agent.finder.rows)
        self.catalog = Catalog(cfg, agent.finder.graph)
        self.datasets = Datasets(cfg)
        self.graph = GraphQueries(cfg, agent.finder.graph, self.library.by_id)
        self.review = Review(cfg, self.library)
        self.flows = Flows(cfg)
        self.runner = Runner(self.flows)
        self.readiness = Readiness(cfg, agent.llm)
        self.conversation = Conversation(cfg, agent, self.packs, self.linked)

    # ------------------------------------------------ what templates and pages need
    def page(self) -> dict:
        """Values shared by every template. Model prompts stay on the server."""
        view = _plain({k: v for k, v in self.view.items() if k not in ("host", "port", "settings", "access")})
        pack = self.packs[view["language"]]
        return {"view": view, "text": pack["text"], "samples": pack["samples"],
                "packs": {k: {f: x for f, x in p.items() if f != "model"} for k, p in self.packs.items()}}

    def links(self, chunk: dict) -> dict:
        """`view` opens here at the clause; `url` is the publisher's page, `exact` when that one does too."""
        url, exact = self.library.published(chunk)
        known = chunk.get("doc_id") in self.library.by_doc
        return {"view": "/document?" + urlencode({"id": chunk["doc_id"], "chunk": chunk["id"]}) if known else "", "url": url, "exact": exact}

    def linked(self, chunks: list[dict]) -> list[dict]:
        return [{**c, "links": self.links(c)} for c in chunks]

    def brief(self, chunk: dict, *extra: str) -> dict:
        return {**{k: chunk[k] for k in (*BRIEF, *extra)}, "links": self.links(chunk)}
