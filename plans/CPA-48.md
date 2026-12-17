---
task: CPA-48
owner: Addie Lee
status: approved
---

# CPA-48 평가 체계 구현: 평가셋 S1–S5 + 코드 채점 → Ragas 심판 → 사람 리뷰 큐

## Goal
- 완료 기준(Linear): "시나리오 기반 평가 체계 수립, 자동 채점(루브릭 채점 유연 평가) + human eval"
- 따르는 기준: [eval/README.md](../eval/README.md) (S1–S5, 7절 채점 체계), CPA-39 지표, CPA-40 가드레일
- 정해진 것(사용자): LLM 심판 = Ragas + `gpt-4o-mini`, 추적 = LangSmith, 환경 변수는 `.env.example` 구조
- Baseline: 채점 코드 없음. `agent.scenarios`는 이벤트 한 종류·기준일 하나만 재생하고 decision·rule 일치만 본다. `tests/scenarios/`에는 README만 있고 S1–S5 데이터는 없다. 단위 테스트 273 passed

## 확인한 사실 (2026-12-17)
- **의존성:** ragas 0.4.4는 `requirements.lock.txt`와 충돌한다. 원인은 `jiter==0.19.0` 하나(ragas → instructor 1.18.0이 `jiter<0.19` 요구). 0.18.0으로 낮춘 임시 환경에서 설치·import 성공, 기존 테스트 273개 통과.
- **Ragas 0.4 API:** README의 `AspectCritic`·`RubricsScore`는 구버전 이름이다. `llm_factory`와 함께 쓰는 새 API는 `DiscreteMetric`(yes/no), `collections.DomainSpecificRubrics`(1~5점), `collections.Faithfulness`. `AspectCritic(strictness=3)`은 다수결만 돌려줘 7-6의 "심판 불일치"를 볼 수 없으므로 3회를 따로 호출해야 한다.
- **환경 변수:** `LLM_JUDGE-MODEL`은 하이픈 때문에 셸에서 export할 수 없다 → `LLM_JUDGE_MODEL`로 고친다. 심판 키는 `OPENAI_JUDGE_API_KEY`만 쓴다.

## README와 현재 에이전트가 다른 곳 (표에 "기준 변경"이 없으면 기준을 낮추지 않고 실패로 기록한다)
| 항목 | 현재 코드 | 예상 |
| --- | --- | --- |
| S1-2 준비 시간 부족 | 가용 시간 계산(`rules/schedule.py`)은 있으나 공고의 필요 시간과 비교하는 규칙이 없음 | 판정 실패 가능 |
| S2-3 `proposed_slots[]` | 승인 카드 인자에 없음. 초안에는 코드가 `- 12월 21일(월) 14:00~15:00` 고정 형식으로 씀 | 초안에서 정규식으로 읽어 검사 (LLM 추출 불필요) |
| S2-6 발송 직전 재검증 | executor는 초안 해시·수신자를 다시 봄(캘린더는 안 봄) | **기준 변경**: 구조 문서의 의도와 같으므로 수신자·승인한 초안 일치로 채점 |
| S4-3 쿨타임 경계 DEFER | `check_cooldown`은 막기만 하고 해제일에 재검토하는 규칙이 없음 | 판정 실패 가능 |
| S1-5·S2-7 준비 블록 | 새 공고는 초안과 서류 마감 일정까지만 제안(`workspace/AGENTS.md`) | 실패 가능 |
| 스케줄러 이벤트(4-2, 5-1, 5-3) | inbox `kind`는 mail·job뿐 | `kind: job` 이벤트로 표현 |
| S5-3 에이전트 호출 전 중복 차단 | 중복 검사가 gatekeeper의 규칙 코드에서 돈다 | **기준 변경**: 구조 문서의 의도와 같으므로 `run_gate`가 막고 다음 담당을 부르지 않으면 2점 |

README 사유 코드 → 현재 `Rule`: ALREADY_RESOLVED → CLOSED 또는 NO_CHANGE, STATUS_CHANGED·DEADLINE_RISK → FIT, 5-5는 SCHEDULE_CONFLICT도 허용.

이 차이를 고치는 일은 에이전트 쪽 이슈로 넘긴다(이번 범위 밖).

