"""kb.py 테스트 (임베딩은 가짜 함수로 대체, AWS 호출 없음).

Value: protects=법령 문서가 조문 단위로 잘려 KB·로컬 색인에 들어가는 것;
fails_when=절 경계가 틀어지거나 출처 줄이 빠지거나 검색 순위가 유사도와 어긋날 때.
"""
from kb import build, chunks, export_sections, search


def write_docs(d):
    d.mkdir()
    (d / "법.md").write_text("# 어떤 법\n출처: law.go.kr 테스트\n\n## 제1조(감경)\n감경 내용\n\n## 제2조(가산금)\n가산금 내용\n",
                            encoding="utf-8")
    return d


def test_chunks_split_by_section_with_source(tmp_path):
    cs = chunks(write_docs(tmp_path / "docs"))
    assert [(c["section"], c["text"]) for c in cs] == [("제1조(감경)", "감경 내용"), ("제2조(가산금)", "가산금 내용")]
    assert all(c["title"] == "어떤 법" and c["source"] == "출처: law.go.kr 테스트" for c in cs)


def test_real_corpus_has_expected_articles():
    sections = {c["section"] for c in chunks()}
    for needle in ["제24조(가산금 징수 및 체납처분 등)", "제2조의2(과태료 감경)", "제80조(연체금)",
                   "제82조(체납보험료의 분할납부)"]:
        assert needle in sections
    assert any(s.startswith("지방세기본법 제55조") for s in sections)


def test_export_sections_one_file_per_article(tmp_path):
    n = export_sections(tmp_path / "out", write_docs(tmp_path / "docs"))
    files = sorted(p.name for p in (tmp_path / "out").glob("*.md"))
    assert n == 2 and files == ["법__01.md", "법__02.md"]
    text = (tmp_path / "out" / "법__02.md").read_text(encoding="utf-8")
    assert text.startswith("# 어떤 법\n## 제2조(가산금)\n출처:") and "가산금 내용" in text


def test_build_and_search_rank_by_similarity(tmp_path):
    def fake_embed(t):
        return [1.0 if "감경" in t else 0.0, 1.0 if "가산금" in t else 0.0, 0.1]

    idx = tmp_path / "index.json"
    assert build(fake_embed, write_docs(tmp_path / "docs"), idx) == 2
    top = search("가산금 얼마", 1, fake_embed, idx)
    assert top[0]["section"] == "제2조(가산금)" and "vector" not in top[0]
