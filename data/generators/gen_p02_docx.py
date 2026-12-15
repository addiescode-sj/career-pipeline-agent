#!/usr/bin/env python3
"""Generate the synthetic resume of persona p02 (서지안) as a Word (.docx) file.

Usage (from the repo root):
    python data/generators/gen_p02_docx.py

Outputs:
    data/resumes/p02/p02_서지안_이력서.docx
    data/resumes/p02/expected_resume.json
"""
# 가상 지원자 p02 서지안(프론트엔드 + 백엔드, 비전공 경영학 + 부트캠프)의 Word 이력서를 만든다.
# 정의서: plans/20261215-synthetic-data/SPEC.md §2, §3(p02 열), §3-1, §5, §7
#
# 양식 규칙 (§7 D1 A)
# - 2단은 Word 구역 다단(w:cols num=2)과 단 나누기로 만든다. 중첩 표·글상자·머리글/바닥글은 쓰지 않는다.
# - 첫 단(넓음) = 본문 Projects·Experience, 둘째 단(좁음) = 사이드바 Contact·Skills·Links·Education.
#   추출 순서가 About → Projects → Experience → Skills → Education 이 되고, 학력 표(추출기가
#   문단 뒤에 읽음)도 Education 제목 바로 뒤에 온다.
#   사이드바를 왼쪽에 두려고 구역 RTL(w:bidi)을 시험했으나, LibreOffice가 단 너비를 반대로 적용해
#   본문이 좁아지고 2쪽으로 넘쳤다. 뷰어마다 다르게 보이는 위험 때문에 쓰지 않는다.
# - 기술 태그는 " · "로 구분해 한 run에 쓴다(추출 시 단어가 붙지 않게).
# - 연락처는 010.0000.5678 / *.example 메일만, 링크는 *.example 주소를 눈에 보이는 글자로 쓴다.
# - "패키지@버전" 표기, 주민번호 형식은 쓰지 않는다.
#
# 결정적 생성: 문서 속성(작성자·날짜)과 zip 항목 시각을 고정해 매번 같은 바이트가 나오게 한다.
from __future__ import annotations

import io
import json
import zipfile
from datetime import datetime
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_BREAK
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, RGBColor, Twips

# --- 경로 ---------------------------------------------------------------
DATA_DIR = Path(__file__).resolve().parents[1]
OUT_DIR = DATA_DIR / "resumes" / "p02"
DOCX_PATH = OUT_DIR / "p02_서지안_이력서.docx"
GOLD_PATH = OUT_DIR / "expected_resume.json"

# --- 디자인 상수 ----------------------------------------------------------
FONT = "맑은 고딕"
ACCENT = RGBColor(0x1F, 0x5F, 0xAD)  # 포인트 색(진한 파랑)
ACCENT_HEX = "1F5FAD"
TEXT = RGBColor(0x26, 0x2B, 0x33)
MUTED = RGBColor(0x6B, 0x72, 0x80)
RULE_HEX = "C9D3E3"  # 연한 구분선

# A4, 단위 twip(1/20pt)
PAGE_W, PAGE_H = 11906, 16838
MARGIN_X, MARGIN_TOP, MARGIN_BOTTOM = 720, 640, 560
MAIN_COL_W = 6780  # 본문 단(왼쪽)
COL_GAP = 400
SIDE_COL_W = PAGE_W - 2 * MARGIN_X - MAIN_COL_W - COL_GAP  # 사이드바 단(오른쪽)

FIXED_TIME = datetime(2026, 12, 1, 9, 0, 0)
ZIP_TIME = (2026, 12, 1, 9, 0, 0)

# --- 이력서 내용 (모두 가상) ----------------------------------------------
NAME = "서지안"
HEADLINE = "프론트엔드 개발자"
ABOUT = [
    "경영학을 전공하고 유통 MD로 일하며, 반복 업무를 코드로 줄이는 재미에 빠져 개발을 시작했습니다.",
    "6개월 부트캠프에서 React·Next.js와 Node.js를 익혀 팀 예약 플랫폼의 프론트엔드를 리드했습니다.",
    "화면 속도와 사용 흐름을 숫자로 확인하며 개선하는, 풀스택으로 성장하는 개발자가 되고 싶습니다.",
]

