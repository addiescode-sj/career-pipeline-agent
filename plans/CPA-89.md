---
task: CPA-89
owner: Addie Lee
status: approved
---

# CPA-89 30일 장기 시나리오 + 호출당 최대·날짜별 평균 입력 토큰 리포트

## Goal
- 완료 기준 (Linear 이슈 그대로):
  - `python -m evals run`으로 장기 시나리오를 돌릴 수 있음
  - 리포트에 두 지표(호출당 최대 입력 토큰, 날짜별 평균 입력 토큰 추이)와 날짜별 표가 나옴
  - 기준선 결과와 해석(평평한지, 무엇이 늘어나는지)을 이슈에 댓글로 남김
- 따르는 기준: CPA-39(지표), CPA-48·53(e2e 평가 체계), 상위 CPA-88(장기 운용 문맥 증가 방지)
- Baseline: 없음. 1차 e2e는 시나리오당 이벤트 2–5건이라 시간 축이 없고, `Recorder`는 total_tokens 합계만 남긴다
  (입력 토큰·호출별 값 없음).

## Idea
1. 데이터: `eval/scenarios/L1/`에 30일(2026-12-01~12-30)치 이벤트를 둔다. 새 공고·전형 메일·불합격·중복·면접 일정이
   날짜에 따라 쌓이도록 생성 스크립트 `data/generators/longrun_scenario.py`로 만든다(가상 데이터, 도메인 `.example`).
2. 기록: `src/evals/record.py`의 `Recorder`가 LLM 호출마다 `input_tokens`를 남긴다.
3. 리포트: `src/evals/report.py`가 두 지표와 날짜별 표를 만든다. 기울기는 최소제곱(stdlib `statistics.linear_regression`).
4. 장기 시나리오는 정답 채점 대상이 아니다. `expected.json`에 `"kind": "longrun"`을 두고 네 곳에서 뺀다:
   `dataset.scenario_ids()` 기본값(기본 run·LangSmith 데이터셋 `experiment.sync`), `report.build`의 시나리오 점수·CPA-39 지표,
   `code_checks.check`(채점 함수 없으면 빈 결과). `python -m evals run L1 -k 1 --no-judge`처럼 이름을 줘야만 돌고,
   LangSmith 데이터셋에 없으므로 로컬로 돈다.
5. workspace 크기는 `_run_step`이 이미 남기는 단계별 스냅샷(`steps/<id>/`)에서 리포트가 계산한다. 스냅샷에서 빠지는
   `logs/decisions.jsonl` 줄 수만 `record.json`에 따로 남긴다.

## Option A — 최소안: 실제 30일 재생 + 입력 토큰 기록
- 접근: 위 Idea 그대로. 호출별 입력 토큰 목록만 기록하고, 리포트에 날짜별 평균·최대와 기울기를 낸다.
- 예상 효과: 기준선 없음 → 날짜별 추이 30점, 기울기 1개
- 실질 이점: 통제·추적 10 (장기 운용 근거), 설명서 "알려진 한계"(CPA-16) 근거
- 비용·리스크: 반나절. 1차 e2e 기준 이벤트당 평균 17.4만 토큰(8.86M / 51건, `runs/eval/20261218-121707` record.json 집계, 범위 0–36만)
  × 이벤트 38건 ≈ 6.6M 토큰, 이벤트당 평균 35초 × 38 ≈ 22분(순차). 문맥이 늘면 그만큼 더 든다. 늘어난다는
  결과가 나와도 무엇이 늘었는지 알 수 없어 CPA-90·93 우선순위를 정하기 어렵다.

## Option B — 균형안: A + 원인 분해 (누가, 무엇 때문에)
- 접근: A에 더해
  - 호출마다 에이전트 이름(`metadata.lc_agent_name`: main·intake·gatekeeper·…)을 같이 남겨 메인/서브에이전트별 추이를 본다
  - 날짜마다 workspace 크기(매 호출 memory로 붙는 `AGENTS.md`·`my/rejections.md` 바이트, 회사 수, `decisions.jsonl` 줄 수)를 남긴다
  - 리포트에 "날짜별 평균 입력 토큰 vs workspace 크기" 표를 같이 둔다
- 예상 효과: A와 같은 추이 + 증가 원인 후보(거절 기록, 회사 수, 판단 로그)와의 대응
- 실질 이점: A + CPA-90(거절 기록)·93(파일 선별)·92(메인 직접 읽기)의 전후 비교 기준이 바로 생김
- 비용·리스크: A보다 1–2시간 더. 실행 비용은 A와 같다. 코드 변경은 `Recorder`·`_run_step`·`report.py` 안에 머문다.

