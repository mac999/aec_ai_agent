"""View languages. One JSON file in `i18n/` is one language.

The agent works in Korean, the language of the standards. A pack with a `model`
section adds two steps around it: the question is put into Korean, and the
answer is written in the reader's language. Korean requests pass unchanged.
"""
from __future__ import annotations

import contextvars
import json
import logging
import re
from pathlib import Path

from ..agent.verify import NUMBER, norm_num

log = logging.getLogger("aec")
HANGUL, WORD = re.compile(r"[가-힣]"), re.compile(r"[A-Za-z]{3}")
_answer_rule: contextvars.ContextVar[str] = contextvars.ContextVar("answer_rule", default="")


def load_packs(profile: dict, folder: Path = Path(__file__).parent / "i18n") -> dict[str, dict]:
    """Language files with the agent's own wording laid over them."""
    packs = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted(folder.glob("*.json"))}
    for lang, pack in packs.items():
        own = profile.get("translations", {}).get(lang, {})
        text = dict(profile.get("text", {}).get(lang, {}))
        pack["samples"] = text.pop("samples", [])
        pack["text"].update(text)
        for part in ("phrases", "terms"):
            if part in pack:
                pack[part].update(own.get(part, {}))
        if "model" in pack:
            words = f" 용어: {own['glossary']}." if own.get("glossary") else ""
            pack["model"]["question"] = pack["model"]["question"].format(subject=profile["prompts"]["subject"], glossary=words)
    return packs


def answer_in(pack: dict) -> None:
    """Set the answer language for the current thread of work."""
    _answer_rule.set(pack.get("model", {}).get("answer", ""))


class LocalizedChat:
    """Decorator over a chat model: adds the language rule to prose, never to JSON extraction."""

    def __init__(self, inner):
        self.inner = inner

    def stream(self, messages, **kw):
        if (rule := _answer_rule.get()) and not kw.get("json_mode"):
            head, *rest = messages
            messages = [{**head, "content": f"{head['content']}\n{rule}"}, *rest]
        return self.inner.stream(messages, **kw)

    def __getattr__(self, name):
        return getattr(self.inner, name)


def to_korean(llm, pack: dict, question: str) -> str:
    """The question in Korean, or as typed when it already is or a number would change."""
    prompt = pack.get("model", {}).get("question")
    if not prompt or HANGUL.search(question) or not WORD.search(question):
        return question
    try:
        out = "".join(llm.stream([{"role": "system", "content": prompt}, {"role": "user", "content": question}], max_tokens=600)).strip()
    except Exception as e:
        log.warning("question not translated: %s", str(e)[:200])
        return question

    def numbers(s):
        return {norm_num(n) for n in NUMBER.findall(s)}
    return out if HANGUL.search(out) and numbers(out) == numbers(question) else question
