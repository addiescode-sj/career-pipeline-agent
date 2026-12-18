---
task: CPA-91
owner: Addie Lee
status: approved
---

# CPA-91 [체크포인트] 처리가 끝난 이벤트의 thread 정리

## Goal
- 완료 기준 (Linear 이슈 그대로): 장기 시나리오를 돌린 뒤 sqlite에 승인 대기 중인 thread만 남는다. 승인 대기·재개 테스트가 통과한다.
  - 할 일: 이벤트가 done으로 끝나면 그 thread의 체크포인트를 지운다. 승인 대기 중인 thread는 남긴다.
    재시도 정책(CPA-58)과 거절 재개(CPA-77)가 지울 thread를 쓰지 않는지 확인한다.
    `build_agent`의 기본 `MemorySaver`는 테스트용이라고 적는다.
- 따르는 기준: CPA-40 "승인 대기 유지"(영속 Checkpointer), CPA-50(세션: 승인 대기·재개), CPA-64(실행 기록), CPA-58, CPA-77, 상위 CPA-88(장기 운용)
- Baseline (가짜 모델, 모델 호출 없음, `tests/test_replay.py`의 `fake_factory` + `session._new_sqlite_checkpointer`):
  이벤트 5건(ACT 승인 · ACT 거절 · SILENT · DEFER · 승인 대기 1건) 처리 뒤 `checkpoints` 테이블의 thread 5개, 그중 승인 대기 1개
  → **필요 없는 thread 4/5**. 지금은 에이전트까지 간 이벤트마다 thread 1개가 남고 아무도 지우지 않는다
  (같은 원문 사전 차단 `by=gate`만 체크포인트를 만들지 않음). L1(36단계)을 sqlite로 돌리면 대략 에이전트 호출 이벤트 수만큼 남는다고 본다(측정 안 함).

## 조사 결과 (지울 thread를 누가 쓰는가)
- thread_id는 `session._start`가 이벤트마다 새로 만든다: `f"{event_id}-{uuid8}"`. 같은 이벤트를 다시 봐도(DEFER 재검토·"다시 판단") 새 thread다.
- **done 뒤에도 체크포인트를 읽는 곳이 있다 (주의):** `replay.record_trace`가 끝난 세션의 상태를 `get_state(thread_id)`로 다시 읽어
  `logs/runs/`와 intake 사실(`facts` → `records.update_application`, `archive_event`의 jobs 등록)을 만든다(CPA-64).
  호출 지점은 `replay.handle_event`(done 뒤)와 `app/backend.py` `LocalBackend._traced`(start·resume 뒤마다).
  그래서 `session._step`의 done 분기에서 바로 지우면 실행 기록·지원 단계 갱신이 조용히 사라진다(예외를 삼키므로 테스트가 안 잡을 수 있음).
- CPA-77 거절 재개: 거절은 승인 대기 중(pending 파일 있음)인 같은 thread를 `Command(resume=...)`로 이어 가는 것이라 지울 대상이 아니다.
  끝난 뒤의 거절 기억은 `my/rejections.md`(executor)와 판단 로그 승인 줄에 있고, `guard.py`도 rejections.md만 읽는다. 체크포인트를 쓰지 않는다.
- CPA-58 재시도: 실패하면 `_fallback_defer`가 판단 로그에 DEFER를 남기고, 재검토는 `start_event`로 새 thread를 만든다. 옛 thread는 다시 안 쓴다.
  단 `start_event`가 예외로 끝나면 thread_id가 호출자에게 돌아오지 않아, "done일 때 그 thread를 지운다"만으로는 실패한 thread가 남는다.
  `resume_event` 도중 예외면 pending 파일이 남으므로 그 thread는 승인 대기로 보고 남긴다(지금 동작 유지).
- 평가(`src/evals/record.py`)는 시나리오마다 `InMemorySaver` 하나를 모든 단계에 같이 쓴다. sqlite가 아니다.
  `agent.scenarios`(E01–E14)는 checkpointer를 안 넘겨 임시 workspace의 sqlite를 쓴다.
