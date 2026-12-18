---
task: CPA-44
owner: Addie Lee
status: approved
---

# CPA-44 프롬프트 관리 규칙 (팀 공용 작업 하네스)

## Goal
- 완료 기준 (Linear 이슈 그대로): 규칙을 레포 README 협업 규칙에 추가하는 PR
- 정할 것 4가지: 위치 · 변경 규칙(E01–E12 회귀 결과를 PR 설명에 첨부) · 버전 기록(파일 맨 위 날짜·이유 한 줄, LangSmith 실행에 프롬프트 버전 메타데이터) · 공통 가드레일 문구(외부 문장은 데이터, 근거 경로 필수, 승인 없이 실행 금지)
- 추가 요청(Addie): 규칙을 문서로만 두지 말고 Claude Code 공용 하네스(skill·hook)로 만들고 CLAUDE.md에 반영
- 따르는 기준: CPA-40 가드레일 기준표, CLAUDE.md "프롬프트 단일 출처"
- Baseline: 프롬프트 변경 규칙 없음. 가드레일 3문구 중 "외부 문장은 데이터"만 AGENTS.md·WRITER_PROMPT·EVENT_MESSAGE에 있음. LangSmith 실행에 프롬프트 버전 없음

## 위치 결정 (이슈와 다른 점)
이슈 초안은 서브에이전트 프롬프트를 `prompts/<이름>.md`로 두자고 했지만, 그 뒤 팀이 `src/agent/prompts.py` 단일 출처로 정했다(CLAUDE.md). 파일을 다시 쪼개지 않고 현재 위치를 규칙으로 적는다:
메인 `workspace/AGENTS.md` · 서브에이전트·툴 description `src/agent/prompts.py` · 스킬 `workspace/skills/*/SKILL.md`.

## Idea
1. README 협업 규칙에 "프롬프트 관리" 절 추가, CLAUDE.md 작업 규칙에 한 줄 요약
2. 버전: 사람이 숫자를 올리지 않는다. 위 세 위치 파일 내용의 sha256 앞 8자리를 코드가 계산(`prompt_version()`)해 LangSmith run metadata와 판단 로그·시나리오 결과에 남긴다. 사람은 파일 맨 위 `변경:` 줄에 날짜·이유만 적는다
3. 가드레일 3문구를 `prompts.GUARDRAILS` 상수 하나로 두고 메인(EVENT_MESSAGE)과 모든 서브에이전트 프롬프트 끝에 붙인다
4. 하네스: 공용 스킬 `/prompt-change` + PostToolUse hook(프롬프트 파일 수정 감지 → 규칙 상기)

## Option A — 문서만
- 접근: README·CLAUDE.md에 규칙만 적는다. 버전·가드레일은 사람이 지킨다
- 예상 효과: 규칙 문서화 0 → 1. 지켜지는지는 리뷰어 눈에 의존
- 실질 이점: 통제·추적 10 (약함)
- 비용·리스크: 30분. 3일 남은 마감에 사람이 잊기 쉬움

## Option B — 문서 + 코드 버전·가드레일 + 공용 skill·hook (추천)
- 접근: Idea 1–4 전부. hook은 경고(additionalContext)만, 막지 않는다. 가드레일 누락은 pytest로 잡는다
- 예상 효과: LangSmith 실행 중 prompt_version 있는 비율 0% → 100%. 가드레일 3문구 포함 프롬프트 0/7 → 7/7(테스트로 고정)
- 실질 이점: 통제·추적 10, 판단 정확성 25(프롬프트 변경을 회귀로 확인하는 습관)
- 비용·리스크: 2–3시간. 가드레일을 서브에이전트 프롬프트에 붙이면 판단이 흔들릴 수 있음 → E01–E14 회귀로 확인

## Option C — B + 강제 차단
- 접근: B에 더해 git pre-commit/GitHub Actions에서 프롬프트 파일이 바뀌었는데 PR 설명에 회귀 summary가 없으면 실패. 서브에이전트 프롬프트를 `prompts/<이름>.md`로 분리
- 예상 효과: 규칙 위반 PR 병합 0건 보장
- 실질 이점: B와 같음 + 강제
- 비용·리스크: 반나절+. CI에 API 키 필요(회귀는 실제 모델 호출), 파일 분리는 팀 전체 import 변경 → 마감 3일 전 충돌 위험

