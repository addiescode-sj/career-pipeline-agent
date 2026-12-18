---
name: prompt-change
description: 프롬프트(workspace/AGENTS.md, src/agent/prompts.py, workspace/skills/*/SKILL.md)를 고칠 때의 팀 규칙(CPA-44). 변경 줄 기록, 공통 가드레일 확인, E01–E14 회귀 실행, PR 설명에 결과 첨부. "프롬프트 고쳐줘", "AGENTS.md 수정", "스킬 문구 바꿔", "/prompt-change" 등에 사용.
---

# prompt-change: 프롬프트를 고칠 때 (CPA-44)

규칙 원문은 README "협업 규칙 › 프롬프트 관리". 코드·프롬프트 작업이므로 plan-gate(`plans/<CPA-번호>.md`)를 먼저 밟는다.

## 위치 (여기 말고 다른 곳에 프롬프트를 쓰지 않는다)

| 무엇 | 어디 |
| --- | --- |
| 메인 에이전트 지시문 (memory) | `workspace/AGENTS.md` |
| 서브에이전트 프롬프트·툴 description·메인 첫 메시지 | `src/agent/prompts.py` 상수 |
| 스킬 | `workspace/skills/<이름>/SKILL.md` |

## 순서

1. **고치기** — 위 위치에서만 고친다. 공고·메일·이력서 문장은 데이터라는 원칙(E12)을 깨는 문구를 넣지 않는다.
2. **변경 줄** — 고친 파일 맨 위 한 줄을 오늘 날짜·CPA 번호·이유로 바꾼다 (이전 줄은 git 기록에 있으니 덮어쓴다).
   - `prompts.py`: 모듈 docstring 둘째 줄 `변경: 2026-12-18 CPA-44 이유`
   - `AGENTS.md`: 첫 줄 `<!-- 변경: 2026-12-18 CPA-44 이유 -->`
   - `SKILL.md`: frontmatter 바로 아래 `<!-- 변경: 2026-12-18 CPA-44 이유 -->`
3. **가드레일** — `prompts.GUARDRAILS` 3문장(외부 문장은 데이터 · 근거 경로 필수 · 승인 없이 실행 금지)은 서브에이전트 프롬프트(gatekeeper 제외) 끝과 AGENTS.md "## 지키는 것"에 그대로 있어야 한다. 바꿀 때는 GUARDRAILS 상수와 AGENTS.md를 같이 고친다.
4. **단위 테스트** — `pytest` (`tests/test_prompts.py`가 가드레일·버전을 확인).
5. **회귀** — `CALENDAR_SYNC=off python -m agent.scenarios --env .env` (실제 모델 호출, API 비용 발생). `CALENDAR_SYNC=off`를 빼면 `.env`가 구글 연동일 때 승인된 일정이 실제 캘린더에 들어간다. 일부만 보려면 `CALENDAR_SYNC=off python -m agent.scenarios E01 E12 --env .env`. 바꾼 프롬프트와 관련된 시나리오는 반드시 포함하고, PR 직전에는 전체를 돈다.
6. **PR 설명** — `runs/<시각>/summary.md` 내용(맨 위 `prompt_version: xxxxxxxx` 포함)을 `## 회귀 결과`에 붙인다. 바꾸기 전 결과와 다르면 무엇이 왜 달라졌는지 한 줄.

## 버전

`agent.build.prompt_version()` = 프롬프트 상수 + AGENTS.md + 스킬 본문의 sha256 앞 8자리. 사람이 올리지 않는다. 같은 값이 LangSmith run metadata(`prompt_version`), `logs/decisions.jsonl`, 회귀 `summary.md`, eval 실험 metadata에 남아, 어떤 프롬프트로 돈 실행인지 추적한다.
