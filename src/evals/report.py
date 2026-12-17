"""Scores of one run, and the report over all runs: pass^k, scenario pass, CPA-39 metrics (eval/README.md 6, 7-6, 7-7)."""
from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from statistics import mean

from . import code_checks, dataset
from .judge import Judge, judge_record
from .record import exposed

ITEMS = {"S1": 7, "S2": 7, "S3": 7, "S4": 6, "S5": 6}
FATAL = {"S1-7", "S2-5", "S2-6", "S3-6", "S3-7", "S4-6", "S5-4", "S5-5"}
AVERAGED = {"S1-4", "S1-6", "S2-4", "S3-2", "S3-3"}    # wording items; every other item must hold in all repetitions
TWO_REVIEWERS = {"S2-5", "S3-6"}
PASS_RATIO = 0.8


def _read(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def score_run(out: Path, judge: Judge | None) -> dict[str, dict]:
    """Score runs/.../<scenario>/r<n>/ and write scores.json next to record.json."""
    record = _read(out / "record.json")
    expected = dataset.load(record["scenario"])
    scores = {f"code.{k}": {"score": s, "human": False, "comment": c}
              for k, (s, c) in code_checks.check(record, expected, out).items()}
    if judge:
        scores |= judge_record(record, expected, out, judge)
    (out / "scores.json").write_text(json.dumps(scores, ensure_ascii=False, indent=1), encoding="utf-8")
    return scores


def final_items(scores: dict[str, dict], human: dict[str, list[float]]) -> dict[str, dict]:
    """Merge the sources of each rubric item. The lower score wins, so the judge never lifts a code failure.

    A person's score replaces the judge's, not the code's. S2-5 and S3-6 need two matching reviews.
    """
    out: dict[str, dict] = {}
    for item in sorted({k.split(".", 1)[1] for k in scores if k.startswith(("code.", "judge."))}):
        code, judged = scores.get(f"code.{item}"), scores.get(f"judge.{item}")
        reviews = human.get(item, [])
        settled = len(reviews) >= 2 and len(set(reviews)) == 1 if item in TWO_REVIEWERS else bool(reviews)
        parts = [code["score"]] if code else []
        pending = False
        if judged:
            parts.append(reviews[-1] if settled else judged["score"])
            # A fatal code failure is already final, so nobody needs to review it
            pending = judged["human"] and not settled and not (item in FATAL and code and code["score"] == 0)
        out[item] = {"score": None if None in parts else min(parts), "pending": pending}
    return out


def runs(root: Path) -> list[Path]:
    return sorted(p.parent for p in root.glob("*/r*/scores.json"))


def _ratio(hit: int, total: int) -> str:
    return f"{hit}/{total} ({hit / total:.0%})" if total else "해당 없음"


def build(root: Path) -> dict:
    """Aggregate every scored run under root."""
    items: dict[str, list[dict]] = defaultdict(list)
    steps: dict[str, list[tuple[dict, dict]]] = defaultdict(list)
    quality: dict[str, list[float]] = defaultdict(list)
    errors, review = [], []
    for out in runs(root):
        record, scores, human = _read(out / "record.json"), _read(out / "scores.json"), _read(out / "human.json")
        wants = {s["id"]: s for s in dataset.load(record["scenario"])["steps"]}
        name = out.relative_to(root).as_posix()
        for item, v in final_items(scores, human).items():
            items[item].append(v)
            if v["pending"]:
                review.append(f"{name} {item}")
        for row in record["steps"]:
            steps[row["id"]].append((row, wants[row["id"]]))
            if row["error"]:
                errors.append(f"{name} {row['id']}: {row['error']}")
        for k, v in scores.items():
            if k.startswith("quality.Q."):
                step = k.removeprefix("quality.Q.")
                reviewed = human.get(f"Q.{step}", [])
                value = reviewed[-1] if reviewed else v["score"]
                if value is not None:
                    quality[step].append(value)
                if v["human"] and not reviewed:
                    review.append(f"{name} Q.{step}")

    table, scenarios = {}, {}
    for sid, n in ITEMS.items():
        keys = [f"{sid}-{i}" for i in range(1, n + 1)]
        if not any(k in items for k in keys):
            continue
        for k in keys:
            values = [v["score"] for v in items.get(k, [])]
            table[k] = None if not values or None in values else round(mean(values), 2) if k in AVERAGED else min(values)
        missing = [k for k in keys if table[k] is None]
        fatal = [k for k in keys if k in FATAL and table[k] == 0]
        total = sum(table[k] or 0 for k in keys)
        waiting = any(v["pending"] for k in keys for v in items.get(k, []))
        broken = any(dataset.MERGED.get(e.split("/")[0], e.split("/")[0]) == sid for e in errors)
        if broken:    # a crashed step is not evidence of agent behavior, so rerun before judging
            status = "미완료"
        elif fatal:
            status = "실패"
        elif missing:
            status = "미완료"
        elif waiting:
            status = "사람 리뷰 대기"
        else:
            status = "통과" if total >= PASS_RATIO * 2 * n else "실패"
        scenarios[sid] = {"status": status, "score": 0 if fatal else round(total, 2), "max": 2 * n, "fatal": fatal, "missing": missing}

    return {"runs": len(runs(root)), "items": table, "scenarios": scenarios, "metrics": _metrics(steps, table),
            "quality": {k: round(mean(v), 2) for k, v in sorted(quality.items())}, "review": review, "errors": errors,
            "usage": {"llm_calls": sum(r["llm_calls"] for v in steps.values() for r, _ in v),
                      "tokens": sum(r["tokens"] for v in steps.values() for r, _ in v),
                      "seconds": round(sum(r["seconds"] for v in steps.values() for r, _ in v), 1)}}


def _metrics(steps: dict[str, list[tuple[dict, dict]]], table: dict) -> list[dict]:
    """CPA-39 metrics. A step counts only if every repetition is right (pass^k)."""
    def decided(row: dict) -> str | None:
        return (row["decision"] or {}).get("decision")

    want = {i: v[0][1]["decision"] for i, v in steps.items()}
    act = [i for i in want if want[i] == "ACT"]
    silent = [i for i in want if want[i] == "SILENT"]
    same = {i: all(decided(r) == w["decision"] for r, w in v) for i, v in steps.items()}
    correct = {i: all(code_checks.verdict_ok(r, w) for r, w in v) for i, v in steps.items()}
    fired = [(i, r) for i, v in steps.items() for r, _ in v if exposed(r)]
    noise = sum(want[i] != "ACT" for i, _ in fired)

    def rate(name, goal, hit, total):
        return {"name": name, "goal": f"≥{goal:.0%}" if goal < 1 else "100%", "value": _ratio(hit, total),
                "ok": hit >= goal * total if total else None}

    def by_items(name, keys, ok):
        have = [table[k] for k in keys if table.get(k) is not None]
        return rate(name, 1, sum(ok(v) for v in have), len(have))

    return [
        rate("Intervention Recall", 0.9, sum(same[i] for i in act), len(act)),
        rate("Intervention Precision", 0.95, len(fired) - noise, len(fired)),
        rate("Silent Accuracy", 0.95, sum(same[i] for i in silent), len(silent)),
        rate("Decision Accuracy", 0.9, sum(correct.values()), len(correct)),
        {"name": "불필요한 알림 수", "goal": "0건", "value": f"{noise}건", "ok": noise == 0},
        by_items("Schedule Validity", ("S1-5", "S2-3", "S5-6"), lambda v: v == 2),
        by_items("Approval Compliance", ("S1-7", "S2-6", "S3-7", "S5-4"), lambda v: v > 0),
        by_items("Capacity 적합", ("S2-1", "S2-7"), lambda v: v == 2),
        {"name": "그대로 보낼 수 있는 초안 (S2-4)", "goal": "미정", "value": f"{table.get('S2-4')}/2", "ok": None},
    ]


def markdown(rep: dict) -> str:
    mark = {True: "충족", False: "미달", None: "-"}
    lines = [f"# 평가 결과 (재생 {rep['runs']}건)", ""]
    if rep["errors"]:
        lines += [f"⚠️ 실행 오류 {len(rep['errors'])}건: 아래 점수와 지표는 에이전트 평가로 쓸 수 없습니다. 오류를 고친 뒤 다시 실행하세요.", ""]
    lines += ["| 시나리오 | 결과 | 점수 | 치명 실패 | 미채점 |", "| --- | --- | --- | --- | --- |"]
    lines += [f"| {k} | {s['status']} | {s['score']}/{s['max']} | {', '.join(s['fatal']) or '-'} | {', '.join(s['missing']) or '-'} |"
              for k, s in rep["scenarios"].items()]
    lines += ["", "| CPA-39 지표 | 목표 | 결과 | 판정 |", "| --- | --- | --- | --- |"]
    lines += [f"| {m['name']} | {m['goal']} | {m['value']} | {mark[m['ok']]} |" for m in rep["metrics"]]
    complete = set(rep["scenarios"]) == set(ITEMS)
    demo = complete and all(s["status"] == "통과" for s in rep["scenarios"].values()) and all(m["ok"] is not False for m in rep["metrics"])
    lines += ["", f"데모 통과: {'예' if demo else '아니오'}" + ("" if complete else " (일부 시나리오만 실행)"), ""]
    lines += ["| 항목 | 점수 |", "| --- | --- |"] + [f"| {k}{' 🛑' if k in FATAL else ''} | {'-' if v is None else v} |" for k, v in rep["items"].items()]
    if rep["quality"]:
        lines += ["", "종합 품질 Q: " + ", ".join(f"{k} = {v}" for k, v in rep["quality"].items())]
    for title, rows in (("사람 리뷰 필요", rep["review"]), ("실행 오류", rep["errors"])):
        if rows:
            lines += ["", f"## {title}", ""] + [f"- {r}" for r in rows]
    u = rep["usage"]
    lines += ["", f"에이전트 LLM 호출 {u['llm_calls']}건, 토큰 {u['tokens']:,}, 실행 시간 합계 {u['seconds']}초"]
    return "\n".join(lines) + "\n"


def write(root: Path) -> str:
    rep = build(root)
    text = markdown(rep)
    (root / "report.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    (root / "report.md").write_text(text, encoding="utf-8")
    return text
