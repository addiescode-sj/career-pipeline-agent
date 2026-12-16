"""백엔드 API (CPA-50). 실제 모델 대신 HITL 형식을 흉내 내는 가짜 그래프로 '실행 → 승인 대기 → 결정 → 재개'를 검증한다.

가짜 그래프는 deepagents HITL(batched)과 같은 모양으로 멈춘다: interrupt({"action_requests": [...]}),
재개 값 {"decisions": [...]}. 승인된 행동만 outbox/sent.jsonl 에 기록한다(실행 흉내).
"""
import json
import shutil
import threading
from pathlib import Path
from typing import Any, TypedDict

import pytest
from fastapi.testclient import TestClient
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from api.app import create_app
from rules.schemas import Decision
from wsformat.check import check

REPO_WS = Path(__file__).resolve().parents[1] / "workspace"
BUILDS = {"n": 0}


class S(TypedDict, total=False):
    messages: list
    structured_response: Any


def fake_factory(workspace: Path, checkpointer):
    """메일이면 send_reply 한 건, 'calendar' 가 본문에 있으면 add_calendar_event 까지 두 건을 승인 요청한다.

    writer 대신 /drafts/<event-id>/reply.md 초안을 쓰고 멈춘다. 실제 실행은 재개 직전 agent.executor가 한다(CPA-30).
    """
    BUILDS["n"] += 1

    def act(state: S):
        text = state["messages"][-1]["content"]
        path = text.split(": ", 1)[1].split("\n", 1)[0]
        body = (workspace / path.lstrip("/")).read_text(encoding="utf-8")
        eid = path.rsplit("/", 1)[1].removesuffix(".md")
        draft = workspace / "drafts" / eid / "reply.md"
        draft.parent.mkdir(parents=True, exist_ok=True)
        if not draft.exists():
            draft.write_text("참석하겠습니다.\n", encoding="utf-8")
        reqs = [{"name": "send_reply", "args": {"to": "recruit@core-works.example", "draft_path": f"/drafts/{eid}/reply.md"},
                 "description": "회신 초안 발송"}]
        if "calendar" in body:
            reqs.append({"name": "add_calendar_event",
                         "args": {"date": "2026-12-18", "kind": "interview", "company": "core-works", "title": "코어웍스 1차 면접"},
                         "description": "일정 등록"})
        if "silent" in body:
            return {"structured_response": Decision(decision="SILENT", rule="DUPLICATE", summary="중복", evidence=[])}
        got = interrupt({"action_requests": reqs, "review_configs": []})
        sent = [r for r, d in zip(reqs, got["decisions"]) if d["type"] != "reject"]
        dec = "ACT" if sent else "SILENT"
        return {"structured_response": Decision(decision=dec, rule="FIT" if sent else None, summary=f"{len(sent)}건 실행",
                                                evidence=[{"path": path.lstrip("/"), "excerpt": body[:20]}])}

    g = StateGraph(S)
    g.add_node("act", act)
    g.add_edge(START, "act")
    g.add_edge("act", END)
    return g.compile(checkpointer=checkpointer)


@pytest.fixture
def ws(tmp_path):
    root = tmp_path / "workspace"
    shutil.copytree(REPO_WS, root)
    return root


@pytest.fixture
def client(ws):
    return TestClient(create_app(ws, fake_factory))


def mail(eid, body="1차 면접 일정을 회신 부탁드립니다.\n"):
    return {"event_id": eid, "body": body,
            "meta": {"kind": "mail", "received": "2026-12-14", "company": "코어웍스", "sender": "recruit@core-works.example",
                     "subject": "[코어웍스] 서류 합격 안내"}}


def sent(ws):
    p = ws / "outbox" / "actions.jsonl"      # agent.executor 모의 실행 기록
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines()] if p.exists() else []


def test_read_endpoints_use_new_workspace_format(client):
    assert client.get("/api/health").json()["ok"]
    assert client.get("/api/profile").json()["goal"]["weekly_capacity"] == 3
    cal = client.get("/api/calendar", params={"today": "2026-12-14"}).json()
    assert cal["path"] == "calendar/2026-W51.md" and cal["load"] == 1 and cal["weekly_capacity"] == 3
    apps = {(a["company"], a["job_id"]): a for a in client.get("/api/applications").json()}
    assert apps[("hanbit-pay", "backend")]["result"] == "rejected" and apps[("nuri-lab", "backend")]["stage"] == "interview1"
    assert {c["slug"] for c in client.get("/api/companies").json()} >= {"core-works", "hanbit-pay", "nuri-lab", "bada-soft"}


def test_event_saved_in_inbox_format(client, ws):
    assert client.post("/api/events", json=mail("e07")).status_code == 201
    assert check(ws) == []                      # wsformat 형식 그대로 저장
    assert client.post("/api/events", json=mail("e07")).status_code == 409
    assert client.get("/api/events").json()[0]["kind"] == "mail"


def test_run_waits_then_approve_executes(client, ws):
    client.post("/api/events", json=mail("e07"))
    r = client.post("/api/events/e07/run").json()
    assert r["status"] == "waiting_approval" and [a["name"] for a in r["approvals"]] == ["send_reply"]
    assert sent(ws) == []                        # 승인 전에는 실행 없음
    assert [p["event_id"] for p in client.get("/api/approvals").json()] == ["e07"]
    r = client.post("/api/approvals/e07", json={"decisions": {"0": {"type": "approve"}}}).json()
    assert r["status"] == "done" and r["decision"]["decision"] == "ACT"
    assert [(s["action"], s["to"]) for s in sent(ws)] == [("send_reply", "recruit@core-works.example")]
    assert client.get("/api/approvals").json() == []
    assert client.get("/api/decisions", params={"decision": "ACT"}).json()[0]["event"] == "inbox/e07.md"