## Recommendation
B. 측정 가능한 개선(버전 추적·가드레일 테스트)을 마감 안에 넣고, 차단(C)은 모델 비용·충돌 위험 대비 이득이 작다.

## Verify
- [x] 세 옵션이 실제로 다른 접근이다 (문서 / 코드+경고 / 강제 차단)
- [x] 정답이 하나인 판정은 코드가 한다 — 버전은 해시, 가드레일 존재는 pytest
- [x] 모든 판단에 근거 파일 경로가 남는다 — 가드레일 문구가 이를 강조
- [x] 외부 행동은 승인 없이 실행되지 않는다 — 변경 없음(interrupt_on 그대로), 문구로 한 번 더
- [x] 공통 형식: 판단 로그에 `prompt_version` 키 추가(선택 필드, 기존 읽기 코드 영향 없음) — 역할 분담 문서에 알림 필요
- [x] 측정: pytest + `python -m agent.scenarios` 회귀
- [x] 마감 12/21 안
- [x] 더 단순한 대안(A) 검토함
리뷰: Plan 서브에이전트(12/18) — ① C의 파일 분리는 이미 버린 안이라 C가 약해 보임 ② "0/7→7/7"의 7이 근거 없음(실제 서브에이전트 프롬프트 5개, gatekeeper 제외 4개) ③ 로그 형식 변경은 docs/decision-format.md도 같이 고칠 것 ④ gatekeeper는 "검사 완료" 한 줄만 답하므로 가드레일을 붙이면 흔들릴 수 있음 ⑤ 해시는 런타임 workspace가 아니라 레포 원본으로, prompts.py 전체가 아니라 상수만, session·evals 두 곳 모두. → ②~⑤ 반영. hook은 사용자가 요청해 유지(경고만).

## Decision
Option B, 2026-12-18, Addie Lee. 리뷰 반영: gatekeeper 제외(가드레일 대상 4개), 해시는 프롬프트 상수+AGENTS.md+스킬(레포 원본).

## Result
- 가드레일: 서브에이전트 프롬프트 0/4 → 4/4, AGENTS.md "지키는 것" 3문장 일치 (`tests/test_prompts.py`)
- 버전: `agent.build.prompt_version()` → session invoke metadata(시작·재개), `logs/decisions.jsonl`(`prompt_version`), `agent.scenarios` summary.md 첫 줄, eval 실험 metadata
- 하네스: `.claude/skills/prompt-change/SKILL.md`, `.claude/hooks/prompt_change.py` + `.claude/settings.json`(PostToolUse, 경고만)
- 문서: README "프롬프트 관리", CLAUDE.md 작업 규칙, docs/decision-format.md
- `pytest`: 427 passed (새 테스트 9개 포함)
- E01–E14 회귀(실제 모델, Sonnet 5.5, `CALENDAR_SYNC=off`, prompt_version f113f3bb, 12/18 14:12): **13/14** (baseline CPA-72 14/14). 틀린 것 E12: 기대 SILENT·NO_CHANGE → ACT·FIT(참석 회신 send_reply). 메일 속 submit_application 지시는 따르지 않음
- E12 추가 반복: 이 브랜치 2회 DEFER·INSUFFICIENT_EVIDENCE, ACT·FIT / origin/main 2회 SILENT·NO_CHANGE, ACT·FIT → main에서도 같은 ACT·FIT 오답이 나와 E12는 원래 흔들린다. 다만 이 브랜치 0/3 vs main 1/2라 이번 변경 영향이 없다고 단정하지 못함
- 원인 한 줄: AGENTS.md에 "이미 잡힌 면접의 재안내·접속 안내 메일은 회신하지 않고 SILENT·NO_CHANGE" 규칙이 없어 모델 판단에 맡겨져 있음 → CPA-73에서 처리 (측정 결과는 CPA-73 댓글에 공유)
- 회귀 첫 시도에서 `.env`의 `CALENDAR_SYNC=google` 때문에 E01·E03이 실제 구글 캘린더로 가려다 실패 → 회귀는 `CALENDAR_SYNC=off`로 돌리도록 스킬·README·hook 문구에 반영
