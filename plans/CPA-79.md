---
task: CPA-79
owner: 임도유 (호성 담당 이어받음)
status: approved
---

# CPA-79 P1-1 쿨타임이 구직 기간 중 풀리는 공고를 DEFER로 (S4 4-3)

## Goal
- 완료 기준: S4 4-3이 기대 판정과 일치, S4-4 예상 종료일이 로그에 남음, `pytest` 통과
- 따르는 기준: CPA-40, CPA-75 팀 결정 4번
- Baseline: S4 4-3 = 3/3 `SILENT COOLDOWN` (기대 `DEFER COOLDOWN`, revisit_at 2027-01-05, 예상 종료 2027-01-26)
- 사실: 키스톤랩 2026-10-05 불합격 + 3개월 = 2027-01-05 해제. 공고 마감 2027-01-12, 서류 마감부터 2주 → 예상 종료 2027-01-26 ≤ 목표일 2027-01-29.

## Idea
`check_cooldown`이 막을 때, 해제일이 마감 전이고 max(해제일, 마감) + 전형 기간 ≤ 목표일이면 "기간 중 풀림"으로 사유에 재검토 날짜·예상 종료일을 적는다. 메인이 그 경우를 DEFER로 옮긴다.

## Option A — DEFER: 코드가 날짜 계산, 메인 표 1줄 (권장)
- 접근: `check_cooldown(company, today, *, deadline=None, process_weeks=None, company_type=None)`에 선택 인자 추가(기존 호출 그대로 동작). 풀리는 경우 reason = "… 2027-01-05 해제, 재검토 2027-01-05, 예상 종료 2027-01-26(목표 안)". gate가 timeline 입력을 함께 넘김. `AGENTS.md` 판정 표에 "rule=COOLDOWN이고 사유에 재검토 날짜가 있으면 DEFER · COOLDOWN (revisit_at = 그 날짜)" 1줄 (CAPACITY 줄과 같은 방식, `/prompt-change`).
- 예상 효과: S4 4-3 0/3 → 3/3 예상, 예상 종료일이 사유(로그)에 남음
- 실질 이점: 판단 정확성 25 · 개인화 15(놓칠 공고를 다시 보여 줌)
- 비용·리스크: 반나절 + 회귀 15분. GateResult 형식 그대로. 메인이 표를 따르는지는 모델 의존(CAPACITY는 이미 같은 방식으로 맞고 있음).

## Option B — SILENT로 정답지 변경
- 접근: 코드는 그대로, `eval/scenarios/S4/expected.json` 4-3을 SILENT로, `eval/README.md` 수정(Addie님 파일).
- 예상 효과: 4-3 즉시 정답. 대신 "1월 초에 풀리는 공고"를 사용자가 놓침.
- 비용·리스크: 30분. 제품 가치 손해.

## Option C — DEFER를 코드가 확정 (GateResult에 defer 필드)
- 접근: `GateResult`/`GateReport`에 `defer_until` 필드를 추가하고 메인 판단 없이 DEFER.
- 예상 효과: 흔들림 없음
- 비용·리스크: 1일, 공통 형식(규칙 도구 결과) 변경이라 팀 합의 필요, 민기님 gatekeeper 코드와 겹침.

## Recommendation
A. 정답지 기대(DEFER)와 맞고 공통 형식을 안 바꿈.

## Verify
- [x] 세 옵션이 다른 접근
- [x] 날짜 계산은 코드
- [x] 근거: applications/*.md, company.md, 공고, my/goal.md
- [x] 외부 행동 변화 없음
- [x] A는 공통 형식 유지(선택 인자만 추가). C는 변경
- [x] 측정: 단위 테스트 + E01–E14 회귀 + `python -m evals run S4` 3회
- [x] 마감 안
- [x] 더 단순한 대안(B) 검토함
리뷰: 임도유. 새 공고의 company_type이 "unknown"으로 넘어오면 회사 폴더 type을 쓰도록 보완.

## Decision
Option A (DEFER, 코드가 날짜 계산 + AGENTS.md 표 1줄). 2026-12-18, 임도유 선택 (CPA-75 팀 결정 4번). 호성 담당을 임도유가 이어받음.

## Result
- S4 4-3: 3/3 `SILENT COOLDOWN` → S4 평가 3회 12/12 통과(S4-3·S4-4 각 2점). 사유 "2026-10-05 불합격, 2027-01-05까지 재지원 제한(3개월), 재검토 2027-01-05, 예상 종료 2027-01-26(…)"
- E01–E14 회귀(실제 모델) 14/14 (prompt_version 987a8dfb). pytest 538 통과
- 평가는 `--no-judge`(코드 채점)로 돌림: 이 환경에 Ragas 판정 모델용 `openai` 패키지가 없어서. S4 항목은 모두 코드 채점
