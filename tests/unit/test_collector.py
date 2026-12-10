import json

import pytest

from kstay import collector


@pytest.fixture
def tmp_store(monkeypatch, tmp_path):
    monkeypatch.setattr(collector, "ROOT", tmp_path)
    monkeypatch.setattr(collector, "ARCHIVE", tmp_path / "data" / "archive")
    monkeypatch.setattr(collector, "STAGING", tmp_path / "data" / "collect_inbox")
    monkeypatch.setattr(collector, "INBOX", tmp_path / "data" / "collect_inbox" / "inbox.json")
    monkeypatch.setattr(collector, "PENDING", tmp_path / "data" / "collect_inbox" / "pending")
    monkeypatch.setattr(collector, "start_reindex", lambda: None)
    (tmp_path / "data" / "community").mkdir(parents=True)
    return tmp_path


def test_parse_hikorea_board():
    doc = ('<tr class="board_line"><td>1</td><td><a href="javascript:void(0)" onclick="boardDetailR(\'2031\')">'
           '2027년 1월 교육 일정</a></td><td>2026-12-08</td></tr>')
    board = {"parser": "hikorea", "list_url": "https://h/l",
             "detail_url": "https://h/d?NTCCTT_SEQ={id}"}
    items = collector.parse_board(board, doc)
    assert items == [{"title": "2027년 1월 교육 일정", "url": "https://h/d?NTCCTT_SEQ=2031", "date": "2026-12-08"}]


def test_parse_kcms_board():
    doc = ('<tr><td><a href="/bbs/immigration/214/613119/artclView.do">제목 A <span>새글작성</span></a></td>'
           '<td>2026.12.09</td></tr>')
    items = collector.parse_board({"parser": "kcms", "list_url": "https://www.immigration.go.kr/x"}, doc)
    assert items[0]["title"] == "제목 A" and items[0]["date"] == "2026-12-09"
    assert items[0]["url"] == "https://www.immigration.go.kr/bbs/immigration/214/613119/artclView.do"


def test_nothing_saved_until_approved_and_pii_masked(tmp_store, monkeypatch):
    monkeypatch.setattr(collector, "chat", lambda *a, **k: {
        "platform": "x", "title": "ARC 후기", "topic": "ARC", "summary": "3주 걸림", "relevant": True, "risks": []})
    cand = collector.preview_paste("I got my ARC in 3 weeks. call me 010-1234-5678 @someone", "https://x.com/a/status/1")
    assert cand["platform"] == "x"
    assert not list((tmp_store / "data" / "archive").rglob("*.md"))  # not saved yet
    out = collector.approve([cand["id"]])
    saved = (tmp_store / out["saved"][0]).read_text(encoding="utf-8")
    assert "010-1234-5678" not in saved and "@someone" not in saved
    assert "source_type: community" in saved and "collected_by: user" in saved
    assert collector.inbox()["candidates"] == []


def test_reject_is_remembered(tmp_store, monkeypatch):
    monkeypatch.setattr(collector, "chat", lambda *a, **k: {"title": "t", "relevant": True})
    cand = collector.preview_paste("some long enough community post text here", None)
    collector.reject([cand["id"]])
    state = json.loads(collector.INBOX.read_text())
    assert cand["id"] in state["rejected"] and state["candidates"] == []
