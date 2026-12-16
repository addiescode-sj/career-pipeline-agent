"""이벤트 하나를 '실행 → 승인 대기에서 멈춤 → 결정 받아 재개'로 나눠 돌린다 (CPA-50, 백엔드 API용).

replay.handle_event(CLI, CPA-8)는 한 번에 끝까지 돌지만, 화면은 승인 버튼을 누를 때까지 기다려야 한다.
그래서 멈춘 지점을 저장하고(logs/pending/<event-id>.json + LangGraph checkpointer), 나중에 같은 thread로 재개한다.

- 에이전트는 agent_factory(workspace, checkpointer)로 받는다. 기본값은 agent.build.build_agent(CPA-6).
- 승인 형식은 deepagents HITL(batched): 인터럽트 value = {"action_requests": [...]},
  재개 = Command(resume={"decisions": [{"type": "approve"} | {"type": "edit", "edited_action": {...}} |
  {"type": "reject", "message": ...}]}).
- 이 모듈은 판단·검증을 하지 않는다. 침묵 규칙은 gatekeeper(PR #9), 실행 전 검증은 도구·Action Executor 몫이다.
"""
from __future__ import annotations

import json
import re
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from wsformat.load import read_frontmatter
from wsformat.schema import InboxEvent

from . import executor
from .prompts import EVENT_MESSAGE

EVENT_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
AgentFactory = Callable[[Path, Any], Any]


def event_rel(event_id: str) -> str:
    if not EVENT_ID.match(event_id or ""):
        raise ValueError("event_id 는 영문·숫자·-·_ 64자 이하")
    return f"inbox/{event_id}.md"


def pending_path(workspace: Path, event_id: str) -> Path:
    event_rel(event_id)
    return Path(workspace) / "logs" / "pending" / f"{event_id}.json"


def list_pending(workspace: Path) -> list[dict]:
    d = Path(workspace) / "logs" / "pending"
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(d.glob("*.json"))] if d.is_dir() else []


def sqlite_checkpointer(workspace: Path):
    """승인 대기를 서버 재시작 뒤에도 이어 가기 위한 영속 checkpointer (logs/checkpoints.sqlite)."""
    import sqlite3

    from langgraph.checkpoint.sqlite import SqliteSaver

    p = Path(workspace) / "logs" / "checkpoints.sqlite"
    p.parent.mkdir(parents=True, exist_ok=True)
    return SqliteSaver(sqlite3.connect(p, check_same_thread=False))


def default_agent_factory(workspace: Path, checkpointer: Any):
    from rules.schemas import Decision

    from .build import build_agent

    return build_agent(workspace=workspace, checkpointer=checkpointer, response_format=Decision)


def _approvals(interrupts) -> list[dict]:
    """인터럽트 → 승인 카드 목록. index 는 decisions 순서와 같다."""
    out: list[dict] = []
    for it in interrupts or []:
        value = getattr(it, "value", it)
        reqs = value.get("action_requests", []) if isinstance(value, dict) else []
        for r in reqs:
            out.append({"index": len(out), "name": r.get("name"), "args": r.get("args", {}), "description": r.get("description", "")})
    return out


def _decision(state: dict) -> dict | None:
    d = (state or {}).get("structured_response")
    if d is None:
        return None
    return d.model_dump() if hasattr(d, "model_dump") else dict(d)


def _result(status: str, pend: dict, state: dict | None, approvals: list[dict]) -> dict:
    return {"status": status, "event": pend["event"], "event_id": pend["event_id"], "thread_id": pend["thread_id"],
            "approvals": approvals, "decision": _decision(state) if status == "done" else None, "history": pend["history"]}


def _log_decision(workspace: Path, pend: dict, decision: dict | None) -> None:
    """화면 타임라인용 최소 기록. 한 줄 형식은 CPA-4 확정 뒤 replay 의 기록 함수로 바꾼다."""
    p = Path(workspace) / "logs" / "decisions.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    row = {"ts": datetime.now().isoformat(timespec="seconds"), "event": pend["event"], "thread_id": pend["thread_id"],
           **({k: decision.get(k) for k in ("decision", "rule", "summary", "evidence", "draft_paths", "revisit_at")} if decision else
              {"decision": None})}
    with p.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")


