"""서브에이전트 목록 (CPA-7·CPA-41, Addie 담당).

gatekeeper, jd-analyst, strategist, writer를 deepagents의 SubAgent 형식
(name, description, system_prompt, tools ...)으로 채운다. build.py가 그대로 가져다 쓴다.
"""

SUBAGENTS: list = []
