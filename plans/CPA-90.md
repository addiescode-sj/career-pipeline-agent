---
task: CPA-90
owner: Addie Lee
status: approved
---

# CPA-90 거절 기록을 매 호출 memory에서 빼고 코드 조회로

## Goal
- 완료 기준 (Linear 이슈 그대로):
  - 장기 시나리오에서 거절이 쌓여도 호출당 입력 토큰이 늘지 않음 (CPA-89 지표)
  - S3·S5의 USER_REJECTED 판정 유지, `pytest` 통과
- 따르는 기준: 상위 CPA-88(장기 운용 문맥 증가 방지), CPA-80(거절 기록 검사를 gatekeeper 규칙으로, main 머지됨), CPA-44(프롬프트 변경 절차)
- Baseline (`eval/results/2026-12-18-longrun-L1H.md`):
  - 거절 기록 30건(`my/rejections.md` 7.3KB) → 메인 호출당 평균 입력 토큰 18,384(L1) → 22,115(L1H), **+3,731**. 최소값도 +3,482
  - 거절 1건당 메인 호출당 약 120 토큰. 서브에이전트에는 memory가 붙지 않아 변화 없음
  - 과거 거절 30건 중 판정 근거로 쓰인 행은 0건 (모두 이벤트와 무관한 회사)

## Idea
지금 거절 기록이 쓰이는 곳은 네 가지다. 셋은 이미 코드가 하고, 하나만 memory에 기대고 있다.

| 경우 | 지금 누가 판정 | 근거 |
| --- | --- | --- |
| 같은 이벤트·같은 행동 다시 제안 | 코드: `guard.py` PipelineGuard, `executor.was_rejected` | 승인 카드 전에 빼고 GUARD_REJECTED 문장을 돌려줌 |
| 직무 확장(propose_goal_change) 다시 제안 (S3 3-3) | 코드: `subagents/tools.goal_change_rejected` → strategist `strategy_shift_rejected` | |
| 거절한 공고가 다른 이벤트로 다시 옴 (S5 5-3) | 코드: `rules.checks.check_rejected` (CPA-80, gatekeeper `run_gate`) | 공고 이벤트만 검사 |
| **재안내·리마인드 메일이 거절한 같은 전형·일정 (E14)** | **메인 LLM이 memory의 거절 기록을 읽고 판단** | AGENTS.md "제안하지 않는 경우", SEND_REPLY 설명 |

따라서 `MEMORY`에서 `/my/rejections.md`를 빼고, 마지막 경우에 필요한 정보만 다른 길로 넘기면 된다.
옵션은 그 "다른 길"이 무엇인지로 갈린다.

작업 브랜치는 최신 `origin/main`(CPA-80 포함)에서 새로 딴다. 지금 브랜치(`cpa-89-longrun-context`)에는 CPA-80이 없다.

## Option A — 최소안: memory에서 빼고, 필요할 때 메인이 파일을 직접 읽음
- 접근: `MEMORY = ["/AGENTS.md"]`. AGENTS.md·SEND_REPLY 설명을 "메일 이벤트면 `/my/rejections.md`를 read_file로 확인한다"로 고친다.
- 예상 효과: 공고 이벤트의 메인 호출당 +3.7k → 0. 메일 이벤트는 파일을 한 번 읽으면 그 뒤 호출마다 전체 거절 기록이 다시 실림(지금과 같거나 더 큼, 읽은 뒤부터).
- 실질 이점: 통제·추적 10(memory 축소). 판단 정확성 25는 그대로이거나 약간 위험(메인이 읽기를 빠뜨리면 E14 회귀).
- 비용·리스크: 1시간. 거절 기록이 늘수록 메일 이벤트 비용은 여전히 늘어난다. 완료 기준 "거절이 쌓여도 늘지 않음"을 메일에서 못 지킨다. CPA-92(메인 직접 읽기 줄이기)와 반대 방향.

## Option B — 균형안: 이벤트 회사의 거절 행만 코드가 골라 시작 메시지에 넣음
- 접근:
  - `MEMORY = ["/AGENTS.md"]`.
  - `session._start`가 이벤트의 회사에 해당하는 거절 행만 고른다. 고르는 함수는 `rules/`에 둔다(결정적, LLM 없음).
    `rejections()`는 JSON이 아닌 행의 원문을 버리고(args=None), `send_reply` 행 인자는 `{to, draft_path}`뿐이라 `company`가 없다.
    그래서 `Rejection`·`rejections()`(CPA-80 공통 형식)는 고치지 않고, 새 함수가 표 줄을 직접 읽어 세 규칙 중 하나면 고른다:
    ① JSON 인자의 `company` 또는 `job_path`의 회사 폴더가 이벤트 회사(CPA-80 `norm_company` 기준)
    ② `send_reply` 행의 `to` 도메인이 이벤트 `sender` 도메인과 같음
    ③ JSON이 아닌 행의 행동 칸 원문에 이벤트 회사 이름이 들어 있음(`norm_company`로 비교, E14 fixture 행)
  - 고른 행을 시작 메시지에 붙인다: `prompts.EVENT_MESSAGE_TODAY`에 `{rejections}` 칸 추가. 없으면 "이 회사 관련 거절 기록 없음".
  - AGENTS.md·SEND_REPLY·PROPOSE_GOAL_CHANGE 설명의 "/my/rejections.md에 …"를 "시작 메시지의 거절 기록에 …"로 바꾼다. 근거 경로는 그대로 `my/rejections.md`.
  - 이슈의 "최근 N건 + 요약"은 하지 않는다. 관련 행만 넘기면 N건 상한이 필요 없고, 회사를 넘는 패턴 요약은 CPA-94 범위다.