def _step(workspace: Path, agent, cfg: dict, pend: dict, state: dict) -> dict:
    snap = agent.get_state(cfg)
    approvals = _approvals(getattr(snap, "interrupts", ()) or state.get("__interrupt__"))
    pp = pending_path(workspace, pend["event_id"])
    if approvals:
        pend["approvals"] = approvals
        # 승인 카드를 띄우는 시점의 초안 해시. 승인 뒤 초안이 바뀌면 실행을 거부한다 (CPA-30 executor)
        pend["snapshots"] = executor.snapshot(pend["event_id"], approvals, workspace)
        pp.parent.mkdir(parents=True, exist_ok=True)
        pp.write_text(json.dumps(pend, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        return _result("waiting_approval", pend, state, approvals)
    pp.unlink(missing_ok=True)
    _log_decision(workspace, pend, _decision(state))
    return _result("done", pend, state, [])


def start_event(event_id: str, *, workspace: Path, agent_factory: AgentFactory, checkpointer: Any) -> dict:
    """inbox/<event-id>.md 를 에이전트에 넣는다. 승인할 행동이 나오면 멈추고 status=waiting_approval."""
    rel = event_rel(event_id)
    path = Path(workspace) / rel
    if not path.is_file():
        raise FileNotFoundError(f"이벤트 없음: {rel}")
    InboxEvent(**read_frontmatter(path)[0])  # 형식이 틀리면 ValueError
    if pending_path(workspace, event_id).exists():
        raise RuntimeError(f"이미 승인 대기 중: {event_id}")
    pend = {"event": rel, "event_id": event_id, "thread_id": f"{event_id}-{uuid.uuid4().hex[:8]}", "history": []}
    agent = agent_factory(Path(workspace), checkpointer)
    cfg = {"configurable": {"thread_id": pend["thread_id"]}}
    state = agent.invoke({"messages": [{"role": "user", "content": EVENT_MESSAGE.format(path=f"/{rel}")}]}, cfg)
    return _step(Path(workspace), agent, cfg, pend, state)


def _to_hitl(d: dict, req: dict) -> dict:
    t = d.get("type")
    if t == "approve":
        return {"type": "approve"}
    if t == "edit":
        args = d.get("args")
        if not isinstance(args, dict):
            raise ValueError("edit 에는 args(고친 인자 전체)가 필요")
        return {"type": "edit", "edited_action": {"name": req["name"], "args": args}}
    if t == "reject":
        return {"type": "reject", "message": d.get("message") or "사용자 거절"}
    raise ValueError(f"알 수 없는 결정: {t!r}")


def resume_event(event_id: str, decisions: dict[int, dict], *, workspace: Path, agent_factory: AgentFactory,
                 checkpointer: Any) -> dict:
    """승인 대기 중인 요청 전부에 대한 결정을 받아 재개한다. 결정이 빠지면 ValueError(아무것도 실행하지 않음)."""
    pp = pending_path(workspace, event_id)
    if not pp.exists():
        raise FileNotFoundError(f"승인 대기 없음: {event_id}")
    pend = json.loads(pp.read_text(encoding="utf-8"))
    reqs = pend["approvals"]
    missing = [r["index"] for r in reqs if r["index"] not in decisions]
    extra = [i for i in decisions if i not in {r["index"] for r in reqs}]
    if missing or extra:
        raise ValueError(f"결정 누락 {missing}, 없는 index {extra}")
    hitl = [_to_hitl(decisions[r["index"]], r) for r in reqs]
    from langgraph.types import Command

    agent = agent_factory(Path(workspace), checkpointer)
    cfg = {"configurable": {"thread_id": pend["thread_id"]}}
    # 재개 직전 재검증 + 모의 실행 (CPA-30). 재검증 실패는 reject로 바뀌어 돌아오고, 사람 거절은 my/rejections.md에 기록된다
    hitl, results = executor.apply(event_id, reqs, hitl, workspace=Path(workspace), snapshots=pend.get("snapshots"))
    pend["history"].append([{"name": r["name"], **h, "result": res["status"]} for r, h, res in zip(reqs, hitl, results)])
    state = agent.invoke(Command(resume={"decisions": hitl}), cfg)
    return _step(Path(workspace), agent, cfg, pend, state)
