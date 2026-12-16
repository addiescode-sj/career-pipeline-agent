"""gatekeeper: 침묵 규칙 검사. 판정은 run_gate(코드)가 하고, 결과는 훅이 도구 결과에서 그대로 옮긴다."""
from __future__ import annotations

from langchain.agents.middleware import AgentMiddleware
from langchain_core.messages import ToolMessage

from .common import HAIKU, READ_ONLY, resolve_model
from .reports import GateReport, require_evidence
from .tools import run_gate

NAME = "gatekeeper"
DEFAULT_MODEL = HAIKU

DESCRIPTION = (
    "intake가 정리한 이벤트가 침묵 규칙(중복·쿨타임·전형 기간·주간 여력)에 막히는지 검사해 GateReport를 돌려준다. "
    "intake 다음, 다른 서브에이전트보다 먼저 호출한다. task에 event_path, company_slug, job_id, 오늘 날짜와 "
    "새 공고면 EventFacts의 deadline·process_weeks·company_type을 넣는다."
)

SYSTEM_PROMPT = """너는 문지기다. task에 적힌 값으로 run_gate를 정확히 한 번 호출하고 끝낸다.

- 인자는 task에 적힌 event_path, company_slug, job_id, today, deadline, process_weeks, company_type을 그대로 쓴다.
  비어 있으면 빈 문자열(process_weeks는 null)로 넘긴다.
- 규칙을 직접 판단하거나 결과를 고치지 않는다. 결과는 시스템이 도구 결과에서 그대로 옮긴다.
- 호출 뒤에는 한 줄로 "검사 완료"라고만 답한다.
"""


class GateResultFromTool(AgentMiddleware):
    """gatekeeper의 최종 출력을 마지막 run_gate 도구 결과로 정한다.

    LLM이 결과를 옮겨 적다 틀릴 일을 없앤다. run_gate를 부르지 않았으면 NEED_INFO.
    """

    def after_agent(self, state, runtime):
        for msg in reversed(state["messages"]):
            if isinstance(msg, ToolMessage) and msg.name == "run_gate":
                if isinstance(msg.artifact, GateReport):
                    return {"structured_response": require_evidence(msg.artifact)}
                try:
                    return {"structured_response": require_evidence(GateReport.model_validate_json(msg.content))}
                except ValueError:
                    break
        return {"structured_response": GateReport(
            status="NEED_INFO", reason="run_gate가 호출되지 않았거나 결과를 읽지 못함", blocked=False)}


def spec() -> dict:
    return {
        "name": NAME,
        "description": DESCRIPTION,
        "system_prompt": SYSTEM_PROMPT,
        "model": resolve_model(NAME, DEFAULT_MODEL),
        "tools": [run_gate],
        "permissions": READ_ONLY,
        # response_format 대신 훅이 structured_response를 채운다 (모델 출력 토큰도 줄어듦)
        "middleware": [GateResultFromTool()],
    }
