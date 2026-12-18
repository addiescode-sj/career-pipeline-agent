"""CPA-44 프롬프트 관리 규칙: 공통 가드레일·프롬프트 버전·hook."""
import json
import subprocess
import sys

import pytest

from agent import build, prompts
from common.paths import REPO, WORKSPACE


@pytest.mark.parametrize("name", ["INTAKE_PROMPT", "JD_ANALYST_PROMPT", "STRATEGIST_PROMPT", "WRITER_PROMPT"])
def test_subagent_prompts_end_with_guardrails(name):
    assert getattr(prompts, name).endswith(prompts.GUARDRAILS)


def test_main_memory_has_guardrails():
    assert prompts.GUARDRAILS in (WORKSPACE / "AGENTS.md").read_text(encoding="utf-8")


def test_prompt_version_tracks_prompt_text(monkeypatch):
    v = build.prompt_version()
    assert len(v) == 8 and v == build.prompt_version()
    monkeypatch.setattr(prompts, "WRITER_PROMPT", prompts.WRITER_PROMPT + "x")
    assert build.prompt_version() != v


@pytest.mark.parametrize("path, fires", [
    ("/r/src/agent/prompts.py", True), ("/r/workspace/AGENTS.md", True),
    ("/r/workspace/skills/fit-scoring/SKILL.md", True), ("/r/src/rules/pace.py", False),
])
def test_hook_fires_only_on_prompt_files(path, fires):
    out = subprocess.run([sys.executable, str(REPO / ".claude/hooks/prompt_change.py")], text=True, capture_output=True,
                         input=json.dumps({"tool_input": {"file_path": path}}), check=True).stdout
    assert bool(out.strip()) == fires
    if fires:
        assert "agent.scenarios" in json.loads(out)["hookSpecificOutput"]["additionalContext"]