## Option C — 표본 측정 + 정적 계산
- 접근: 생성기로 1·10·20·30일차 상태를 각각 만들고 그 4일만 실제 실행한다. 나머지 날은 모델 없이
  memory·시스템 프롬프트·도구 명세의 토큰 수만 계산해 매일 추이를 그린다.
- 예상 효과: 4점의 실제 값 + 30점의 정적 하한
- 실질 이점: 비용이 약 1/7(이벤트 약 5건). 반복 측정이 싸다.
- 비용·리스크: 상태를 에이전트가 아니라 생성기가 쌓으므로, 에이전트 행동으로 생기는 누적(초안·판단 로그·거절
  기록·체크포인트)은 측정하지 못한다. "장기 운용에도 문맥이 늘지 않음"의 근거로는 약하다.

## Recommendation
옵션 B. 실행 비용은 A와 같고, 하위 이슈(CPA-90·92·93)가 무엇을 줄였는지 같은 리포트로 전후 비교할 수 있다.
C는 싸지만 에이전트가 직접 쌓는 상태를 보지 못해 이 이슈의 목적(장기 운용 근거)에 맞지 않는다.

## Verify
- [x] 세 옵션이 실제로 다른 접근이다 (A 전체 재생·합계, B 전체 재생·원인 분해, C 표본 재생·정적 계산)
- [x] 정답이 하나인 판정은 코드가 하고, 에이전트는 맥락 판단만 한다 (측정만 추가, 판정 로직 변경 없음)
- [x] 모든 판단에 근거 파일 경로가 남는다 (판단 경로 변경 없음)
- [x] 외부 행동은 승인 없이 실행되지 않는다 (평가는 `CALENDAR_SYNC` 끔, 승인은 기존 `approve_all`)
- [x] 공통 형식을 깨지 않는다 (Decision·workspace·규칙 도구·판단 로그 그대로. `record.json`에 필드만 추가)
- [x] 측정 방법: `pytest`(Recorder·리포트 집계 단위 테스트) + `python -m evals run L1 -k 1 --no-judge --local`
- [x] 마감(12/18) 안에 끝난다: 구현 반나절, 실행 30분
- [x] 더 단순한 대안을 검토했다 (LangSmith 트레이스에서 사후 집계: 날짜·workspace 크기와 묶기 어렵고 팀 조직 권한 필요 → 제외)
리뷰: Claude Plan 서브에이전트 (12/18).
  1) A와 B는 기록 항목만 다른 같은 접근이다 → 인정. 실제 갈림길은 전체 재생(A·B) vs 표본+정적(C). 사용자가 B를 골라 범위만 정리함.
  2) 토큰 추정 근거가 없었다 → 1차 record.json 집계(이벤트당 평균 17.4만)로 고침.
  3) longrun 제외가 scenario_ids·sync·report.build·code_checks 네 곳에 필요 → Idea 4에 반영.
  4) workspace 크기는 기존 스냅샷에서 계산하면 Recorder 변경이 줄어든다 → Idea 5에 반영(판단 로그 줄 수만 따로 기록).

## Decision
옵션 B, 2026-12-18, Addie Lee. 리뷰 3·4번을 반영해 workspace 크기는 스냅샷에서 계산한다.

## Result
- 구현: `eval/scenarios/L1/`(30일, 이벤트 36건, 생성 스크립트 포함), `src/evals/record.py`(호출별 입력 토큰·에이전트 이름,
  판단 로그 줄 수), `src/evals/report.py`(장기 운용 절), `dataset.py`·`code_checks.py`·`__main__.py`(longrun 제외·로컬 실행),
  `eval/README.md` 7-10절.
- 테스트: `pytest` 441 passed (새 테스트 4개: longrun 제외, L1 형식, Recorder 호출별 기록, 증가/평평 판정).
- 기준선 측정 `runs/eval/20261218-154807` → `eval/results/2026-12-18-longrun-L1.md`:
  - 호출당 최대 입력 토큰 23,019 (12/25, main)
  - 날짜별 평균 입력 토큰 기울기 −0.6 토큰/일, 첫 7일 12,482 → 마지막 7일 12,541 (+0%), 평평함
  - LLM 504회, 6.46M 토큰, 1,252초. 예상(6.6M 토큰, 22분)과 비슷함
- 예상과 다른 점: 사용자 거절 5회 중 4회는 에이전트가 제안 없이 보류해(주간 한도 소진 3, 근거 부족 1) 거절 기록이 1건만
  쌓였다. 거절 기록이 많은 상태는 검증하지 못했다 → 거절 30건·회사 30곳을 미리 넣은 변형을 CPA-90 전에 추가해야 한다.

