---
task: CPA-50
owner: 호성
status: approved
---

# CPA-50 백엔드: 승인 대기·재개 세션 + FastAPI API

## Goal
- 완료 기준(Linear): 공고 1건 실행 → 승인 대기로 멈춤 → 승인하면 끝까지 실행. 거절하면 외부 실행 없음. 서버를 다시 켜도 승인 대기에서 이어 감. 가짜 모델로 테스트 통과.
- 따르는 기준: CPA-40 5장(승인 정책: 승인·수정·거절, 영속 Checkpointer), CPA-43(승인 UX), CPA-2(workspace 형식)
- Baseline: 백엔드 없음. replay.handle_event 는 스텁이고 한 번에 끝까지 도는 CLI 설계

## Idea
`src/agent/session.py`에 `start_event`(인터럽트에서 멈추고 저장)·`resume_event`(결정 받아 재개)를 두고, `src/api/app.py`(FastAPI)가 이를 HTTP로 엽니다. 에이전트는 `build_agent`를 주입받고, 읽기 API는 `wsformat.load`로 새 형식을 읽습니다.

## Option A — Streamlit에서 함수 직접 호출
- 접근: API 없이 화면이 session 함수를 import
- 예상 효과: 승인 흐름은 같음
- 실질 이점: 작업 완수 20
- 비용·리스크: 화면이 Streamlit으로 묶임. 별도 웹 화면이면 다시 만들어야 함

## Option B — 얇은 FastAPI + 에이전트 주입 (판단·검증은 다른 모듈)
- 접근: HTTP·멈춤/재개·영속화·읽기만. 에이전트는 `build_agent` 주입, 판단은 gatekeeper(PR #9), 실행 검증은 도구(CPA-30)
- 예상 효과: 화면 기술과 무관하게 승인 흐름 연결, 다른 PR과 겹치는 파일 없음
- 실질 이점: 실제 유용성 30(승인 카드 시연), 통제·추적 10(승인 없는 실행 경로 없음, 재시작 후 재개)
- 비용·리스크: 반나절. CPA-6·8 시그니처가 바뀌면 factory 한 곳만 고치면 됨

## Option C — 백엔드가 gate·검증·기록까지 직접
- 접근: API 안에서 침묵 규칙·승인 전 검증·로그·이벤트 이동까지 처리
- 예상 효과: 혼자서도 끝까지 동작
- 실질 이점: B와 같음
- 비용·리스크: CPA-8·30·PR #9와 기능이 겹치고 충돌. 어제 준비본(prep-core)이 이 방식이라 옛 형식 기준이었음

## Recommendation
Option B. 다른 담당 영역과 겹치지 않고, 화면이 무엇이든 붙는다.

## Verify
- [x] 세 옵션이 다른 접근이다
- [x] 정답이 하나인 판정은 코드(rules)·gatekeeper가 하고, API는 판단하지 않는다
- [x] 판단 기록에 evidence 가 남는다(Decision 그대로)
- [x] 외부 행동은 `/api/approvals` 없이 재개되지 않는다. 결정이 하나라도 빠지면 아무것도 실행하지 않는다
- [x] 공통 형식(Decision, workspace)을 바꾸지 않는다. `src/agent/prompts.py`를 새로 만들고 상수 1개만 넣음
- [x] 단위 테스트(가짜 그래프)로 측정
- [x] 마감 안에 끝남
- [x] 더 단순한 대안(A)을 검토했다
리뷰: (PR 리뷰에서)

## Decision
Option B, 2026-12-16, 호성("FastAPI로", "백엔드도 맞게 고치고 PR까지만").

## Result
- `tests/test_api.py` 11 passed(전체 51 passed), `python -m wsformat.check` OK
- 승인 → 실행, 거절 → 실행 없음, 수정 → 고친 인자로 실행, 재시작 뒤 재개, 결정 누락 시 실행 없음, 동시 실행 409, CORS 확인
- main 의 build_agent 가 스텁이라 실제 에이전트로는 아직 못 돌림(503). PR #3 병합 뒤 확인 필요
