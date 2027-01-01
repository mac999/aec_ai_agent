"""LangGraph workflow: look -> understand -> search -> check -> answer -> verify.

Numbers are compared in code. The model reads the question, locates a limit in
a passage (its quote is checked against the passage), and writes the prose.
"""
from __future__ import annotations

import logging
import operator
import re
import time
from dataclasses import asdict
from typing import Annotated, TypedDict

from langgraph.graph import END, START, StateGraph

from ..checker import CONDITIONAL, FAIL, PASS, UNKNOWN, convert, satisfies
from ..config import Config
from ..formulas import Formulas
from ..ontology import Ontology
from ..telemetry import Meter, PerfLog, mark_first_token, record_call
from ..vision import as_text
from .parse import Parsed, QuestionParser
from .verify import quote_supports, states, table_supports, verify

log = logging.getLogger("aec")
OPS = {"이상": ">=", "이하": "<=", "이내": "<=", "초과": ">", "미만": "<"}


class State(TypedDict, total=False):
    question: str
    images: list                   # JPEG bytes
    reading: dict                  # what the pictures show
    context: dict                  # facts and checks carried over from the previous turn
    emit: object
    parsed: Parsed
    sources: list
    absent: list
    verdicts: list
    answer: str
    checks: dict
    trace: Annotated[list, operator.add]


SYSTEM = """너는 {role}다. 아래 [근거]와 [판정 결과]만 사용해 한국어로 답하라.
- 사실마다 문장 끝에 근거 번호를 [S1] 형식으로 붙인다. 목록에 없는 번호를 만들지 않는다.
- [판정 결과]는 계산으로 확정된 것이다. 바꾸거나 다시 계산하지 말고 이유와 조치만 설명한다.
- 근거에 답이 없으면 "제공된 기준에서 확인할 수 없습니다"라고 쓰고 무엇이 필요한지 말한다.
- 질문한 조항이 다른 조항을 따르도록 정했으면, 참조로 표시된 그 조항의 수치 기준을 찾아 답한다.
- [사진 판독]은 사진에서 읽은 값이다. 판독값을 썼으면 그렇다고 밝히고, 사진만으로 알 수 없는 것은 단정하지 않는다.
- 근거에 없는 숫자나 조문 번호를 쓰지 않는다. 짧고 분명하게, 결론부터 쓴다. "[판정 결과]", "[근거]" 같은 표시는 답에 옮기지 않는다."""

SYSTEM_ALONE = "너는 {role_alone}다. 알고 있는 기준으로 한국어로 짧고 분명하게, 결론부터 답하라."

EXTRACT = """시공·설계 값을 근거 조문의 기준과 비교하려 한다. 각 항목에 직접 적용되는 수치 기준을 근거에서 찾아 JSON으로만 답하라.
{"items": [{"index": 항목번호, "source": "S1", "quote": "기준이 적힌 원문 그대로", "limit": 숫자, "unit": "단위", "qualifier": "이상|이하|이내|초과|미만", "applies": "yes|unclear", "condition": "적용 조건, 없으면 빈 문자열"}]}
같은 대상의 기준이 근거에 없으면 그 항목은 빼라. 조건이 질문과 맞는지 확실하지 않으면 applies를 unclear로 하라."""


