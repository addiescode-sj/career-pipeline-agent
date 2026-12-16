"""workspace 파일별 frontmatter 스키마. 명세: docs/workspace-spec.md"""
from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

# 영문 kebab-case. 폴더·파일 이름에 쓴다.
SLUG = r"^[a-z0-9]+(-[a-z0-9]+)*$"
# 24시간 HH:MM. YAML에서는 따옴표 필수: 따옴표 없는 14:00은 PyYAML이 정수(60진수 840)로 읽는다
HHMM = r"^([01]\d|2[0-3]):[0-5]\d$"
Weekday = Literal["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


class _Strict(BaseModel):
    # 오타 난 필드를 조용히 넘기지 않도록 모르는 필드는 거부한다
    model_config = ConfigDict(extra="forbid")


class Goal(_Strict):
    """my/goal.md"""

    target_role: str
    job_search_deadline: date
    weekly_capacity: int = Field(gt=0, description="한 주에 감당할 서류+면접 건수")
    confidence_target: float = Field(gt=0, lt=1, description="마감일까지 1곳 이상 합격할 목표 확률")
    regions: list[str] = Field(default_factory=list)
    started_at: date
    adjacent_roles: list[str] = Field(default_factory=list, description="진행이 늦을 때 넓힐 수 있는 유사 직무 (E11)")
    daily_hours: float = Field(default=4, gt=0, le=24, description="하루 준비 가능 시간 (가용 시간 계산 입력, CPA-39)")
    rest_days: list[Weekday] = Field(default_factory=lambda: ["sat", "sun"], description="쉬는 요일. 이날은 가용 시간 0")


class ResumeMeta(_Strict):
    """my/resume.md — 사실 정보. 본문 섹션은 src/ingest/render.py가 고정한다"""

    source: str
    name: str = ""
    target_role: str = Field(default="", description="이력서 원문 표기. 파이프라인 기준값은 goal.md의 target_role")
    career_level: str = ""


class EssaysMeta(_Strict):
    """my/essays.md — 자기소개서 문항별 원문. writer만 읽는다"""

    source: str


class Company(_Strict):
    """companies/<slug>/company.md"""

    name: str = Field(description="표시 이름 (한글 가능)")
    type: Literal["startup", "mid", "large", "public", "unknown"] = "unknown"
    cooldown_months: int | None = Field(default=None, ge=0, description="없으면 skills/cooldown-rules 기본값")


class Job(_Strict):
    """companies/<slug>/jobs/<job-id>.md — 본문은 JD 원문"""

    title: str
    role: str = Field(description="직무 분류 (예: 백엔드, 프론트엔드)")
    posted: date | None = None
    deadline: date | None = Field(default=None, description="없으면 상시 채용")
    process_weeks: int | None = Field(default=None, ge=0, description="없으면 skills/hiring-timeline 기본값")
    status: Literal["open", "closed", "unknown"] = "unknown"
    source: str = Field(default="", description="원문 출처 (URL 또는 처리한 이벤트 파일)")
    source_hash: str = Field(default="", description="원문 sha1 앞 12자리. 중복 판정 근거")


Stage = Literal["document", "test", "interview1", "interview2", "final", "offer"]
Result = Literal["in_progress", "rejected", "offer", "withdrawn"]


class Application(_Strict):
    """companies/<slug>/applications/<job-id>.md — 같은 이름의 jobs/<job-id>.md가 있어야 한다"""

    stage: Stage
    result: Result
    applied: date
    updated: date
    next_step_at: date | None = None


class Mail(_Strict):
    """companies/<slug>/mail/<YYYY-MM-DD>-<hash8>.md — 처리된 메일 원문"""

    received: date
    sender: str
    subject: str
    job_id: str | None = None
    source_hash: str


class InboxEvent(_Strict):
    """inbox/<event-id>.md — 아직 처리하지 않은 새 이벤트"""

    kind: Literal["mail", "job"]
    received: date
    company: str = Field(default="", description="회사 표시 이름. 모르면 비움")
    sender: str = ""
    subject: str = ""
    title: str = ""


class CalendarItem(_Strict):
    date: date
    kind: Literal["document", "test", "interview", "prep", "other"]
    company: str = Field(default="", description="회사 slug")
    title: str
    start: str | None = Field(default=None, pattern=HHMM, description="시작 시각 'HH:MM' (따옴표 필수). 없으면 종일")
    end: str | None = Field(default=None, pattern=HHMM, description="끝 시각 'HH:MM' (따옴표 필수)")
    end_date: date | None = Field(default=None, description="기간 일정(과제 수행 기간 등)의 끝 날짜. 하루 일정이면 비움")

    @model_validator(mode="after")
    def _order(self):
        if self.end_date and self.end_date < self.date:
            raise ValueError("end_date는 date 이후여야 함")
        if self.start and self.end and not self.end_date and self.end <= self.start:
            raise ValueError("end는 start 이후여야 함")
        return self


class CalendarWeek(_Strict):
    """calendar/<YYYY>-W<ww>.md — 월요일 시작 ISO 주"""

    week_start: date
    items: list[CalendarItem] = Field(default_factory=list)

    def load(self) -> int:
        """부하 계산에 들어가는 건수: 서류·테스트·면접 (준비·기타 제외)"""
        return sum(1 for i in self.items if i.kind in ("document", "test", "interview"))
