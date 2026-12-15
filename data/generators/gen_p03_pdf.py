"""p03 문채원 — 2-page academic CV (text PDF) generator.

Usage (from repo root):
    python data/generators/gen_p03_pdf.py [--out PATH]

Default output: data/resumes/p03/p03_문채원_CV.pdf
"""
# 가상 지원자 p03(데이터 + AI + 리서처)의 학술 CV 스타일 PDF를 만든다.
# - 모든 이름·학교·회사·학회·도메인은 가상이며 링크는 *.example 만 쓴다.
# - 연락처는 SPEC §7 배정값(+82 10-0000-9012, *.example 이메일)만 쓰고 DOI·ORCID는 넣지 않는다.
# - pypdf 읽기 순서가 섞이지 않도록 표(Table)·다단을 쓰지 않는다.
#   날짜는 제목과 같은 줄(같은 기준선)에 한 번에 그린다.
# - invariant=1 로 같은 입력이면 항상 같은 바이트가 나온다.
from __future__ import annotations

import argparse
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib.colors import HexColor
from reportlab.lib.enums import TA_JUSTIFY, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Flowable, KeepTogether, Paragraph, SimpleDocTemplate, Spacer

HERE = Path(__file__).resolve().parent
FONT_DIR = HERE / "fonts"
REPO_ROOT = HERE.parents[1]
DEFAULT_OUT = REPO_ROOT / "data" / "resumes" / "p03" / "p03_문채원_CV.pdf"

# --- 폰트: 나눔고딕(SIL OFL) 일반·굵게를 등록해 PDF에 임베드한다 -------------
REG = "NanumGothic"
BOLD = "NanumGothic-Bold"
pdfmetrics.registerFont(TTFont(REG, str(FONT_DIR / "NanumGothic-Regular.ttf")))
pdfmetrics.registerFont(TTFont(BOLD, str(FONT_DIR / "NanumGothic-Bold.ttf")))
pdfmetrics.registerFontFamily(REG, normal=REG, bold=BOLD, italic=REG, boldItalic=BOLD)

# --- 색·크기 ---------------------------------------------------------------
INK = HexColor("#1A1A1A")
ACCENT = HexColor("#1F3A5F")
MUTED = HexColor("#5A6270")
RULE = HexColor("#9AA5B4")

PAGE_W, PAGE_H = A4
MARGIN_X = 19 * mm
MARGIN_TOP = 16 * mm
MARGIN_BOTTOM = 16 * mm
CONTENT_W = PAGE_W - 2 * MARGIN_X

BODY_SIZE = 9.4
BODY_LEAD = 13.0

STYLES = {
    "name": ParagraphStyle("name", fontName=BOLD, fontSize=21, leading=25, textColor=ACCENT),
    "contact": ParagraphStyle("contact", fontName=REG, fontSize=8.9, leading=12.5, textColor=MUTED),
    "body": ParagraphStyle(
        "body", fontName=REG, fontSize=BODY_SIZE, leading=BODY_LEAD, textColor=INK, alignment=TA_JUSTIFY
    ),
    "meta": ParagraphStyle("meta", fontName=REG, fontSize=8.8, leading=12, textColor=MUTED, leftIndent=10),
    "detail": ParagraphStyle(
        "detail", fontName=REG, fontSize=BODY_SIZE, leading=BODY_LEAD, textColor=INK,
        leftIndent=10, alignment=TA_LEFT,
    ),
    "bullet": ParagraphStyle(
        "bullet", fontName=REG, fontSize=BODY_SIZE, leading=BODY_LEAD, textColor=INK,
        leftIndent=21, bulletIndent=10, bulletFontName=REG, bulletFontSize=BODY_SIZE,
        alignment=TA_LEFT,
    ),
    "pub": ParagraphStyle(
        "pub", fontName=REG, fontSize=BODY_SIZE, leading=BODY_LEAD, textColor=INK,
        leftIndent=30, bulletIndent=0, bulletFontName=BOLD, bulletFontSize=BODY_SIZE,
        alignment=TA_LEFT,
    ),
    "skill": ParagraphStyle(
        "skill", fontName=REG, fontSize=BODY_SIZE, leading=BODY_LEAD + 0.6, textColor=INK, leftIndent=0
    ),
}


def esc(text: str) -> str:
    """Paragraph 마크업용 특수문자 이스케이프."""
    return escape(text)


# --- 사용자 정의 플로어블 ----------------------------------------------------

