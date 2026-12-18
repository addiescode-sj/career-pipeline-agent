"""처리가 끝난 이벤트의 체크포인트 thread 정리 (CPA-91, 옵션 B).

sqlite checkpointer + 가짜 그래프(tests/test_replay.fake_factory)로 이벤트를 여러 가지로 끝낸 뒤
승인 대기 thread만 남는지, 실행 기록(logs/runs)은 그대로 생기는지, 두 번 불러도 같은지 본다. 모델 호출 없음.
"""
import sqlite3
import sys
from datetime import date
from pathlib import Path

import pytest
from deepagents import create_deep_agent
from deepagents.backends import FilesystemBackend
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from agent import replay, session
from test_replay import fake_factory, put, ws  # noqa: F401 — ws is a fixture


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from backend import LocalBackend  # noqa: E402


def _boom_factory(workspace, checkpointer):
    """Graph that checkpoints its input and then fails inside a node (model error stand-in)."""
    from langgraph.graph import END, START, StateGraph

    from test_replay import S

    def boom(state):
        raise RuntimeError("model down")

    g = StateGraph(S)
    g.add_node("boom", boom)
    g.add_edge(START, "boom")
    g.add_edge("boom", END)
    return g.compile(checkpointer=checkpointer)


def threads(ws) -> set[str]:
    con = sqlite3.connect(ws / "logs" / "checkpoints.sqlite")
    try:
        return {r[0] for r in con.execute("SELECT thread_id FROM checkpoints UNION SELECT thread_id FROM writes")}
    finally:
        con.close()


@pytest.fixture
def cp(ws):
    return session._new_sqlite_checkpointer(ws)


def _run_mix(ws, cp):
    """ACT approved, ACT rejected, SILENT, DEFER, exception, and one event left waiting for approval."""
    kw = {"agent_factory": fake_factory, "checkpointer": cp}
    put(ws, "act-ok", "회신 부탁드립니다. 하나\n")
    put(ws, "act-no", "회신 부탁드립니다. 둘\n")
    put(ws, "sil", "silent 공고\n")
    put(ws, "def", "defer 이번 주 꽉 참\n")
    put(ws, "err", "회신 부탁드립니다. 셋\n")
    put(ws, "wait", "회신 부탁드립니다. 넷\n")
    # one approval left open (app path: start only, no decision yet)
    waiting = session.start_event("wait", workspace=ws, today="2026-12-14", **kw)
    assert waiting["status"] == "waiting_approval"
    out = [
        replay.handle_event("act-ok", "2026-12-14", workspace=ws, **kw),
        replay.handle_event("act-no", "2026-12-14", workspace=ws, decide=replay.reject_all("직접 쓸게요"), **kw),
        replay.handle_event("sil", "2026-12-14", workspace=ws, **kw),
        replay.handle_event("def", "2026-12-14", workspace=ws, **kw),
        replay.handle_event("err", "2026-12-14", workspace=ws, agent_factory=_boom_factory, checkpointer=cp),
    ]
    return waiting, out


def test_only_pending_thread_remains_after_mixed_events(ws, cp):
    waiting, out = _run_mix(ws, cp)
    assert [r["decision"]["decision"] for r in out] == ["ACT", "ACT", "SILENT", "DEFER", "DEFER"]
    assert out[-1]["status"] == "error"
    assert threads(ws) == {waiting["thread_id"]}
    # record_trace ran before the threads were deleted
    for eid in ("act-ok", "act-no", "sil", "def"):
        assert (ws / "logs" / "runs" / f"{eid}.json").is_file(), eid
    # idempotent
    assert session.prune_checkpoints(ws, cp) == 0
    assert session.prune_checkpoints(ws, cp) == 0
    assert threads(ws) == {waiting["thread_id"]}


def test_pending_thread_still_resumes_after_prune(ws, cp):
    waiting, _ = _run_mix(ws, cp)
    res = session.resume_event("wait", {0: {"type": "approve"}}, workspace=ws, agent_factory=fake_factory,
                               checkpointer=cp)
    assert res["status"] == "done" and res["decision"]["decision"] == "ACT"
    assert session.prune_checkpoints(ws, cp) == 1
    assert threads(ws) == set()


def test_without_prune_every_thread_remains(ws, cp, monkeypatch):
    """Baseline: without cleanup every event that reached the agent keeps its thread."""
    monkeypatch.setattr(replay, "prune", lambda *a, **k: None)
    waiting, _ = _run_mix(ws, cp)
    assert len(threads(ws)) == 6          # 5 finished/failed + 1 pending
    assert session.prune_checkpoints(ws, cp) == 5
    assert threads(ws) == {waiting["thread_id"]}


def test_app_backend_prunes_after_trace(ws, cp):
    be = LocalBackend(ws, today=date(2026, 12, 14), agent_factory=fake_factory, checkpointer=cp)
    put(ws, "a1", "silent 공고\n")
    put(ws, "a2", "회신 부탁드립니다.\n")
    be.judge("a1")
    w = be.judge("a2")
    assert w["status"] == "waiting_approval"
    assert threads(ws) == {w["thread_id"]}
    assert (ws / "logs" / "runs" / "a1.json").is_file()
    be.resume("a2", {0: {"type": "approve"}})
    assert threads(ws) == set()
    assert (ws / "logs" / "runs" / "a2.json").is_file()


class _Scripted(GenericFakeChatModel):
    def bind_tools(self, tools, **kwargs):
        return self


def test_subagent_checkpoints_share_thread_id_and_are_pruned(ws, cp, monkeypatch):
    """deepagents subagents checkpoint under the parent thread_id (nested checkpoint_ns), so one delete covers them."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    sub = _Scripted(messages=iter([AIMessage(content="서브 결과")]))
    main = _Scripted(messages=iter([
        AIMessage(content="", tool_calls=[{"name": "task", "id": "t1",
                                           "args": {"subagent_type": "helper", "description": "도와줘"}}]),
        AIMessage(content="끝"),
    ]))
    agent = create_deep_agent(model=main, tools=[], checkpointer=cp,
                              subagents=[{"name": "helper", "description": "도우미", "system_prompt": "돕는다",
                                          "model": sub}],
                              backend=FilesystemBackend(root_dir=ws, virtual_mode=True))
    agent.invoke({"messages": [{"role": "user", "content": "시작"}]}, {"configurable": {"thread_id": "t-main"}})
    con = sqlite3.connect(ws / "logs" / "checkpoints.sqlite")
    rows = set(con.execute("SELECT thread_id, checkpoint_ns FROM checkpoints"))
    con.close()
    assert {t for t, _ in rows} == {"t-main"}
    assert any(ns for _, ns in rows), rows          # subagent checkpoints exist under a nested namespace
    assert session.prune_checkpoints(ws, cp) == 1
    assert threads(ws) == set()
