"""침묵 규칙 4개. 각 함수는 GateResult를 돌려준다.

에이전트에 연결할 때는 langchain의 @tool로 감싼다 (CPA-7).
파일 읽기는 wsformat.load를 쓴다 (형식 명세: docs/workspace-spec.md).
"""
from .schemas import GateResult


def check_duplicate(event_path: str) -> GateResult:
    """같은 원문(해시)이 이미 처리됐거나(logs/seen.jsonl), 이미 지원한 공고이거나(companies/*/applications/),
    공고가 닫혔는지(jobs/*.md status) 확인한다."""
    raise NotImplementedError


def check_cooldown(company: str, today: str) -> GateResult:
    """같은 회사 불합격 후 재지원 제한 기간 안인지 확인한다. 기간은 company.md의 cooldown_months, 없으면 skills/cooldown-rules 표를 따른다."""
    raise NotImplementedError


def check_timeline(job_id: str, today: str) -> GateResult:
    """오늘 + 예상 전형 기간(jobs/*.md process_weeks 또는 skills/hiring-timeline)이
    my/goal.md의 구직 마감일을 넘는지 확인한다."""
    raise NotImplementedError


def check_capacity(today: str) -> GateResult:
    """calendar/<YYYY>-W<ww>.md의 이번 주 부하(CalendarWeek.load)가 weekly_capacity 이상인지 확인한다."""
    raise NotImplementedError
