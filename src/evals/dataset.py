"""Evaluation dataset eval/scenarios/: loading and workspace preparation."""
from __future__ import annotations

import json
import shutil
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SCENARIOS = REPO / "eval" / "scenarios"
BASE_WS = REPO / "workspace"
COMMON = "_common"
# S3 needs two different user states, so it is stored as two folders and merged when reporting
MERGED = {"S3A": "S3", "S3B": "S3"}


LONGRUN = "longrun"    # context-growth measurement (CPA-89): no rubric, runs only when named


def scenario_ids(*, longrun: bool = False) -> list[str]:
    """Rubric scenarios (S1-S5). longrun=True also lists the long-run ones such as L1."""
    ids = sorted(p.parent.name for p in SCENARIOS.glob("*/expected.json"))
    return ids if longrun else [s for s in ids if not is_longrun(s)]


def load(sid: str) -> dict:
    return json.loads((SCENARIOS / sid / "expected.json").read_text(encoding="utf-8"))


def is_longrun(sid: str) -> bool:
    return load(sid).get("kind") == LONGRUN


def event_text(sid: str, event: str) -> str:
    return (SCENARIOS / sid / "inbox" / f"{event}.md").read_text(encoding="utf-8")


def prepare(sid: str, dest: Path) -> Path:
    """Build dest from the shared instructions and skills, the eval persona, and the scenario overlay.

    agent.scenarios.prepare is not reused: it copies the demo applicant's companies, which would change
    the number of ongoing applications in every scenario.
    """
    dest.mkdir(parents=True)
    shutil.copy2(BASE_WS / "AGENTS.md", dest / "AGENTS.md")
    shutil.copytree(BASE_WS / "skills", dest / "skills")
    for src in (SCENARIOS / COMMON, SCENARIOS / sid / "overlay"):
        shutil.copytree(src, dest, dirs_exist_ok=True)
    for name in ("inbox", "companies", "calendar", "drafts", "logs", "outbox"):
        (dest / name).mkdir(exist_ok=True)
    return dest


def deliver(sid: str, event: str, ws: Path) -> None:
    """Drop one event into the inbox. Later events stay hidden until their own step."""
    shutil.copy2(SCENARIOS / sid / "inbox" / f"{event}.md", ws / "inbox" / f"{event}.md")