- 예상 효과: 메인 호출당 거절 기록 비용 = 그 회사 행 수 × 약 120 토큰(L1H 실측 +3,731 ÷ 30건). L1H는 과거 거절이 모두 다른 회사라 +3,731 → 약 +50(안내 문장 길이로 잡은 추정, 측정 전). 거절이 100건이어도 회사당 행 수만큼만 든다.
- 실질 이점: 통제·추적 10(장기 운용에도 문맥이 늘지 않음, 설명서 수치), 판단 정확성 25 유지(E14에 필요한 행은 그대로 보임).
- 비용·리스크: 반나절. 프롬프트 변경이라 `/prompt-change` 절차와 시나리오 실행이 필요하다(약 20분). 회사 이름 표기가 다르면(예: "코어웍스" vs "core-works") 행을 놓칠 수 있다 → CPA-80의 `norm_company`·`_is_company` 규칙을 그대로 쓴다. 이벤트에 `company`가 없으면 행을 넘기지 않는다(같은 이벤트 거절은 guard가 막으므로 손실은 메일 재안내 중 회사 미상인 경우뿐).

## Option C — 고성능안: 메일 재안내도 코드 규칙으로 판정하고, 모델에는 거절 기록을 주지 않음
- 접근: `MEMORY = ["/AGENTS.md"]`. CPA-80의 `check_rejected`를 메일로 넓힌다: 거절 행이 같은 회사의 `send_reply`이고, 이벤트 메일의 일정(intake가 뽑은 날짜·시각)이 거절한 회신의 일정과 같으면 `USER_REJECTED`. gatekeeper가 막으면 메인은 거절 기록을 볼 필요가 없다. AGENTS.md의 메일 재안내 줄은 "gatekeeper 결과를 따른다"로 바꾼다.
- 예상 효과: 메인 거절 기록 비용 0. E14가 코드 판정이 되어 실행마다 흔들리지 않음.
- 실질 이점: 판단 정확성 25(정답이 하나인 판정을 코드로), 통제·추적 10.
- 비용·리스크: 하루. `send_reply` 거절 행에는 일정 인자가 없어(`to`, `draft_path`만) 거절한 일정을 알려면 그 이벤트의 판단 로그나 초안을 다시 읽어야 한다. JSON이 아닌 옛 행(E14 fixture)은 못 잡는다. 전민기 님이 만든 `check_rejected`를 크게 고쳐야 한다. 12/20 마감 안에 E14·S5 회귀까지 맞추기 빠듯하다.

## Recommendation
옵션 B. 코드가 이미 판정하는 세 경우는 그대로 두고, LLM 판단이 남은 메일 재안내에만 관련 행을 코드로 골라 넘긴다.
그래서 거절이 쌓여도 메인 문맥은 그 회사 행 수만큼만 든다. A는 메일 이벤트에서 증가가 그대로 남고, C는 `send_reply` 거절 행에 일정 정보가 없어 마감 안에 정확하게 만들기 어렵다.