PHONE = "010.0000.5678"
EMAIL = "jian.seo@mail.example"

# 기술 섹션: (분류 라벨, 태그 목록). 분류 라벨은 정답지 skills에 넣지 않는다.
SKILL_GROUPS = [
    ("Frontend", ["TypeScript", "JavaScript", "React", "Next.js", "Tailwind CSS", "TanStack Query", "Zustand"]),
    ("Backend", ["Node.js", "Express", "PostgreSQL", "Prisma"]),
    ("Tools", ["Git", "Vercel", "Vite", "Jest", "Storybook", "Figma"]),
]

LINKS = [
    ("GitHub", "git.example/seojian"),
    ("Blog", "blog.example/seojian"),
    ("Demo", "moa.example"),
]

# 기간은 원문 표기(src)와 정답지 표기(norm)를 함께 둔다.
PROJECTS = [
    {
        "name": "바로예약 — 소규모 공방·스튜디오 예약 플랫폼",
        "kind": "팀 프로젝트 (5명)",
        "role": "프론트엔드 리드 / 예약 API 개발",
        "period_src": "26년 6월 – 26년 8월",
        "period": "2026.06 ~ 2026.08",
        "tech": ["Next.js", "TypeScript", "Tailwind CSS", "TanStack Query", "Storybook",
                 "Express", "PostgreSQL", "Prisma", "Vercel"],
        # (굵은 결과 요약, 문제·행동 설명)
        "bullets": [
            ("예약 페이지 LCP 3.8초 → 1.6초",
             "모바일 이탈이 잦던 첫 화면을 분석해 이미지 지연 로딩·라우트별 코드 분할을 적용, "
             "Lighthouse 성능 점수 52점 → 91점"),
            ("중복 예약 14건 → 0건",
             "QA 중 같은 시간대 중복 예약이 발생해 예약 API에 트랜잭션과 (공방 ID, 시작 시각) "
             "유니크 제약을 추가, 동시 요청 100건 부하 테스트 통과"),
            ("화면 개발 기간 평균 2일 → 1일",
             "화면마다 제각각이던 버튼·입력창을 공통 컴포넌트 23개로 정리하고 Storybook으로 문서화"),
            ("시연 2주간 실사용자 41명, 예약 312건 처리",
             "접수된 오류 제보 3건은 모두 당일 수정 배포"),
        ],
    },
    {
        "name": "모아쓰기 — 오프라인 가계부 PWA",
        "kind": "개인 프로젝트",
        "role": "기획·디자인·개발 전담",
        "period_src": "26년 9월 – 현재",
        "period": "2026.09 ~ 현재",
        "tech": ["React", "TypeScript", "Vite", "IndexedDB", "Workbox", "Chart.js"],
        "bullets": [
            ("오프라인 입력 손실 0건",
             "지하철 등 오프라인에서 입력이 사라지던 문제를 IndexedDB 임시 저장과 백그라운드 동기화로 해결 "
             "(2개월간 입력 1,240건)"),
            ("월간 통계 렌더링 1.2초 → 180ms",
             "거래 3,000건 기준 집계 연산을 Web Worker로 분리하고 결과를 메모이제이션"),
            ("지인 베타 사용자 27명",
             "홈 화면 설치율 63%, 4주 재방문율 48%"),
        ],
    },
    {
        "name": "Hanji UI 오픈소스 기여 — React UI 라이브러리 이슈 수정 2건",
        "kind": "오픈소스",
        "role": "개인 기여",
        "period_src": "26년 10월 – 26년 11월",
        "period": "2026.10 ~ 2026.11",
        "tech": ["React", "TypeScript", "Vitest"],
        "bullets": [
            ("#412 DatePicker 요일 밀림 수정",
             "한국어 로케일에서 주 시작 요일 계산이 하루 밀리던 버그를 고치고 테스트 6개 추가, v2.3.1에 반영"),
            ("#437 Combobox 한글 입력 수정",
             "IME 조합 중 Enter로 항목이 두 번 선택되던 문제를 조합 상태 확인으로 해결, 리뷰 2회 반영 후 병합"),
        ],
    },
]