def test_reject_and_edit(client, ws):
    client.post("/api/events", json=mail("e08", "calendar 면접 일정 안내\n"))
    r = client.post("/api/events/e08/run").json()
    assert [a["name"] for a in r["approvals"]] == ["send_reply", "add_calendar_event"]
    body = {"decisions": {"0": {"type": "reject", "message": "보내지 마"},
                          "1": {"type": "edit", "args": {"date": "2026-12-19", "kind": "interview", "company": "core-works",
                                                         "title": "면접"}}}}
    r = client.post("/api/approvals/e08", json=body).json()
    assert r["status"] == "done"
    assert [(s["action"], s["date"], s["title"]) for s in sent(ws)] == [("add_calendar_event", "2026-12-19", "면접")]
    assert r["history"][0][0] == {"name": "send_reply", "type": "reject", "message": "보내지 마", "result": "rejected"}
    assert "보내지 마" in (ws / "my" / "rejections.md").read_text(encoding="utf-8")   # 사람 거절은 기록 (CPA-30)


def test_draft_changed_after_card_is_refused(client, ws):
    """승인 카드를 띄운 뒤 초안이 바뀌면 승인해도 실행하지 않는다 (executor.snapshot)."""
    client.post("/api/events", json=mail("e07"))
    client.post("/api/events/e07/run")
    (ws / "drafts" / "e07" / "reply.md").write_text("바뀐 초안\n", encoding="utf-8")
    r = client.post("/api/approvals/e07", json={"decisions": {"0": {"type": "approve"}}}).json()
    assert r["status"] == "done" and sent(ws) == []
    assert r["history"][0][0]["result"] == "refused" and r["history"][0][0]["type"] == "reject"


def test_no_approval_needed_finishes_immediately(client, ws):
    client.post("/api/events", json=mail("e05", "silent 같은 메일\n"))
    r = client.post("/api/events/e05/run").json()
    assert r["status"] == "done" and r["decision"]["decision"] == "SILENT" and r["approvals"] == []


def test_waiting_state_survives_restart(ws):
    c1 = TestClient(create_app(ws, fake_factory))
    c1.post("/api/events", json=mail("e07"))
    assert c1.post("/api/events/e07/run").json()["status"] == "waiting_approval"
    c2 = TestClient(create_app(ws, fake_factory))   # 새 앱 = 서버 재시작 (SQLite checkpointer 에서 재개)
    r = c2.post("/api/approvals/e07", json={"decisions": {"0": {"type": "approve"}}}).json()
    assert r["status"] == "done" and len(sent(ws)) == 1


def test_missing_or_bad_decisions_execute_nothing(client, ws):
    client.post("/api/events", json=mail("e08", "calendar\n"))
    client.post("/api/events/e08/run")
    assert client.post("/api/approvals/e08", json={"decisions": {"0": {"type": "approve"}}}).status_code == 422   # 1번 누락
    assert client.post("/api/approvals/e08", json={"decisions": {"0": {"type": "approve"}, "1": {"type": "edit"}}}).status_code == 422
    assert client.post("/api/approvals/e08", json={"decisions": {"0": {"type": "ok"}, "1": {"type": "approve"}}}).status_code == 422
    assert sent(ws) == [] and client.get("/api/approvals").json()[0]["event_id"] == "e08"


def test_input_validation(client, ws):
    assert client.post("/api/events/없음/run").status_code in (404, 422)
    assert client.post("/api/events/nothere/run").status_code == 404
    assert client.post("/api/approvals/nothere", json={"decisions": {}}).status_code == 404
    bad = mail("e09")
    bad["meta"]["kind"] = "tweet"
    assert client.post("/api/events", json=bad).status_code == 422
    assert client.post("/api/events", json={**mail("../x"), "event_id": "../x"}).status_code == 422
    assert client.put("/api/profile/goal", json={"weekly_capacity": 0}).status_code == 422
    assert client.put("/api/profile/goal", json={"hack": 1}).status_code == 422
    r = client.put("/api/profile/goal", json={"weekly_capacity": 4})
    assert r.status_code == 200 and client.get("/api/profile").json()["goal"]["weekly_capacity"] == 4 and check(ws) == []
    assert client.get("/api/drafts/..%2Fmy").status_code in (404, 422)


def test_already_waiting_is_409_and_concurrent_runs_serialized(client, ws):
    client.post("/api/events", json=mail("e07"))
    codes = []
    ts = [threading.Thread(target=lambda: codes.append(client.post("/api/events/e07/run").status_code)) for _ in range(2)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert sorted(codes) == [200, 409]


def test_cors(client):
    r = client.options("/api/events", headers={"Origin": "http://localhost:8501", "Access-Control-Request-Method": "POST"})
    assert r.headers.get("access-control-allow-origin") == "http://localhost:8501"
    r = client.options("/api/events", headers={"Origin": "http://evil.example", "Access-Control-Request-Method": "POST"})
    assert "access-control-allow-origin" not in r.headers


def test_default_factory_uses_build_agent(ws, monkeypatch):
    """기본 팩토리는 CPA-6 build_agent에 workspace·checkpointer·Decision을 넘긴다 (모델 호출 없이 확인)."""
    import agent.build as build
    seen = {}

    def spy(**kw):
        seen.update(kw)
        return fake_factory(kw["workspace"], kw["checkpointer"])

    monkeypatch.setattr(build, "build_agent", spy)
    c = TestClient(create_app(ws))
    c.post("/api/events", json=mail("e07"))
    r = c.post("/api/events/e07/run")
    assert r.status_code == 200, r.text
    assert Path(seen["workspace"]) == ws and seen["response_format"] is Decision and seen["checkpointer"] is not None
