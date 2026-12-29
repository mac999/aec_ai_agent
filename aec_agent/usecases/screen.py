"""Keep only items whose figure is a requirement, and name what it governs.

Pattern mining cannot tell "두께는 20cm 이상으로 한다" from "두께가 20cm 이상일
경우 나누어 다진다". The first is a requirement; the second says when another
one applies, and keying it would mark right answers wrong.
"""
from __future__ import annotations

import re
from concurrent.futures import ThreadPoolExecutor

from ..llm import make_chat

# What follows the qualifier when the figure is a condition.
CONDITION = re.compile(r"^\s?(?:인|일|의|으로\s?두꺼|이\s?(?:된다고|되는|발생)|되는|되지|미달|필요할|확보되지|떨어진|이고|이거나|인\s?경우|시에?는|에서는|마다)")

PROMPT = """건설기준 조문에서 뽑은 시험 문항을 검수한다. JSON으로만 답하라.
{"requirement": true|false, "item": "...", "condition": "..."}
- requirement: 표시된 수치가 반드시 지켜야 하는 기준값(최소·최대 허용값)이면 true. 다른 규정이 적용되는 조건·적용 범위·예시·시험 횟수 간격이거나 무엇의 수치인지 불분명하면 false.
- item: 그 수치가 제한하는 대상을 조문을 안 본 사람도 알 수 있게 쓴 명사구. 숫자를 넣지 않는다. 예: "숏크리트의 재령 28일 압축강도"
- condition: 그 기준이 적용되는 조건. 없으면 빈 문자열. 정답 수치는 넣지 않는다."""


def screen(cfg, rows: list[dict]) -> list[dict]:
    """rows: {context, start, end, value, unit}. Returns the kept rows with item and condition added."""
    llm = make_chat(cfg.for_batch()["llm"])

    def one(r):
        ctx, a, b = r["context"], r["start"], r["end"]
        tail = re.sub(r"^\s*(이상|이하|이내|미만|초과)", "", ctx[b:b + 40])
        if tail != ctx[b:b + 40] and CONDITION.match(tail):
            return None
        marked = f"{ctx[max(0, a - 450):a]}<<{ctx[a:b]}>>{ctx[b:b + 250]}"
        got = llm.json([{"role": "system", "content": PROMPT}, {"role": "user", "content": f"[조문: << >> 가 수치]\n{marked}"}], max_tokens=250)
        item, cond = str(got.get("item") or "").strip(), str(got.get("condition") or "").strip()
        num = f"{r['value']:g}"
        if got.get("requirement") is not True or not 4 <= len(item) <= 60 or re.search(rf"(?<!\d){re.escape(num)}(?!\d)", item + cond):
            return None
        return {**r, "item": item, "condition": cond}
    with ThreadPoolExecutor(cfg.at("batch.workers")) as ex:
        return [x for x in ex.map(one, rows) if x]
