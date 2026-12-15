"""workspace 형식 검사 (CPA-2)."""
import shutil
from datetime import date
from pathlib import Path

import pytest

from wsformat.check import check
from wsformat.load import FormatError, load_companies, load_goal, load_week, read_frontmatter

BASE = Path(__file__).resolve().parents[1] / "workspace"


@pytest.fixture
def ws(tmp_path):
    # 기본 workspace를 복사해 고쳐 본다 (시나리오 overlay와 같은 방식)
    root = tmp_path / "workspace"
    shutil.copytree(BASE, root)
    return root


def test_base_workspace_is_valid():
    assert check(BASE) == []


def test_loaders_read_base_workspace():
    goal = load_goal(BASE)
    assert goal.weekly_capacity == 3 and goal.job_search_deadline == date(2027, 2, 28)
    companies = load_companies(BASE)
    assert companies["hanbit-pay"].applications["backend"].result == "rejected"
    week = load_week(BASE, date(2026, 12, 14))
    assert week is not None and week.load() == 1  # 준비 일정은 부하에서 뺀다
    assert load_week(BASE, date(2026, 12, 21)) is None


def test_missing_frontmatter_names_file(ws):
    (ws / "companies/nuri-lab/company.md").write_text("# 누리랩\n", encoding="utf-8")
    assert check(ws) == ["companies/nuri-lab/company.md: frontmatter('---'로 시작)가 없습니다"]


def test_missing_and_unknown_fields_name_field(ws):
    p = ws / "companies/core-works/applications/server.md"
    p.write_text("---\nstage: document\nresult: pending\napplied: 2026-12-08\nupdated: 2026-12-08\nnote: x\n---\n", encoding="utf-8")
    errors = check(ws)
    assert any(e.startswith("companies/core-works/applications/server.md: result:") for e in errors)
    assert any(e.startswith("companies/core-works/applications/server.md: note:") for e in errors)


def test_application_needs_matching_job(ws):
    (ws / "companies/bada-soft/jobs/backend.md").rename(ws / "companies/bada-soft/jobs/backend-old.md")
    assert "companies/bada-soft/applications/backend.md: 같은 이름의 jobs/backend.md가 없습니다" in check(ws)


def test_company_folder_must_be_slug(ws):
    (ws / "companies/nuri-lab").rename(ws / "companies/누리랩")
    assert any("영문 kebab-case" in e for e in check(ws))


def test_calendar_week_must_match_file_name(ws):
    p = ws / "calendar/2026-W51.md"
    p.write_text(p.read_text(encoding="utf-8").replace("2026-12-14", "2026-12-15"), encoding="utf-8")
    assert "calendar/2026-W51.md: week_start: 파일 이름의 주 월요일이어야 합니다" in check(ws)


def test_crlf_files_are_read(tmp_path):
    # Windows 체크아웃(CRLF)에서도 같은 결과여야 한다
    p = tmp_path / "a.md"
    p.write_bytes(b"---\r\nname: x\r\n---\r\n\r\nbody\r\n")
    assert read_frontmatter(p) == ({"name": "x"}, "body\n")


def test_unclosed_frontmatter(tmp_path):
    p = tmp_path / "a.md"
    p.write_text("---\nname: x\n", encoding="utf-8")
    with pytest.raises(FormatError, match="닫는"):
        read_frontmatter(p)


def test_essays_file_required(ws):
    (ws / "my/essays.md").unlink()
    assert "my/essays.md: 파일이 없습니다" in check(ws)