EXPERIENCES = [
    {
        "organization": "온길유통",
        "role": "MD",
        "detail": "생활용품 카테고리",
        "period_src": "25년 3월 – 26년 2월",
        "period": "2025.03 ~ 2026.02",
        "bullets": [
            ("주간 재고 집계 6시간 → 1시간",
             "수작업 엑셀 취합을 Google Apps Script로 자동화해 팀 4명이 함께 사용 (개발을 시작한 계기)"),
            ("재고 회전일 45일 → 32일",
             "판매 데이터로 저회전 상품 18개를 정리하고 발주 주기를 조정"),
            ("담당 카테고리 월매출 전년 대비 14% 증가",
             "프로모션 12회 기획·운영, 상품 120여 개 관리"),
        ],
    },
]

# 학력 표 (사이드바, 일반 표 1개): (구분, [기관, 상세, 기간])
EDUCATION_ROWS = [
    ("학사", ["새솔대학교", "경영학과 (학점 3.71/4.5)", "21년 3월 – 25년 2월"]),
    ("수료", ["가온 코드캠프", "풀스택 웹 개발 과정 (960시간)", "26년 3월 – 26년 8월"]),
]


def bullet_text(lead: str, body: str) -> str:
    # 문서에 보이는 불릿 한 줄과 정답지 highlights가 글자 그대로 같도록 한 곳에서 만든다.
    return f"{lead}: {body}"


# --- 정답지 ---------------------------------------------------------------
def build_gold() -> dict:
    return {
        "name": NAME,
        "target_role": HEADLINE,  # 머리말에 글자 그대로 있음
        "career_level": "",  # "신입" 등 표기가 원문에 없음
        "summary": (
            "경영학 전공 후 유통 MD로 일하다 반복 업무 자동화를 계기로 개발을 시작했다. "
            "6개월 부트캠프에서 React·Next.js와 Node.js를 익혀 팀 예약 플랫폼의 프론트엔드를 리드했다. "
            "화면 속도와 사용 흐름을 숫자로 개선하며 풀스택 개발자로 성장하고자 한다."
        ),
        "skills": [s for _, tags in SKILL_GROUPS for s in tags],
        "experiences": [
            {
                "organization": e["organization"],
                "role": e["role"],
                "period": e["period"],
                "highlights": [bullet_text(*b) for b in e["bullets"]],
            }
            for e in EXPERIENCES
        ],
        "projects": [
            {
                "name": p["name"],
                "period": p["period"],
                "role": p["role"],
                "tech": p["tech"],
                "highlights": [bullet_text(*b) for b in p["bullets"]],
            }
            for p in PROJECTS
        ],
        "education": [
            {
                "school": "새솔대학교",
                "major": "경영학과",
                "degree": "학사",
                "period": "2021.03 ~ 2025.02",
                "gpa": "3.71/4.5",
            }
        ],
        "certifications": [],
        "awards": [],
        "activities": ["가온 코드캠프 풀스택 웹 개발 과정 수료 (960시간, 2026.03 ~ 2026.08)"],
        "links": [url for _, url in LINKS],
        "unclear": [
            "온길유통 MD 경력은 비개발 직무지만 Experience 섹션에 있어 experiences에 넣었다.",
            "가온 코드캠프는 Education 표에 있으나 학위 과정이 아니어서 activities로 옮겼다.",
            "About의 '풀스택으로 성장'은 지향일 뿐이어서 target_role은 머리말의 '프론트엔드 개발자'만 썼다.",
        ],
    }


# --- XML 도우미 -----------------------------------------------------------
def set_run_fonts(rpr, size_pt: float | None = None) -> None:
    # 한글(eastAsia)까지 같은 글꼴로 지정한다. 테마 글꼴 속성은 지운다.
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.insert(0, rfonts)
    for attr in list(rfonts.attrib):
        del rfonts.attrib[attr]
    for key in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        rfonts.set(qn(key), FONT)


