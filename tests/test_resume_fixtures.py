"""가상 지원자 이력서 3건(data/resumes)이 변환기 입력으로 쓸 만한지 확인한다. 모델 호출 없음."""
import json
import re
from pathlib import Path

import pytest

from ingest.extract import extract_text
from ingest.privacy import mask_pii
from ingest.schema import Resume

RESUMES = Path(__file__).resolve().parents[1] / "data" / "resumes"
PERSONAS = sorted(p.name for p in RESUMES.iterdir() if p.is_dir())
RRN = re.compile(r"\d{6}\s*-\s*[1-8]\d{6}")
# .example 이외의 실제 도메인처럼 보이는 주소
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
REAL_DOMAIN = re.compile(r"\b[\w-]+\.(?:com|net|org|io|kr|dev|me|ai)\b")


def _source(persona: str) -> Path:
    files = [f for f in (RESUMES / persona).iterdir() if f.suffix in {".pdf", ".docx", ".hwp", ".hwpx"}]
    assert len(files) == 1, f"{persona}: 원본 이력서는 하나여야 한다"
    return files[0]


def _flat(text: str) -> str:
    # 줄바꿈·연속 공백을 한 칸으로 (PDF 줄바꿈 대비)
    return re.sub(r"\s+", " ", text)


@pytest.fixture(scope="module", params=PERSONAS)
def case(request):
    persona = request.param
    raw = extract_text(_source(persona))
    gold = Resume.model_validate(json.loads((RESUMES / persona / "expected_resume.json").read_text(encoding="utf-8")))
    return persona, raw, gold


def test_three_personas_with_different_formats():
    assert PERSONAS == ["p01", "p02", "p03"]
    assert len({_source(p).suffix for p in PERSONAS}) == 3


def test_gold_values_appear_in_extracted_text(case):
    persona, raw, gold = case
    flat = _flat(raw)
    expected = [gold.name, *gold.skills]
    expected += [e.organization for e in gold.experiences]
    expected += [ed.school for ed in gold.education]
    for p in gold.projects:
        expected += [p.name, *p.tech]
    missing = [v for v in expected if v and _flat(v) not in flat]
    assert not missing, f"{persona}: 추출문에 없는 정답 값 {missing}"


def test_contacts_are_masked(case):
    persona, raw, _ = case
    masked = mask_pii(raw)
    assert masked.count("[전화번호]") == 1, persona
    assert masked.count("[이메일]") == 1, persona
    assert not EMAIL.search(masked), persona


def test_no_real_personal_data(case):
    persona, raw, gold = case
    assert not RRN.search(raw), f"{persona}: 주민번호 형식이 있으면 안 된다"
    assert not REAL_DOMAIN.search(raw), f"{persona}: .example 이외 도메인 {REAL_DOMAIN.findall(raw)}"
    dumped = gold.model_dump_json()
    assert not EMAIL.search(dumped) and "010-0000" not in dumped and "10-0000" not in dumped, f"{persona}: 정답지에 연락처가 있으면 안 된다"
