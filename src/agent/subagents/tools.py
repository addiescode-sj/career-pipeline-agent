"""서브에이전트 전용 도구. 메인의 외부 행동 도구(send_reply 등)는 CPA-46 범위라 여기 두지 않는다."""
from __future__ import annotations

from langchain_core.tools import tool

from rules import checks
from rules.schemas import GateResult

from .reports import GateReport


def gate(event_path: str, company_slug: str, job_id: str, today: str) -> GateReport:
    """침묵 규칙 4개를 정해진 순서로 실행하고 처음 막힌 규칙에서 멈춘다. LLM 없이 결정적으로 돈다.

    순서: 중복·닫힘 → 쿨타임 → 전형 기간 → 이번 주 여력 (설계 문서·CPA-40 순서).
    입력이 비어 실행할 수 없는 규칙은 skipped에 남긴다.
    규칙 본체가 아직 없으면(NotImplementedError) NEED_INFO로 돌려 메인이 DEFER하게 한다.
    """
    steps = [
        ("check_duplicate", (event_path,), bool(event_path), "이벤트 경로 없음"),
        ("check_cooldown", (company_slug, today), bool(company_slug), "회사 폴더를 찾지 못함"),
        ("check_timeline", (f"{company_slug}/{job_id}", today), bool(company_slug and job_id),
         "기존 공고 job_id 없음 (새 공고)"),  # 규칙 도구의 공고 id 형식은 <slug>/<job-id> (CPA-12)
        ("check_capacity", (today,), True, ""),
    ]
    results: list[GateResult] = []
    skipped: list[str] = []
    for name, args, ready, why in steps:
        if not ready:
            skipped.append(f"{name}: {why}")
            continue
        try:
            result = getattr(checks, name)(*args)
        except NotImplementedError:
            return GateReport(status="NEED_INFO", reason=f"규칙 미구현: {name}", blocked=False,
                              checks=results, skipped=skipped)
        results.append(result)
        if result.blocked:
            ev = [{"path": result.evidence, "excerpt": result.reason}] if result.evidence else []
            return GateReport(status="OK", blocked=True, rule=result.rule, checks=results,
                              skipped=skipped, evidence=ev)
    return GateReport(status="OK", blocked=False, checks=results, skipped=skipped)


@tool(response_format="content_and_artifact")
def run_gate(event_path: str, company_slug: str, job_id: str, today: str):
    """새 이벤트가 침묵 규칙(중복·쿨타임·전형 기간·주간 여력)에 막히는지 한 번에 검사한다.

    event_path: /inbox/ 이벤트 경로. company_slug: /companies/ 폴더 이름(모르면 "").
    job_id: 기존 공고 id(새 공고면 ""). today: YYYY-MM-DD.
    """
    report = gate(event_path, company_slug, job_id, today)
    return report.model_dump_json(), report