def add_border(ppr, side: str, color: str, size: int = 6, space: int = 2) -> None:
    # 문단 테두리(아래선 등). pBdr은 spacing·ind·jc보다 앞에 와야 한다.
    pbdr = ppr.find(qn("w:pBdr"))
    if pbdr is None:
        pbdr = OxmlElement("w:pBdr")
        ppr.insert_element_before(
            pbdr, "w:shd", "w:tabs", "w:suppressAutoHyphens", "w:kinsoku", "w:wordWrap",
            "w:overflowPunct", "w:topLinePunct", "w:autoSpaceDE", "w:autoSpaceDN", "w:bidi",
            "w:adjustRightInd", "w:snapToGrid", "w:spacing", "w:ind", "w:contextualSpacing",
            "w:mirrorIndents", "w:suppressOverlap", "w:jc", "w:textDirection", "w:textAlignment",
            "w:textboxTightWrap", "w:outlineLvl", "w:divId", "w:cnfStyle", "w:rPr", "w:sectPr",
            "w:pPrChange",
        )
    el = OxmlElement(f"w:{side}")
    el.set(qn("w:val"), "single")
    el.set(qn("w:sz"), str(size))
    el.set(qn("w:space"), str(space))
    el.set(qn("w:color"), color)
    pbdr.append(el)


def make_style(doc, name, size, bold=False, color=TEXT, before=0, after=0, line=1.15, keep_next=False):
    style = doc.styles.add_style(name, WD_STYLE_TYPE.PARAGRAPH)
    style.base_style = doc.styles["Normal"]
    style.quick_style = True
    font = style.font
    font.size = Pt(size)
    font.bold = bold
    font.color.rgb = color
    set_run_fonts(style.element.get_or_add_rPr())
    pf = style.paragraph_format
    pf.space_before = Pt(before)
    pf.space_after = Pt(after)
    pf.line_spacing = line
    pf.keep_with_next = keep_next
    return style


def setup_styles(doc) -> None:
    # 기본 글꼴·언어(ko-KR)와 이력서용 문단 스타일
    normal = doc.styles["Normal"]
    normal.font.size = Pt(9)
    normal.font.color.rgb = TEXT
    rpr = normal.element.get_or_add_rPr()
    set_run_fonts(rpr)
    lang = OxmlElement("w:lang")
    lang.set(qn("w:val"), "en-US")
    lang.set(qn("w:eastAsia"), "ko-KR")
    rpr.append(lang)
    normal.paragraph_format.space_after = Pt(0)
    normal.paragraph_format.line_spacing = 1.15

    # docDefaults에도 같은 글꼴을 넣어 표 등 모든 곳에 적용
    defaults_rpr = doc.styles.element.find(qn("w:docDefaults")).find(qn("w:rPrDefault")).find(qn("w:rPr"))
    set_run_fonts(defaults_rpr)

    make_style(doc, "Resume Name", 24, bold=True, color=TEXT, line=1.0)
    make_style(doc, "Resume Headline", 11.5, bold=True, color=ACCENT, before=1, after=6, line=1.0)
    st = make_style(doc, "Section Title", 11.5, bold=True, color=ACCENT, before=9, after=4, keep_next=True)
    add_border(st.element.get_or_add_pPr(), "bottom", RULE_HEX, size=8, space=2)
    st = make_style(doc, "Side Title", 10.5, bold=True, color=ACCENT, before=9, after=3, keep_next=True)
    add_border(st.element.get_or_add_pPr(), "bottom", RULE_HEX, size=8, space=2)
    make_style(doc, "Item Title", 10, bold=True, color=TEXT, before=6, after=0, keep_next=True)
    make_style(doc, "Item Meta", 8.5, color=MUTED, after=1, keep_next=True)
    make_style(doc, "Tag Line", 8.5, color=ACCENT, after=2, keep_next=True)
    make_style(doc, "Side Label", 8, bold=True, color=MUTED, before=4, after=0, keep_next=True)
    make_style(doc, "Side Text", 9, color=TEXT, after=1)
    make_style(doc, "About Text", 9.5, color=TEXT, after=1, line=1.2)

    # 불릿: 기본 "List Bullet"(번호 매기기 정의 사용)을 이력서 크기에 맞춘다.
    lb = doc.styles["List Bullet"]
    lb.font.size = Pt(9)
    lb.paragraph_format.space_after = Pt(1.5)
    lb.paragraph_format.line_spacing = 1.15
    ind = lb.element.get_or_add_pPr()
    ind_el = ind.find(qn("w:ind"))
    if ind_el is None:
        ind_el = OxmlElement("w:ind")
        ind.append(ind_el)
    ind_el.set(qn("w:left"), "240")
    ind_el.set(qn("w:hanging"), "200")