class Agent:
    def __init__(self, cfg: Config, onto: Ontology, checker, finder, llm, reader=None):
        self.reader, self.perf = reader, PerfLog(cfg)
        self.cfg, self.onto, self.checker, self.finder, self.llm = cfg, onto, checker, finder, llm
        self.parser, self.opt, self.formulas = QuestionParser(onto, cfg["profile"]), cfg["agent"], Formulas(onto)
        self.system, self.system_alone = (p.format(**cfg["profile"]["prompts"]) for p in (SYSTEM, SYSTEM_ALONE))
        steps = ("look", "understand", "search", "check", "answer", "verify")
        self.app, self.judge_only = self._compile(steps), self._compile(steps[:4])

    def _compile(self, steps):
        g = StateGraph(State)
        for s in steps:
            g.add_node(s, self._traced(s, getattr(self, "_" + s)))
        for a, b in zip((START, *steps), (*steps, END)):
            g.add_edge(a, b)
        return g.compile()

    # ------------------------------------------------------------ plumbing
    @staticmethod
    def _traced(name, fn):
        def node(s: State):
            s["emit"]("step", {"step": name, "status": "start"})
            t0 = time.time()
            out, detail = fn(s)
            entry = {"step": name, "detail": detail, "seconds": round(time.time() - t0, 2)}
            s["emit"]("step", {**entry, "status": "done"})
            return {**out, "trace": [entry]}
        return node

    def run(self, question: str, context: dict | None = None, on_event=None, images: list | None = None,
            source: str = "api") -> dict:
        with Meter() as meter:
            try:
                out = self._run(question, context, on_event, images or [])
            except Exception as e:
                self.perf.request(meter, source, question, None, type(e).__name__)
                raise
            out["perf"] = {"seconds": meter.seconds(), "first_token": meter.first_token,
                           "model_failures": sum(c["kind"] == "failed" for c in meter.calls),
                           "output_tokens": sum(c.get("output_tokens") or 0 for c in meter.calls)}
            self.perf.request(meter, source, question, out)
            return out

    def _run(self, question, context, on_event, images) -> dict:
        s = self.app.invoke({"question": question, "images": images, "context": context or {}, "trace": [],
                             "emit": on_event or (lambda kind, data: None)})
        p = s["parsed"]
        return {"question": question, "images": len(images), "reading": s["reading"], "answer": s["answer"], "verdicts": s["verdicts"], "sources": s["sources"],
                "absent": s["absent"], "checks": s["checks"], "trace": s["trace"],
                "context": {"facts": p.facts, "checks": p.checks, "asks": p.asks,
                            "expecting": sorted({k for v in s["verdicts"] for k in v.get("missing_keys", [])})}}

    def judge(self, question: str) -> dict:
        """Verdict rows without the written answer, for many values at once."""
        with Meter() as meter:
            s = self.judge_only.invoke({"question": question, "images": [], "context": {}, "trace": [], "emit": lambda kind, data: None})
        return {"question": question, "verdicts": s["verdicts"], "sources": s["sources"],
                "seconds": meter.seconds(), "model_failures": sum(c["kind"] == "failed" for c in meter.calls)}

    @staticmethod
    def _down(e: Exception) -> None:
        log.warning("model unavailable: %s", str(e)[:200])
        record_call(kind="failed", model="", seconds=0.0)

    def _model_json(self, messages) -> dict:
        try:
            return self.llm.json(messages, max_tokens=700)
        except Exception as e:                 # the rule path still works without a model
            self._down(e)
            return {}

    # --------------------------------------------------------------- nodes
    def _look(self, s: State):
        """The picture becomes text appended to the question, so one path judges both."""
        if not s["images"] or not self.opt["use_vision"]:
            return {"reading": {}}, "사진 없음" if not s["images"] else "사진 판독 사용 안 함"
        try:
            reading = self.reader.read(s["images"], s["question"])
        except Exception as e:
            self._down(e)
            reading = {"ok": False}
        if not reading["ok"]:
            s["emit"]("reading", reading)
            return ({"reading": reading, "question": f"{s['question']}\n[사진 판독] 첨부한 사진을 읽지 못했다. 더 선명한 사진이나 값 입력이 필요하다."},
                    "사진을 판독하지 못함")
        s["emit"]("reading", reading)
        return ({"reading": reading, "question": f"{s['question']}\n[사진 판독] {as_text(reading)}"},
                f"{reading['kind']} · 항목 {len(reading['fields'])}개" + (f" · 불명확 {len(reading['unclear'])}건" if reading["unclear"] else ""))

    def _understand(self, s: State):
        q, prev = s["question"], s["context"]
        if not self.opt["use_rules"]:
            return {"parsed": Parsed()}, "규칙표 사용 안 함"
        p = self.parser.merge(q, self.parser.rules(q, prev.get("expecting", ())), self._model_json(self.parser.prompt(q)))
        if prev.get("expecting") and not p.checks and not p.other:      # the reply to "which terrain?"
            p.checks, p.asks = prev["checks"], prev["asks"]
            p.facts = {**prev["facts"], **p.facts}
        names = [f"{self.onto.label(c['property'])} {c['value']:g}{c['unit']}" for c in p.checks]
        names += [f"{c['item']} {c['value']:g}{c['unit']}" for c in p.other]
        return {"parsed": p}, " · ".join(filter(None, [", ".join(names), self.onto.describe(p.facts)])) or "일반 질문"

    def _search(self, s: State):
        p, onto = s["parsed"], self.onto
        if not self.opt["use_retrieval"]:
            return {"sources": [], "absent": []}, "검색 사용 안 함"
        hits, props = self.finder.named(s["question"]) if self.opt["use_graph"] else [], [c["property"] for c in p.checks] + p.asks
        for f in self.formulas.relevant(props):
            for src in (f["source"], f.get("range", {}).get("source")):
                hits += self.finder.passage(src["title"], src["find"]) if src else []
        for prop in props:
            for r in self.checker.candidates(prop, p.facts)[:1]:
                cond = [onto.describe({k: v}) for k, v in r.when.items() if k in p.facts and onto.describe({k: v})]
                hits += self.finder.clause(onto.norm["title"], r.clause, cond)
        query = " ".join([s["question"], *map(onto.label, props), *(c["item"] for c in p.other)])
        first: dict = {}
        for h in hits:
            first.setdefault(h["id"], h)
        hits = list(first.values())
        have = {h["id"] for h in hits}
        hits += [h for h in self.finder.search(query) if h["id"] not in have]
        extra, absent = self.finder.expand(hits, query, self.opt["reference_limit"]) if self.opt["use_graph"] else ([], [])
        hits = hits[:self.opt["max_sources"]]
        sources = [{**h, "cite": f"S{i}"} for i, h in enumerate(hits + extra, 1)]
        s["emit"]("sources", sources)
        return {"sources": sources, "absent": absent}, f"조문 {len(hits)}건, 참조 확장 {len(extra)}건"

    def _check(self, s: State):
        p, out = s["parsed"], []
        cite = {(x["title"], x["clause"]): x["cite"] for x in reversed(s["sources"])}
        for c in p.checks:
            v = self.checker.check(c["property"], c["value"], c["unit"], p.facts)
            out.append({"item": self.onto.label(v.property), "value": f"{v.value:g}{v.unit}", "verdict": v.verdict,
                        "reason": v.reason, "clause": f"{self.onto.norm['title']} {v.clause}".strip(),
                        "cite": cite.get((self.onto.norm["title"], v.clause), ""), "method": "규칙표",
                        "missing": [self.onto.label(m) for m in v.missing], "missing_keys": v.missing})
        for prop in p.asks:
            cand = self.checker.candidates(prop, p.facts)
            if cand:
                rows = [f"{self.onto.limit_text(r) if not r.divide_by else f'{r.limit:g}/θ{r.unit} 이상'}"
                        + (f" ({d})" if (d := self.onto.describe({k: v for k, v in r.when.items() if k not in p.facts})) else "")
                        for r in cand]
                out.append({"item": self.onto.label(prop), "value": "", "verdict": "기준", "method": "규칙표", "missing": [],
                            "reason": " / ".join(rows[:8]) + (f" 외 {len(rows) - 8}건" if len(rows) > 8 else "")
                            + (f". 단서: {cand[0].relief['when']}" if cand[0].relief else ""),
                            "clause": f"{self.onto.norm['title']} {cand[0].clause}",
                            "cite": cite.get((self.onto.norm["title"], cand[0].clause), "")})
        worked = self.formulas.work({c["property"]: convert(c["value"], c["unit"], self.onto.properties[c["property"]]["unit"])
                                     for c in p.checks if self._convertible(c)}, p.asks)
        if any(w["verdict"] == "계산" for w in worked):
            # Values given to work something out are inputs; an undecidable check on them is noise.
            inputs = self.formulas.inputs()
            out = [v for v in out if not (v["verdict"] == UNKNOWN and v["missing"] and self._key(v["item"]) in inputs)]
        for w in worked:
            hit = next((x for x in s["sources"] if x["title"] == w["source"]["title"]
                        and re.sub(r"\s+", "", w["source"]["find"]) in re.sub(r"\s+", "", x["text"])), None)
            out.append({**{k: v for k, v in w.items() if k not in ("source", "formula")},
                        "clause": f"{hit['title']} {hit['clause']}" if hit else w["source"]["title"], "cite": hit["cite"] if hit else ""})
        if p.other:
            out += self._check_passages(s)
        s["emit"]("verdicts", out)
        return {"verdicts": out}, ", ".join(f"{v['item']} {v['verdict']}" for v in out) or "수치 판정 없음"

    def _convertible(self, c: dict) -> bool:
        try:
            convert(c["value"], c["unit"], self.onto.properties[c["property"]]["unit"])
            return True
        except ValueError:
            return False

    def _key(self, label: str) -> str:
        return next((k for k, p in self.onto.properties.items() if p["label"] == label), label)

    def _check_passages(self, s: State) -> list[dict]:
        """Values outside the rule tables: the model finds the limit, code verifies and compares."""
        items, src = s["parsed"].other, {x["cite"]: x for x in s["sources"]}
        listing = "\n".join(f"{i}. {c['item']} {c['value']:g}{c['unit']}" for i, c in enumerate(items))
        got = self._model_json([{"role": "system", "content": EXTRACT},
                                {"role": "user", "content": f"{self._evidence(s)}\n\n[질문]\n{s['question']}\n\n[항목]\n{listing}"}])
        found, asked = {}, set(re.findall(r"[가-힣A-Za-z]{2,}", s["question"]))

        def fits(g):
            """The question names every word of the limit's condition (or it has none)."""
            words = re.findall(r"[가-힣A-Za-z]{2,}", str(g.get("condition") or ""))
            return all(any(w.startswith(a) or a.startswith(w) for a in asked) for w in words)
        for g in got.get("items") or []:
            if isinstance(g, dict) and isinstance(g.get("index"), int) and 0 <= g["index"] < len(items):
                if g["index"] not in found or fits(g) > fits(found[g["index"]]):
                    found[g["index"]] = g
        out = []
        for i, c in enumerate(items):
            g, x = found.get(i), None
            row = {"item": c["item"], "value": f"{c['value']:g}{c['unit']}", "verdict": UNKNOWN, "clause": "", "cite": "",
                   "method": "조문 추출", "missing": [], "reason": "직접 적용되는 수치 기준을 찾지 못했습니다"}
            out.append(row)
            if not g or not (x := src.get(g.get("source"))):
                continue
            op, limit = OPS.get(g.get("qualifier")), g.get("limit")
            quote = str(g.get("quote") or "")
            verbatim = isinstance(limit, (int, float)) and quote_supports(quote, limit, x["text"])
            row_of_table = isinstance(limit, (int, float)) and not verbatim and table_supports(quote, limit, x["text"])
            if not op or not (verbatim or row_of_table) or not states(g["qualifier"], quote if verbatim else x["text"]):
                row["reason"] = "모델이 제시한 기준을 조문 원문에서 확인하지 못했습니다"
                continue
            row.update(clause=f"{x['title']} {x['clause']}".strip(), cite=x["cite"], quote=quote)
            unit = str(g.get("unit") or "")
            basis = f"기준 {limit:g}{unit} {g['qualifier']}"
            try:
                ok = satisfies(convert(c["value"], c["unit"], unit), op, limit)
            except ValueError:
                row["reason"] = f"{basis}. 단위가 달라 비교할 수 없습니다"
                continue
            cond = str(g.get("condition") or "")
            if g.get("applies") != "yes":
                row["reason"] = f"{basis}. 적용 조건 확인 필요" + (f": {cond}" if cond else "")
            else:
                row.update(verdict=PASS if ok else FAIL, reason=basis + (f" ({cond})" if cond else ""))
        return out

    def _evidence(self, s: State) -> str:
        n = self.opt["source_chars"]
        return "[근거]\n" + "\n\n".join(
            f"[{x['cite']}] {x['title']} {x['clause']} {x['clause_title']}".rstrip()
            + (f" (참조: {x['from']} 조항이 따르도록 한 조항)" if x.get("via") == "reference" and x.get("from") else "")
            + f"\n{x['text'][:n]}" for x in s["sources"])

    def _answer(self, s: State):
        table = "\n".join(f"- {v['item']} {v['value']}: {v['verdict']} — {v['reason']} "
                          + (f"[{v['cite']}]" if v["cite"] else "") for v in s["verdicts"])
        user = self._evidence(s) + (f"\n\n[판정 결과]\n{table}" if table else "") + f"\n\n[질문]\n{s['question']}"
        parts = []
        try:
            for piece in self.llm.stream([{"role": "system", "content": self.system if self.opt["use_retrieval"] else self.system_alone},
                                          {"role": "user", "content": user if self.opt["use_retrieval"] else s["question"]}]):
                mark_first_token()
                parts.append(piece)
                s["emit"]("token", piece)
        except Exception as e:
            self._down(e)
        text = "".join(parts).strip()
        if not text:
            text = table or "답변 모델에 연결할 수 없어 찾은 조문만 표시합니다."
            s["emit"]("token", text)
        return {"answer": text}, f"{len(text)}자"

    def _verify(self, s: State):
        known = " ".join([s["question"], self._evidence(s), *(v["reason"] + v["value"] + v["clause"] for v in s["verdicts"]),
                          *(f"{x['title']} {x['clause']} {x['published']}" for x in s["sources"])])
        r = verify(s["answer"], s["sources"], known)
        return {"checks": r}, f"인용 {len(r['cited'])} · 없는 인용 {len(r['ghost'])} · 근거 없는 숫자 {len(r['unsupported_numbers'])}"
