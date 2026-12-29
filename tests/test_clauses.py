from aec_agent.clauses import limits, pack, references, split_clauses


def test_numbered_clauses_skip_front_matter():
    blocks = ["건설기준 연혁", "1. 일반사항", "1.1 목적", "이 기준은 배수시설에 적용한다.", "4. 설계", "4.2 암거", "(1) 최소 높이는 1.2 m 이상으로 한다."]
    got = split_clauses(blocks)
    assert [(c.no, c.title) for c in got] == [("1.1", "목적"), ("4.2", "암거")]
    assert got[1].path == ["4 설계"]


def test_articles_keep_their_text():
    c = split_clauses(["제1조(목적) 이 규칙은 기준을 정한다.", "제2조(정의) 용어는 다음과 같다.", "1. 도로"])
    assert [x.no for x in c] == ["제1조", "제2조"] and "1. 도로" in c[1].blocks


def test_references():
    r = references("KDS 11 10 05 (4.4)를 따른다. 4.2.1에 따라 시공한다. 「도로법」을 적용한다.", False)
    assert {"kind": "code", "code": "KDS 11 10 05", "clause": "4.4"} in r
    assert {"kind": "local", "clause": "4.2.1"} in r and {"kind": "law", "title": "도로법"} in r


def test_article_of_another_statute_is_not_local():
    assert not [r for r in references("「도로법」 제50조에 따른다.", True) if r["kind"] == "local" and r["clause"] == "제50조"]


def test_limits_and_pack():
    x = limits("두께는 100 mm 이상으로 한다. 길이는 1,200 m 이하로 한다.")
    assert [(i["value"], i["unit"], i["qualifier"]) for i in x] == [(100, "mm", "이상"), (1200, "m", "이하")]
    assert all(len(p) <= 100 for p in pack(["가" * 250, "나" * 30], 100))


def test_a_quoted_article_does_not_make_a_guideline_a_statute():
    blocks = ["1.1 목적", "안전을 위한 지침이다.", "3.2 옥내소화전", "방수압력은 0.35MPa 이상으로 한다.", "제1조(목적) 인용한 예시 조문이다."]
    assert [c.no for c in split_clauses(blocks)] == ["1.1", "3.2", "제1조"]
