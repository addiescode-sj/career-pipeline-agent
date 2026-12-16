"""백엔드 API (CPA-50, FastAPI). 명세: docs/api-spec.md

    pip install -e ".[api]"
    uvicorn api.app:app --app-dir src --reload

DB 없이 workspace 파일(docs/workspace-spec.md)을 wsformat.load로 읽고, 승인 대기만 SQLite checkpointer에 둔다.
외부 행동은 POST /api/approvals/{event_id}를 거쳐야만 재개된다(승인을 건너뛰는 엔드포인트 없음).
한 사람이 자기 PC에서 쓰는 로컬 앱이 전제라 인증은 없다.
"""
from __future__ import annotations

import os
import threading
from datetime import date
from pathlib import Path
from typing import Literal

import yaml
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, ValidationError

from agent.session import (EVENT_ID, AgentFactory, default_agent_factory, list_pending, resume_event,
                           sqlite_checkpointer, start_event)
from wsformat.load import FormatError, load_companies, load_goal, load_week, read_frontmatter
from wsformat.schema import Goal, InboxEvent

DEFAULT_WORKSPACE = Path(__file__).resolve().parents[2] / "workspace"
DEFAULT_ORIGINS = "http://localhost:3000,http://localhost:5173,http://localhost:8501,http://127.0.0.1:3000,http://127.0.0.1:5173,http://127.0.0.1:8501"


class EventIn(BaseModel):
    """새 이벤트. inbox/<event_id>.md 로 저장된다 (frontmatter = InboxEvent, 본문 = 원문)."""

    event_id: str = Field(pattern=EVENT_ID.pattern)
    meta: InboxEvent
    body: str = Field(min_length=1, max_length=200_000)


class DecisionIn(BaseModel):
    type: Literal["approve", "edit", "reject"]
    args: dict | None = None          # edit: 고친 인자 전체
    message: str | None = None        # reject: 사유


class ApprovalIn(BaseModel):
    decisions: dict[int, DecisionIn]  # 승인 카드 index → 결정


