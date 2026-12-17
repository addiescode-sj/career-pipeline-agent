---
task: CPA-1
owner: 나호성
status: approved
---

# CPA-1 판단 결과 형식(Decision) 확정 (+ CPA-4 판단 로그 한 줄)

## Goal
- 완료 기준 (Linear): 필드와 rule 값 목록 합의, `schemas.py`와 역할 분담 문서 반영. CPA-4: 필드 합의, 예시 한 줄 반영
- 따르는 기준: CPA-40 기준표, CPA-42 오류 유형, CPA-43 침묵 기록 보기
- Baseline: 12/16 E07 실제 실행(Sonnet 5.5)에서 정답 `rule: FIT`, 에이전트 `rule: null`. 사용자에게 보일 짧은 사유 칸 없음(summary가 한 문단)

## Idea
`Decision`에 사용자용 `reason`을 더하고, ACT면 rule을 코드로 강제한다. 판단 로그 한 줄은 `Decision` + ts·event·thread_id·trace_id·by로 정하고, 승인 결과는 별도 줄(`kind: approval`)로 남긴다.

## Option A — 문서만 (지시문으로 rule 채우게)
- 접근: AGENTS.md·문서에만 규칙을 쓰고 스키마는 그대로
- 예상 효과: rule null 비율 감소(측정 전). 사유 칸은 여전히 없음
- 비용·리스크: 작음. 모델이 어기면 채점 실패

## Option B — 스키마 강제 + reason 칸 + 로그 모델 (채택)
- 접근: `Decision` model_validator(ACT → FIT·STRATEGY_SHIFT·SCHEDULE_CONFLICT), `reason`(120자), `DecisionLog`·`ApprovalLog` 모델, 문서 `docs/decision-format.md`
- 예상 효과: ACT rule null 0건(구조화 출력 검증에서 재시도). 침묵 기록에 그대로 쓸 문장 확보
- 실질 이점: 판단 정확성 25 · 통제·추적 10
- 비용·리스크: 구조화 출력 검증 실패 시 재시도 1회 비용. reason 120자 초과 시도 같은 재시도

## Option C — 로그를 별도 저장소(SQLite)로
- 접근: decisions.jsonl 대신 DB 테이블
- 비용·리스크: 마감 안에 화면·평가 모두 바꿔야 함. 과함

## Recommendation
B. 형식이 코드로 강제돼야 채점·화면·평가가 같은 값을 본다.

## Verify
- [x] 세 옵션이 실제로 다른 접근이다
- [x] 정답이 하나인 판정은 코드가 한다 (rule 강제는 검증 코드)
- [x] 모든 판단에 근거 파일 경로가 남는다 (evidence 유지)
- [x] 외부 행동은 승인 없이 실행되지 않는다 (변경 없음)
- [x] 공통 형식을 바꾼다: 영향 = 구조화 출력(build.py response_format), 백엔드 로그(#12), 정답지(#13), 화면(CPA-24). reason 기본값 "". rule이 항상 필수가 되므로 rule=None으로 Decision을 만드는 코드는 깨짐 → 12/16 main·열린 PR(#12·#16~#23) 검색 결과 0건
- [x] 측정: tests/test_schemas.py, E01–E14 정답지 형식 검사
- [x] 마감 안에 끝난다
- [x] 더 단순한 대안(A)을 검토했다
리뷰: 도유님 12/16 요청(ACT rule·reason 칸·trace_id)

## Decision
B, 2026-12-16, 나호성(팀원 요청 반영). SCHEDULE_CONFLICT를 사유 코드에 추가(CPA-40 11행, PR #16 "사유 코드 추가는 회의 결정" 대응).
추가 결정(12/16, 도유님 수정본 대응): rule은 ACT가 아니어도 항상 필수. INSUFFICIENT_EVIDENCE(E09)·USER_REJECTED(E14)·NO_CHANGE(E12) 추가. E08 최종 = ACT·FIT. E11 `propose_goal_change`는 메인 도구로 추가(도유님, #20 후속).

## Result
- `src/rules/schemas.py`: Rule에 SCHEDULE_CONFLICT·INSUFFICIENT_EVIDENCE·USER_REJECTED·NO_CHANGE, rule 항상 필수, Decision.reason, ACT rule 검증, DecisionLog·ApprovalLog
- `docs/decision-format.md`, `workspace/AGENTS.md` "최종 판단" 절
- tests/test_schemas.py 4개, 전체 통과