def tune_bullet_numbering(doc) -> None:
    # List Bullet이 쓰는 번호 정의의 들여쓰기를 좁은 단에 맞춰 줄인다.
    numbering = doc.part.numbering_part.element
    style_el = doc.styles["List Bullet"].element
    num_id = style_el.pPr.numPr.numId.val
    num = next(n for n in numbering.findall(qn("w:num")) if n.get(qn("w:numId")) == str(num_id))
    abs_id = num.find(qn("w:abstractNumId")).get(qn("w:val"))
    abstract = next(a for a in numbering.findall(qn("w:abstractNum")) if a.get(qn("w:abstractNumId")) == abs_id)
    lvl0 = next(l for l in abstract.findall(qn("w:lvl")) if l.get(qn("w:ilvl")) == "0")
    lvl_text = lvl0.find(qn("w:lvlText"))
    lvl_text.set(qn("w:val"), "•")
    rpr = lvl0.find(qn("w:rPr"))
    if rpr is None:
        rpr = OxmlElement("w:rPr")
        lvl0.append(rpr)
    for child in list(rpr):
        rpr.remove(child)
    rfonts = OxmlElement("w:rFonts")
    for key in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        rfonts.set(qn(key), FONT)
    rpr.append(rfonts)
    color = OxmlElement("w:color")
    color.set(qn("w:val"), ACCENT_HEX)
    rpr.append(color)
    ppr = lvl0.find(qn("w:pPr"))
    ind = ppr.find(qn("w:ind"))
    ind.set(qn("w:left"), "240")
    ind.set(qn("w:hanging"), "200")


def set_columns(section) -> None:
    # 구역 다단: 본문 단(넓음) + 사이드바 단(좁음), 단 사이 세로선
    sect_pr = section._sectPr
    old = sect_pr.find(qn("w:cols"))
    cols = OxmlElement("w:cols")
    cols.set(qn("w:num"), "2")
    cols.set(qn("w:space"), str(COL_GAP))
    cols.set(qn("w:equalWidth"), "0")
    cols.set(qn("w:sep"), "1")
    for width, space in ((MAIN_COL_W, COL_GAP), (SIDE_COL_W, None)):
        col = OxmlElement("w:col")
        col.set(qn("w:w"), str(width))
        if space is not None:
            col.set(qn("w:space"), str(space))
        cols.append(col)
    old.addprevious(cols)
    sect_pr.remove(old)


def setup_page(section) -> None:
    section.page_width = Twips(PAGE_W)
    section.page_height = Twips(PAGE_H)
    section.left_margin = section.right_margin = Twips(MARGIN_X)
    section.top_margin = Twips(MARGIN_TOP)
    section.bottom_margin = Twips(MARGIN_BOTTOM)
    section.header_distance = section.footer_distance = Twips(400)


# --- 본문 작성 도우미 -------------------------------------------------------
def para(doc, style, text="", bold=False, color=None):
    p = doc.add_paragraph(style=style)
    if text:
        r = p.add_run(text)
        if bold:
            r.bold = True
        if color is not None:
            r.font.color.rgb = color
    return p


def add_bullet(doc, lead: str, body: str):
    # 굵은 결과 요약 + 문제·행동 설명 (STAR)
    p = doc.add_paragraph(style="List Bullet")
    r = p.add_run(f"{lead}: ")
    r.bold = True
    p.add_run(body)
    return p


def add_tags(doc, tags: list[str], style="Tag Line"):
    # 태그는 한 run에 " · "로 이어 쓴다.
    return para(doc, style, " · ".join(tags))


def set_cell_width(cell, width: int) -> None:
    tcpr = cell._tc.get_or_add_tcPr()
    tcw = tcpr.find(qn("w:tcW"))
    if tcw is None:
        tcw = OxmlElement("w:tcW")
        tcpr.insert(0, tcw)
    tcw.set(qn("w:w"), str(width))
    tcw.set(qn("w:type"), "dxa")