def create_app(workspace: Path | str | None = None, agent_factory: AgentFactory | None = None) -> FastAPI:
    ws = Path(workspace or os.environ.get("CPA_WORKSPACE") or DEFAULT_WORKSPACE).resolve()
    factory = agent_factory or default_agent_factory
    app = FastAPI(title="취준 파이프라인 비서 API", version="0.1.0")
    origins = [o.strip() for o in os.environ.get("CORS_ORIGINS", DEFAULT_ORIGINS).split(",") if o.strip()]
    app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["GET", "POST", "PUT"], allow_headers=["Content-Type"])
    lock = threading.Lock()   # 실행·재개는 같은 workspace 를 고치므로 한 번에 하나씩
    state: dict = {}

    def checkpointer():
        if "cp" not in state:
            state["cp"] = sqlite_checkpointer(ws)
        return state["cp"]

    def bad_format(e: Exception):
        return HTTPException(422, f"형식 오류: {str(e).splitlines()[0]}")

    def parse_today(t: str | None) -> date:
        try:
            return date.fromisoformat(t) if t else date.today()
        except ValueError:
            raise HTTPException(422, f"today 형식은 YYYY-MM-DD: {t}")

    # ---------- 상태 ----------
    @app.get("/api/health")
    def health():
        return {"ok": True, "workspace": str(ws), "model": os.environ.get("AGENT_MODEL") or "default",
                "langsmith": os.environ.get("LANGSMITH_TRACING", "").lower() == "true" and bool(os.environ.get("LANGSMITH_API_KEY"))}

    # ---------- 프로필 (my/goal.md) ----------
    @app.get("/api/profile")
    def profile():
        try:
            return {"goal": load_goal(ws).model_dump(mode="json")}
        except (FormatError, ValidationError, OSError) as e:
            raise bad_format(e)

    @app.put("/api/profile/goal")
    def update_goal(patch: dict):
        p = ws / "my" / "goal.md"
        try:
            meta, body = read_frontmatter(p)
            new = Goal(**{**meta, **patch})   # 모르는 키·잘못된 값은 ValidationError
        except (FormatError, ValidationError, OSError, TypeError) as e:
            raise bad_format(e)
        p.write_text("---\n" + yaml.safe_dump(new.model_dump(mode="json"), allow_unicode=True, sort_keys=False) + "---\n\n" + body,
                     encoding="utf-8")
        return {"goal": new.model_dump(mode="json")}

    # ---------- 이벤트 (inbox/) ----------
    @app.post("/api/events", status_code=201)
    def add_event(ev: EventIn):
        p = ws / "inbox" / f"{ev.event_id}.md"
        if p.exists():
            raise HTTPException(409, f"이미 있는 이벤트: inbox/{ev.event_id}.md")
        p.parent.mkdir(parents=True, exist_ok=True)
        meta = ev.meta.model_dump(mode="json")
        p.write_text("---\n" + yaml.safe_dump(meta, allow_unicode=True, sort_keys=False) + "---\n" + ev.body, encoding="utf-8")
        return {"event_id": ev.event_id, "path": f"inbox/{ev.event_id}.md"}

    @app.get("/api/events")
    def list_events():
        out = []
        for p in sorted((ws / "inbox").glob("*.md")):
            try:
                meta, _ = read_frontmatter(p)
                out.append({"event_id": p.stem, "path": f"inbox/{p.name}", **InboxEvent(**meta).model_dump(mode="json")})
            except (FormatError, ValidationError) as e:
                out.append({"event_id": p.stem, "path": f"inbox/{p.name}", "error": str(e).splitlines()[0]})
        return out

    @app.post("/api/events/{event_id}/run")
    def run_event(event_id: str):
        try:
            with lock:
                return start_event(event_id, workspace=ws, agent_factory=factory, checkpointer=checkpointer())
        except FileNotFoundError as e:
            raise HTTPException(404, str(e))
        except NotImplementedError as e:   # RuntimeError 의 하위 클래스라 먼저 잡는다
            raise HTTPException(503, f"에이전트가 아직 구현되지 않음: {e}")
        except RuntimeError as e:
            raise HTTPException(409, str(e))
        except (ValueError, FormatError) as e:
            raise bad_format(e)

    # ---------- 승인 ----------
    @app.get("/api/approvals")
    def approvals():
        return list_pending(ws)

    @app.post("/api/approvals/{event_id}")
    def decide(event_id: str, body: ApprovalIn):
        try:
            with lock:
                return resume_event(event_id, {i: d.model_dump() for i, d in body.decisions.items()},
                                    workspace=ws, agent_factory=factory, checkpointer=checkpointer())
        except FileNotFoundError as e:
            raise HTTPException(404, str(e))
        except NotImplementedError as e:
            raise HTTPException(503, f"에이전트가 아직 구현되지 않음: {e}")
        except ValueError as e:
            raise HTTPException(422, str(e))

    # ---------- 기록·상태 보기 ----------
    def jsonl(rel: str) -> list[dict]:
        import json

        p = ws / rel
        rows = []
        for line in (p.read_text(encoding="utf-8").splitlines() if p.exists() else []):
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(r, dict):
                rows.append(r)
        return rows

    @app.get("/api/decisions")
    def decisions(decision: Literal["ACT", "DEFER", "SILENT"] | None = None):
        return [r for r in jsonl("logs/decisions.jsonl") if decision is None or r.get("decision") == decision]

    @app.get("/api/drafts/{event_id}")
    def drafts(event_id: str):
        if not EVENT_ID.match(event_id):
            raise HTTPException(422, "잘못된 event_id")
        d = ws / "drafts" / event_id
        files = sorted(f for f in d.rglob("*") if f.is_file()) if d.is_dir() else []
        return [{"path": f.relative_to(ws).as_posix(), "content": f.read_text(encoding="utf-8")} for f in files]

    @app.get("/api/calendar")
    def calendar(today: str | None = None):
        t = parse_today(today)
        monday = date.fromordinal(t.toordinal() - t.weekday())
        try:
            week = load_week(ws, monday)
            cap = load_goal(ws).weekly_capacity
        except (FormatError, ValidationError, OSError) as e:
            raise bad_format(e)
        y, w, _ = monday.isocalendar()
        return {"week_start": monday.isoformat(), "path": f"calendar/{y}-W{w:02d}.md",
                "items": [i.model_dump(mode="json") for i in week.items] if week else [],
                "load": week.load() if week else 0, "weekly_capacity": cap}

    @app.get("/api/companies")
    def companies():
        try:
            cs = load_companies(ws)
        except (FormatError, ValidationError, OSError) as e:
            raise bad_format(e)
        return [{"slug": c.slug, **c.company.model_dump(mode="json"),
                 "jobs": {k: v.model_dump(mode="json") for k, v in c.jobs.items()},
                 "applications": {k: v.model_dump(mode="json") for k, v in c.applications.items()}} for c in cs.values()]

    @app.get("/api/applications")
    def applications():
        try:
            cs = load_companies(ws)
        except (FormatError, ValidationError, OSError) as e:
            raise bad_format(e)
        return [{"company": c.slug, "company_name": c.company.name, "job_id": jid,
                 "title": c.jobs[jid].title if jid in c.jobs else "", **a.model_dump(mode="json")}
                for c in cs.values() for jid, a in c.applications.items()]

    return app


app = create_app()
