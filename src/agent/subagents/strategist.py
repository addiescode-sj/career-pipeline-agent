"""strategist: 마감일 역산 페이스와 직무 확장 판단. 계산 도구와 기준표는 CPA-13에서 채운다."""
from __future__ import annotations

from .common import READ_ONLY, SONNET, resolve_model, structured
from .hooks import EvidenceRequired
from .reports import StrategyReport

NAME = "strategist"
DEFAULT_MODEL = SONNET

DESCRIPTION = (
    "구직 마감일까지의 페이스와 진행 중 전형을 보고, 이 공고 직무가 목표에 맞는지·직무를 넓힐 때인지 StrategyReport로 돌려준다. "
    "gatekeeper를 통과한 공고에 jd-analyst와 동시에 호출할 수 있다. task에 공고 직무와 오늘 날짜를 넣는다."
)

# 뼈대 프롬프트. 페이스 도구와 판정 기준은 CPA-13이 채운다.
SYSTEM_PROMPT = """너는 전략 담당이다. /my/goal.md와 진행 중 지원 기록을 보고 StrategyReport로 답한다.

규칙:
- 계산 도구가 있으면 그 결과의 값을 그대로 인용하고 직접 다시 계산하지 않는다.
- 목표 기간이 현실적이지 않으면(unrealistic, too_late) advice 첫 문장에 그것부터 적는다.
- 근거 파일 경로를 evidence에 남긴다. 값이 없어 판단할 수 없으면 status=NEED_INFO.
"""


def spec() -> dict:
    model = resolve_model(NAME, DEFAULT_MODEL)
    return {
        "name": NAME,
        "description": DESCRIPTION,
        "system_prompt": SYSTEM_PROMPT,
        "model": model,
        "tools": [],  # CPA-13에서 compute_pace_tool 추가
        "skills": ["/skills/hiring-timeline/"],
        "permissions": READ_ONLY,
        "middleware": [EvidenceRequired()],
        "response_format": structured(model, StrategyReport),
    }
