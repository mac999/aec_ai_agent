"""The same facts asked the way a field engineer would, without the clause's wording."""
from concurrent.futures import ThreadPoolExecutor

from ..config import read_jsonl
from ..llm import make_chat
from . import BUILDERS, ItemBuilder, key_path

PROMPT = """건설 현장 기술자가 동료에게 묻듯이 질문을 다시 써라. JSON으로만 답하라: {"question": "..."}
- 조문의 문구를 그대로 쓰지 말고 일상적인 말로 바꾼다. 문서 이름과 조문 번호는 넣지 않는다.
- 무엇의 기준값을 묻는지는 조문을 모르는 사람도 알 수 있게 구체적으로 쓴다.
- 정답 숫자나 힌트를 넣지 않는다. 한 문장으로 쓴다."""


@BUILDERS.register("paraphrase")
class ParaphraseItems(ItemBuilder):
    def build(self):
        llm = make_chat(self.cfg.for_batch()["llm"])
        src = read_jsonl(key_path(self.cfg, self.p["source"]))[:self.p.get("max_items")]

        def one(it):
            q = llm.json([{"role": "system", "content": PROMPT}, {"role": "user", "content":
                          f"[조문]\n{it['meta']['context'][:900]}\n[원래 질문]\n{it['question']}\n[정답]\n{it['gold']['value']:g}{it['gold']['unit']}"}],
                         max_tokens=200).get("question")
            if not isinstance(q, str) or len(q) < 10 or f"{it['gold']['value']:g}{it['gold']['unit']}" in q.replace(" ", ""):
                return None
            return self.item(q.strip(), it["gold"], it["evidence"], it["doc"], it["code"], source_id=it["id"])
        with ThreadPoolExecutor(self.cfg.at("batch.workers")) as ex:
            return [x for x in ex.map(one, src) if x]
