---
task: CPA-50
owner: 호성
status: approved
---

# CPA-50 백엔드: 승인 대기·재개 세션 (Streamlit이 직접 호출)

## Goal
- 완료 기준(Linear): 공고 1건 실행 → 승인 대기로 멈춤 → 승인하면 ACT로 끝남. 거절하면 외부 실행 없이 거절 기록(E08·E14). 앱을 다시 켜도 승인 대기에서 이어 감. 가짜 모델로 `tests/test_session.py` 통과(HTTP 테스트 없음).
- 따르는 기준: CPA-40 5장(승인 정책, 영속 Checkpointer), CPA-43(승인 UX), CPA-2(workspace 형식), CPA-30(executor), CPA-4(판단 로그)
- Baseline: 승인 대기·재개를 나눠 돌리는 층이 없음. `replay.handle_event`는 스텁이고 한 번에 끝까지 도는 CLI 설계

## Idea
`src/agent/session.py` 하나에 화면·메일 워커가 부를 함수를 둔다: `save_event`·`list_events`(inbox), `start_event`(인터럽트에서 멈추고 `logs/pending/<id>.json` 저장), `list_pending`, `resume_event`(결정 → `executor.apply` → 재개), `read_decisions`·`read_drafts`. 상태는 `logs/checkpoints.sqlite`. HTTP 서버는 두지 않는다.

## Option A — Streamlit이 세션 함수를 직접 호출 (HTTP 없음)
- 접근: 같은 프로세스에서 `agent.session`을 import. 실행·재개는 모듈 잠금으로 한 번에 하나
- 예상 효과: 승인 흐름 전부 동작, 서버·포트·CORS 없음
- 실질 이점: 작업 완수 20, 통제·추적 10(승인 없는 실행 경로 없음, 재시작 후 재개)
- 비용·리스크: 화면이 Python(Streamlit)으로 묶임

## Option B — 얇은 FastAPI + 세션
- 접근: A의 세션 위에 HTTP 엔드포인트
- 예상 효과: 화면 기술과 무관
- 실질 이점: A와 같음
- 비용·리스크: 서버·CORS·HTTP 테스트 유지 비용. 화면이 Streamlit이면 쓸 곳이 없음

## Option C — 세션이 gate·검증·기록까지 직접
- 접근: 침묵 규칙·실행 검증을 세션 안에서
- 예상 효과: 혼자서도 끝까지 동작
- 실질 이점: A와 같음
- 비용·리스크: gatekeeper(CPA-47)·executor(CPA-30)와 기능이 겹침

## Recommendation
Option A. 12/16 회의에서 화면을 Streamlit 하나로 정했고, 세션은 판단·검증을 하지 않고 다른 모듈을 부르기만 한다.

## Verify
- [x] 세 옵션이 다른 접근이다
- [x] 정답이 하나인 판정은 rules·gatekeeper·executor가 하고 세션은 판단하지 않는다
- [x] 판단 기록에 evidence가 남는다(Decision 그대로 `logs/decisions.jsonl`)
- [x] 외부 행동은 `resume_event` 없이 실행되지 않는다. 결정이 하나라도 빠지면 아무것도 실행하지 않는다
- [x] 공통 형식(Decision, workspace)을 바꾸지 않는다. 프롬프트 문자열을 코드에 쓰지 않는다(`prompts.EVENT_MESSAGE`, 오늘 날짜 칸이 생기면 `EVENT_MESSAGE_TODAY`를 자동 사용)
- [x] 단위 테스트(가짜 그래프)로 측정
- [x] 더 단순한 대안을 검토했다
리뷰: (PR 리뷰에서)

## Decision
Option A, 2026-12-16 팀 회의(FastAPI 쓰지 않음), 호성.

## Result
- `tests/test_session.py` 11 passed: 승인 → 실행, 거절·수정, 승인 뒤 초안 변경 시 거부, 승인 불필요 시 바로 끝, 재시작(새 SQLite 연결) 뒤 재개, 결정 누락 시 실행 없음, 동시 실행 하나만, 기준일이 executor·거절 기록까지 전달, 기본 팩토리 = `build_agent`, 판단 로그 두 종류 줄
- 의존성: `.[app]`에 `langgraph-checkpoint-sqlite` 추가(lock에 aiosqlite·langgraph-checkpoint-sqlite·sqlite-vec)
- 실제 모델로는 아직 안 돌림(키 확인 필요)
