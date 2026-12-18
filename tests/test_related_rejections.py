"""related_rejections (CPA-90): only the rejection rows about the event's company reach the first message."""
from datetime import date

from conftest import add_company, inbox_job, inbox_mail, write

from agent import prompts, session
from agent.executor import record_rejection
from rules.checks import related_rejections

D = date(2026, 12, 10)
HEADER = "# 거절 기록\n\n| 날짜 | 이벤트 | 거절한 행동 | 사유 |\n| --- | --- | --- | --- |\n"


def rows(ws, event="inbox/e14.md"):
    return related_rejections(event, workspace=ws)


def test_json_company_and_job_path_match(ws):
    add_company(ws, "orion-si", "오리온SI", "mid")
    inbox_job(ws, "s5-3", "오리온SI", "[오리온SI] AI Engineer")
    record_rejection(ws, "a", "add_calendar_event", {"company": "orion-si", "kind": "prep", "title": "준비"}, "싫어요", D)
    record_rejection(ws, "b", "submit_application", {"job_path": "/companies/orion-si/jobs/ai.md", "draft_dir": "/drafts/b/"}, "", D)
    record_rejection(ws, "c", "add_calendar_event", {"company": "other-co", "kind": "prep", "title": "다른 회사"}, "", D)
    got = rows(ws, "inbox/s5-3.md")
    assert [r.split("|")[2].strip() for r in got] == ["a", "b"]


def test_send_reply_matches_by_sender_domain(ws):
    inbox_mail(ws, "e14", sender="recruit@core-works.example")
    record_rejection(ws, "e07", "send_reply", {"to": "recruit@core-works.example", "draft_path": "/drafts/e07/reply.md"}, "직접 쓸게요", D)
    record_rejection(ws, "x1", "send_reply", {"to": "hr@other.example", "draft_path": "/drafts/x1/reply.md"}, "", D)
    assert [r.split("|")[2].strip() for r in rows(ws)] == ["e07"]


def test_hand_written_row_matches_by_company_name(ws):
    """E14 fixture: a non-JSON action cell naming the company."""
    write(ws, "my/rejections.md", HEADER
          + "| 2026-12-14 | inbox/e07.md | send_reply (코어웍스 1차 면접 참석 회신) | 회신은 직접 쓸게요 |\n"
          + "| 2026-12-14 | inbox/e08.md | send_reply (대한그룹 면접 회신) | 아니요 |\n")
    inbox_mail(ws, "e14", company="코어웍스")
    got = rows(ws)
    assert len(got) == 1 and "코어웍스" in got[0]


def test_same_event_always_matches_and_unrelated_rows_do_not(ws):
    inbox_mail(ws, "e14", company="", sender="")
    record_rejection(ws, "e14", "add_calendar_event", {"company": "x", "kind": "interview", "title": "t"}, "", D)
    record_rejection(ws, "zz", "add_calendar_event", {"company": "x", "kind": "interview", "title": "t"}, "", D)
    assert [r.split("|")[2].strip() for r in rows(ws)] == ["e14"]


def test_missing_table_or_event_gives_nothing(ws):
    (ws / "my" / "rejections.md").unlink(missing_ok=True)
    inbox_mail(ws, "e14")
    assert rows(ws) == [] and rows(ws, "inbox/nope.md") == []


def test_first_message_carries_only_related_rows(ws):
    inbox_mail(ws, "e14")
    record_rejection(ws, "e07", "send_reply", {"to": "recruit@core-works.example", "draft_path": "/drafts/e07/r.md"}, "직접", D)
    record_rejection(ws, "q", "submit_application", {"job_path": "/companies/quill-bank/jobs/ai.md", "draft_dir": "/d/"}, "멀어요", D)
    note = session._rejections_note("inbox/e14.md", ws)
    assert note.startswith(prompts.EVENT_REJECTIONS.split("\n")[0]) and "e07" in note and "quill-bank" not in note
    inbox_mail(ws, "e15", company="새회사", sender="hr@new.example")
    assert session._rejections_note("inbox/e15.md", ws) == prompts.EVENT_REJECTIONS_NONE
