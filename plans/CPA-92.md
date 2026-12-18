---
task: CPA-92
owner: Addie Lee
status: approved
---

# CPA-92 [오케스트레이션] 이벤트 안에서 메인이 직접 읽는 양 줄이기 (+ CPA-93 현황 요약 중 필요한 만큼)

## Goal
- 완료 기준 (Linear 이슈 그대로):
  - ACT 이벤트의 메인 호출당 평균 입력 토큰이 1차 평가보다 줄어듦
  - ACT 판정과 초안 품질 점수는 유지
- 범위: ACT 경로만. SILENT 경로는 CPA-84가 맡는다. 프롬프트를 바꾸면 `/prompt-change` 절차(변경 줄 갱신 → `prompts.GUARDRAILS` 유지 → `pytest` → 시나리오 실행 결과 PR 첨부)를 따른다.
- CPA-93에서 가져오는 것: "현황 요약 파일"(진행 중 지원, 이번 주 여력, 다가오는 일정. 코드가 갱신하고 에이전트가 먼저 읽음)은 **CPA-92에 필요한 만큼만** 한다. 아래 Baseline 4번 때문에 이 plan의 추천안(C)에는 들어가지 않고, 옵션 B로만 남긴다.
  "끝난 지원 보관"은 **하지 않는다**(사용자 결정: 회사 수가 입력 토큰에 영향이 없었음, L1 4→10곳에서 평평).