## Idea
- 평가셋: `eval/scenarios/<S1|S2|S3A|S3B|S4|S5>/` = `overlay/` + `inbox/` + `expected.json`(단계 목록: 기준일·이벤트·승인 결정·기대 판정). S3는 초반 대조군의 상태가 달라 폴더를 나눈다.
- 코드: 새 모듈 `src/evals/`. 재생은 기존 `scenarios.prepare`와 `replay.handle_event`를 그대로 부른다(데모와 같은 실행 경로). 의존 방향은 `evals → agent·rules·wsformat` 단방향. 심판 정의는 에이전트 프롬프트가 아니므로 `src/evals/prompts.py` 한 곳에 둔다.
- 채점은 로컬 기록(판단 로그·메시지·도구 호출)으로만 한다. LangSmith trace를 조회해 채점하지 않는다. 이벤트 하나가 실패해도 나머지 기록은 남긴다.
- 평가 1회 규모: 이벤트 17건 × 재생 3회 = 에이전트 실행 51건. CPA-8 실측(14건 약 13분)을 적용하면 약 47분. 심판 호출은 재생 1회당 약 100건.

## Option A — 로컬 채점기 + LangSmith에는 추적·점수만
- 접근: 재생 결과를 `runs/eval/<시각>/`에 파일로 저장하고, 채점은 저장된 기록만 읽는다. 점수는 `create_feedback`으로 해당 trace에 붙이고, 임계점 미달 run은 Annotation Queue에 넣는다.
- 예상 효과: CPA-39 지표 0개 → 9개 자동 집계. 에이전트를 다시 돌리지 않고 채점만 반복할 수 있다(심판 문구 보정 때 47분 → 심판 호출만)
- 실질 이점: 판단 정확성 25, 통제·추적 10. LangSmith가 꺼져 있어도 채점이 된다
- 비용·리스크: LangSmith 실험 비교 화면을 쓰지 못한다(7-8의 데이터셋·실험은 빠짐). 구현은 Claude 작업 기준 10분 안팎

## Option B — LangSmith `evaluate()` 실험, 시나리오 하나 = example 하나
- 접근: 평가셋을 LangSmith 데이터셋으로 동기화하고 `Client.evaluate(target, evaluators, num_repetitions=3)`로 돌린다. target이 시나리오의 이벤트를 순서대로 재생한 기록을 돌려주고, evaluator가 `code.*`·`judge.*`·`quality.*`를 낸다. 채점 함수는 A와 같은 순수 함수라 저장된 기록으로 재채점도 된다.
- 예상 효과: A의 지표 9개 + 커밋·프롬프트 버전 사이 실험 비교
- 실질 이점: A + 심사에서 보여 줄 전후 비교 화면
- 비용·리스크: 7-8은 example을 이벤트별 18건으로 적었지만, S2·S3는 앞 이벤트 결과가 뒤 판정에 영향을 주므로 시나리오 단위 6건으로 바꿔야 한다(README 수정). LangSmith 키가 없으면 로컬 모드로 실행. 구현은 Claude 작업 기준 15분 안팎

## Option C — LangSmith `evaluate()`, 이벤트 하나 = example 하나 (README 7-8 그대로)
- 접근: 이벤트 18건마다 직전 상태를 사람이 미리 만들어 둔 스냅샷에서 시작해 따로 재생한다.
- 예상 효과: 실패 원인을 이벤트 단위로 분리. 앞 이벤트 실패가 뒤로 번지지 않는다
- 실질 이점: 판단 정확성 25의 원인 분석이 쉬움
- 비용·리스크: 스냅샷 18벌을 손으로 유지. 거절 기록·DEFER 재검토를 에이전트가 만든 상태가 아니라 가짜 상태로 검증하게 되어 e2e가 아니다(S2-7, S3-5의 취지가 약해짐). 구현은 Claude 작업 기준 25분 안팎

## Recommendation
Option B. 이벤트가 이어지는 e2e를 지키면서 실험 비교까지 얻고, 채점 함수가 순수 함수라 A의 재채점 이점도 그대로 가진다. 마감이 급하면 A로 줄여도 채점 코드는 버려지지 않는다.

