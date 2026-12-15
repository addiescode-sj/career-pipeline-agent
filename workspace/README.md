# workspace (영역: 데이터)

Deep Agent가 `FilesystemBackend(root_dir=workspace, virtual_mode=True)`로 읽고 쓰는 폴더입니다. 에이전트에게는 이 폴더가 `/`로 보입니다.
여기 있는 사람·회사·메일은 모두 가상 데이터입니다. 실제 개인정보는 넣지 않습니다.

형식은 [docs/workspace-spec.md](../docs/workspace-spec.md)를 따르고, 파일을 고친 뒤에는 `python -m wsformat.check`로 확인합니다.

## 폴더별 역할

| 경로 | 역할 | 누가 쓰나 | 에이전트 |
| --- | --- | --- | --- |
| `AGENTS.md` | 메인 에이전트 지시문. 실행마다 memory로 읽힌다 | 사람 | 읽기 |
| `my/` | 지원자 본인: `goal.md`(목표 직무·마감일·주간 한도), `resume.md`(이력서 사실), `essays.md`(자기소개서 원문), `preferences.md`(선호 조건), `rejections.md`(거절한 제안) | 사람, `python -m ingest`, replay | 읽기 |
| `companies/<slug>/` | 회사 하나의 모든 근거: `company.md`(유형·쿨타임), `jobs/`(공고·JD), `applications/`(지원 상태·진행 기록), `mail/`(처리된 메일) | replay, 사람 | 읽기 |
| `inbox/` | 아직 처리하지 않은 새 메일·공고. 이벤트 재생의 입력이며, 처리 후 회사 폴더로 옮겨진다 | 시나리오, 재생 | 읽기 |
| `calendar/` | ISO 주 단위 일정(`2026-W51.md`). 이번 주 부하 계산의 근거 | 사람, 승인된 `add_calendar_event` | 읽기 |
| `skills/` | 쿨타임 표, 전형 기간, 핏 채점 기준, 면접 준비법. 필요할 때만 로드된다 | 사람 | 읽기 |
| `drafts/` | writer가 만든 자기소개서·회신·면접 준비 초안 (`<event-id>/` 단위) | writer 서브에이전트 | 쓰기 (유일) |
| `outbox/` | 사람이 승인한 외부 행동 기록 (데모용 발송, git 제외) | 외부 행동 도구 | 없음 |
| `logs/` | `decisions.jsonl`(이벤트별 판단), `seen.jsonl`(처리한 원문 해시, 중복 판정) (git 제외) | replay | 없음 |
