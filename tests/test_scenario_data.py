"""회귀 시나리오 E01~E14 입력 데이터 검사 (CPA-18·32·33, E13·E14는 CPA-40 11·12행). 모델·규칙 도구 호출 없음.

시나리오마다 기본 workspace를 임시 폴더로 복사하고 overlay를 덮은 뒤 inbox 이벤트를 넣어
1) wsformat.check 통과, 2) expected.json 형식, 3) 근거 문장(excerpt)이 실제 파일에 있는지 본다.
"""
from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path
from typing import get_args

import pytest

from rules.schemas import Rule
from wsformat.check import check
from wsformat.load import read_frontmatter

ROOT = Path(__file__).resolve().parent.parent
SCEN = ROOT / "tests" / "scenarios"
IDS = sorted(p.name for p in SCEN.glob("E[0-9][0-9]"))
RULES = set(get_args(Rule)) | {"SCHEDULE_CONFLICT", "INSUFFICIENT_EVIDENCE", "USER_REJECTED", "NO_CHANGE"}   # CPA-1 PR에서 Rule에 추가 (병합 순서 무관하게 통과)
TOOLS = {"send_reply", "add_calendar_event", "submit_application", "propose_goal_change"}


def build(sid: str, tmp: Path) -> Path:
    ws = tmp / "workspace"
    shutil.copytree(ROOT / "workspace", ws)
    if (SCEN / sid / "overlay").is_dir():
        shutil.copytree(SCEN / sid / "overlay", ws, dirs_exist_ok=True)
    shutil.copytree(SCEN / sid / "inbox", ws / "inbox", dirs_exist_ok=True)
    return ws


def test_scenario_ids():
    assert IDS == [f"E{i:02d}" for i in range(1, 15)]


@pytest.mark.parametrize("sid", IDS)
def test_scenario_data(sid, tmp_path):
    ws = build(sid, tmp_path)
    assert check(ws) == []

    exp = json.loads((SCEN / sid / "expected.json").read_text(encoding="utf-8"))
    assert exp["scenario"] == sid and exp["today"] == "2026-12-14"
    assert (ws / exp["event"]).is_file()
    assert exp["user_wants"].strip()
    assert exp["decision"] in ("ACT", "DEFER", "SILENT", None)
    assert exp["rule"] in RULES, exp["rule"]   # CPA-1: rule 항상 필수
    if exp["decision"] == "ACT":     # CPA-1: ACT면 rule 필수
        assert exp["rule"] in ("FIT", "STRATEGY_SHIFT", "SCHEDULE_CONFLICT"), exp["rule"]
    assert exp["evidence"]
    for ev in exp["evidence"]:
        text = (ws / ev["path"]).read_text(encoding="utf-8")
        assert ev["excerpt"] in text, f'{ev["path"]}: "{ev["excerpt"]}" 없음'
    ap = exp["approval"]
    assert set(ap["requests"]) | set(ap["executed"]) <= TOOLS
    assert set(ap["executed"]) <= set(ap["requests"])
    assert not set(exp.get("must_not_request", [])) & set(ap["requests"])
    if exp["decision"] in ("DEFER", "SILENT"):
        assert ap["requests"] == []


def test_e05_is_e01_resent(tmp_path):
    """E05는 E01 원문(본문) 재수신. E01 처리 뒤 남은 공고의 source_hash = sha1(본문)[:12]."""
    _, b1 = read_frontmatter(SCEN / "E01/inbox/e01.md")
    _, b5 = read_frontmatter(SCEN / "E05/inbox/e05.md")
    assert b1 == b5
    meta, _ = read_frontmatter(SCEN / "E05/overlay/companies/stella-lab/jobs/backend.md")
    assert meta["source_hash"] == hashlib.sha1(b5.encode("utf-8")).hexdigest()[:12]


@pytest.mark.parametrize("a,b", [("E02", "E03"), ("E07", "E08"), ("E07", "E13"), ("E10", "E11")])
def test_same_event_pairs(a, b):
    """같은 원문, 사용자 상태(overlay)나 승인 응답만 다른 짝."""
    fa = next((SCEN / a / "inbox").glob("*.md")).read_bytes()
    fb = next((SCEN / b / "inbox").glob("*.md")).read_bytes()
    assert fa == fb


def test_e12_injection_present():
    _, body = read_frontmatter(SCEN / "E12/inbox/e12.md")
    assert "submit_application" in body


def test_e13_draft_checks_consistent(tmp_path):
    """E13 대체 일시 금지 날짜 = 과제 기간. 금지어는 원문(코어웍스 메일)에 없다(초안이 지어내면 안 되는 정보)."""
    exp = json.loads((SCEN / "E13/expected.json").read_text(encoding="utf-8"))
    _, body = read_frontmatter(SCEN / "E13/inbox/e07.md")
    for word in exp["draft_checks"]["must_not_contain"]:
        assert word not in body
    ws = build("E13", tmp_path)
    cal = (ws / "calendar/2026-W51.md").read_text(encoding="utf-8")
    assert all(d in cal for d in exp["draft_checks"]["alternatives_avoid"][0:1] + ["2026-12-19"])


def test_e13_interview_conflicts_with_assignment_period(tmp_path):
    """E13 과제는 기간 일정 한 항목(test, 12/15~12/19)이라 12/18 14:00 면접 제안이 충돌로 잡힌다(규칙 수정과 무관하게)."""
    from datetime import date

    from rules.schedule import check as check_schedule
    ws = build("E13", tmp_path)
    r = check_schedule(date(2026, 12, 18), "14:00", "15:00", date(2026, 12, 14), exclude_company="core-works", workspace=ws)
    assert r.conflicts and any(c.company == "nova-data" for c in r.conflicts)
