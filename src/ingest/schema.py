"""이력서 구조화 결과. 변환 에이전트의 response_format이자 resume.md의 원본."""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


def _all_required(schema: dict) -> None:
    # 구조화 출력은 선택(optional) 필드를 요청당 24개까지만 허용한다.
    # 파이썬 기본값은 유지하고, 모델에 보내는 JSON 스키마에서만 모든 필드를 필수로 표시한다.
    # 모델은 값이 없으면 빈 문자열·빈 목록을 채운다.
    schema["required"] = list(schema.get("properties", {}))


class _Strict(BaseModel):
    model_config = ConfigDict(json_schema_extra=_all_required)


class Experience(_Strict):
    organization: str = Field(description="회사·기관 이름")
    role: str = Field(default="", description="직무·직책")
    period: str = Field(default="", description="기간. 원문 표기를 YYYY.MM ~ YYYY.MM 형태로 맞춘다")
    highlights: list[str] = Field(default_factory=list, description="한 일과 성과. 숫자는 원문 그대로")


class Project(_Strict):
    name: str
    period: str = ""
    role: str = ""
    tech: list[str] = Field(default_factory=list, description="사용 기술")
    highlights: list[str] = Field(default_factory=list)


class Education(_Strict):
    school: str
    major: str = ""
    degree: str = Field(default="", description="학사·석사·졸업예정 등")
    period: str = ""
    gpa: str = ""


class Essay(_Strict):
    title: str = Field(description="자기소개서 문항 제목 원문 (예: 성장과정, 지원동기)")
    body: str = Field(description="문항 본문 원문 그대로. 요약·수정·번역하지 않는다")


class Resume(_Strict):
    """원문에 없는 값은 비워 둔다. 지어내지 않는다."""

    name: str = Field(default="", description="지원자 이름. 원문에 없으면 빈 문자열")
    target_role: str = Field(default="", description="희망 직무. 원문에 명시된 경우만")
    career_level: str = Field(default="", description="신입·경력 N년 등. 원문 근거가 있을 때만")
    summary: str = Field(default="", description="원문의 자기소개를 2~3문장으로 요약")
    skills: list[str] = Field(default_factory=list, description="기술 스택. 핏 채점에 쓰이므로 원문 표기 그대로 한 항목씩")
    experiences: list[Experience] = Field(default_factory=list, description="경력·인턴")
    projects: list[Project] = Field(default_factory=list)
    education: list[Education] = Field(default_factory=list)
    certifications: list[str] = Field(default_factory=list, description="자격증·어학 점수")
    awards: list[str] = Field(default_factory=list, description="수상")
    activities: list[str] = Field(default_factory=list, description="대외활동·교육·동아리")
    links: list[str] = Field(default_factory=list, description="GitHub·블로그·포트폴리오 URL")
    essays: list[Essay] = Field(
        default_factory=list,
        description="자기소개서 문항별 원문. my/essays.md로 따로 저장된다. 없으면 빈 목록",
    )
    unclear: list[str] = Field(default_factory=list, description="원문에서 판단하기 애매했던 부분과 이유")
