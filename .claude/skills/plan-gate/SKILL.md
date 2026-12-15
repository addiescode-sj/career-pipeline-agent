---
name: plan-gate
description: 취준 파이프라인 비서 해커톤의 이슈 수행 절차. 코드·프롬프트·스킬·설계 문서를 만들기 전에 사용 — plans/<CPA-ID>.md에 아이디어와 옵션 3개를 쓰고, 검증하고, 사용자에게 옵션을 고르게 한 뒤 구현·측정한다. "CPA-36 하자", "다음 이슈", "구현해줘", "/plan-gate" 등에 사용.
---

# plan-gate: Plan → 3 Options → Verify → Decide → Implement → Measure

절차와 템플릿은 [plans/README.md](../../../plans/README.md), [plans/TEMPLATE.md](../../../plans/TEMPLATE.md)를 따른다.

1. **Pick** — 인자로 받은 CPA 번호의 Linear 이슈를 읽는다 (완료 기준, "제품·UX 기준", 막고 있는 이슈).
2. **Context** — README, 관련 코드·스키마(`src/rules/schemas.py`), 따라야 할 설계 이슈, 직전 plan의 `## Result`를 읽는다.
3. **Plan** — `plans/TEMPLATE.md`를 `plans/<CPA-ID>.md`로 복사해 채운다. 옵션 3개는 실제로 다른 접근이어야 한다.
4. **Verify** — 체크리스트를 실제로 확인하고, `Plan` 서브에이전트에 독립 리뷰(5줄 이내)를 받아 `리뷰:`에 적는다.
5. **Decide** — AskUserQuestion으로 옵션 3개를 제시한다 (추천을 첫 번째, "(Recommended)"). 선택을 `## Decision`에 적고 `status: approved`. **사용자 선택 없이 approved로 바꾸지 않는다.**
6. **Implement** — 고른 옵션 범위만. 범위가 바뀌면 plan을 고치고 다시 Decide. 비자명한 로직엔 pytest.
7. **Measure** — 테스트·E01–E12 회귀 결과를 `## Result`에 적고, plan 파일을 구현과 같은 PR에 넣는다. 커밋·PR 제목 맨 앞에 CPA 번호.
