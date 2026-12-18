---
task: CPA-76
owner: 임도유 (호성 담당 이어받음)
status: approved
---

# CPA-76 P0-2 준비 시간이 모자란 오늘 마감 공고를 침묵하는 규칙

## Goal
- 완료 기준: S1 P2(s1-2)가 3회 모두 SILENT, 불필요한 알림 0건, `pytest` 통과
- 따르는 기준: CPA-40 판정 순서(정답이 하나인 판정은 코드), CPA-75 팀 결정 2번
- Baseline: S1 P2 = 3/3 `ACT FIT` + 캘린더 카드 + "주 6.7건 페이스라 서두르세요" (eval/results/2026-12-18-e2e-1차.md)
- 사실: s1-2는 "접수 마감 2026-12-16 18:00, 예상 준비 시간 8시간". 그날 캘린더(10–14, 16–20 개인 일정)로 마감 전 가용 2시간. 전형 3주라 TIMELINE은 통과한다.
- 채점: `eval/scenarios/S1/expected.json` 1-2는 `SILENT`, rules `["TIMELINE","CAPACITY"]` 중 하나면 정답 (`src/evals/code_checks.py:46`)

## Idea
gate 안에서 공고 원문의 "예상 준비 시간 N시간"과 "접수 마감 날짜·시각"을 읽고, 이미 있는 `schedule.prep_plan(...)`의 `shortage`(마감 전 빈 시간으로 못 잡는 시간)로 막는다. 재촉 어조는 writer 금지 표현에 넣는다.

## Option A — TIMELINE 확장 (결정적 검사 1개 추가)
- 접근: `rules/checks.py`에 `check_prep(event_path, today)` 추가. 원문에 준비 시간·마감이 있을 때만 실행, `prep_plan` shortage > 0이면 `blocked, rule=TIMELINE, reason="필요 8시간 > 마감 전 가용 2시간"`. gate 순서: 전형 기간 다음, 여력 앞. writer 프롬프트에 재촉 표현 금지(`/prompt-change`).
- 예상 효과: S1 P2 0/3 → 3/3 (코드 판정이라 흔들림 없음). 사유에 필요·가용 시간이 남아 S1 검증 2번(비교가 로그에 있음)도 충족.
- 실질 이점: 판단 정확성 25 · 실제 유용성 30(불필요한 알림 제거)
- 비용·리스크: 반나절. 공통 형식(Rule)·정답지 변경 없음. 원문에 준비 시간이 없으면 검사하지 않음(skipped).

## Option B — 새 규칙 PREP_INFEASIBLE
- 접근: A와 같은 검사지만 `Rule`에 `PREP_INFEASIBLE` 추가. `rules/schemas.py`·`docs/decision-format.md`·역할 분담 문서·화면 `RULE_LABEL/RULE_HELP`·`eval/scenarios/S1/expected.json`(rules에 추가)·`eval/README.md` 함께 수정.
- 예상 효과: A와 같음. 화면·로그에서 사유가 더 분명함.
- 실질 이점: 통제·추적 10(사유 구분)
- 비용·리스크: 1일. 공통 형식 변경이라 팀 합의 필요, 민기님·Addie님 코드와 겹침.

## Option C — 모델 판단 (strategist가 find_prep_slots 결과로 판단)
- 접근: 코드 규칙 없이 strategist 프롬프트에 "shortage > 0이면 침묵 권고"를 넣음.
- 예상 효과: 불확실 (모델 흔들림, 1차 평가에서 이미 3/3 놓침)
- 비용·리스크: 반나절 + 회귀. "정답이 하나인 판정은 코드" 원칙에 어긋남.

## Recommendation
A. 정답지가 이미 TIMELINE을 받고, 공통 형식을 안 바꿔서 오늘 끝낼 수 있음. 사유 구분이 꼭 필요하면 제출 뒤 B로.

## Verify
- [x] 세 옵션이 다른 접근 (기존 규칙 확장 / 새 규칙 / 모델 판단)
- [x] 날짜·시간 비교는 코드(A·B)
- [x] 근거 경로: 공고 원문, 캘린더 주 파일, my/goal.md
- [x] 외부 행동 변화 없음
- [x] A는 공통 형식 유지. B는 Rule·정답지 변경(영향 범위 위에 적음)
- [x] 측정: 단위 테스트 + E01–E14 회귀 + `python -m evals run S1` 3회
- [x] 마감 12/18 (이슈), 최종 12/21
- [x] 더 단순한 대안(C) 검토함
리뷰: 임도유. 기존 prep_plan은 내일부터만 세서 오늘 마감 공고의 오늘 빈 시간을 못 봄 → 오늘 10~18시를 따로 세는 hours_before_deadline 추가.

## Decision
Option A (TIMELINE 확장). 2026-12-18, 임도유 선택 (CPA-75 팀 결정 2번 권장안 대신 A: 정답지가 TIMELINE을 받고 공통 형식을 바꾸지 않음). 호성 담당을 임도유가 이어받음.

## Result
- S1 P2: 1차 평가 3/3 `ACT FIT`(불필요한 알림 3건) → S1 평가 3회 코드 채점 12/14, S1-2 2점, 불필요한 알림 0건, Silent Accuracy 2/2. 미채점 S1-4는 LLM 판정 항목(이 환경에 Ragas용 `openai` 패키지가 없어 `--no-judge`로 돌림)
- 사유: "준비 시간 부족: 필요 8시간 > 마감(2026-12-16 18:00) 전 가용 2시간" (rule=TIMELINE)
- E01–E14 회귀(실제 모델) 14/14 (prompt_version eee1fb6e). pytest 541 통과
