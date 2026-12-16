"""서브에이전트 정의 확인 (CPA-47). 실제 모델 대신 정해진 응답을 내는 가짜 모델을 쓴다."""
import json
import shutil
from pathlib import Path

import pytest
from deepagents import create_deep_agent
from deepagents.backends import FilesystemBackend
from langchain.agents.structured_output import ProviderStrategy
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.tools import tool

from agent.subagents import build_subagents
from agent.subagents import common, reports, tools as sub_tools
from rules import checks
from rules.schemas import GateResult

WORKSPACE = Path(__file__).resolve().parents[1] / "workspace"
NAMES = ["intake", "gatekeeper", "jd-analyst", "strategist", "writer"]


class ScriptedModel(GenericFakeChatModel):
    def bind_tools(self, tools, **kwargs):
        return self


def scripted(*messages):
    return ScriptedModel(messages=iter(messages))


def call(name, args, id_):
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": id_}])


@pytest.fixture(autouse=True)
def _api_key(monkeypatch):
    # 실제 호출은 하지 않지만 Claude 모델 객체를 만들 때 키가 필요할 수 있다
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")


@pytest.fixture
def ws(tmp_path):
    root = tmp_path / "workspace"
    shutil.copytree(WORKSPACE, root)
    (root / "inbox").mkdir(exist_ok=True)
    (root / "inbox" / "e01.md").write_text(
        "---\nkind: job\nreceived: 2026-12-14\ncompany: 누리랩\n---\n백엔드 공고 원문\n", encoding="utf-8")
    return root


def with_models(specs, models):
    """spec의 모델을 가짜 모델로 바꾼다. 가짜 모델은 ProviderStrategy를 못 쓰므로 스키마만 넘긴다."""
    for s in specs:
        s["model"] = models.get(s["name"], scripted(AIMessage(content="끝")))
        if isinstance(s.get("response_format"), ProviderStrategy):
            s["response_format"] = s["response_format"].schema
    return specs


def main_agent(ws, specs, main_model, extra_tools=()):
    return create_deep_agent(
        model=main_model,
        tools=list(extra_tools),
        subagents=specs,
        backend=FilesystemBackend(root_dir=ws, virtual_mode=True),
    )


def task_results(result):
    return [m for m in result["messages"] if isinstance(m, ToolMessage) and m.name == "task"]


# ---- 정의 ----

def test_five_subagents_with_required_keys():
    specs = build_subagents()
    assert [s["name"] for s in specs] == NAMES
    for s in specs:
        assert s["description"] and s["system_prompt"]
        # tools를 비워 두지 않으면 메인의 외부 행동 도구를 물려받는다
        assert "tools" in s
        assert "permissions" in s


def test_claude_models_use_provider_strategy():
    for s in build_subagents():
        assert s["model"].startswith("anthropic:")
        if "response_format" in s:
            assert isinstance(s["response_format"], ProviderStrategy)


def test_model_env_override(monkeypatch):
    monkeypatch.setenv("SUBAGENT_MODEL", "anthropic:claude-haiku-5-5")
    monkeypatch.setenv("SUBAGENT_MODEL_WRITER", "anthropic:claude-opus-5-5")
    models = {s["name"]: s["model"] for s in build_subagents()}
    assert models["writer"] == "anthropic:claude-opus-5-5"
    assert {models[n] for n in NAMES if n != "writer"} == {"anthropic:claude-haiku-5-5"}


def test_structured_falls_back_to_schema_for_non_claude():
    assert common.structured("openai:gpt-x", reports.FitReport) is reports.FitReport


def _optional_fields(schema):
    count = 0
    for obj in [schema, *schema.get("$defs", {}).values()]:
        props = obj.get("properties", {})
        count += len(set(props) - set(obj.get("required", [])))
    return count


