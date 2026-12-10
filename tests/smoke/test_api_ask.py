from fastapi.testclient import TestClient

from kstay import community, guard, lang, pipeline, retriever, server


def test_ask_answered(monkeypatch):
    p = retriever.Passage(number=1, title="t", excerpt="D-2 주당 25시간", source="data/corpus/official/hikorea-download-546.hwp", page_start=3)
    monkeypatch.setattr(lang, "prepare", lambda q: {"lang": "vi", "ko": "D-2 시간제", "en": "D-2 part time"})
    monkeypatch.setattr(guard, "is_illegal_request", lambda q: False)
    monkeypatch.setattr(retriever, "lite_retrieve", lambda q, k=8: retriever.SearchResult(passages=[p], session_id="s"))
    monkeypatch.setattr(pipeline, "grounded_answer", lambda *a, **k: {"found": True, "answer": "25 giờ [1]", "citations": [1]})
    monkeypatch.setattr(community, "summarize", lambda *a, **k: [])
    r = TestClient(server.app).post("/api/ask", json={"question": "Visa D-2 làm thêm bao nhiêu giờ?"})
    d = r.json()
    assert r.status_code == 200 and d["status"] == "answered" and d["lang"] == "vi"
    assert d["citations"][0]["number"] == 1 and d["disclaimer"]


def test_empty_question_rejected():
    assert TestClient(server.app).post("/api/ask", json={"question": "   "}).status_code == 422
