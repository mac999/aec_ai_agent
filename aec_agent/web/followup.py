"""What the user meant, before the agent sees it.

The agent judges one self-contained question. A follow-up ("it is 100 km/h,
calculate") is rewritten into such a question from the turns the page sent
back; numbers may only come from the conversation. Nothing is kept here.
"""
from __future__ import annotations

import logging
import re

from ..agent.verify import CITE, NUMBER, norm_num

log = logging.getLogger("aec")

PROMPT = """{subject} 상담의 [이전 대화]와 사용자의 [새 메시지]를 읽고 JSON 하나로만 답하라.
{{"follow_up": true|false, "question": "이전 대화 없이도 뜻이 통하는 질문 한 개"}}
- 새 메시지가 이전 대화를 이어 가면(값 정정·보충, "계산해", "그럼", "왜", 대상 생략 등) follow_up은 true다. 이때 question에는 이전 질문의 대상과 조건을 모두 살려 쓴다.
- 새 메시지가 값이나 조건을 고치면 고친 값만 쓰고 이전 값은 버린다. 새 메시지의 숫자는 모두 남긴다.
- 사용자가 말하지 않은 값이나 조건을 더하지 않는다. 답변에 나온 값은 새 메시지가 그 값을 가리킬 때만 쓴다.
- 질문에 답하거나 계산하지 않는다. 사용자가 시킨 일(계산, 비교, 설명, 정리)은 question에 그대로 남긴다. 틀린 맞춤법은 표준 용어로 고친다.
- 새 메시지만으로 뜻이 통하는 다른 질문이면 follow_up은 false, question은 새 메시지 그대로다."""


def read_history(raw, limits: dict) -> list[dict]:
    """The last turns as the page sent them; anything malformed is dropped."""
    turns = [t for t in raw if isinstance(t, dict) and isinstance(t.get("question"), str)
             and isinstance(t.get("answer"), str)] if isinstance(raw, list) else []
    n = limits["history_turns"]
    return [{"question": t["question"][:limits["question_chars"]], "answer": t["answer"][:limits["history_answer_chars"]]}
            for t in (turns[-n:] if n else [])]


def spell_out(question: str, shorthand: list) -> str:
    """Units people leave off when typing: "설계속도 100km" is a speed."""
    for pattern, full in shorthand:
        question = re.sub(pattern, full, question)
    return question


def _numbers(text: str) -> set[str]:
    return {norm_num(n) for n in NUMBER.findall(text)}


def standalone(llm, subject: str, history: list[dict], question: str) -> str:
    """The question with its context written in, or as typed when it needs none or the rewrite is not safe."""
    if not history:
        return question
    talk = "\n".join(f"사용자: {t['question']}\n답변: {CITE.sub('', t['answer'])}" for t in history)
    try:
        got = llm.json([{"role": "system", "content": PROMPT.format(subject=subject)},
                        {"role": "user", "content": f"[이전 대화]\n{talk}\n\n[새 메시지]\n{question}"}], max_tokens=600)
    except Exception as e:
        log.warning("follow-up not resolved: %s", str(e)[:200])
        return question
    out = got.get("question")
    if got.get("follow_up") is not True or not isinstance(out, str) or not out.strip():
        return question
    if not _numbers(question) <= _numbers(out) <= _numbers(f"{talk}\n{question}"):
        log.warning("follow-up rewrite changed a number; using the message as typed")
        return question
    return out.strip()
