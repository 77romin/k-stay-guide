import json

from kstay.retriever import parse_lines


def test_parses_last_envelope_and_progress():
    lines = [
        json.dumps({"type": "progress", "text": "searching"}),
        json.dumps({"type": "preliminary", "response": {"answer": "a", "results": []}}),
        json.dumps({"sessionId": "s1", "answer": "final", "results": [
            {"number": 1, "title": "체류민원 매뉴얼", "summary": "sum",
             "evidence": [{"excerpt": "주당 25시간", "pageStart": 41, "pageEnd": 41}]}]}),
    ]
    r = parse_lines(lines)
    assert r.session_id == "s1" and r.progress == ["searching"]
    assert r.passages[0].excerpt == "주당 25시간" and r.passages[0].page_start == 41
