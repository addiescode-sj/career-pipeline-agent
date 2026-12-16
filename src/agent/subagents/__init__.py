"""서브에이전트 5개 정의 (CPA-47). 명세: docs/subagents-spec.md

메인 연결(CPA-7)은 이렇게 쓴다:
    from agent.subagents import SUBAGENTS
    create_deep_agent(..., subagents=SUBAGENTS)

호출 순서: intake → gatekeeper → (jd-analyst ∥ strategist) → writer
"""
from __future__ import annotations

from . import gatekeeper, intake, jd_analyst, strategist, writer

MODULES = [intake, gatekeeper, jd_analyst, strategist, writer]


def build_subagents() -> list[dict]:
    """환경 변수(SUBAGENT_MODEL 등)를 지금 값으로 읽어 spec 목록을 만든다."""
    return [m.spec() for m in MODULES]


SUBAGENTS = build_subagents()

__all__ = ["SUBAGENTS", "build_subagents"]
