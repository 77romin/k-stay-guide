from kstay.community import clean, is_community, pseudonymize


def test_pseudonymize_handles():
    out = pseudonymize("u/foo_bar said @baz was right; u/foo_bar again")
    assert "foo_bar" not in out and "baz" not in out
    assert out.count("참여자 A") == 2


def test_clean_masks_phone():
    assert "010-9999-8888" not in clean("text me 010-9999-8888")


def test_classification():
    assert is_community("data/community/reddit/x.md")
    assert is_community("/discord/community/chunks/1")
    assert not is_community("data/corpus/official/law.pdf")


def test_summarize_hides_x_handles(monkeypatch, tmp_path):
    from kstay import community
    from kstay.retriever import Passage

    monkeypatch.setattr(community, "_front_matter", lambda src: {
        "platform": "x", "channel": "@someone", "date": "2024-01-01", "url": "https://x.com/someone/status/1"})
    monkeypatch.setattr(community, "chat", lambda *a, **k: {
        "relevant": True, "reveals_status_violation": False, "promotes_illegal": False,
        "conflicts_official": False, "summary": "took 3 weeks"})
    out = community.summarize([Passage(1, "t", "x", "data/community/x/a.md")], "q", "en", "")
    assert out and out[0]["channel"] == "" and out[0]["link"] is None and "someone" not in str(out)