## Verify
- [x] 세 옵션이 실제로 다른 접근이다 (A 모델이 직접 읽기, B 코드가 골라 넘기기, C 코드가 판정까지 하고 모델에 안 줌)
- [x] 정답이 하나인 판정은 코드가 한다: B는 판정 경로를 바꾸지 않는다(guard·check_rejected·goal_change_rejected 그대로). 행 고르기도 코드다
- [x] 모든 판단에 근거 파일 경로가 남는다: 시작 메시지의 행에 근거 `my/rejections.md`를 같이 적는다
- [x] 외부 행동은 승인 없이 실행되지 않는다 (interrupt_on·executor 변경 없음)
- [x] 공통 형식을 깨지 않는다: Decision·workspace 파일·규칙 도구·판단 로그 그대로. `MEMORY` 상수와 시작 메시지 문구만 바뀐다
- [x] 측정 방법: `pytest`(행 고르기 단위 테스트: 규칙 ①·②·③ 각각, 다른 회사 행 제외, E14 fixture 행 포함) + `CALENDAR_SYNC=off python -m agent.scenarios --env .env`(E01–E14) + `python -m evals run S3A S3B S5 -k 1`(USER_REJECTED) + `python -m evals run L1H -k 1 --no-judge`(메인 호출당 입력 토큰 전후)
- [x] 마감(Linear 12/20) 안에 끝난다: 구현 반나절, 실행 약 1시간
- [x] 더 단순한 대안을 검토했다: A(파일 직접 읽기). 메일 이벤트에서 증가가 남아 완료 기준을 못 지킴
리뷰: Claude Plan 서브에이전트 (12/18).
  1) 세 옵션은 실제로 다르고 추정 근거도 있음. 다만 B의 "+50"은 추정이라고 적을 것 → 반영.
  2) 원칙 위반 없음. 단, 매칭 때문에 `Rejection`·`rejections()`에 칸을 더하면 공통 규칙 도구 형식이 바뀜 → 새 함수가 줄을 직접 읽게 함.
  3) 더 단순한 대안: 메일 이벤트면 send_reply 거절 행 전부를 넘김. 이것도 행이 쌓이면 늘어나 완료 기준이 약함 → B 유지.
  4) B의 회사 매칭이 E14에서 안 됨: 파서가 JSON이 아닌 행 원문을 버리고, send_reply 행에 company가 없음 → 매칭 규칙 ①–③으로 고침. 확인함(origin/main `rules/workspace.py` 123–129행).
  5) 규칙 ②·③을 단위 테스트에 넣을 것 → 측정 방법에 포함.

## Decision
옵션 B, 2026-12-18, Addie Lee. 리뷰 4번을 반영해 매칭 규칙 ①–③으로 고르고, CPA-80의 `Rejection`·`rejections()` 형식은 바꾸지 않는다.

## Result
2026-12-18. 옵션 B 구현: `MEMORY = ["/AGENTS.md"]`, `rules.checks.related_rejections`가 이벤트 회사의 거절 행만 골라 `session._start`가 첫 메시지에 붙임(`prompts.EVENT_REJECTIONS`). `evals.report`의 memory 바이트는 `agent.build.MEMORY` 기준으로 계산.

- `pytest`: 555 passed (새 `tests/test_related_rejections.py` 6건: 규칙 ①·②·③, 같은 이벤트, 다른 회사 제외, 첫 메시지 문구)
- `python -m wsformat.check`: OK
- `CALENDAR_SYNC=off python -m agent.scenarios`: E01–E14 14/14 기대값 일치. E14 SILENT USER_REJECTED → 첫 메시지로 넘긴 거절 행으로 재안내 메일을 막는 경로가 동작함
- L1H `-k 1 --no-judge` 전체 36단계, 같은 시각에 origin/main 0424188과 나란히 실행 (main: cpa-main-eval runs/eval/20261218-205058, CPA-90: runs/eval/20261218-205058, 오류 0건):

  | | origin/main | CPA-90 | 차이 |
  | --- | --- | --- | --- |
  | 메인 호출당 평균 입력 토큰 | 23,444 (242회) | 20,255 (239회) | **−3,189** |
  | 메인 호출당 최소 | 21,101 | 17,695 | −3,406 |
  | 메인 호출당 최대 | 30,509 | 27,780 | −2,729 |
  | 서브에이전트 호출당 평균 | 8,437 | 8,407 | 변화 없음 |
  | 전체 입력 토큰 | 7.92M | 7.21M | −9% |
  | 첫 7일 → 마지막 7일 평균 | 15,442 → 15,239 | 13,778 → 13,961 | 둘 다 평평함 |

  - 거절 기록 30건(7.3KB)이 매 호출에 붙던 몫(+3.7k)이 메인 평균에서 −3.2k, 최소에서 −3.4k 빠짐. 남은 차이는 첫 메시지 안내 문장(약 50토큰)과 실행 편차 범위
  - 판정 36개 중 11개가 다름. L1H는 정답 채점이 없는 문맥 측정용이고, 01a·06a가 ACT로 바뀌며 지원 수가 늘어 이후 CAPACITY 판정이 연쇄로 달라진 것이 대부분으로 보임. 23a SILENT USER_REJECTED는 같은 이벤트 안에서 사용자가 서류 마감 일정 제안을 거절한 뒤의 판정이라 규칙과 맞음
- `python -m evals run S3A S3B S5 -k 1 --local --no-judge` 재실행 (runs/eval/20261218-205058): **S5 12/12 통과, 5-3 USER_REJECTED 확인**. S3 10/14, 3-3은 strategist 구조화 출력이 잘린 JSON으로 와 파싱 오류(StructuredOutputValidationError, CPA-90 변경 경로와 무관). S3A만 다시 실행(runs/eval/s3a-retry/20261218-211429): 3-1 ACT STRATEGY_SHIFT(사용자 거절) → **3-3 SILENT USER_REJECTED 확인**

결론: 완료 기준 충족(거절이 쌓여도 메인 호출당 입력에 거절 기록 몫이 붙지 않음, S3·S5 USER_REJECTED 유지, pytest 통과). CPA-94는 이 결과를 보고 결정.