class SectionHeading(Flowable):
    """섹션 제목(굵은 강조색) + 아래 가는 선. 선은 텍스트가 아니므로 추출에 영향이 없다."""

    def __init__(self, title: str, space_before: float = 9, space_after: float = 5):
        super().__init__()
        self.title = title
        self.space_before = space_before
        self.space_after = space_after
        self.size = 10.8

    def wrap(self, avail_w, avail_h):
        self.width = avail_w
        self.height = self.space_before + self.size + 4 + self.space_after
        return self.width, self.height

    def draw(self):
        c = self.canv
        base_y = self.space_after + 4
        c.setFillColor(ACCENT)
        c.setFont(BOLD, self.size)
        c.drawString(0, base_y, self.title)
        c.setStrokeColor(RULE)
        c.setLineWidth(0.6)
        c.line(0, self.space_after, self.width, self.space_after)


class EntryHeader(Flowable):
    """한 줄짜리 항목 제목: 왼쪽에 (굵은 제목 + 일반 부제), 같은 줄 오른쪽에 날짜.

    세 조각을 같은 기준선에 왼쪽→오른쪽 순서로 그리므로 추출하면 한 줄로 이어진다.
    """

    def __init__(self, title: str, subtitle: str, dates: str, size: float = 9.8):
        super().__init__()
        self.title = title
        self.subtitle = subtitle
        self.dates = dates
        self.size = size

    def wrap(self, avail_w, avail_h):
        self.width = avail_w
        self.height = self.size + 4.2
        left = pdfmetrics.stringWidth(self.title, BOLD, self.size) + pdfmetrics.stringWidth(
            self.subtitle, REG, self.size
        )
        right = pdfmetrics.stringWidth(self.dates, REG, self.size - 0.6)
        # 왼쪽 글자와 날짜가 겹치면 레이아웃 오류로 본다(조용히 겹치지 않게).
        if left + right + 12 > avail_w:
            raise ValueError(f"entry header too long: {self.title}{self.subtitle}")
        return self.width, self.height

    def draw(self):
        # 하나의 텍스트 객체(BT…ET) 안에서 글꼴만 바꿔 가며 쓴다.
        # 조각마다 drawString 을 쓰면 pypdf 가 조각 사이에 줄바꿈을 넣기 때문이다.
        c = self.canv
        y = 3.2
        date_size = self.size - 0.6
        left_w = pdfmetrics.stringWidth(self.title, BOLD, self.size) + pdfmetrics.stringWidth(
            self.subtitle, REG, self.size
        )
        date_w = pdfmetrics.stringWidth(self.dates, REG, date_size)
        t = c.beginText(0, y)
        t.setFillColor(INK)
        t.setFont(BOLD, self.size)
        t.textOut(self.title)
        if self.subtitle:
            t.setFont(REG, self.size)
            t.textOut(self.subtitle)
        # 날짜는 같은 기준선에서 오른쪽 끝에 맞춘다(Td 로 x만 이동).
        t.setFillColor(MUTED)
        t.setFont(REG, date_size)
        t.textOut(" ")
        # moveCursor 는 현재 줄의 시작점 기준이므로 절대 x 위치를 준다.
        assert left_w + date_w < self.width
        t.moveCursor(self.width - date_w, 0)
        t.textOut(self.dates)
        c.drawText(t)


# --- 내용 (가상 데이터) -----------------------------------------------------

NAME = "문채원"
NAME_EN = "Chaewon Moon"
CONTACT = "Seoul, Korea  ·  +82 10-0000-9012  ·  chaewon.moon@mail.example"
LINKS = "git.example/chaewon-moon  ·  blog.example/chaewon  ·  data.example/hb-review"

EDUCATION = [
    {
        "title": "M.S. in Artificial Intelligence",
        "org": ", 한별대학교 대학원 인공지능학과",
        "dates": "Mar 2025 – Feb 2027 (expected)",
        "lines": [
            "Natural Language Processing Lab (자연어처리 연구실), advisor: Prof. 김도현",
            "Thesis (in progress): Robust Aspect-Level Sentiment Analysis for Noisy Korean Product Reviews",
            "GPA 4.21/4.5",
        ],
    },
    {
        "title": "B.S. in Statistics",
        "org": ", 한별대학교 통계학과",
        "dates": "Mar 2021 – Feb 2025",
        "lines": [
            "Coursework: Mathematical Statistics, Regression Analysis, Bayesian Statistics, Database Systems, "
            "Machine Learning",
            "GPA 3.87/4.5",
        ],
    },
]

RESEARCH_INTERESTS = (
    "I study how to build and evaluate Korean language models with data I can trust. My work so far spans "
    "aspect-level sentiment analysis of Korean product reviews, construction of annotated review corpora, and "
    "evaluation of large language models (LLMs) and retrieval-augmented generation (RAG) for Korean question "
    "answering. Coming from a statistics background, I care about measurement: annotation agreement, robust "
    "metrics, and whether an offline evaluation actually predicts human judgment. A data engineering "
    "internship taught me that reproducible pipelines matter as much as models, and I want to keep working "
    "where careful data work and NLP research meet."
)