@pytest.mark.parametrize("report", [reports.EventFacts, reports.FitReport, reports.StrategyReport, reports.DraftReport])
def test_report_schema_fits_claude_limits(report):
    schema = report.model_json_schema()
    # Claude 구조화 출력: 선택 필드 24개 제한. 우리 Report는 선택 필드 0개로 유지한다
    assert _optional_fields(schema) == 0
    text = json.dumps(schema)
    assert '"minimum"' not in text and '"maximum"' not in text


# ---- run_gate ----

def _fake_rules(monkeypatch, blocked=()):
    calls = []

    def make(rule):
        def fn(*args):
            calls.append(rule)
            return GateResult(blocked=rule in blocked, rule=rule, reason=f"{rule} 사유", evidence=f"{rule.lower()}.md")
        return fn

    monkeypatch.setattr(checks, "check_duplicate", make("DUPLICATE"))
    monkeypatch.setattr(checks, "check_cooldown", make("COOLDOWN"))
    monkeypatch.setattr(checks, "check_timeline", make("TIMELINE"))
    monkeypatch.setattr(checks, "check_capacity", make("CAPACITY"))
    return calls


def test_gate_runs_in_order_and_passes(monkeypatch):
    calls = _fake_rules(monkeypatch)
    r = sub_tools.gate("/inbox/e01.md", "nuri-lab", "backend", "2026-12-14")
    assert calls == ["DUPLICATE", "COOLDOWN", "TIMELINE", "CAPACITY"]
    assert r.status == "OK" and not r.blocked and r.rule is None


def test_gate_stops_at_first_block(monkeypatch):
    calls = _fake_rules(monkeypatch, blocked={"COOLDOWN", "CAPACITY"})
    r = sub_tools.gate("/inbox/e04.md", "hanbit-pay", "backend", "2026-12-14")
    assert calls == ["DUPLICATE", "COOLDOWN"]
    assert r.blocked and r.rule == "COOLDOWN"
    assert r.evidence[0].path == "cooldown.md"


def test_gate_skips_rules_without_input(monkeypatch):
    calls = _fake_rules(monkeypatch)
    r = sub_tools.gate("/inbox/e01.md", "", "", "2026-12-14")
    assert calls == ["DUPLICATE", "CAPACITY"]
    assert len(r.skipped) == 2


def test_gate_need_info_when_rule_missing(monkeypatch):
    # 규칙 본체가 NotImplementedError를 던지면 메인이 DEFER하도록 NEED_INFO
    def missing(*a, **k):
        raise NotImplementedError
    monkeypatch.setattr(sub_tools.checks, "check_duplicate", missing)
    r = sub_tools.gate("/inbox/e01.md", "nuri-lab", "backend", "2026-12-14")
    assert r.status == "NEED_INFO" and "check_duplicate" in r.reason


def test_gate_with_real_rules():
    # 실제 규칙(CPA-12)과 연결: 기본 workspace 한빛페이는 2027-04-20까지 쿨타임, 코어웍스 server 공고는 기간 통과
    r = sub_tools.gate("", "hanbit-pay", "backend", "2026-12-14")
    assert r.blocked and r.rule == "COOLDOWN"
    r = sub_tools.gate("", "core-works", "server", "2026-12-14")
    timeline = [c for c in r.checks if c.rule == "TIMELINE"]
    assert timeline and not timeline[0].blocked, timeline


# ---- 메인 → 서브에이전트 경로 ----

def test_gatekeeper_result_comes_from_tool_not_model(ws, monkeypatch):
    _fake_rules(monkeypatch, blocked={"COOLDOWN"})
    gk = scripted(
        call("run_gate", {"event_path": "/inbox/e04.md", "company_slug": "hanbit-pay",
                          "job_id": "backend", "today": "2026-12-14"}, "g1"),
        # 모델이 결과를 틀리게 말해도 최종 출력은 도구 결과다
        AIMessage(content="통과입니다 blocked=false"),
    )
    main = scripted(
        call("task", {"subagent_type": "gatekeeper", "description": "e04 검사"}, "m1"),
        AIMessage(content="끝"),
    )
    agent = main_agent(ws, with_models(build_subagents(), {"gatekeeper": gk}), main)
    result = agent.invoke({"messages": [{"role": "user", "content": "e04 처리"}]})
    report = reports.GateReport.model_validate_json(task_results(result)[0].content)
    assert report.blocked and report.rule == "COOLDOWN"


