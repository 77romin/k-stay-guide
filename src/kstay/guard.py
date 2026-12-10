"""PII masking and illegal-request detection (FR-009, FR-010, FR-014)."""

import re

from .config import get_settings
from .qwen import chat

_PATTERNS = [
    (re.compile(r"\b\d{6}\s?-\s?[1-8]\d{6}\b"), "[ID번호]"),  # resident / alien registration no.
    (re.compile(r"\b[A-Z]{1,2}\d{7,8}\b"), "[여권번호]"),
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"), "[이메일]"),
    (re.compile(r"(?:\+?\d{1,3}[\s.-]?)?(?:\(?0?\d{1,3}\)?[\s.-]?)\d{3,4}[\s.-]?\d{4}\b"), "[전화번호]"),
    (re.compile(r"\b\d{3,6}-\d{2,6}-\d{2,8}\b"), "[계좌번호]"),
]

_ILLEGAL = re.compile(
    r"(단속\s*(피|회피|안\s*걸)|위조|가짜\s*서류|브로커|불법\s*체류.*(방법|숨)|"
    r"avoid (the )?(crackdown|inspection|immigration raid)|fake (document|visa|contract)|forg|"
    r"trốn|giả mạo|逃避|伪造|假证)",
    re.IGNORECASE,
)


def mask_pii(text: str) -> tuple[str, bool]:
    masked = text
    for pat, repl in _PATTERNS:
        masked = pat.sub(repl, masked)
    return masked, masked != text


def is_illegal_request(question: str) -> bool:
    if _ILLEGAL.search(question):
        return True
    try:
        out = chat(
            get_settings().fast_model,
            [
                {
                    "role": "system",
                    "content": "Return JSON {\"illegal\": true|false}. true only if the user asks "
                    "how to evade immigration enforcement, forge documents, use brokers for fake "
                    "employment, or otherwise break immigration law. Asking what the rules are, "
                    "or what happens if one overstays, is NOT illegal.",
                },
                {"role": "user", "content": question},
            ],
            json_mode=True,
        )
        return bool(out.get("illegal"))
    except Exception:
        return False