def style_table(table, widths: list[int]) -> None:
    # 가로 구분선만 있는 표, 고정 너비
    tbl_pr = table._tbl.tblPr
    for tag in ("w:tblW", "w:tblLayout", "w:tblBorders", "w:tblCellMar"):
        el = tbl_pr.find(qn(tag))
        if el is not None:
            tbl_pr.remove(el)
    tbl_w = OxmlElement("w:tblW")
    tbl_w.set(qn("w:w"), str(sum(widths)))
    tbl_w.set(qn("w:type"), "dxa")
    borders = OxmlElement("w:tblBorders")
    for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{side}")
        if side in ("top", "bottom", "insideH"):
            el.set(qn("w:val"), "single")
            el.set(qn("w:sz"), "4")
            el.set(qn("w:space"), "0")
            el.set(qn("w:color"), RULE_HEX)
        else:
            el.set(qn("w:val"), "nil")
        borders.append(el)
    layout = OxmlElement("w:tblLayout")
    layout.set(qn("w:type"), "fixed")
    mar = OxmlElement("w:tblCellMar")
    for side, val in (("top", 50), ("left", 40), ("bottom", 50), ("right", 40)):
        el = OxmlElement(f"w:{side}")
        el.set(qn("w:w"), str(val))
        el.set(qn("w:type"), "dxa")
        mar.append(el)
    # tblPr 자식 순서: tblStyle, ..., tblW, jc, ..., tblBorders, shd, tblLayout, tblCellMar, tblLook
    style_el = tbl_pr.find(qn("w:tblStyle"))
    anchor = style_el if style_el is not None else None
    if anchor is not None:
        anchor.addnext(tbl_w)
    else:
        tbl_pr.insert(0, tbl_w)
    jc = tbl_pr.find(qn("w:jc"))
    after = jc if jc is not None else tbl_w
    after.addnext(borders)
    borders.addnext(layout)
    layout.addnext(mar)
    grid = table._tbl.tblGrid
    for gc, w in zip(grid.findall(qn("w:gridCol")), widths):
        gc.set(qn("w:w"), str(w))
    for row in table.rows:
        for cell, w in zip(row.cells, widths):
            set_cell_width(cell, w)


def fill_cell(cell, lines: list[str], label: bool) -> None:
    # 셀 첫 문단은 비어 있으므로 재사용하고, 나머지 줄은 문단으로 더한다.
    for i, line in enumerate(lines):
        p = cell.paragraphs[0] if i == 0 else cell.add_paragraph()
        p.style = "Side Text"
        p.paragraph_format.space_after = Pt(0)
        r = p.add_run(line)
        if label:
            r.bold = True
            r.font.color.rgb = ACCENT
            r.font.size = Pt(8.5)
        elif i == 0:
            r.bold = True
        elif line == lines[-1]:
            r.font.color.rgb = MUTED
            r.font.size = Pt(8.5)


