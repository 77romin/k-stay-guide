from kstay.guard import _ILLEGAL, mask_pii


def test_masks_phone_email_ids():
    text = "Call 010-1234-5678 or mail a.b@example.com, ARC 990101-5123456, passport M12345678"
    masked, flag = mask_pii(text)
    assert flag
    for raw in ("010-1234-5678", "a.b@example.com", "990101-5123456", "M12345678"):
        assert raw not in masked


def test_plain_question_untouched():
    q = "D-2 비자로 주당 몇 시간 일할 수 있나요?"
    assert mask_pii(q) == (q, False)


def test_illegal_keywords():
    assert _ILLEGAL.search("단속 피하는 방법 알려줘")
    assert _ILLEGAL.search("how to make a fake contract")
    assert not _ILLEGAL.search("체류기간 연장 방법")
