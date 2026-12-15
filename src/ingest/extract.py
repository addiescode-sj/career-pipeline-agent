"""파일 형식별 텍스트 추출. LLM 없이 결정적으로 동작한다.

지원 형식: .pdf, .docx, .hwp(5.0 바이너리), .hwpx
"""
from __future__ import annotations

import re
import struct
import zipfile
import zlib
from pathlib import Path
from xml.etree import ElementTree

SUPPORTED = {".pdf", ".docx", ".hwp", ".hwpx"}


class UnsupportedFormat(ValueError):
    pass


def extract_text(path: str | Path) -> str:
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        text = _pdf(path)
    elif suffix == ".docx":
        text = _docx(path)
    elif suffix == ".hwpx":
        text = _hwpx(path)
    elif suffix == ".hwp":
        text = _hwp(path)
    else:
        raise UnsupportedFormat(f"지원하지 않는 형식: {suffix} (지원: {', '.join(sorted(SUPPORTED))})")
    return normalize(text)


def normalize(text: str) -> str:
    """줄 끝 공백 제거, 3줄 이상 빈 줄을 2줄로."""
    lines = [line.rstrip() for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


# --- PDF ---------------------------------------------------------------

def _pdf(path: Path) -> str:
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    pages = [page.extract_text() or "" for page in reader.pages]
    text = "\n\n".join(pages)
    if not text.strip():
        raise ValueError("PDF에서 텍스트를 찾지 못했습니다. 스캔 이미지 PDF는 지원하지 않습니다.")
    return text


# --- DOCX --------------------------------------------------------------

def _docx(path: Path) -> str:
    import docx

    document = docx.Document(str(path))
    parts: list[str] = [p.text for p in document.paragraphs]
    # 이력서는 표로 쓴 경우가 많아 표도 행 단위로 읽는다.
    for table in document.tables:
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells]
            cells = [c for i, c in enumerate(cells) if c and (i == 0 or c != cells[i - 1])]
            if cells:
                parts.append(" | ".join(cells))
    return "\n".join(parts)



# --- HWPX (OWPML: zip + XML) ------------------------------------------

def _hwpx(path: Path) -> str:
    with zipfile.ZipFile(path) as zf:
        sections = sorted(
            (n for n in zf.namelist() if re.fullmatch(r"Contents/section\d+\.xml", n)),
            key=lambda n: int(re.search(r"(\d+)", n.rsplit("/", 1)[1]).group(1)),
        )
        if not sections:
            raise ValueError("HWPX 안에서 본문(Contents/section*.xml)을 찾지 못했습니다.")
        return "\n".join(_hwpx_section_text(zf.read(n)) for n in sections)


def _hwpx_section_text(xml_bytes: bytes) -> str:
    root = ElementTree.fromstring(xml_bytes)
    paragraphs: list[str] = []
    for el in root.iter():
        if _local(el.tag) == "p":
            # 표 안의 문단은 바깥 문단에 중복으로 잡히지 않도록 직속 run의 t만 모은다.
            texts = [
                t.text or ""
                for run in el
                if _local(run.tag) == "run"
                for t in run
                if _local(t.tag) == "t"
            ]
            paragraphs.append("".join(texts))
    return "\n".join(paragraphs)


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


# --- HWP 5.0 (OLE 복합 문서) -------------------------------------------

HWPTAG_PARA_TEXT = 0x10 + 51  # 67

# 한 글자(WCHAR)짜리 제어 문자. 나머지 0~31 제어 문자는 8 WCHAR(16바이트)를 차지한다.
_CHAR_CONTROLS = {0, 10, 13, 24, 25, 26, 27, 28, 29, 30, 31}


def _hwp(path: Path) -> str:
    import olefile

    if not olefile.isOleFile(str(path)):
        raise ValueError("HWP 5.0 형식이 아닙니다. 한글 97 이하 문서는 HWPX나 PDF로 저장해 주세요.")
    with olefile.OleFileIO(str(path)) as ole:
        header = ole.openstream("FileHeader").read()
        flags = struct.unpack_from("<I", header, 36)[0]
        compressed = bool(flags & 0x1)
        encrypted = bool(flags & 0x2)
        distributed = bool(flags & 0x4)

        sections = sorted(
            (e for e in ole.listdir() if len(e) == 2 and e[0] == "BodyText" and e[1].startswith("Section")),
            key=lambda e: int(e[1][len("Section"):]),
        )
        if sections and not (encrypted or distributed):
            texts = []
            for entry in sections:
                data = ole.openstream(entry).read()
                if compressed:
                    data = zlib.decompress(data, -15)
                texts.append(parse_hwp_records(data))
            return "\n".join(texts)

        # 암호화·배포용 문서는 본문을 못 읽으므로 미리보기 텍스트로 대신한다(앞부분만 들어 있음).
        if ole.exists("PrvText"):
            return ole.openstream("PrvText").read().decode("utf-16-le", errors="ignore")
        raise ValueError("HWP 본문을 읽지 못했습니다(암호화 또는 배포용 문서).")


def parse_hwp_records(data: bytes) -> str:
    """BodyText 섹션 스트림(압축 해제 후)에서 PARA_TEXT 레코드의 글자만 모은다."""
    paragraphs: list[str] = []
    pos = 0
    while pos + 4 <= len(data):
        header = struct.unpack_from("<I", data, pos)[0]
        pos += 4
        tag_id = header & 0x3FF
        size = (header >> 20) & 0xFFF
        if size == 0xFFF:
            size = struct.unpack_from("<I", data, pos)[0]
            pos += 4
        payload = data[pos:pos + size]
        pos += size
        if tag_id == HWPTAG_PARA_TEXT:
            paragraphs.append(_decode_para_text(payload))
    return "\n".join(paragraphs)


def _decode_para_text(payload: bytes) -> str:
    out: list[str] = []
    i = 0
    n = len(payload) // 2
    while i < n:
        code = struct.unpack_from("<H", payload, i * 2)[0]
        if code < 32:
            if code in (10, 13):
                out.append("\n")
            elif code == 9:  # 탭은 inline 제어(8 WCHAR)지만 공백으로 남긴다
                out.append("\t")
            i += 1 if code in _CHAR_CONTROLS else 8
            continue
        out.append(chr(code))
        i += 1
    return "".join(out).rstrip("\n")