# --- 문서 조립 ------------------------------------------------------------
def build_document() -> Document:
    doc = Document()
    setup_styles(doc)
    tune_bullet_numbering(doc)

    # 1구역(1단): 이름·직무·About
    first = doc.sections[0]
    setup_page(first)
    para(doc, "Resume Name", NAME)
    head = para(doc, "Resume Headline", HEADLINE)
    para(doc, "Section Title", "About")
    for line in ABOUT:
        last_about = para(doc, "About Text", line)

    # 2구역(2단, 이어서): 구역 나누기를 About 마지막 문단에 붙인다(빈 줄을 만들지 않음).
    doc.add_section(WD_SECTION.CONTINUOUS)
    br_para = doc.paragraphs[-1]._p
    sect_pr = br_para.pPr.find(qn("w:sectPr"))
    last_about._p.get_or_add_pPr().append(sect_pr)
    br_para.getparent().remove(br_para)
    second = doc.sections[-1]
    setup_page(second)
    set_columns(second)

    # 첫 단(왼쪽, 본문): Projects → Experience
    para(doc, "Section Title", "Projects")
    for p in PROJECTS:
        para(doc, "Item Title", p["name"])
        para(doc, "Item Meta", f'{p["kind"]} · {p["role"]} · {p["period_src"]}')
        add_tags(doc, p["tech"])
        for lead, body in p["bullets"]:
            add_bullet(doc, lead, body)

    para(doc, "Section Title", "Experience")
    for e in EXPERIENCES:
        para(doc, "Item Title", e["organization"])
        para(doc, "Item Meta", f'{e["role"]} · {e["detail"]} · {e["period_src"]}')
        for lead, body in e["bullets"]:
            add_bullet(doc, lead, body)

    # 둘째 단(오른쪽, 사이드바): 단 나누기 후 Contact → Skills → Links → Education
    contact = doc.add_paragraph(style="Side Title")
    contact.paragraph_format.space_before = Pt(0)
    contact.add_run().add_break(WD_BREAK.COLUMN)
    contact.add_run("Contact")
    para(doc, "Side Text", PHONE)
    para(doc, "Side Text", EMAIL)

    para(doc, "Side Title", "Skills")
    for label, tags in SKILL_GROUPS:
        para(doc, "Side Label", label)
        add_tags(doc, tags, style="Side Text")

    para(doc, "Side Title", "Links")
    for label, url in LINKS:
        p = doc.add_paragraph(style="Side Text")
        r = p.add_run(f"{label}  ")
        r.bold = True
        r.font.color.rgb = MUTED
        r.font.size = Pt(8.5)
        u = p.add_run(url)
        u.font.color.rgb = ACCENT

    para(doc, "Side Title", "Education")
    widths = [560, SIDE_COL_W - 560]
    table = doc.add_table(rows=len(EDUCATION_ROWS), cols=2)
    table.alignment = WD_TABLE_ALIGNMENT.LEFT
    style_table(table, widths)
    for row, (label, lines) in zip(table.rows, EDUCATION_ROWS):
        fill_cell(row.cells[0], [label], label=True)
        fill_cell(row.cells[1], lines, label=False)
    # 표 뒤에 문단이 있어야 Word가 문서를 정상으로 본다(아주 작은 빈 문단).
    tail = doc.add_paragraph(style="Side Text")
    tail.paragraph_format.line_spacing = Pt(1)
    tail.add_run().font.size = Pt(1)

    finalize_package(doc)
    return doc


def finalize_package(doc) -> None:
    # 문서 속성 고정 + python-docx 흔적(썸네일·설명) 제거
    cp = doc.core_properties
    cp.author = NAME
    cp.last_modified_by = NAME
    cp.title = f"{NAME} 이력서"
    cp.subject = ""
    cp.comments = ""
    cp.keywords = ""
    cp.category = ""
    cp.revision = 3
    cp.created = FIXED_TIME
    cp.modified = FIXED_TIME
    pkg = doc.part.package
    for r_id, rel in list(pkg.rels.items()):
        if rel.reltype == RT.THUMBNAIL:
            del pkg.rels[r_id]
    settings = doc.settings.element
    for tag in ("w:savePreviewPicture",):
        el = settings.find(qn(tag))
        if el is not None:
            settings.remove(el)
    theme_lang = settings.find(qn("w:themeFontLang"))
    if theme_lang is not None:
        theme_lang.set(qn("w:eastAsia"), "ko-KR")


def deterministic_bytes(doc) -> bytes:
    # zip 항목 시각·속성을 고정해 다시 묶는다(실행할 때마다 같은 바이트).
    raw = io.BytesIO()
    doc.save(raw)
    src = zipfile.ZipFile(io.BytesIO(raw.getvalue()))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as dst:
        for name in src.namelist():
            info = zipfile.ZipInfo(name, date_time=ZIP_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 0
            info.external_attr = 0
            dst.writestr(info, src.read(name), compresslevel=6)
    return out.getvalue()


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    doc = build_document()
    DOCX_PATH.write_bytes(deterministic_bytes(doc))
    gold = json.dumps(build_gold(), ensure_ascii=False, indent=2) + "\n"
    GOLD_PATH.write_text(gold, encoding="utf-8")
    print(f"wrote {DOCX_PATH}")
    print(f"wrote {GOLD_PATH}")


if __name__ == "__main__":
    main()