# 저자 목록에서 본인 이름은 굵게
PUBLICATIONS = [
    (
        "[C1]",
        "<b>문채원</b>, 이하준, 김도현. "
        "“Aspect-Aware Contrastive Learning for Korean Product Review Sentiment Classification.” "
        "In <i>Proceedings of the Nuri Conference on Language Intelligence (NCLI 2026)</i>, pp. 112–117, "
        "Jun 2026. Oral presentation, first author.",
    ),
    (
        "[P1]",
        "<b>문채원</b>, 박서윤, 김도현. "
        "“HB-Review: A Korean Product Review Corpus with Aspect-Level Sentiment Labels.” "
        "Poster, <i>Gaon Workshop on Data-Centric Language Resources (GWDLR 2026)</i>, Nov 2026.",
    ),
]

EXPERIENCE = [
    {
        "title": "Graduate Research Assistant",
        "org": ", Natural Language Processing Lab, 한별대학교",
        "dates": "Mar 2025 – Present",
        "paragraph": (
            "Research on aspect-level sentiment analysis for Korean e-commerce reviews under a lab project on "
            "trustworthy Korean NLP. Proposed an aspect-aware contrastive fine-tuning objective for a Korean "
            "RoBERTa-base encoder that raised macro-F1 on the HB-Review test split from 0.842 to 0.871 and "
            "reduced the error rate on reviews containing slang and typos by 18%. Ran all experiments as "
            "versioned PyTorch training scripts on the lab GPU server and maintained the shared "
            "preprocessing code for three lab members."
        ),
    },
    {
        "title": "Data Engineering Intern",
        "org": ", 데이터숲 (Data Platform Team)",
        "dates": "Dec 2025 – Feb 2026",
        "paragraph": (
            "Migrated 23 legacy cron-based ETL jobs into Apache Airflow DAGs with explicit task dependencies, "
            "retries, and SLA alerts. Rewrote the daily sales aggregation as incremental dbt models on "
            "BigQuery and parallelized independent Spark extraction tasks, cutting the daily batch runtime "
            "from 40 min to 12 min. Added 41 dbt schema and freshness tests, which caught two upstream "
            "schema changes before they reached the analytics dashboards."
        ),
    },
]

PROJECTS = [
    {
        "title": "HB-Review: 한국어 상품 리뷰 감성 데이터셋",
        "org": "",
        "dates": "Mar 2025 – Aug 2025",
        "tech": "Python, pandas, Label Studio, Hugging Face Datasets",
        "bullets": [
            "Built a corpus of 48,000 Korean product reviews labeled for 6 aspects (price, quality, delivery, "
            "design, size, service) and 3 sentiment polarities, sampled from a partner retailer's "
            "anonymized review export.",
            "Wrote a 14-page annotation guideline and coordinated 6 annotators over two rounds; inter-annotator "
            "agreement reached Cohen's kappa 0.81.",
            "Released the dataset card and train/dev/test splits at data.example/hb-review.",
        ],
    },
    {
        "title": "Korean Policy QA: LLM Evaluation and RAG Benchmark",
        "org": "",
        "dates": "Jul 2026 – Oct 2026",
        "tech": "Python, LangChain, FAISS, Hugging Face, BM25",
        "bullets": [
            "Built a RAG pipeline over 3,200 public policy documents and a 600-question Korean evaluation set "
            "with gold evidence passages.",
            "Hybrid BM25 + dense retrieval improved Recall@5 from 0.61 to 0.78 compared with dense-only "
            "retrieval.",
            "Measured LLM-as-a-judge scores against human ratings (Spearman 0.74) and documented failure "
            "cases where the judge rewarded fluent but unsupported answers.",
        ],
    },
    {
        "title": "Seoul Bike-Sharing Demand Forecasting",
        "org": " (B.S. capstone)",
        "dates": "Mar 2024 – Dec 2024",
        "tech": "R, Python, LightGBM, SQL",
        "bullets": [
            "Forecast hourly rental demand for 120 stations using weather and calendar features; reduced "
            "MAPE from 18.4% (seasonal baseline) to 12.9%.",
            "Presented the results at the department capstone exhibition (team of 3, modeling lead).",
        ],
    },
]

# 분류별 한 줄 (Languages: / ML: / Data: / Tools:)
SKILLS = [
    ("Languages", "Python, SQL, R"),
    ("ML", "PyTorch, Hugging Face, LangChain, scikit-learn, FAISS"),
    ("Data", "Spark, Airflow, dbt, BigQuery, pandas"),
    ("Tools", "Git, Linux, LaTeX, Label Studio"),
]