- langgraph API (설치본 langgraph-checkpoint 4.4.0, -sqlite 3.2.0): `BaseCheckpointSaver.delete_thread(thread_id)`가
  `SqliteSaver`(checkpoints·writes 두 테이블에서 DELETE)와 `InMemorySaver` 모두에 있다. thread 목록은 공통 `list(None)`으로 얻는다.
  서브에이전트 체크포인트도 같은 thread_id(다른 checkpoint_ns)로 저장되므로 함께 지워진다(구현 때 테스트로 확인).
- sqlite 파일 크기는 DELETE만으로 줄지 않는다(VACUUM 필요). 완료 기준은 thread 수라서 이번 범위 밖으로 둔다.

## Idea
thread 정리 함수 하나를 `src/agent/session.py`에 두고, "이 이벤트에 대한 체크포인트를 더 읽을 사람이 없는 시점"에 부른다.
그 시점은 `record_trace` 뒤다. 남길 thread의 기준은 `logs/pending/*.json`의 `thread_id`(승인 대기 목록, 이미 있는 파일)다.
`build.py`의 `build_agent` docstring과 `checkpointer` 기본값 주석에 "MemorySaver는 테스트·단일 프로세스용, 앱·재생은 session.sqlite_checkpointer"를 적는다.

## Option A — done 이벤트의 thread만 그 자리에서 지움 (최소안)
- 접근: `session.forget_thread(checkpointer, thread_id)`(= `delete_thread`) 추가. `replay.handle_event`에서 `record_trace` 뒤 status가 done이면 부르고,
  `LocalBackend._traced`에서도 `record_trace` 뒤 status가 done이면 부른다. 실패(`_fallback_defer`) 경로는 건드리지 않는다.
- 예상 효과: baseline 필요 없는 thread 4/5 → 0/5. 단 모델 오류로 끝난 이벤트(CPA-58 fallback)의 thread는 남는다(thread_id를 모름).
- 실질 이점: 통제·추적 10(승인 대기 상태만 남아 무엇이 대기 중인지 체크포인트와 pending이 일치), 장기 운용 안정성.
- 비용·리스크: 1–2시간. 호출 지점이 둘이라 새 호출자(메일 워커 등)가 생기면 빠뜨릴 수 있다. 오류 thread·이 변경 전에 쌓인 thread는 영원히 남아 완료 기준을 엄밀히는 못 맞춘다.

## Option B — pending에 없는 thread를 모두 지우는 청소 함수 (균형안)
- 접근: `session.prune_checkpoints(workspace, checkpointer)`:
  `keep = {pending thread_id}`, `{c.config["configurable"]["thread_id"] for c in checkpointer.list(None)} - keep`을 `delete_thread`.
  `session._LOCK` 안에서 돈다(실행 중인 thread를 지우지 않게). 부르는 곳: `replay.handle_event` 끝(성공·`_fallback_defer` 모두, `record_trace` 뒤),
  `LocalBackend._traced` 끝. 멱등이라 여러 번 불려도 된다.
  ```python
  def prune_checkpoints(workspace: Path, checkpointer: Any = None) -> int:
      """Delete every checkpoint thread that is not awaiting approval. Returns the number deleted."""
  ```
- 예상 효과: baseline 4/5 → 0/5, 오류로 끝난 이벤트·이전에 쌓인 thread까지 0. 평형 상태에서 DB에는 승인 대기 thread만 있으므로 `list(None)` 비용도 작다.
- 실질 이점: A와 같고, 완료 기준("승인 대기 thread만")을 경로와 무관하게 맞춘다. 기존 사용자 workspace의 쌓인 DB도 첫 실행에 정리된다.
- 비용·리스크: 2–3시간. 같은 workspace를 두 프로세스(CLI 재생 + 앱)가 동시에 쓰면 `_LOCK`이 프로세스 안에서만 잡혀 상대의 실행 중 thread를 지울 수 있다
  → 지금도 두 프로세스 동시 실행은 workspace 파일 충돌로 지원하지 않는 구성이라 "알려진 한계"로 적는다. `list(None)`이 첫 실행에서 큰 DB를 전부 역직렬화한다(한 번뿐).