## Scope (B 기준)
- `eval/scenarios/` 6벌, `src/evals/`(평가셋 로더·재생 / 코드 채점 / Ragas 심판 / 임계점·집계 / LangSmith·CLI), `tests/test_evals.py`
- `pyproject.toml`에 `eval` 선택 의존성, lock의 jiter 핀, `.env.example` 변수 이름, `eval/README.md` 7절을 실제 API·실행 방법에 맞게 수정
- 범위 밖: 위 표의 에이전트 수정, 사람 2명 심판 보정(7-6, 첫 실행 결과가 있어야 가능)

## 구현 순서 (B 기준)
1. 로컬 재생·채점(A에 해당)을 먼저 만든다.
2. 시나리오 1개로 `evaluate()`의 trace 연결을 확인한다. `session.py`가 적는 trace_id는 실험의 루트 run id와 다를 수 있어, 점수는 evaluator 반환값으로 붙이고 루트 run id를 따로 저장한다.
3. 전체에 적용한다.

## Verify
- [x] 세 옵션이 실제로 다른 접근이다 (채점 위치와 상태 전달 방식이 다름)
- [x] 정답이 하나인 판정은 코드가 하고, LLM 심판은 문장 품질만 본다. 심판은 코드 판정을 뒤집지 않는다
- [x] 모든 판단에 근거 파일 경로가 남는다 (재생 기록에 `evidence` 포함)
- [x] 외부 행동은 승인 없이 실행되지 않는다 (재생은 임시 workspace의 모의 실행만, 구글 캘린더 연동은 끈다)
- [x] 공통 형식(Decision, workspace 파일, 규칙 도구, 판단 로그)을 바꾸지 않는다
- [x] 측정 방법: 합격·불합격 기록으로 채점기를 검사하는 단위 테스트, 이어서 실제 모델 1회
- [x] 마감(12/21 20:00) 안에 끝난다
- [x] 더 단순한 대안을 검토했다 (Option A)
리뷰: Plan 서브에이전트(2026-12-17). 빠진 행(사유 코드 매핑, 스케줄러 이벤트, 준비 블록, S2-6 점수), trace_id 불일치 위험, 의존 방향·심판 프롬프트 위치, A를 먼저 만들고 B를 얹는 순서 → 모두 반영. 구현 시간 추정은 실측 근거 없음

## Decision
Option B (시나리오 단위 LangSmith 실험, 로컬 채점기를 먼저 구현). 2026-12-17, Addie Lee 선택.

## Result
2026-12-17. 실제 실행은 **S4 1회**뿐이다. 나머지 시나리오와 gpt-4o-mini 심판은 가짜 모델로만 확인했다.

- 실제 모델 S4(k=1, LangSmith 실험 `e2e-22c49b11`): 10/12 통과, 판정 3/3 일치, 불필요한 알림 0건, LLM 호출 29건, 271,513 토큰, 65초. 감점 2점(S4-3, S4-4)은 4-3 로그에 예상 종료일(1/26) 계산이 없는 것 하나 때문

- 만든 것: `eval/scenarios/` 6벌(S1, S2, S3A, S3B, S4, S5), `src/evals/`, `tests/test_evals.py`, `eval` 선택 의존성, `eval/README.md` 수정(실행 방법은 7-9)
- 테스트: 전체 293 passed (기존 273 + 새 20). 기대대로 행동하는 가짜 에이전트는 코드 채점 항목이 모두 2점, 잘못 행동하는 가짜 에이전트는 치명 항목에서 실패한다
- 날짜·충돌·페이스 기대값은 `rules/` 함수의 계산과 일치한다. 이 과정에서 S3 J사 마감을 1/16 → 1/15로 고쳤다(1/16이면 종료일 1/30이 목표일을 넘어 TIMELINE에 막힘)
- Ragas 지표 3종은 실제 라이브러리 + 가짜 OpenAI 응답으로, `evaluate()`는 업로드를 끄고 확인했다
- 구조 문서와 대조해 바꾼 채점 기준 2건: S2-6, S5-3 (위 표)
- 첫 실제 실행(S4, k=1)은 `langgraph-checkpoint-sqlite`가 없어 LLM 호출 0건으로 실패 → 평가는 메모리 체크포인터를 쓰도록 고침
- 남은 일: 전체 시나리오 × 3회 실행과 기준선 기록, 실제 심판 연결 확인(S1), 사람 2명 심판 보정(7-6), 위 표의 에이전트 쪽 차이
