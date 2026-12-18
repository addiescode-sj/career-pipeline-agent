"""check_prep (CPA-76) 단위 테스트. 공고 원문의 예상 준비 시간 > 접수 마감 전 가용 시간이면 rule=TIMELINE 으로 막는다.

평가 시나리오 S1(eval/scenarios/S1, 기준일 2026-12-16) 데이터를 그대로 쓴다.
s1-2: 오늘 18:00 마감, 준비 8시간. 오늘 10~14·16~20시 개인 일정 → 10~18시 중 빈 시간은 14~16시 2시간.
"""
import shutil
from pathlib import Path

import pytest

from agent.subagents.tools import gate
from rules.checks import check_prep

ROOT = Path(__file__).resolve().parents[1]
S1 = ROOT / "eval" / "scenarios" / "S1"
TODAY = "2026-12-16"


@pytest.fixture
def s1(tmp_path):
    ws = tmp_path / "workspace"
    shutil.copytree(ROOT / "workspace", ws)
    shutil.copytree(S1 / "overlay", ws, dirs_exist_ok=True)
    for f in (S1 / "inbox").glob("*.md"):
        shutil.copy(f, ws / "inbox" / f.name)
    return ws


def test_prep_shortage_blocks_as_timeline(s1):
    g = check_prep("inbox/s1-2.md", TODAY, workspace=s1)
    assert (g.blocked, g.rule) == (True, "TIMELINE")
    assert "필요 8시간" in g.reason and "가용 2시간" in g.reason and "2026-12-16 18:00" in g.reason
    assert g.evidence.split(", ")[0] == "inbox/s1-2.md" and "calendar/2026-W51.md" in g.evidence and "my/goal.md" in g.evidence


@pytest.mark.parametrize("event", ["s1-1", "s1-3"])
def test_prep_enough_passes(s1, event):
    g = check_prep(f"inbox/{event}.md", TODAY, workspace=s1)
    assert (g.blocked, g.rule) == (False, "TIMELINE") and "충분" in g.reason


def test_prep_skips_without_hours_or_deadline(s1):
    p = s1 / "inbox" / "s1-2.md"
    p.write_text(p.read_text(encoding="utf-8").replace("예상 준비 시간: 8시간", ""), encoding="utf-8")
    g = check_prep("inbox/s1-2.md", TODAY, workspace=s1)
    assert g.blocked is False and "검사 안 함" in g.reason


def test_prep_more_free_time_passes(s1):
    # 오늘 오후 개인 일정을 지우면 10~18시가 비어 하루 한도(4시간)까지 쓴다 → 8 > 4 여전히 부족
    cal = s1 / "calendar" / "2026-W51.md"
    text = cal.read_text(encoding="utf-8")
    cal.write_text(text.replace("  start: '10:00'\n  end: '14:00'", "  start: '20:00'\n  end: '21:00'"), encoding="utf-8")
    g = check_prep("inbox/s1-2.md", TODAY, workspace=s1)
    assert g.blocked is True and "가용 4시간" in g.reason


def test_prep_bad_input_is_input_error(s1):
    g = check_prep("inbox/없음.md", TODAY, workspace=s1)
    assert g.blocked is True and g.reason.startswith("입력 오류")


def test_gate_runs_prep_after_timeline(s1):
    r = gate("inbox/s1-2.md", "", "", TODAY, deadline="2026-12-16", process_weeks=3, company_type="foreign", workspace=s1)
    assert r.blocked and r.rule == "TIMELINE"
    assert [c.rule for c in r.checks][-1] == "TIMELINE" and "준비 시간 부족" in r.checks[-1].reason
    assert "전형" in r.checks[-2].reason   # 전형 기간 검사는 통과한 뒤 준비 시간에서 막힘