## Option C — session이 thread 수명을 끝까지 맡음 (고성능안)
- 접근: `session._step`의 done 분기에서 이미 읽은 `snap.values`로 실행 기록(`trace.summarize`·`write_trace`)을 만들고 결과에 `trace`를 담은 뒤
  thread를 지운다. `_start`·`_resume`은 `try/finally`로 예외 때도 pending 파일이 없으면 thread를 지운다.
  `replay.record_trace`·`LocalBackend._traced`는 체크포인트를 다시 읽지 않고 `res["trace"]`를 쓴다.
- 예상 효과: baseline 4/5 → 0/5. 체크포인트를 done 뒤에 읽는 코드가 사라져 "지운 thread를 누가 읽는가" 문제가 구조적으로 없어진다.
- 실질 이점: A·B와 같고, 새 호출자(메일 워커)가 생겨도 session만 부르면 정리된다.
- 비용·리스크: 반나절+. 세션 결과 dict에 필드가 늘고(`trace`) CPA-64 실행 기록 흐름과 앱 `_traced`를 같이 고친다.
  `session.py`·`app/backend.py`는 다른 팀원 담당이라 동의가 필요하다. 12/20 마감 전 리뷰 왕복 위험.

## Recommendation
Option B. 완료 기준이 "승인 대기 thread만 남음"이라 오류로 끝난 이벤트(CPA-58 fallback)와 이전에 쌓인 thread까지 지워야 하는데,
A는 그것을 못 하고 C는 같은 결과에 고칠 곳이 많다. B는 함수 하나 + 호출 두 곳이고, `record_trace` 뒤에 부르면 CPA-64 실행 기록을 깨지 않는다.

## Verify
- [x] 세 옵션이 실제로 다른 접근이다 (A: done 이벤트 하나를 그 자리에서 지움 / B: pending 기준 청소 / C: 수명을 session으로 옮기고 체크포인트 재조회 제거)
- [x] 정답이 하나인 판정은 코드가 한다: 해당 없음(판단 로직 변경 없음, 정리는 코드)
- [x] 모든 판단에 근거 파일 경로가 남는다: 판단 로그·`logs/runs/`는 그대로. `record_trace` 뒤에 지우는 순서를 테스트로 고정한다
- [x] 외부 행동은 승인 없이 실행되지 않는다: 승인 대기(pending) thread는 지우지 않으므로 재개 경로 그대로
- [x] 공통 형식을 깨지 않는다: Decision·판단 로그·workspace 파일 형식 변경 없음. 체크포인트 DB는 공통 형식이 아님. (C는 세션 결과 dict에 필드 추가)
- [x] 측정 방법: 새 pytest — sqlite checkpointer + 가짜 모델로 ACT 승인·ACT 거절·SILENT·DEFER·모델 오류(fallback)·승인 대기 이벤트를 처리한 뒤
      `SELECT DISTINCT thread_id FROM checkpoints` == pending thread 집합, 그리고 `logs/runs/<id>.json`이 그대로 생기는지 확인.
      기존 `test_session.py`(특히 `test_waiting_survives_restart`)·`test_replay.py`·`test_records.py` 통과.
      장기 시나리오: L1은 `InMemorySaver`를 쓰므로 sqlite로 보려면 checkpointer를 넘겨 다시 돌려야 한다(모델 비용, 사용자 결정). 기본은 가짜 모델 장기 재생 테스트로 대신한다
