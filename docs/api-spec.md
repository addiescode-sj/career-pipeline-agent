# 백엔드 API 명세 (CPA-50)

화면이 에이전트를 실행하고 승인·수정·거절을 보내는 HTTP API입니다. FastAPI로 만들었고, DB 없이 workspace 파일(`docs/workspace-spec.md`)을 `wsformat.load`로 읽습니다. 승인 대기 상태만 SQLite(`logs/checkpoints.sqlite`)에 둡니다.
서버를 띄우면 `/docs`(Swagger UI)와 `/openapi.json`에서 같은 내용을 볼 수 있습니다.

## 1. 실행

```bash
pip install -e ".[api,dev]"          # conda: environment.yml 에 api 포함
uvicorn api.app:app --app-dir src --reload
```

| 환경 변수 | 기본값 | 뜻 |
|---|---|---|
| `CPA_WORKSPACE` | 저장소 `workspace/` | 읽고 쓸 workspace |
| `AGENT_MODEL` | build.py 기본값 | `provider:model` |
| `CORS_ORIGINS` | localhost 3000·5173·8501 (127.0.0.1 포함) | 화면 주소, 쉼표로 여러 개 |

전제: 한 사람이 자기 PC에서 쓰는 로컬 앱이라 인증이 없습니다. 외부에 띄우려면 인증을 따로 붙여야 합니다.

