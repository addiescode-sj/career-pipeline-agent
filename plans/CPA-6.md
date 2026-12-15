---
task: CPA-6
owner: 임도유
status: approved
---

# CPA-6 create_deep_agent + FilesystemBackend로 JD 1개 읽기

> 사후 기록: 구현(PR #3)을 먼저 하고 plan 절차를 도입하면서 결정 내용을 정리했습니다.

## Goal
- 완료 기준: `workspace/jobs/`의 JD 1개를 넣으면 에이전트가 `read_file`로 원문을 읽고 요약을 돌려줌. LangSmith 없이도 로컬에서 실행됨
- 따르는 기준: CPA-40 (승인 대상 도구), CPA-41 (도구·서브에이전트 경계)
- Baseline: 에이전트 없음 (`build_agent()`가 NotImplementedError)

## Idea
`src/agent/build.py`에서 `create_deep_agent`에 백엔드·메모리·스킬·체크포인터를 연결한다.
도구와 서브에이전트는 Addie님 담당(CPA-7)이므로 `agent.tools.TOOLS`, `agent.subagents.SUBAGENTS`에서 가져온다.

## Option A — 최소 연결
- 접근: 모델·백엔드만 연결, 도구·승인은 CPA-30에서
- 예상 효과: JD 읽기 가능. 승인 흐름 0
- 실질 이점: 작업 완수(20) 일부
- 비용·리스크: 반나절. CPA-30에서 build.py를 다시 고쳐야 함

## Option B — 본체 + 승인 자동 연결 + 오프라인 테스트
- 접근: 승인 대상 도구 이름(`send_reply` 등)이 목록에 있으면 `interrupt_on`으로 자동 묶음. 가짜 모델로 API 키 없이 테스트
- 예상 효과: JD 읽기 + 승인 전 멈춤·거절 시 미실행·승인 시 실행을 테스트로 고정
- 실질 이점: 통제·추적(10), 재현 검증. CPA-7·30이 이 위에 바로 얹힘
- 비용·리스크: 반나절~하루. 실제 모델 동작은 따로 확인 필요

## Option C — B + Decision 구조화 출력 + LangSmith
- 접근: `response_format=Decision`, LangSmith 추적까지 연결
- 예상 효과: 판단 결과가 바로 채점 가능한 형식
- 실질 이점: 판단 정확성(25) 측정 준비
- 비용·리스크: CPA-1(Decision 형식)이 아직 미확정이라 다시 고칠 가능성 큼. LangSmith는 CPA-31

## Recommendation
B. 오늘 확정되지 않은 형식(CPA-1)에 묶이지 않으면서, 승인 흐름을 테스트로 먼저 고정할 수 있다.

## Verify
- [x] 세 옵션이 실제로 다른 접근이다
- [x] 정답이 하나인 판정은 코드가 한다 (이 이슈는 판정 없음)
- [x] 모든 판단에 근거 파일 경로가 남는다 (해당 없음, CPA-8에서 기록)
- [x] 외부 행동은 승인 없이 실행되지 않는다 — 테스트로 확인
- [x] 공통 형식을 깨지 않는다 — `response_format`은 인자로만 열어 둠
- [x] 측정 방법: `tests/test_build.py`
- [x] 마감(12/16) 안에 끝난다
- [x] 더 단순한 대안(A) 검토함
리뷰: (PR #3 리뷰에서 기록)

## Decision
옵션 B, 2026-12-15, 임도유

## Result
- `pytest` 7 passed (새 테스트 3: JD 읽기, 승인 전 멈춤·거절 미실행, 승인 시 실행 / 기존 목표 역산 4)
- 실제 `workspace/profile/goal.md` 읽기 확인
- 실제 모델(API 키)로는 아직 실행 안 함