- [x] 마감(Linear 12/20, 최종 12/21 20:00) 안에 끝난다 (B 2–3시간)
- [x] 더 단순한 대안을 검토했다: A가 더 단순하지만 오류 thread가 남아 완료 기준을 못 맞춤. "아무것도 안 하고 파일을 가끔 지움"은 승인 대기까지 지워 CPA-40 위반
리뷰: 

## Decision
- 옵션 B (2026-12-18, Addie Lee). 완료 기준 "승인 대기 thread만 남음"을 오류로 끝난 이벤트·이전에 쌓인 thread까지 맞추는 안.
  `record_trace` 뒤에 부르는 순서를 지킨다(먼저 지우면 logs/runs·intake 사실·지원 단계 갱신·jobs 등록이 조용히 사라짐).

## Result
- 구현
  - `src/agent/session.py` `prune_checkpoints(workspace, checkpointer=None) -> int`: `_LOCK` 안에서 `checkpointer.list(None)`의 thread 중
    `logs/pending/*.json`의 `thread_id`에 없는 것을 `delete_thread`. 지운 수를 돌려준다. 멱등.
  - `src/agent/replay.py` `handle_event`: 본문을 `_run`으로 옮기고 `finally`에서 `prune`(실패를 삼키는 래퍼) 호출.
    성공 경로는 `record_trace` 뒤, `_fallback_defer`(예외·Decision 없음) 경로도 정리된다. 같은 원문 사전 차단(`by=gate`)은 체크포인트를 만들지 않아 부르지 않음.
  - `app/backend.py` `LocalBackend._traced`: `record_trace` 뒤 `replay.prune` 호출 (start·resume 모두).
  - `src/agent/build.py`: `checkpointer` 기본 `MemorySaver`는 테스트·한 프로세스 안 실험용, 앱·재생은 `session.sqlite_checkpointer`라고 docstring·주석에 적음.
- 테스트 `tests/test_prune_checkpoints.py` (가짜 그래프 + `session._new_sqlite_checkpointer`, 모델 호출 없음) 5개 추가
  - ACT 승인·ACT 거절·SILENT·DEFER·예외(fallback DEFER)·승인 대기 1건 → sqlite `checkpoints ∪ writes`의 thread = 승인 대기 thread 하나.
    ACT·SILENT·DEFER 4건의 `logs/runs/<id>.json`이 그대로 생김. `prune_checkpoints` 두 번 더 불러도 0건.
  - 정리 뒤에도 승인 대기 thread가 재개되어 ACT로 끝나고, 그 뒤 정리하면 0개.
  - `LocalBackend.judge`/`resume` 경로도 기록 뒤 정리됨(대기 중엔 그 thread만, 재개 뒤엔 0개).
  - 서브에이전트: `create_deep_agent` + 가짜 모델로 `task` 호출 → 체크포인트가 부모와 같은 thread_id, 비어 있지 않은 checkpoint_ns로 저장됨을 확인.
    `delete_thread` 한 번에 함께 지워짐.
- 측정 (오프라인, 가짜 모델, 위 6건 혼합): 정리 전 thread **6개(필요 없는 것 5/6)** → 정리 뒤 **1개(승인 대기만, 0/1)**.
  (plan의 baseline 5건에 예외 이벤트 1건을 더함. 예외 thread도 체크포인트가 남는 것을 확인했고 지워짐.)
- `PYTHONPATH=src pytest -q`: **551 passed** (새 테스트 5개 포함).
- 확인 못 한 것: 실제 모델로 장기 시나리오(L1)를 sqlite checkpointer로 돌린 thread 수 측정은 하지 않음 — 평가 실행기(`evals.record`)는 `InMemorySaver`를 써서 sqlite 경로를 타지 않고, 정리 동작은 모델 출력과 무관해 가짜 모델 테스트로 같은 경로를 확인함.
  sqlite 파일 크기는 DELETE만으로 줄지 않음(VACUUM 범위 밖). 두 프로세스가 같은 workspace를 동시에 쓰는 구성은 알려진 한계(`_LOCK`은 프로세스 안에서만).

