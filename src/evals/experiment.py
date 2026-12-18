"""LangSmith: dataset sync, experiment run, human review queue (eval/README.md 7-8).

One example is one scenario, because events inside a scenario depend on earlier ones. Scores attach to the
experiment's root run through evaluator results, not through the trace_id in decisions.jsonl: inside evaluate()
that id belongs to a child run.
"""
from __future__ import annotations

import json
import uuid
from collections import defaultdict
from pathlib import Path
from typing import Any

from . import dataset, report
from .judge import Judge
from .record import run_scenario, shown

DATASET = "career-pipeline-e2e"
QUEUE = "eval-human-review"
_NAMESPACE = uuid.UUID("6f0f3c1e-5d0b-4b7e-9a51-0c4848484848")


def example_id(sid: str) -> uuid.UUID:
    return uuid.uuid5(_NAMESPACE, sid)


def example(sid: str) -> dict:
    want = dataset.load(sid)
    events = [{"id": s["id"], "today": s["today"], "event": dataset.event_text(sid, s["event"])} for s in want["steps"]]
    return {"inputs": {"scenario": sid, "state": want["state"], "events": events}, "outputs": {"steps": want["steps"]}}


def sync(client) -> Any:
    """Create or update the examples in place; git stays the source of truth."""
    ds = (client.read_dataset(dataset_name=DATASET) if client.has_dataset(dataset_name=DATASET)
          else client.create_dataset(DATASET, description="CPA-48 e2e S1-S5 (eval/scenarios)"))
    known = {e.id for e in client.list_examples(dataset_id=ds.id)}
    data = {example_id(s): example(s) for s in dataset.scenario_ids()}
    new = [{"id": i, "inputs": e["inputs"], "reference_outputs": e["outputs"]} for i, e in data.items() if i not in known]
    old = [{"id": i, **e} for i, e in data.items() if i in known]
    if new:
        client.create_examples(dataset_id=ds.id, examples=new)
    if old:
        client.update_examples(dataset_id=ds.id, updates=old)
    return ds


def run(client, data, root: Path, judge: Judge | None, *, repeats: int, metadata: dict, upload: bool = True,
        **scenario_kw: Any) -> str:
    """Replay and score each example `repeats` times. Returns the experiment name."""
    counts: dict[str, int] = defaultdict(int)

    def target(inputs: dict) -> dict:
        sid = inputs["scenario"]
        counts[sid] += 1
        out = root / sid / f"r{counts[sid]}"
        record = run_scenario(sid, out, **scenario_kw)
        # Reviewer material: decision, what the user saw, and the call order
        steps = [{**{k: r[k] for k in ("id", "decision", "approvals", "executed", "error", "skipped", "trace")},
                  "shown": shown(r) or "없음"} for r in record["steps"]]
        return {"steps": steps, "out": str(out)}

    def grade(run, example) -> dict:
        out = Path(run.outputs["out"])
        (out / "run.json").write_text(json.dumps({"run_id": str(run.id)}), encoding="utf-8")
        scores = report.score_run(out, judge)
        return {"results": [{"key": k, "score": v["score"], "comment": ("[사람 리뷰] " if v["human"] else "") + v["comment"]}
                            for k, v in scores.items()]}

    # Sequential: session.py holds a process-wide lock anyway, and the r<n> counter relies on it
    results = client.evaluate(target, data=data, evaluators=[grade], num_repetitions=repeats, max_concurrency=0,
                              experiment_prefix="e2e", metadata=metadata, upload_runs=upload)
    return results.experiment_name


def _run_ids(root: Path) -> dict[str, Path]:
    return {json.loads(p.read_text(encoding="utf-8"))["run_id"]: p.parent for p in root.glob("*/r*/run.json")}


def queue_reviews(client, root: Path) -> int:
    """Add runs that still need a person to the annotation queue."""
    waiting = {r.split(" ")[0] for r in report.build(root)["review"]}
    ids = [i for i, out in _run_ids(root).items() if out.relative_to(root).as_posix() in waiting]
    if ids:
        from .prompts import HUMAN_REVIEW

        queue = next(iter(client.list_annotation_queues(name=QUEUE)), None) or client.create_annotation_queue(
            name=QUEUE, description="CPA-48 사람 리뷰", rubric_instructions=HUMAN_REVIEW)
        client.add_runs_to_annotation_queue(queue.id, run_ids=ids)
    return len(ids)


def pull_reviews(client, root: Path) -> int:
    """Save human.* feedback as human.json ({"S2-4": [2], "Q.2-2": [4]}), oldest first."""
    outs, found = _run_ids(root), defaultdict(lambda: defaultdict(list))
    if not outs:
        return 0
    feedback = [f for f in client.list_feedback(run_ids=list(outs)) if f.key.startswith("human.") and f.score is not None]
    for f in sorted(feedback, key=lambda f: f.created_at):
        found[str(f.run_id)][f.key.removeprefix("human.")].append(float(f.score))
    for run_id, scores in found.items():
        (outs[run_id] / "human.json").write_text(json.dumps(scores, ensure_ascii=False), encoding="utf-8")
    return len(feedback)
