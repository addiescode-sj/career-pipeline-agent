---
task: CPA-77
owner: 임도유
status: approved
---

# CPA-77 거절된 제안의 판정이 ACT에서 SILENT로 덮어써지는 문제 (P0-3)

## Goal
- 완료 기준 (Linear): S3 3-1 최종 판정이 3회 모두 ACT STRATEGY_SHIFT (안 A) 또는 평가가 재개 전 판정을 채점 (안 B). `docs/decision-format.md`와 코드가 일치.
- 따르는 기준: CPA-75 팀 결정 1번(권장: ACT 유지 + 거절은 별도 기록), CPA-4 판단 로그 형식, E08 정답(거절해도 ACT · FIT)
- Baseline: S3 3-1 최종 판정 ACT 1/3, SILENT · USER_REJECTED 2/3 (`eval/results/2026-12-18-e2e-1차.md`)

## Idea
원인은 지시문이다. `workspace/AGENTS.md` 6단계 "외부 행동이 거절됐으면 실행하지 않은 것으로 적는다"와 표의 "USER_REJECTED → SILENT"가 겹쳐, 모델이 같은 실행에서 방금 거절된 제안을 "이미 거절된 제안"으로 읽고 판정을 바꾼다.
거절 사실은 이미 따로 남는다: 판단 로그의 승인 줄(`kind: approval`, `choice: reject`)과 `my/rejections.md`. 그래서 팀 결정 1번 권장안(ACT 유지)은 공통 형식을 바꾸지 않고 지시문만 고치면 된다.

## Option A — 지시문만 고침 (최소안)
- 접근: AGENTS.md 6단계를 "이번 실행에서 제안한 행동이 거절돼도 판정은 제안할 때의 ACT와 원래 rule로 둔다. 거절은 시스템이 승인 줄과 rejections.md에 남긴다. USER_REJECTED는 이전 실행에서 거절된 제안(rejections.md)에만 쓴다"로 바꾼다. 표의 USER_REJECTED 두 줄에 "이전 실행에서"를 붙인다.
- 예상 효과: S3 3-1 ACT 1/3 → 3/3. E08(이미 ACT · FIT 기대)과 E14(이전 거절 → SILENT · USER_REJECTED)는 그대로.
- 실질 이점: 판단 정확성 25 (S3-1·S3-2·S3-3·S3-6과 종합 품질이 같이 오름), 통제·추적 10 (거절은 승인 줄에 그대로 보임)
- 비용·리스크: 30분 + 회귀 1회(약 15분). 모델이라 가끔 다시 바꿀 수 있음.

## Option B — 코드가 판정을 바로잡음 (균형안)
- 접근: A에 더해, `agent/session.py`의 재개 처리에서 "이번 실행에 거절된 승인 카드가 있는데 최종 판정이 SILENT · USER_REJECTED"면 행동 종류로 rule을 정해(propose_goal_change → STRATEGY_SHIFT, 일정 조율 회신 → SCHEDULE_CONFLICT, 그 밖 → FIT) ACT로 고쳐 기록한다.
- 예상 효과: S3 3-1 3/3을 코드로 보장.
- 실질 이점: A와 같고 흔들림이 없음.
- 비용·리스크: 반나절. 호성님 담당 `session.py`를 고쳐 동의가 필요. 행동 → rule 매핑이 틀리면 다른 시나리오에서 오판.

## Option C — 평가가 재개 전 판정을 채점 (Linear 안 B)
- 접근: 에이전트는 그대로 두고 `src/evals/record.py`가 승인 카드가 뜬 시점의 판정을 채점한다.
- 예상 효과: 채점 점수만 오름. 사용자에게 보이는 최종 판정·화면은 여전히 SILENT.
- 실질 이점: 거의 없음 (심사는 실제 동작을 봄).
- 비용·리스크: Addie님 평가 코드 수정. 실제 문제(화면에 "조용히 넘김"으로 보임)를 남김.

## Recommendation
Option A. 공통 형식을 바꾸지 않고, 팀 결정 1번 권장안과 E08 정답에 맞는다. 회귀에서 다시 바뀌면 그때 B를 검토한다.

## Verify
- [x] 세 옵션이 실제로 다른 접근이다 (지시문 / 코드 보정 / 평가 쪽)
- [x] 정답이 하나인 판정은 코드가 한다: 해당 없음(판정 기록 방식 문제)
- [x] 모든 판단에 근거 파일 경로가 남는다: 바꾸지 않음
- [x] 외부 행동은 승인 없이 실행되지 않는다: 바꾸지 않음
- [x] 공통 형식을 깨지 않는다: A는 Decision·로그 형식 그대로 (거절은 기존 승인 줄)
- [x] 측정: E08·E14·전체 E01–E14 회귀 + S3 1회
- [x] 마감(12/18) 안에 끝난다 (A)
- [x] 더 단순한 대안: A가 가장 단순
리뷰: 

## Decision
Option A (지시문만 고침). 2026-12-18, 임도유 선택.


## Result