TEACHING_SERVICE = [
    (
        "Teaching Assistant",
        ", STA2010 Introduction to Statistical Computing",
        "Sep 2025 – Dec 2025",
        "한별대학교 통계학과. Led weekly R and Python lab sessions for 45 undergraduates and graded assignments.",
    ),
    (
        "Student Volunteer",
        ", NCLI 2026 Organizing Committee",
        "Jun 2026",
        "Managed the poster session schedule and the on-site registration desk.",
    ),
    (
        "Study Group Mentor",
        ", “Python for Data Analysis” study group",
        "Mar 2026 – Jun 2026",
        "한별대학교 통계학과. Mentored 8 undergraduate students through weekly pandas and SQL exercises.",
    ),
]


# --- 문서 조립 --------------------------------------------------------------

def add_section(story: list, title: str, blocks: list[list], gap: float = 0) -> None:
    """섹션 제목을 첫 블록과 KeepTogether 로 묶어 제목만 쪽 끝에 홀로 남지 않게 한다."""
    for i, block in enumerate(blocks):
        items = list(block)
        if i == 0:
            items.insert(0, SectionHeading(title, space_before=8 if title == "Education" else 9))
        if gap and i < len(blocks) - 1:
            items.append(Spacer(1, gap))
        story.append(KeepTogether(items))


def build_story() -> list:
    s = STYLES
    story: list = []

    # 머리말(이름·연락처) — 쪽 머리글이 아니라 본문 첫 부분이다.
    story.append(Paragraph(f"{esc(NAME)}  <font size=13 color='#5A6270'>{esc(NAME_EN)}</font>", s["name"]))
    story.append(Spacer(1, 3))
    story.append(Paragraph(esc(CONTACT), s["contact"]))
    story.append(Paragraph(esc(LINKS), s["contact"]))
    story.append(Spacer(1, 1))

    # Education
    add_section(story, "Education", [
        [EntryHeader(e["title"], e["org"], e["dates"])]
        + [Paragraph(esc(line), s["bullet"], bulletText="•") for line in e["lines"]]
        for e in EDUCATION
    ], gap=4)

    # Research Interests
    add_section(story, "Research Interests", [[Paragraph(esc(RESEARCH_INTERESTS), s["body"])]])

    # Publications
    add_section(story, "Publications", [
        [Paragraph(text, s["pub"], bulletText=label)] for label, text in PUBLICATIONS
    ], gap=3)

    # Research / Work Experience
    add_section(story, "Research / Work Experience", [
        [EntryHeader(x["title"], x["org"], x["dates"]), Spacer(1, 1), Paragraph(esc(x["paragraph"]), s["detail"])]
        for x in EXPERIENCE
    ], gap=5)

    # Projects
    add_section(story, "Projects", [
        [EntryHeader(p["title"], p["org"], p["dates"]), Paragraph(esc(p["tech"]), s["meta"])]
        + [Paragraph(esc(b), s["bullet"], bulletText="•") for b in p["bullets"]]
        for p in PROJECTS
    ], gap=5)

    # Skills — 분류별 한 줄
    add_section(story, "Skills", [[
        Paragraph(f"<b>{esc(label)}:</b> {esc(items)}", s["skill"]) for label, items in SKILLS
    ]])

    # Teaching · Service
    add_section(story, "Teaching · Service", [
        [EntryHeader(title, sub, dates), Paragraph(esc(desc), s["detail"])]
        for title, sub, dates, desc in TEACHING_SERVICE
    ], gap=4)

    return story


def build(out_path: Path) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(
        str(out_path),
        pagesize=A4,
        leftMargin=MARGIN_X,
        rightMargin=MARGIN_X,
        topMargin=MARGIN_TOP,
        bottomMargin=MARGIN_BOTTOM,
        title="Curriculum Vitae — 문채원",
        author="문채원",
        subject="Curriculum Vitae",
        creator="data/generators/gen_p03_pdf.py",
        invariant=1,  # 생성 시각·ID를 고정해 바이트 단위로 같은 결과를 만든다
        initialFontName=REG,  # 기본 Helvetica(비임베드) 참조가 남지 않게 한다
        initialFontSize=BODY_SIZE,
    )
    # onFirstPage/onLaterPages 를 주지 않아 쪽 머리글·바닥글·쪽번호가 없다.
    doc.build(build_story())
    return out_path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="output PDF path")
    args = parser.parse_args()
    path = build(args.out)
    print(path)


if __name__ == "__main__":
    main()