에이전트는 `agent.build.build_agent(workspace=, checkpointer=, response_format=Decision)`로 만듭니다(CPA-6, PR #3). 모델 설정은 `.env`의 `AGENT_MODEL`·API 키를 따릅니다.

## 2. 핵심 흐름: 실행 → 승인 대기 → 결정 → 재개

```
POST /api/events                 inbox/<event-id>.md 저장 (InboxEvent frontmatter + 원문)
POST /api/events/{id}/run        → status: done              (승인할 행동 없음)
                                 → status: waiting_approval  (approvals[] 를 승인 카드로 보여 줌)
POST /api/approvals/{id}         → 다시 waiting_approval 이면 반복, done 이면 끝
```

- 외부 행동(`send_reply`·`add_calendar_event`·`submit_application`, CPA-40)은 `interrupt_on`으로 멈춰 있다가 `/api/approvals`를 거쳐야만 재개됩니다. 승인을 건너뛰는 엔드포인트는 없습니다.
- 대기 중인 요청 **전부**에 결정을 보내야 합니다. 하나라도 빠지거나 형식이 틀리면 422이고 아무것도 실행하지 않습니다.
- 대기 상태는 `logs/pending/<event-id>.json` + `logs/checkpoints.sqlite`에 남아서, 서버를 다시 켜도 이어 갈 수 있습니다.
- 실행·재개는 한 번에 하나씩 돕니다(서버 안 잠금). 이미 승인 대기 중인 이벤트를 다시 run 하면 409입니다.
- 이 API는 판단을 하지 않습니다. 침묵 규칙은 gatekeeper(`rules.checks`) 몫입니다.
- 외부 행동은 `agent.executor`(CPA-30)가 합니다. 승인 카드를 띄울 때 `executor.snapshot`으로 초안 sha256을 `logs/pending/<id>.json`의 `snapshots`에 저장하고, 재개 직전 `executor.apply`가 재검증·모의 실행(`outbox/actions.jsonl`, 캘린더, 지원 기록)합니다. 재검증에 실패한 결정은 `reject`로 바뀌어 에이전트에 넘어가고, 사람이 거절한 행동은 `my/rejections.md`에 기록됩니다. 결과는 `history`의 각 항목 `result`(executed·refused·rejected)에 남습니다.

### 실행 결과 (`run`·`approvals/{id}` 공통)

```json
{
  "status": "waiting_approval",
  "event": "inbox/e07.md",
  "event_id": "e07",
  "thread_id": "e07-3f2a9c1d",
  "approvals": [
    {"index": 0, "name": "send_reply",
     "args": {"to": "recruit@core-works.example", "draft_path": "/drafts/e07/reply.md"},
     "description": "..."}
  ],
  "decision": null,
  "history": []
}
```

- `done`이면 `decision`에 `Decision`(`rules/schemas.py`: decision·rule·summary·evidence·draft_paths·revisit_at)이 들어갑니다.
- `history`는 지금까지 보낸 결정(도구 이름 + approve/edit/reject)입니다.

### 결정 보내기 `POST /api/approvals/{event_id}`

```json
{"decisions": {
  "0": {"type": "approve"},
  "1": {"type": "edit", "args": {"title": "코어웍스 1차 면접", "start": "2026-12-18 15:00"}},
  "2": {"type": "reject", "message": "이 회사는 보류"}
}}
```

- 키는 `approvals[].index`입니다.
- `edit`은 고친 인자 **전체**를 보냅니다. deepagents에는 `{"type": "edit", "edited_action": {"name", "args"}}`로 넘어갑니다.
- `reject`의 `message`는 에이전트에 전달됩니다. 거절 기록(`my/rejections.md`)은 replay·도구 몫입니다(CPA-30).

### 새 이벤트 `POST /api/events`

```json
{"event_id": "e07",
 "meta": {"kind": "mail", "received": "2026-12-14", "company": "코어웍스",
          "sender": "recruit@core-works.example", "subject": "[코어웍스] 서류 합격 안내"},
 "body": "1차 면접 일정을 회신 부탁드립니다."}
```

`meta`는 `InboxEvent` 스키마 그대로입니다(모르는 필드는 422). 공고는 `kind: job`과 `title`을 씁니다.

## 3. 엔드포인트

| 메서드 | 경로 | 하는 일 | 읽는·쓰는 파일 | 오류 |
|---|---|---|---|---|
| GET | `/api/health` | 서버·workspace·모델 | | |
| GET | `/api/profile` | 목표 | `my/goal.md` | 422 형식 |
| PUT | `/api/profile/goal` | 목표 바꾸기(`Goal` 필드만, 검증 후 저장) | `my/goal.md` | 422 |
| POST | `/api/events` | 새 이벤트 저장 | `inbox/<id>.md` | 409 있음, 422 |
| GET | `/api/events` | 처리 전 이벤트 목록 | `inbox/*.md` | |
| POST | `/api/events/{id}/run` | 판단 실행 | 에이전트, `logs/pending/` | 404, 409 대기 중, 503 에이전트 미구현 |
| GET | `/api/approvals` | 승인 대기 목록(승인함) | `logs/pending/*.json` | |
| POST | `/api/approvals/{id}` | 결정 보내고 재개 | 에이전트 | 404 대기 없음, 422 |
| GET | `/api/decisions?decision=` | 판단 기록 | `logs/decisions.jsonl` | |
| GET | `/api/drafts/{id}` | 초안 파일과 본문 | `drafts/<id>/` | 422 |
| GET | `/api/calendar?today=` | 이번 주 일정·부하·한도 | `calendar/<YYYY>-W<ww>.md`, `my/goal.md` | 422 |
| GET | `/api/companies` | 회사·공고·지원 | `companies/*/` | 422 |
| GET | `/api/applications` | 지원 현황 한 줄씩 | `companies/*/applications/*.md` | 422 |

오류 본문은 FastAPI 기본값 `{"detail": "..."}`입니다.

## 4. 화면 매핑 (CPA-24·25·43)

| 화면 | 부르는 API |
|---|---|
| 타임라인(ACT/DEFER/SILENT, 사유, 근거) | `GET /api/decisions` |
| 승인 카드(무엇을, 근거, 초안, 승인·수정·거절) | `GET /api/approvals` + `GET /api/drafts/{id}` → `POST /api/approvals/{id}` |
| 새 메일·공고 넣기(데모) | `POST /api/events` → `POST /api/events/{id}/run` |
| 목표·주간 여력 | `GET/PUT /api/profile`, `GET /api/calendar` |
| 회사·지원 현황 | `GET /api/companies`, `GET /api/applications` |

## 5. 다른 작업과 맞출 것

- `logs/decisions.jsonl` 한 줄 형식(CPA-4): 지금은 최소 기록(ts·event·thread_id·Decision 필드)을 씁니다. 확정되면 replay의 기록 함수로 바꿉니다.
- 처리 끝난 이벤트를 회사 폴더로 옮기기·`seen.jsonl` 쓰기: replay(CPA-8) 몫이라 이 API는 하지 않습니다.
- 승인 직전 재검증(초안 sha, 받는 사람, 일정 충돌): 도구·Action Executor(CPA-30·40) 몫입니다.
- 이벤트 첫 메시지 문구는 `src/agent/prompts.py`의 `EVENT_MESSAGE`입니다.
