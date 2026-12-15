"""변환 에이전트 배선 확인. 실제 모델 대신 정해진 도구 호출을 내는 가짜 모델을 쓴다."""
import docx
import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from agent.profile_builder import ingest_resume


class ScriptedModel(GenericFakeChatModel):
    def bind_tools(self, tools, **kwargs):
        return self


def test_ingest_resume_writes_md_and_masks_pii(tmp_path):
    d = docx.Document()
    d.add_paragraph("김가상 / 010-1234-5678 / gasang@example.com")
    d.add_paragraph("기술: Python, FastAPI")
    src = tmp_path / "resume.docx"
    d.save(src)

    seen = {}

    model = ScriptedModel(messages=iter([
        AIMessage(content="", tool_calls=[{"name": "read_resume_document", "args": {}, "id": "c1"}]),
        AIMessage(content="", tool_calls=[{"name": "Resume", "id": "c2", "args": {
            "name": "김가상", "skills": ["Python", "FastAPI"]}}]),
    ]))
    original = model._generate

    def spy(messages, *a, **k):
        seen.setdefault("tool_outputs", []).extend(m.content for m in messages if m.type == "tool")
        return original(messages, *a, **k)

    object.__setattr__(model, "_generate", spy)

    out = ingest_resume(src, tmp_path / "resume.md", model=model)

    md = out.read_text(encoding="utf-8")
    assert "# 이력서: 김가상" in md and "- FastAPI" in md
    tool_text = "\n".join(seen["tool_outputs"])
    assert "기술: Python, FastAPI" in tool_text
    assert "010-1234-5678" not in tool_text and "gasang@example.com" not in tool_text


def test_agent_cannot_write_workspace(tmp_path):
    # 에이전트가 workspace 파일을 직접 쓰려 해도 권한 규칙으로 막힌다.
    from agent.profile_builder import WORKSPACE

    d = docx.Document()
    d.add_paragraph("기술: Python")
    src = tmp_path / "resume.docx"
    d.save(src)
    target = WORKSPACE / "my" / "_should_not_exist.md"

    model = ScriptedModel(messages=iter([
        AIMessage(content="", tool_calls=[{"name": "write_file", "id": "w1",
                                           "args": {"file_path": "/my/_should_not_exist.md", "content": "x"}}]),
        AIMessage(content="", tool_calls=[{"name": "Resume", "id": "r1", "args": {"skills": ["Python"]}}]),
    ]))

    ingest_resume(src, tmp_path / "resume.md", model=model)

    assert not target.exists()


def test_essays_written_next_to_resume_and_mismatch_flagged(tmp_path):
    d = docx.Document()
    d.add_paragraph("[성장과정]")
    d.add_paragraph("학생회 사물함 신청 페이지를 만들며 동시 요청 문제를 처음 겪었습니다.")
    src = tmp_path / "resume.docx"
    d.save(src)

    model = ScriptedModel(messages=iter([
        AIMessage(content="", tool_calls=[{"name": "Resume", "id": "r1", "args": {"essays": [
            {"title": "성장과정", "body": "학생회 사물함 신청 페이지를 만들며\n동시 요청 문제를 처음 겪었습니다."},
            {"title": "지원동기", "body": "원문에 없는 문장입니다."},
        ]}}]),
    ]))

    out = ingest_resume(src, tmp_path / "resume.md", model=model)

    essays = (tmp_path / "essays.md").read_text(encoding="utf-8")
    assert "## 성장과정" in essays and "## 지원동기" in essays
    md = out.read_text(encoding="utf-8")
    # 줄바꿈 차이는 원문과 같다고 보고, 원문에 없는 본문만 확인 필요로 남긴다
    assert "'지원동기' 본문이 원문과 다릅니다" in md and "'성장과정'" not in md


@pytest.mark.parametrize("model", ["anthropic:claude-sonnet-5-5", "anthropic:claude-opus-5-5", "anthropic:claude-haiku-5-5"])
def test_claude_request_has_no_forced_tool_choice(tmp_path, monkeypatch, model):
    # Opus·Sonnet 5.5는 tool_choice any/tool을 400으로 거부한다 → 네이티브 구조화 출력을 써야 한다
    import anthropic.resources.messages as messages

    seen = {}

    def capture(self, **kwargs):
        seen.update(kwargs)
        raise RuntimeError("요청만 확인")

    monkeypatch.setattr(messages.Messages, "create", capture)
    monkeypatch.setattr(messages.Messages, "stream", capture)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    d = docx.Document()
    d.add_paragraph("기술: Python")
    src = tmp_path / "resume.docx"
    d.save(src)

    with pytest.raises(Exception):
        ingest_resume(src, tmp_path / "resume.md", model=model)

    assert seen.get("tool_choice", {}).get("type") not in ("any", "tool")
    assert "format" in seen.get("output_config", {})