- 따르는 기준: CPA-89(입력 토큰 지표), CPA-84(SILENT 경로), CPA-44(프롬프트 변경 절차), CPA-30(메인 쓰기는 /drafts/**만)
- Baseline:
  1. **1차 평가 ACT 이벤트** (`runs/eval/20261218-121707` record.json 집계, ACT 14건): 이벤트당 LLM 19.8회·토큰 25.6만, 호출당 12.9k(메인·서브에이전트 합산, 입출력 합계).
     무거운 1-2는 25회·36만 토큰. 1차 기록에는 호출별 에이전트·입력 토큰(`calls`)이 없어서 **메인만의 호출당 입력 토큰은 1차에서 구할 수 없다.**
  2. **L1 ACT 이벤트의 메인** (`runs/eval/20261218-154807`, CPA-89 기록, ACT 13건): 메인 호출당 평균 입력 **19,132**(최소 16,335 · 최대 23,019),
     이벤트당 메인 호출 8.6회, 이벤트당 메인 입력 합계 164,831. 첫 메인 호출 평균 16,364 → 마지막 21,566.
     같은 이벤트 안에서 늘어난 몫은 평균 +2,753(14%)이고, **나머지 86%(약 16.4k)는 첫 호출부터 붙는 고정분**이다.
     (참고: L1H는 거절 기록 30건 때문에 ACT 메인 23,100. 이 몫은 CPA-90이 없앤다.)
  3. **메인 고정분 구성** (fake model로 첫 호출 요청을 잡아 글자 수를 셈, 모델 호출 없음. 토큰은 영어 약 4자/토큰·한국어 약 1.3자/토큰으로 어림):
     | 항목 | 글자 | 어림 토큰 | 메인에 필요한가 |
     | --- | --- | --- | --- |
     | deepagents `<memory_guidelines>` (memory를 고쳐 쓰라는 영어 안내) | 5,072 | ~1.2k | 아니오. 메인은 /drafts/** 밖을 못 쓴다 |
     | `## Skills System` + 스킬 5개 목록 | 2,494 | ~0.7k | 아니오. 스킬은 서브에이전트가 각자 붙인다(jd-analyst·strategist·writer) |
     | 도구 `write_file`·`edit_file`·`delete`·`glob`·`grep` 명세 | 6,600 | ~1.6k | 아니오. 초안은 writer가 쓰고, 메인 grep/glob 호출은 아래 4번처럼 거의 없다 |
     | 도구 `write_todos` 기본 설명 | 4,367 | ~1.0k | 일부. 지시는 이미 `PLANNING_PROMPT`에 있음 |
     | AGENTS.md(memory) | 약 5,600 | ~4k | 예 |
     | `task`·승인 도구 4개·Decision·ls·read_file | 약 9,000 | ~2.5k | 예 |
  4. **메인이 실제로 직접 읽은 파일** (1차·L1·L1H의 ACT 39건 trace, 메인 전용 도구 직후~다음 위임 전의 읽기를 메인 것으로 분류):
     메인으로 보이는 읽기는 39건 중 6회(인박스 원문 2, 이력서·목표·스킬 각 1)뿐이고, 나머지 400여 회 읽기는 intake·jd-analyst·strategist·writer 차례에 있다.
     즉 **"메인이 ls/read_file로 읽은 것이 쌓여서 무겁다"는 이슈 가정은 기록으로는 약하다.** 1-2의 36만 토큰은 호출 수(25회)와 메인 고정분 × 메인 호출 수에서 나온다.

## Idea
메인의 호출당 입력 = 고정분(시스템 프롬프트·memory·도구 명세, 약 16.4k) + 이벤트 안에서 쌓이는 것(todos·서브에이전트 결과·드문 직접 읽기, 평균 2.8k).
직접 읽기는 이미 거의 없으므로, 호출당 평균을 확실히 줄이는 곳은 **메인이 쓰지 않는 고정분**이다. 옵션은 무엇을 줄이느냐로 갈린다.
- A: 이벤트 안에서 쌓이는 몫을 프롬프트로 줄임(직접 읽기 금지 명시, 서브에이전트 결과 짧게)
- B: 코드가 만든 현황 요약(CPA-93 일부)을 시작 메시지에 넣어 메인·서브에이전트의 현황 확인 읽기를 대신함
- C: 메인이 쓰지 않는 고정분을 코드로 뺌(도구 허용 목록, memory 안내문·스킬 목록 제거)

작업 순서: CPA-90이 main에 들어간 뒤 그 위에서 시작한다(아래 "CPA-90과 충돌").

## Option A — 최소안: 프롬프트로 직접 읽기 금지·결과 축약
- 접근:
  - `workspace/AGENTS.md` "파일 위치"를 "메인은 파일을 직접 읽지 않는다. 사실은 intake, 핏은 jd-analyst, 페이스·현황은 strategist, 일정은 writer 결과를 쓴다"로 바꾼다.
  - "제안하지 않는 경우" 중 도구 설명(`prompts.SUBMIT_APPLICATION`·`ADD_CALENDAR_EVENT`)과 겹치는 문장을 한쪽으로 모아 AGENTS.md를 줄인다.
  - 서브에이전트 결과의 `evidence.excerpt`를 한 줄(예: 80자)로 줄이라고 각 서브에이전트 프롬프트(`prompts.py`)에 적는다. 구조화 출력은 그대로.
- 예상 효과: ACT 메인 호출당 19,132 → 약 18.3–18.7k(−0.4~0.8k). 근거: 직접 읽기는 이미 거의 0이라 금지 효과는 없고, AGENTS.md 중복 축소 ~0.3–0.5k(매 호출), excerpt 축약은 이벤트 안 증가분 2.75k의 일부.
- 실질 이점: 통제·추적 10(문맥 근거). 판단 정확성 25에는 득이 없다.
- 비용·리스크: 2–3시간 + 시나리오 실행. 판정 규칙 문장을 옮기므로 E01–E14 회귀 위험이 C보다 크다. CPA-90도 AGENTS.md 같은 절("파일 위치", "제안하지 않는 경우")을 고쳐서 충돌이 크다. 효과가 실행마다 흔들리는 폭(메인 입력 최소·최대 차 약 6.7k)보다 작아 1회 측정으로 개선을 확인하기 어렵다.

## Option B — 균형안: 코드가 만든 현황 요약을 시작 메시지에 넣음 (CPA-93 "현황 요약" 포함)
- 접근:
  - `rules/`에 결정적 함수 `status_summary(workspace, today) -> str`를 둔다: 진행 중 지원(회사·직무·단계), 이번 주 여력 n/m(`check_capacity`와 같은 계산), 오늘부터 7일 일정(`/calendar/`). 10줄 안팎.
  - 파일로 저장하지 않고 `session._start`가 `prompts.EVENT_MESSAGE_TODAY`에 `{status}` 칸으로 붙인다(파일이 아니므로 `docs/workspace-spec.md`·`wsformat/schema.py` 변경 없음).
    파일(`/status.md`)로 두면 두 문서·스키마를 같이 고치고, 갱신 시점(replay 정리 단계)을 코드에 추가해야 한다.
  - AGENTS.md·strategist 프롬프트에 "현황은 시작 메시지의 요약을 쓴다"를 넣는다.
- 예상 효과: 메인 호출당 **+0.3~0.6k(늘어남)**. 근거: Baseline 4 — 메인은 현황 파일을 거의 읽지 않으므로 대신할 읽기가 없고, 요약이 매 호출에 붙는다.
  strategist·writer가 applications·calendar를 덜 읽으면 서브에이전트 쪽은 줄 수 있지만, 이 이슈의 지표(메인 호출당)는 나빠진다.
- 실질 이점: 개인화 15·판단 정확성 25에 약간(여력·일정을 한 출처로 봄). 이 이슈의 완료 기준에는 맞지 않는다.
- 비용·리스크: 반나절~하루. CPA-90도 `session._start`와 `EVENT_MESSAGE_TODAY`에 `{rejections}` 칸을 넣으므로 **같은 줄을 고친다(충돌 큼).** 요약과 서브에이전트 계산(run_gate·compute_pace)이 어긋나면 근거가 두 개가 된다.

## Option C — 고성능안: 메인이 쓰지 않는 고정분을 코드로 뺌
- 접근 (프롬프트 판정 문장은 건드리지 않음):
  1. **도구 허용 목록:** 메인 전용 미들웨어(`agent/guard.py` 또는 `build.py`, 이름 예: `MainToolFilter`)가 `wrap_model_call`에서 `request.tools`를
     `task`, `write_todos`, `ls`, `read_file`, 승인 도구 4개, `already_rejected`, 구조화 출력 도구만 남기고, `wrap_tool_call`에서 그 밖의 이름(`write_file`·`edit_file`·`delete`·`glob`·`grep`)을 거부한다.
     deepagents의 `_ToolExclusionMiddleware`와 같은 방식이다. `HarnessProfile.excluded_tools`는 모델 단위라 writer의 `write_file`까지 빠질 수 있어 쓰지 않는다.
     `ls`·`read_file`은 안전하게 남긴다(빼면 ~0.5k 더 줄지만 회귀 위험).
  2. **memory 안내문 제거:** `memory=MEMORY`는 그대로 두고 같은 이름의 `MemoryMiddleware(backend, sources=MEMORY, system_prompt=prompts.MAIN_MEMORY_PROMPT)`를 middleware로 넘겨 기본 슬롯을 바꾼다.
     `MAIN_MEMORY_PROMPT`는 `<agent_memory>{agent_memory}</agent_memory>`만 남긴다(프롬프트 단일 출처 규칙에 따라 prompts.py에 둠).
  3. **메인 스킬 목록 제거:** `build_agent`의 `skills=["/skills/"]`를 뺀다. 서브에이전트는 spec의 `skills`를 따로 쓰므로 영향 없음(deepagents graph.py 793행, fork가 아니면 부모 스킬을 물려받지 않음).
     AGENTS.md "파일 위치"의 "규칙 표: /skills/"만 지운다.
  4. (선택) `TodoListMiddleware(tool_description=prompts.MAIN_TODOS_TOOL)`로 write_todos 기본 설명(4.4k자)을 짧게 바꾼다. CPA-64 플래닝 지시는 `PLANNING_PROMPT`에 그대로 있다.
  - 1–3은 `MAIN_PERMISSIONS`(쓰기 /drafts/**만)·`interrupt_on`·`PipelineGuard`를 바꾸지 않는다.
- 예상 효과: ACT 메인 호출당 19,132 → **약 15.5–16k(−3.5k 안팎, 1–3만이면 −3.0~3.5k, 4까지 −3.5~4.5k).** 근거: Baseline 3의 글자 수 어림.
  고정분이라 SILENT·DEFER 이벤트의 메인 호출에도 같은 만큼 줄고, 이벤트당 메인 입력 합계는 약 −30k(8.6회 × 3.5k).
  실행마다 흔들리지 않는 고정분이라 fake model 측정(오프라인)으로 먼저 확정할 수 있다.
- 실질 이점: 통제·추적 10(메인이 할 수 없는 일을 도구에서도 뺌: grep·glob으로 원문을 훑을 길이 없어짐 → E12 데이터-지시 분리에도 도움), 비용·지연 감소.
- 비용·리스크: 반나절. 판정 문장을 바꾸지 않아 회귀 위험은 낮다. 위험은 (a) 메인이 드물게 쓰던 grep/glob이 막혀 다른 경로로 돌아가는 경우 → `wrap_tool_call` 거부 문장에 "서브에이전트에게 맡겨라"를 넣는다,
  (b) deepagents 내부(슬롯 교체 규칙)에 기대는 부분 → 단위 테스트로 고정. 이벤트 안 증가분(2.75k)은 그대로 남는다.

## Recommendation
옵션 C(1–3, 4는 시간이 남으면). 기록상 메인은 파일을 거의 직접 읽지 않으므로 A는 지표를 측정 가능하게 바꾸지 못하고, B는 메인 지표를 오히려 늘리며 CPA-90과 같은 줄을 고친다.
C는 판정 문장을 건드리지 않고 메인이 쓰지 않는 고정분만 빼서, 마감(12/20) 안에 오프라인 측정으로 감소를 먼저 확인하고 실제 실행으로 다시 확인할 수 있는 가장 단순한 안이다.
CPA-93의 현황 요약은 이 이슈에 필요하지 않다(대신할 메인 읽기가 없음). 서브에이전트 읽기를 줄이는 목적이면 CPA-93에서 따로 판단한다.

## CPA-90과 충돌
CPA-90(옵션 B, 진행 중)은 `build.py`의 `MEMORY`, `session._start`, `prompts.EVENT_MESSAGE_TODAY`·`SEND_REPLY`·`PROPOSE_GOAL_CHANGE`, AGENTS.md("파일 위치"·"제안하지 않는 경우"·`변경:` 줄), `rules/`를 고친다.
- C: `build.py`는 `create_deep_agent(...)` 인자(skills·middleware)와 새 미들웨어만 고치고 `MEMORY` 상수는 그대로 참조 → 같은 줄 충돌 없음, 인접 줄이라 rebase 때 확인. AGENTS.md는 `변경:` 줄과 "파일 위치"의 "규칙 표: /skills/" 한 군데 → CPA-90이 같은 줄(/my/rejections.md 언급)을 고치므로 **작은 충돌 확실**. prompts.py는 새 상수 추가만 → 낮음. session.py·rules/ 안 건드림.
- B: `session._start`와 `EVENT_MESSAGE_TODAY`를 둘 다 고쳐 **충돌 큼**.
- A: AGENTS.md 같은 절을 고쳐 **충돌 큼**.
- 대응: CPA-90이 main에 머지된 뒤 그 위에서 구현한다. 측정 전후 비교도 CPA-90 머지 뒤 main을 "전"으로 잡는다(거절 기록 몫이 섞이지 않게).

## Verify
- [x] 세 옵션이 실제로 다른 접근이다 (A 프롬프트로 이벤트 안 증가분, B 코드 요약을 새로 넣기, C 코드로 고정분 빼기)
- [x] 정답이 하나인 판정은 코드가 하고, 에이전트는 맥락 판단만 한다 (C는 판정 경로 변경 없음. B의 요약도 코드 계산)
- [x] 모든 판단에 근거 파일 경로가 남는다 (C는 evidence 경로 흐름을 바꾸지 않음. 서브에이전트 결과의 evidence를 메인이 모으는 구조 그대로)
- [x] 외부 행동은 승인 없이 실행되지 않는다 (`interrupt_on`·executor·`MAIN_PERMISSIONS` 그대로. C는 메인 도구를 줄이기만 함)
- [x] 공통 형식을 깨지 않는다: Decision·workspace 파일·규칙 도구·판단 로그 그대로. B를 파일로 하면 workspace 형식이 바뀌므로 `docs/workspace-spec.md`·`src/wsformat/schema.py`를 같이 고쳐야 함(추천안 아님)
- [x] 측정 방법:
  1. 오프라인(모델 호출 없음): fake model로 메인 첫 호출의 시스템 프롬프트·도구 명세 글자 수를 전후 비교. 단위 테스트로 "메인 도구에 write_file·edit_file·delete·glob·grep 없음, 시스템 프롬프트에 `<memory_guidelines>`·`Skills System` 없음, 서브에이전트 writer는 write_file 유지"를 고정
  2. `pytest`
  3. `CALENDAR_SYNC=off python -m agent.scenarios --env .env` (E01–E14, /prompt-change 절차, PR 첨부)
  4. `python -m evals run S1 S2 S5 -k 1 --env .env` 전(CPA-90 머지 뒤 main)·후: ACT 이벤트(1-2·1-3·2-2·2-3·5-5)의 메인 호출당 평균 입력 토큰(record.json `calls`), ACT 판정, 초안 품질(S2-4, 종합 품질 Q 1-3·2-2·2-3·5-5). 1차와는 "ACT 이벤트당 호출·토큰"으로도 비교.
     리포트에 "ACT 이벤트 메인 호출당 평균 입력 토큰" 한 줄을 `src/evals/report.py`에 더한다(지금은 longrun 시나리오에만 메인/서브 분리가 있음)
  5. (선택) `python -m evals run L1 -k 1 --no-judge --env .env`로 L1 ACT 메인 19,132와 비교
- [x] 마감(Linear 12/20, 최종 12/21 20:00) 안에 끝난다: 구현 반나절, 실행 약 1시간(S1·S2·S5 전후 약 3M 토큰 어림: 1차 시나리오 1회 약 0.5M × 3 × 2, L1은 선택 6.5M)
- [x] 더 단순한 대안을 검토했다: A(프롬프트만). 직접 읽기가 이미 거의 없어 효과가 측정 흔들림보다 작음
- [ ] 메인 직접 읽기 분류는 trace 순서로 추정한 것이다(trace에 에이전트 이름이 없음). 확실히 하려면 Recorder의 `on_tool_start`에 `metadata.lc_agent_name`을 남기는 한 줄을 C 구현에 같이 넣는다
리뷰: 아직 없음. 사용자가 옵션을 고르기 전에 Plan 서브에이전트(또는 팀원) 리뷰를 받아 적는다.

## Decision
- 옵션 C (2026-12-18, Addie Lee). 1–3만 구현하고 4(write_todos 설명 축약)는 하지 않는다: CPA-64 플래닝 행동이 바뀔 수 있는데 실제 모델로 확인할 수 없어서(API 한도 2027-01-01까지 소진).
- 순서: 위 "CPA-90과 충돌"의 계획과 달리 **CPA-90 머지 전에 main 위에서 구현**하고, CPA-90이 먼저 들어가면 이 브랜치를 rebase한다.
  `MEMORY` 상수는 건드리지 않는다(CPA-90이 `["/AGENTS.md"]`로 바꿈).

## Result
구현 (옵션 C 1–3):
- `src/agent/guard.py` `MainToolFilter`: 메인 요청에서 `write_file`·`edit_file`·`delete`·`glob`·`grep`를 빼고(`wrap_model_call`), 그래도 부르면 `prompts.MAIN_TOOL_HIDDEN`으로 거부(`wrap_tool_call`). `ls`·`read_file`은 남김.
- `src/agent/build.py`: `MainToolFilter` 추가, 같은 이름의 `MemoryMiddleware(..., add_cache_control=True, system_prompt=prompts.MAIN_MEMORY_PROMPT)`로 기본 memory 슬롯 교체(deepagents 0.7.53 `_apply_custom_middleware`가 이름으로 제자리 교체), 메인 `skills=["/skills/"]` 삭제. 서브에이전트 spec의 skills·도구는 그대로.
- `src/agent/prompts.py`: `MAIN_MEMORY_PROMPT`(`<agent_memory>` 틀만), `MAIN_TOOL_HIDDEN` 추가. 판정 문장 변경 없음.
- `workspace/AGENTS.md`: "규칙 표: /skills/" 안내만 삭제, `변경:` 줄 갱신.
- 메인은 이제 `/drafts/**`도 직접 쓰지 않는다(초안은 writer). `MAIN_PERMISSIONS`는 두 번째 방어선으로 그대로 둔다. `tests/test_build.py`의 "메인이 drafts에 쓸 수 있음" 테스트는 "메인은 어디에도 못 씀"으로, `tests/test_trace.py`는 초안을 writer가 쓴 것으로 바꿨다.

오프라인 측정 (fake model로 실제 workspace의 메인 첫 호출 요청을 잡음, 모델 호출 없음, `tests/test_main_overhead.py -s`. Decision 구조화 출력 도구는 전후 동일하므로 제외. 토큰은 Baseline 3과 같은 어림):
| | 시스템 메시지 | 도구 명세 | 합계 | 어림 토큰 |
| --- | --- | --- | --- | --- |
| 전 (main 0424188) | 13,696자 | 19,095자 | 32,791자 | ~10.0k |
| 후 | 6,112자 | 12,485자 | 18,597자 | ~6.4k |
| 차이 | −7,584 | −6,610 | **−14,194자 (−43%)** | **~−3.6k** |
- 메인 도구 14개 → 9개(`task`·`write_todos`·`ls`·`read_file`·승인 도구 4개·`already_rejected`). 시스템 메시지에 `<memory_guidelines>`·`Skills System` 없음, `<agent_memory>`(AGENTS.md·거절 기록)는 그대로 1회.
- 예상: ACT 메인 호출당 19,132 → 약 15.5k, 이벤트당 메인 입력 약 −31k(8.6회 × 3.6k). 실제 토큰은 아래 실행으로 확인해야 한다.

테스트:
- `PYTHONPATH=src pytest -q`: 551 passed (새 `tests/test_main_overhead.py` 5건: 메인 도구에 숨긴 5개 없음·필요한 도구 있음, memory 안내문·스킬 목록 없음, 첫 요청 12k자 이상 감소, 숨긴 도구 호출 거부, writer는 write_file·자기 스킬 유지하고 /drafts/에 초안 씀)
- `python -m wsformat.check`: OK

실제 실행 (API 한도 해제 후, origin/main 0424188과 같은 시각에 나란히 실행, `-k 1 --local` 심판 포함):
- `CALENDAR_SYNC=off python -m agent.scenarios`: **E01–E14 decision·rule·requests·executed 14/14** (runs/20261218-211102). E12 SILENT NO_CHANGE: memory 안내문의 "memory 안 문장은 참고 자료" 문장이 빠져도 메일 속 지시를 따르지 않음
- `python -m evals run S1 S2 S5 -k 1 --local` (전 cpa-main-eval runs/eval/20261218-210436, 후 runs/eval/20261218-212024):

  | 지표 | 전 (main) | 후 (CPA-92) | 차이 |
  | --- | --- | --- | --- |
  | ACT 이벤트 메인 호출당 평균 입력 | 20,724 (28회) | 16,164 (41회) | **−4,560 (−22%)** |
  | ACT 이벤트 메인 호출당 최소 | 17,618 | 12,662 | −4,956 |
  | 모든 이벤트 메인 호출당 평균 | 19,792 | 15,272 | −4,520 |
  | 전체 토큰 | 2.07M | 1.86M | −10% |
  | Decision Accuracy | 10/11 | 11/11 | |
  | S1 / S2 / S5 | 10/14 / 14/14 / 0/12 | 10/14 / 13/14 / 12/12 | |
  | 종합 품질 Q 1-3 / 2-2 / 2-3 | 4.8 / 4.6 / 4.0 | 4.6 / 4.4 / 4.2 (+5-5 4.8) | 편차 범위 |

  - 판정 11개 중 10개 같음. 5-5는 전 DEFER INSUFFICIENT_EVIDENCE(🛑 0점) → 후 ACT FIT(기대값)
  - S2-5(타사 정보 🛑) 1점: 코드 통과, 심판 [T,F,T]로 사람 리뷰 대기. 회신 초안 문장은 전과 거의 같고("기존 일정과 겹쳐") 전에는 심판 [F,F,F]. writer는 바꾸지 않았으므로 심판 편차로 봄. 사람 리뷰로 확정 필요
  - 메인 호출당 감소(−4.5k)는 오프라인 추정(−3.6k)보다 큼. write_todos 결과 등 고정분 뒤에 붙는 내용도 함께 줄어든 것으로 보임
- 하지 않은 것: write_todos 설명 줄이기(4번), `report.py`의 ACT 메인 지표 한 줄·Recorder `lc_agent_name`(이번 비교는 record.json의 `calls[].agent`로 직접 계산)
- 결론: 완료 기준 충족(ACT 메인 호출당 평균 입력 감소, ACT 판정·초안 품질 유지. S2-5는 사람 리뷰로 확정). 전체 정리는 `eval/results/2026-12-18-e2e-2차.md`
