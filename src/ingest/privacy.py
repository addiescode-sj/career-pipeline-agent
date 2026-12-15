"""LLM에 보내기 전에 개인정보를 가린다. 저장소에는 가상 데이터만 커밋한다."""
from __future__ import annotations

import re

_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    # 주민등록번호·외국인등록번호: 앞 6자리-뒤 7자리
    ("[주민번호]", re.compile(r"\b\d{6}\s*-\s*[1-8]\d{6}\b")),
    ("[이메일]", re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")),
    # 휴대폰·일반 전화: 010-1234-5678, 02-123-4567, +82 10 1234 5678
    ("[전화번호]", re.compile(r"(?:\+82[\s-]?|\b0)\d{1,2}[\s.-]?\d{3,4}[\s.-]?\d{4}\b")),
]


def mask_pii(text: str) -> str:
    for token, pattern in _PATTERNS:
        text = pattern.sub(token, text)
    return text
