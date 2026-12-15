"""workspace 읽기. frontmatter는 YAML, 본문은 그대로 돌려준다."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml

from .schema import Application, CalendarWeek, Company, Goal, Job, Mail

DEFAULT_ROOT = Path(__file__).resolve().parents[2] / "workspace"


class FormatError(ValueError):
    """파일 형식 오류. 경로와 이유를 함께 담는다."""

    def __init__(self, path: Path | str, message: str):
        super().__init__(f"{path}: {message}")
        self.path = str(path)
        self.message = message


def read_frontmatter(path: Path) -> tuple[dict, str]:
    """'---'로 감싼 YAML 머리말과 본문을 나눈다. 머리말이 없으면 FormatError."""
    text = path.read_text(encoding="utf-8").replace("\r\n", "\n")
    if not text.startswith("---\n"):
        raise FormatError(path, "frontmatter('---'로 시작)가 없습니다")
    end = text.find("\n---", 4)
    if end == -1:
        raise FormatError(path, "frontmatter를 닫는 '---'가 없습니다")
    try:
        meta = yaml.safe_load(text[4:end]) or {}
    except yaml.YAMLError as e:
        raise FormatError(path, f"YAML 오류: {e}") from e
    if not isinstance(meta, dict):
        raise FormatError(path, "frontmatter는 key: value 형식이어야 합니다")
    body = text[end + 4:].lstrip("\n")
    return meta, body


@dataclass
class CompanyFolder:
    slug: str
    path: Path
    company: Company
    jobs: dict[str, Job] = field(default_factory=dict)
    applications: dict[str, Application] = field(default_factory=dict)
    mail: dict[str, Mail] = field(default_factory=dict)


def load_goal(root: Path = DEFAULT_ROOT) -> Goal:
    meta, _ = read_frontmatter(root / "my" / "goal.md")
    return Goal(**meta)


def _load_dir(folder: Path, model):
    if not folder.is_dir():
        return {}
    return {p.stem: model(**read_frontmatter(p)[0]) for p in sorted(folder.glob("*.md"))}


def load_company(folder: Path) -> CompanyFolder:
    meta, _ = read_frontmatter(folder / "company.md")
    return CompanyFolder(
        slug=folder.name,
        path=folder,
        company=Company(**meta),
        jobs=_load_dir(folder / "jobs", Job),
        applications=_load_dir(folder / "applications", Application),
        mail=_load_dir(folder / "mail", Mail),
    )


def load_companies(root: Path = DEFAULT_ROOT) -> dict[str, CompanyFolder]:
    base = root / "companies"
    if not base.is_dir():
        return {}
    return {p.name: load_company(p) for p in sorted(base.iterdir()) if p.is_dir()}


def load_week(root: Path, week_start) -> CalendarWeek | None:
    """week_start(월요일)가 속한 주 파일. 없으면 None (= 일정 없음)."""
    year, week, _ = week_start.isocalendar()
    path = root / "calendar" / f"{year}-W{week:02d}.md"
    if not path.exists():
        return None
    return CalendarWeek(**read_frontmatter(path)[0])
