"""에이전트 도구 목록 (CPA-7·CPA-41, Addie 담당).

build.py는 이 TOOLS를 그대로 가져다 쓴다. 도구 명세(CPA-41)에 맞춰 채운다.
이름이 send_reply, add_calendar_event, submit_application인 도구는
build.py가 자동으로 사람 승인(interrupt_on) 대상으로 묶는다.
"""

TOOLS: list = []