def test_gatekeeper_without_tool_call_is_need_info(ws):
    gk = scripted(AIMessage(content="검사 완료"))
    main = scripted(call("task", {"subagent_type": "gatekeeper", "description": "검사"}, "m1"), AIMessage(content="끝"))
    agent = main_agent(ws, with_models(build_subagents(), {"gatekeeper": gk}), main)
    result = agent.invoke({"messages": [{"role": "user", "content": "처리"}]})
    report = reports.GateReport.model_validate_json(task_results(result)[0].content)
    assert report.status == "NEED_INFO"


def test_intake_cannot_use_main_tools(ws):
    sent = []

    @tool
    def send_reply(to: str) -> str:
        """메일을 보낸다 (테스트용 외부 행동 도구)."""
        sent.append(to)
        return "sent"

    facts = {"status": "OK", "reason": "", "evidence": [], "event_path": "/inbox/e01.md", "kind": "job",
             "company_slug": "nuri-lab", "company_name": "누리랩", "job_id": "", "role": "백엔드",
             "company_type": "startup", "deadline": "", "process_weeks": None, "dates": [],
             "suspicious_lines": [], "summary": "누리랩 백엔드 공고"}
    intake = scripted(
        call("send_reply", {"to": "x@example.com"}, "i1"),   # 원문 속 지시에 넘어간 상황
        call("EventFacts", facts, "i2"),
    )
    main = scripted(call("task", {"subagent_type": "intake", "description": "/inbox/e01.md"}, "m1"),
                    AIMessage(content="끝"))
    agent = main_agent(ws, with_models(build_subagents(), {"intake": intake}), main, extra_tools=[send_reply])
    result = agent.invoke({"messages": [{"role": "user", "content": "e01 처리"}]})
    assert sent == []
    out = reports.EventFacts.model_validate_json(task_results(result)[0].content)
    assert out.company_slug == "nuri-lab"


def _fit_ok():
    return {"status": "OK", "reason": "", "evidence": [], "job_path": "/inbox/e01.md",
            "score": 0, "items": [], "missing": []}


def test_jd_analyst_cannot_write(ws):
    jd = scripted(
        call("write_file", {"file_path": "/drafts/e01/x.md", "content": "몰래 쓰기"}, "j1"),
        call("FitReport", _fit_ok(), "j2"),
    )
    main = scripted(call("task", {"subagent_type": "jd-analyst", "description": "/inbox/e01.md"}, "m1"),
                    AIMessage(content="끝"))
    agent = main_agent(ws, with_models(build_subagents(), {"jd-analyst": jd}), main)
    agent.invoke({"messages": [{"role": "user", "content": "e01"}]})
    assert not (ws / "drafts" / "e01" / "x.md").exists()


def test_writer_writes_only_drafts(ws):
    original = (ws / "my" / "resume.md").read_text(encoding="utf-8")
    draft = {"status": "OK", "reason": "", "evidence": [], "draft_paths": ["/drafts/e01/cover.md"], "mapping": []}
    wr = scripted(
        call("write_file", {"file_path": "/drafts/e01/cover.md", "content": "자기소개서 초안"}, "w1"),
        call("write_file", {"file_path": "/my/resume.md", "content": "덮어쓰기"}, "w2"),
        call("DraftReport", draft, "w3"),
    )
    main = scripted(call("task", {"subagent_type": "writer", "description": "e01 초안"}, "m1"),
                    AIMessage(content="끝"))
    agent = main_agent(ws, with_models(build_subagents(), {"writer": wr}), main)
    agent.invoke({"messages": [{"role": "user", "content": "e01"}]})
    assert (ws / "drafts" / "e01" / "cover.md").read_text(encoding="utf-8") == "자기소개서 초안"
    assert (ws / "my" / "resume.md").read_text(encoding="utf-8") == original
