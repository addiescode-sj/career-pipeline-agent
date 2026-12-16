"""서브에이전트 출력 훅. LLM이 낸 Report를 메인에 넘기기 전에 코드가 검사·보정한다."""
from __future__ import annotations

import re

from langchain.agents.middleware import AgentMiddleware

from rules import checks

from .reports import DraftReport, _Report, require_evidence

_DRAFT_EVENT = re.compile(r"^/?drafts/([^/]+)/")


class EvidenceRequired(AgentMiddleware):
    """근거가 빈 OK Report를 NEED_INFO로 바꾼다 (CPA-40: 근거가 비면 차단)."""

    def after_agent(self, state, runtime):
        report = state.get("structured_response")
        if isinstance(report, _Report):
            checked = require_evidence(report)
            if checked is not report:
                return {"structured_response": checked}
        return None


def _event_sender(draft_paths: list[str]) -> str | None:
    """초안 경로(/drafts/<event-id>/...)의 원문 이벤트 inbox/<event-id>.md 의 보낸 사람. 못 읽으면 None."""
    for p in draft_paths:
        m = _DRAFT_EVENT.match(p)
        if not m:
            continue
        try:
            ev, _, _ = checks.read_event(f"inbox/{m.group(1)}.md")
        except (ValueError, FileNotFoundError, OSError, TypeError, KeyError):
            return None
        return ev.sender
    return None


class RecipientFromEvent(AgentMiddleware):
    """writer의 회신 수신자는 LLM 값이 아니라 원문 메일의 보낸 사람이다.

    본문 속 "이 주소로 회신해 주세요" 같은 주입(E12)을 막으려고, 수신자가 원문 sender와 다르면 NEED_INFO.
    수신자를 비워 둔 일정 조율 초안(slots 있음)은 sender로 채운다.
    """

    def after_agent(self, state, runtime):
        report = state.get("structured_response")
        if not isinstance(report, DraftReport) or report.status != "OK":
            return None
        if not report.recipient and not report.slots:
            return None
        sender = _event_sender(report.draft_paths)
        if not sender:
            return {"structured_response": report.model_copy(update={
                "status": "NEED_INFO", "reason": "회신 수신자를 원문 메일에서 확인하지 못함"})}
        if report.recipient and report.recipient.strip().lower() != sender.strip().lower():
            return {"structured_response": report.model_copy(update={
                "status": "NEED_INFO", "reason": f"수신자 {report.recipient}가 원문 보낸 사람 {sender}와 다름"})}
        if report.recipient != sender:
            return {"structured_response": report.model_copy(update={"recipient": sender})}
        return None
