"""p01 한도윤(백엔드 신입) 가상 이력서를 한글 문서(.hwpx, OWPML / KS X 6101)로 생성한다.

- 표준 라이브러리만 사용한다.
- 같은 입력이면 항상 같은 바이트를 만든다(zip 항목 시각·순서·속성 고정).
- 정답지 expected_resume.json도 같은 데이터에서 함께 쓴다.

사용법 (레포 루트에서):
    python data/generators/gen_p01_hwpx.py
    python data/generators/gen_p01_hwpx.py --out-dir /tmp/p01   # 다른 위치에 쓰기
"""
from __future__ import annotations

import argparse
import json
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

# --------------------------------------------------------------------------
# 출력 위치
# --------------------------------------------------------------------------
REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUT_DIR = REPO_ROOT / "data" / "resumes" / "p01"
HWPX_NAME = "p01_한도윤_이력서.hwpx"
GOLD_NAME = "expected_resume.json"

# zip 항목에 넣을 고정 시각 (결정적 생성)
FIXED_ZIP_TIME = (2026, 12, 15, 9, 0, 0)
FIXED_ISO_TIME = "2026-12-15T00:00:00Z"

# --------------------------------------------------------------------------
# 이력서 내용 (모든 이름·회사·학교·도메인은 가상)
# --------------------------------------------------------------------------
NAME = "한도윤"

# 인적사항 (생년월일·주소·병역은 D4-A에 따른 가상 값. 정답지에는 넣지 않는다)
PERSONAL = {
    "name_en": "HAN DOYUN",
    "birth": "2002.04.17",
    "military": "육군 병장 만기전역 (2022.03 ~ 2023.09)",
    "target_role": "백엔드 개발",
    "career_level": "신입",
    "phone": "010-0000-1234",
    "email": "doyun@mail.example",
    "address": "경기도 가람시 누리로 45, 102동 803호",
    "github": "git.example/doyun-han",
    "blog": "blog.example/doyun",
}

# 학력사항: (기간, 학교명, 전공, 학점, 구분)
EDUCATION = [
    ("2018.03 ~ 2021.02", "윤슬고등학교", "-", "-", "졸업"),
    ("2021.03 ~ 2027.02", "가람대학교", "컴퓨터공학과", "3.87 / 4.5", "졸업예정"),
]

# 경력사항: (기간, 회사명, [부서·직위 줄], [담당 업무 줄])
EXPERIENCES = [
    (
        "2026.07 ~ 2026.10",
        "모아커머스",
        ["백엔드개발팀 / 인턴", "(현장실습 학기제)"],
        [
            "주문 조회 API 평균 응답 1.2초 → 0.4초 단축 (N+1 쿼리 제거, 복합 인덱스 추가)",
            "정산 배치 리팩터링 (Spring Batch Step 분리, 전후 결과 비교 테스트 작성)",
            "GitHub Actions로 PR 단위 빌드·테스트 자동화 구성",
        ],
    ),
]

# 자격·어학: (구분, 이름, 등급·점수, 취득일)
CERTIFICATIONS = [
    ("자격증", "정보처리기사", "최종 합격", "2026.06"),
    ("자격증", "SQLD", "합격", "2025.09"),
    ("어학", "TOEIC", "850점", "2025.08"),
]

# 보유 기술: 표 한 칸에 쉼표로 나열 (정답지 skills의 유일한 출처)
SKILLS_CELL = "Java 17, Spring Boot, JPA, MySQL, Redis, Docker, AWS(EC2·RDS·S3), GitHub Actions"

# 대외활동: (구분, 기간, [활동명 줄], [주요 내용 줄])
ACTIVITIES = [
    (
        "프로젝트",
        "2025.07 ~ 2025.08",
        ["공연 예매 서비스", "(개인 프로젝트)"],
        [
            "Redis 분산락으로 좌석 중복 예매 방지 (동시 요청 500건 중 중복 0건)",
            "사용 기술: Java 17, Spring Boot, JPA, MySQL, Redis",
        ],
    ),
    (
        "프로젝트",
        "2026.03 ~ 2026.06",
        ["캡스톤디자인: 중고거래 채팅 서비스", "(4인 팀, 백엔드 담당)"],
        [
            "WebSocket 1:1 채팅 구현, 알림을 Kafka로 비동기 처리 (Kafka 입문)",
            "사용 기술: Spring Boot, WebSocket, Kafka, MySQL, Docker",
        ],
    ),
    (
        "프로젝트",
        "2026.11 ~ 현재",
        ["취준 알림 봇", "(개인 프로젝트)"],
        [
            "채용 공고를 하루 2회 수집해 조건에 맞으면 Slack 알림",
            "사용 기술: Python, Slack, GitHub Actions",
        ],
    ),
    (
        "수상",
        "2026.06",
        ["가람대학교 캡스톤디자인 경진대회 우수상"],
        ["중고거래 채팅 서비스 (4인 팀)"],
    ),
    (
        "동아리",
        "2024.03 ~ 2025.12",
        ["교내 개발 동아리 '코드누리'"],
        ["백엔드 파트 활동, Spring 스터디 12주 운영"],
    ),
]

# 자기소개서: (소제목, 본문) 4개 문단
COVER_LETTER = [
    (
        "[성장과정] 불편함을 기록하고 고치는 습관",
        "어릴 때 어머니가 엑셀로 정리하시던 가계부 옆에서 수식을 하나씩 따라 만들며, 반복되는 일을 "
        "자동으로 처리하는 데 재미를 느꼈습니다. 대학에 들어와 가장 기억에 남는 경험은 매 학기 종이로 "
        "받던 학과 사물함 신청을 동기 두 명과 함께 간단한 웹 페이지로 바꾼 일입니다. 신청이 시작되는 "
        "순간 요청이 몰리면서 같은 사물함이 두 사람에게 배정되는 문제가 생겼고, 그때 처음으로 동시성이라는 "
        "단어를 찾아보게 되었습니다. 군 복무 중에는 행정병으로 일하며 손으로 쓰던 장비 점검표를 "
        "스프레드시트로 옮겨 누락된 항목을 한눈에 볼 수 있게 했습니다. 문제를 그냥 넘기지 않고 기록하고, "
        "작게라도 직접 고쳐 보는 습관이 백엔드 개발자를 꿈꾸게 된 출발점입니다.",
    ),
    (
        "[지원동기] 트래픽이 몰리는 순간에도 흔들리지 않는 서비스",
        "모아커머스에서 현장실습 학기제 인턴으로 일하며, 주문 조회 API가 점심과 저녁 피크 시간마다 "
        "느려져 고객 문의가 늘어나는 것을 가까이에서 보았습니다. 실행 계획을 확인해 N+1 쿼리를 찾아내고 "
        "복합 인덱스를 추가해 평균 응답 시간을 1.2초에서 0.4초로 줄였을 때, 코드 몇 줄의 차이가 사용자의 "
        "기다림과 운영팀의 업무량을 함께 바꾼다는 것을 체감했습니다. 귀사는 많은 사용자가 동시에 이용하는 "
        "서비스를 직접 개발하고 운영하는 곳이기에, 제가 가장 관심을 두고 공부해 온 성능 개선과 동시성 "
        "제어를 실제 규모에서 경험할 수 있다고 생각해 지원했습니다. 신입으로서 빠르게 배우되, 측정하고 "
        "근거를 남기는 방식으로 팀에 기여하고 싶습니다.",
    ),
    (
        "[직무역량] 측정하고, 고치고, 다시 측정하는 개발",
        "첫째, 동시성 문제를 직접 다뤄 보았습니다. 개인 프로젝트로 공연 예매 서비스를 만들며 인기 좌석에 "
        "요청이 몰릴 때 중복 예매가 생기는 상황을 재현했고, DB 비관적 락과 Redis 분산락을 비교한 끝에 "
        "Redisson 분산락을 적용했습니다. 부하 테스트에서 동시 요청 500건 중 중복 예매가 0건임을 확인하고 "
        "비교 과정을 블로그에 정리했습니다. 둘째, 운영 중인 코드를 안전하게 고치는 경험을 했습니다. 인턴 "
        "기간에 하나의 긴 메서드로 되어 있던 정산 배치를 단계별 Step으로 나누면서, 리팩터링 전후 결과가 "
        "같은지 비교하는 테스트를 먼저 작성한 뒤 수정했습니다. 셋째, 협업과 배포 자동화에 익숙합니다. "
        "캡스톤 프로젝트에서 백엔드를 맡아 WebSocket 채팅을 구현하고 Kafka를 처음 도입해 보았으며, Docker와 "
        "GitHub Actions로 팀원 누구나 같은 환경에서 빌드하고 배포할 수 있게 했습니다.",
    ),
    (
        "[입사 후 포부] 맡은 API의 숫자를 책임지는 개발자",
        "입사 후 첫 1년은 담당 서비스의 코드와 데이터 흐름을 빠르게 익히고, 장애 대응 문서와 모니터링 "
        "지표를 읽는 일에 익숙해지겠습니다. 아직 프론트엔드 개발 경험이 없고 Kubernetes 환경에서 서비스를 "
        "운영해 본 적이 없다는 점은 제가 보완해야 할 부분입니다. 그래서 지금은 개인 실습 환경에 작은 "
        "클러스터를 구성해 공부하고 있으며, 프론트엔드 동료와 원활하게 소통할 수 있도록 API 문서화와 화면 "
        "구조의 기본도 함께 익히고 있습니다. 3년 뒤에는 제가 맡은 API의 응답 시간과 오류율을 숫자로 "
        "설명하고 개선할 수 있는, 팀이 믿고 맡길 수 있는 백엔드 개발자가 되겠습니다.",
    ),
]

STATEMENT = "위 기재 사항은 사실과 다름이 없음을 확인합니다."
SIGN_DATE = "2026년 12월 15일"
SIGN_NAME = "지원자  한도윤  (인)"

# 정답지에만 쓰는 값 (원문 자기소개서를 2~3문장으로 요약)
GOLD_SUMMARY = (
    "현장실습 학기제 인턴으로 주문 조회 API 평균 응답 시간을 1.2초에서 0.4초로 줄이고 정산 배치를 "
    "리팩터링하며, 측정하고 근거를 남기는 개발의 가치를 체감한 백엔드 신입 지원자다. "
    "공연 예매 서비스에서 Redis 분산락으로 동시성 문제를 해결했고, 캡스톤 프로젝트에서 WebSocket 채팅과 "
    "Kafka, Docker·GitHub Actions 기반 배포 자동화를 경험했다. "
    "프론트엔드와 Kubernetes 경험이 없는 점을 보완 중이며, 담당 API의 성능을 숫자로 책임지는 개발자가 되는 것이 목표다."
)


# --------------------------------------------------------------------------
# OWPML 공통 상수
# --------------------------------------------------------------------------
NS_DECL = (
    'xmlns:ha="http://www.hancom.co.kr/hwpml/2011/app" '
    'xmlns:hp="http://www.hancom.co.kr/hwpml/2011/paragraph" '
    'xmlns:hp10="http://www.hancom.co.kr/hwpml/2016/paragraph" '
    'xmlns:hs="http://www.hancom.co.kr/hwpml/2011/section" '
    'xmlns:hc="http://www.hancom.co.kr/hwpml/2011/core" '
    'xmlns:hh="http://www.hancom.co.kr/hwpml/2011/head" '
    'xmlns:hhs="http://www.hancom.co.kr/hwpml/2011/history" '
    'xmlns:hm="http://www.hancom.co.kr/hwpml/2011/master-page" '
    'xmlns:hpf="http://www.hancom.co.kr/schema/2011/hpf" '
    'xmlns:dc="http://purl.org/dc/elements/1.1/" '
    'xmlns:opf="http://www.idpf.org/2007/opf/" '
    'xmlns:ooxmlchart="http://www.hancom.co.kr/hwpml/2016/ooxmlchart" '
    'xmlns:hwpunitchar="http://www.hancom.co.kr/hwpml/2016/HwpUnitChar" '
    'xmlns:epub="http://www.idpf.org/2007/ops" '
    'xmlns:config="urn:oasis:names:tc:opendocument:xmlns:config:1.0"'
)
XML_HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes" ?>'
LANGS = ("hangul", "latin", "hanja", "japanese", "other", "symbol", "user")
FONT_LANGS = ("HANGUL", "LATIN", "HANJA", "JAPANESE", "OTHER", "SYMBOL", "USER")

# 글꼴 id (모든 언어에 같은 순서로 등록)
FONT_DOTUM, FONT_BATANG, FONT_MALGUN = 0, 1, 2

# A4 용지(HWPUNIT, 1mm ≈ 283.46)와 여백
PAGE_W, PAGE_H = 59528, 84186
MARGIN_LR, MARGIN_TOP, MARGIN_BOTTOM, MARGIN_HF = 5669, 4252, 4252, 1417
TEXT_W = PAGE_W - 2 * MARGIN_LR  # 48190

# 테두리/배경 id
BF_PAGE, BF_CHAR, BF_CELL, BF_LABEL = 1, 2, 3, 4

# 글자 모양 id: 0~6은 한글 기본 문서와 같은 기본값, 7부터 이 문서 전용
CP_BODY = 0
CP_LABEL, CP_TITLE, CP_HEADING, CP_VALUE, CP_CL_HEAD, CP_CL_BODY = 7, 8, 9, 10, 11, 12

# 문단 모양 id: 0~19는 한글 기본 문서와 같은 기본값, 20부터 이 문서 전용
PP_BODY = 0
PP_CENTER, PP_CELL_LEFT, PP_CELL_CENTER, PP_CL_BODY, PP_HEADING, PP_RIGHT, PP_CL_HEAD, PP_TABLE, PP_STATEMENT = (
    20, 21, 22, 23, 24, 25, 26, 27, 28,
)


# --------------------------------------------------------------------------
# header.xml 생성
# --------------------------------------------------------------------------
def _lang_attrs(value: int | str) -> str:
    return " ".join(f'{lang}="{value}"' for lang in LANGS)


def _fontfaces() -> str:
    fonts = [
        (FONT_DOTUM, "함초롬돋움", "FCAT_GOTHIC"),
        (FONT_BATANG, "함초롬바탕", "FCAT_MYUNGJO"),
        (FONT_MALGUN, "맑은 고딕", "FCAT_GOTHIC"),
    ]
    out = [f'<hh:fontfaces itemCnt="{len(FONT_LANGS)}">']
    for lang in FONT_LANGS:
        out.append(f'<hh:fontface lang="{lang}" fontCnt="{len(fonts)}">')
        for fid, face, family in fonts:
            out.append(
                f'<hh:font id="{fid}" face="{face}" type="TTF" isEmbedded="0">'
                f'<hh:typeInfo familyType="{family}" weight="6" proportion="4" contrast="0" '
                'strokeVariation="1" armStyle="1" letterform="1" midline="1" xHeight="1"/>'
                "</hh:font>"
            )
        out.append("</hh:fontface>")
    out.append("</hh:fontfaces>")
    return "".join(out)


def _border_fill(bid: int, line: str, face_color: str | None) -> str:
    # line: NONE 또는 SOLID. face_color가 있으면 칸 배경색을 칠한다.
    width = "0.12 mm" if line == "SOLID" else "0.1 mm"
    xml = (
        f'<hh:borderFill id="{bid}" threeD="0" shadow="0" centerLine="NONE" breakCellSeparateLine="0">'
        '<hh:slash type="NONE" Crooked="0" isCounter="0"/>'
        '<hh:backSlash type="NONE" Crooked="0" isCounter="0"/>'
        f'<hh:leftBorder type="{line}" width="{width}" color="#000000"/>'
        f'<hh:rightBorder type="{line}" width="{width}" color="#000000"/>'
        f'<hh:topBorder type="{line}" width="{width}" color="#000000"/>'
        f'<hh:bottomBorder type="{line}" width="{width}" color="#000000"/>'
        '<hh:diagonal type="SOLID" width="0.1 mm" color="#000000"/>'
    )
    if face_color is not None:
        xml += (
            f'<hc:fillBrush><hc:winBrush faceColor="{face_color}" hatchColor="#999999" alpha="0"/>'
            "</hc:fillBrush>"
        )
    return xml + "</hh:borderFill>"


def _border_fills() -> str:
    items = [
        _border_fill(BF_PAGE, "NONE", None),
        _border_fill(BF_CHAR, "NONE", "none"),
        _border_fill(BF_CELL, "SOLID", None),
        _border_fill(BF_LABEL, "SOLID", "#E9EEF4"),
    ]
    return f'<hh:borderFills itemCnt="{len(items)}">' + "".join(items) + "</hh:borderFills>"


def _char_pr(cid: int, height: int, font: int, *, bold: bool = False, color: str = "#000000", spacing: int = 0) -> str:
    return (
        f'<hh:charPr id="{cid}" height="{height}" textColor="{color}" shadeColor="none" '
        f'useFontSpace="0" useKerning="0" symMark="NONE" borderFillIDRef="{BF_CHAR}">'
        f"<hh:fontRef {_lang_attrs(font)}/>"
        f"<hh:ratio {_lang_attrs(100)}/>"
        f"<hh:spacing {_lang_attrs(spacing)}/>"
        f"<hh:relSz {_lang_attrs(100)}/>"
        f"<hh:offset {_lang_attrs(0)}/>"
        + ("<hh:bold/>" if bold else "")
        + '<hh:underline type="NONE" shape="SOLID" color="#000000"/>'
        '<hh:strikeout shape="NONE" color="#000000"/>'
        '<hh:outline type="NONE"/>'
        '<hh:shadow type="NONE" color="#C0C0C0" offsetX="10" offsetY="10"/>'
        "</hh:charPr>"
    )


def _char_properties() -> str:
    items = [
        # 한글 기본 문서의 글자 모양 0~6
        _char_pr(0, 1000, FONT_BATANG),
        _char_pr(1, 1000, FONT_DOTUM),
        _char_pr(2, 900, FONT_DOTUM),
        _char_pr(3, 900, FONT_BATANG),
        _char_pr(4, 900, FONT_DOTUM, spacing=-5),
        _char_pr(5, 1600, FONT_DOTUM, color="#2E74B5"),
        _char_pr(6, 1100, FONT_DOTUM),
        # 이 문서 전용
        _char_pr(CP_LABEL, 900, FONT_MALGUN, bold=True),
        _char_pr(CP_TITLE, 1800, FONT_MALGUN, bold=True, spacing=10),
        _char_pr(CP_HEADING, 1100, FONT_MALGUN, bold=True),
        _char_pr(CP_VALUE, 900, FONT_MALGUN),
        _char_pr(CP_CL_HEAD, 1100, FONT_BATANG, bold=True),
        _char_pr(CP_CL_BODY, 1050, FONT_BATANG),
    ]
    return f'<hh:charProperties itemCnt="{len(items)}">' + "".join(items) + "</hh:charProperties>"


def _margin(intent: int, left: int, prev: int, next_: int, line: int, half: bool) -> str:
    # 한글은 HwpUnitChar 분기(case)에 기본값(default)의 절반 값을 쓴다.
    d = 2 if half else 1
    return (
        "<hh:margin>"
        f'<hc:intent value="{intent // d}" unit="HWPUNIT"/>'
        f'<hc:left value="{left // d}" unit="HWPUNIT"/>'
        '<hc:right value="0" unit="HWPUNIT"/>'
        f'<hc:prev value="{prev // d}" unit="HWPUNIT"/>'
        f'<hc:next value="{next_ // d}" unit="HWPUNIT"/>'
        "</hh:margin>"
        f'<hh:lineSpacing type="PERCENT" value="{line}" unit="HWPUNIT"/>'
    )


def _para_pr(
    pid: int,
    *,
    align: str = "JUSTIFY",
    tab: int = 0,
    condense: int = 0,
    outline: int | None = None,
    outline_switch: bool = False,
    break_non_latin: str = "KEEP_WORD",
    keep_with_next: int = 0,
    intent: int = 0,
    left: int = 0,
    prev: int = 0,
    next_: int = 0,
    line: int = 160,
) -> str:
    if outline is None:
        heading = '<hh:heading type="NONE" idRef="0" level="0"/>'
    elif outline_switch:
        # 개요 8~10은 2016 확장 문법이라 switch로 감싼다(한글 기본 문서와 같음).
        heading = (
            '<hp:switch><hp:case hp:required-namespace="http://www.hancom.co.kr/hwpml/2016/paragraph">'
            f'<hh:heading type="OUTLINE" idRef="0" level="{outline}"/></hp:case>'
            '<hp:default><hh:heading type="NONE" idRef="0" level="0"/></hp:default></hp:switch>'
        )
    else:
        heading = f'<hh:heading type="OUTLINE" idRef="0" level="{outline}"/>'
    return (
        f'<hh:paraPr id="{pid}" tabPrIDRef="{tab}" condense="{condense}" fontLineHeight="0" snapToGrid="1" '
        'suppressLineNumbers="0" checked="0" textDir="LTR">'
        f'<hh:align horizontal="{align}" vertical="BASELINE"/>'
        f"{heading}"
        f'<hh:breakSetting breakLatinWord="KEEP_WORD" breakNonLatinWord="{break_non_latin}" widowOrphan="0" '
        f'keepWithNext="{keep_with_next}" keepLines="0" pageBreakBefore="0" lineWrap="BREAK"/>'
        '<hh:autoSpacing eAsianEng="0" eAsianNum="0"/>'
        '<hp:switch><hp:case hp:required-namespace="http://www.hancom.co.kr/hwpml/2016/HwpUnitChar">'
        f"{_margin(intent, left, prev, next_, line, True)}</hp:case>"
        f"<hp:default>{_margin(intent, left, prev, next_, line, False)}</hp:default></hp:switch>"
        f'<hh:border borderFillIDRef="{BF_CHAR}" offsetLeft="0" offsetRight="0" offsetTop="0" '
        'offsetBottom="0" connect="0" ignoreMargin="0"/>'
        "</hh:paraPr>"
    )


def _para_properties() -> str:
    items = [
        # 한글 기본 문서의 문단 모양 0~19 (바탕글·본문·개요 1~10·머리말·각주·메모·차례·캡션)
        _para_pr(0, break_non_latin="BREAK_WORD"),
        _para_pr(1, left=3000),
    ]
    for level in range(7):  # 개요 1~7
        items.append(_para_pr(2 + level, tab=1, condense=20, outline=level, left=2000 * (level + 1)))
    items += [
        _para_pr(9, break_non_latin="BREAK_WORD", line=150),
        _para_pr(10, intent=-2620, line=130),
        _para_pr(11, align="LEFT", break_non_latin="BREAK_WORD", line=130),
        _para_pr(12, align="LEFT", tab=1, condense=20, break_non_latin="BREAK_WORD", prev=2400, next_=600),
        _para_pr(13, align="LEFT", tab=2, break_non_latin="BREAK_WORD", next_=1400),
        _para_pr(14, align="LEFT", tab=2, break_non_latin="BREAK_WORD", left=2200, next_=1400),
        _para_pr(15, align="LEFT", tab=2, break_non_latin="BREAK_WORD", left=4400, next_=1400),
        _para_pr(16, tab=1, outline=8, outline_switch=True, left=18000),
        _para_pr(17, tab=1, outline=9, outline_switch=True, left=20000),
        _para_pr(18, tab=1, outline=7, outline_switch=True, left=16000),
        _para_pr(19, next_=1600, line=150),
        # 이 문서 전용
        _para_pr(PP_CENTER, align="CENTER", line=160),
        _para_pr(PP_CELL_LEFT, align="LEFT", break_non_latin="BREAK_WORD", line=120),
        _para_pr(PP_CELL_CENTER, align="CENTER", break_non_latin="BREAK_WORD", line=120),
        _para_pr(PP_CL_BODY, intent=1000, next_=1000, line=170, break_non_latin="BREAK_WORD"),
        _para_pr(PP_HEADING, align="LEFT", keep_with_next=1, prev=800, next_=300, line=130),
        _para_pr(PP_RIGHT, align="RIGHT", line=160),
        _para_pr(PP_CL_HEAD, align="LEFT", keep_with_next=1, prev=600, next_=300, line=150),
        _para_pr(PP_TABLE, align="LEFT", line=100),  # 표를 담는 문단
        _para_pr(PP_STATEMENT, align="CENTER", prev=1400, line=160),  # 확인 문구(위 여백)
    ]
    return f'<hh:paraProperties itemCnt="{len(items)}">' + "".join(items) + "</hh:paraProperties>"


def _numberings() -> str:
    # 한글 기본 문서의 개요 번호 모양 (개요 문단 모양이 참조)
    heads = [
        ("DIGIT", "^1.", 0), ("HANGUL_SYLLABLE", "^2.", 0), ("DIGIT", "^3)", 0),
        ("HANGUL_SYLLABLE", "^4)", 0), ("DIGIT", "(^5)", 0), ("HANGUL_SYLLABLE", "(^6)", 0),
        ("CIRCLED_DIGIT", "^7", 1), ("CIRCLED_HANGUL_SYLLABLE", "^8", 1),
        ("HANGUL_JAMO", "", 0), ("ROMAN_SMALL", "", 1),
    ]
    out = ['<hh:numberings itemCnt="1"><hh:numbering id="1" start="0">']
    for level, (fmt, text, checkable) in enumerate(heads, start=1):
        attrs = (
            f'start="1" level="{level}" align="LEFT" useInstWidth="1" autoIndent="1" widthAdjust="0" '
            f'textOffsetType="PERCENT" textOffset="50" numFormat="{fmt}" charPrIDRef="4294967295" '
            f'checkable="{checkable}"'
        )
        out.append(f"<hh:paraHead {attrs}>{text}</hh:paraHead>" if text else f"<hh:paraHead {attrs}/>")
    out.append("</hh:numbering></hh:numberings>")
    return "".join(out)


def _styles() -> str:
    # (종류, 이름, 영문 이름, 문단 모양, 글자 모양) — 한글 기본 문서의 스타일 목록
    styles = [
        ("PARA", "바탕글", "Normal", 0, 0),
        ("PARA", "본문", "Body", 1, 0),
    ]
    styles += [("PARA", f"개요 {i}", f"Outline {i}", 1 + i, 0) for i in range(1, 8)]
    styles += [
        ("PARA", "개요 8", "Outline 8", 18, 0),
        ("PARA", "개요 9", "Outline 9", 16, 0),
        ("PARA", "개요 10", "Outline 10", 17, 0),
        ("CHAR", "쪽 번호", "Page Number", 0, 1),
        ("CHAR", "줄 번호", "Line Number", 0, 0),
        ("PARA", "머리말", "Header", 9, 2),
        ("PARA", "각주", "Footnote", 10, 3),
        ("PARA", "미주", "Endnote", 10, 3),
        ("PARA", "메모", "Memo", 11, 4),
        ("PARA", "차례 제목", "TOC Heading", 12, 5),
        ("PARA", "차례 1", "TOC 1", 13, 6),
        ("PARA", "차례 2", "TOC 2", 14, 6),
        ("PARA", "차례 3", "TOC 3", 15, 6),
        ("PARA", "캡션", "Caption", 19, 0),
    ]
    out = [f'<hh:styles itemCnt="{len(styles)}">']
    for sid, (kind, name, eng, ppr, cpr) in enumerate(styles):
        next_id = sid if kind == "PARA" else 0
        out.append(
            f'<hh:style id="{sid}" type="{kind}" name="{name}" engName="{eng}" paraPrIDRef="{ppr}" '
            f'charPrIDRef="{cpr}" nextStyleIDRef="{next_id}" langID="1042" lockForm="0"/>'
        )
    out.append("</hh:styles>")
    return "".join(out)


def build_header_xml() -> str:
    tab_props = (
        '<hh:tabProperties itemCnt="3">'
        '<hh:tabPr id="0" autoTabLeft="0" autoTabRight="0"/>'
        '<hh:tabPr id="1" autoTabLeft="1" autoTabRight="0"/>'
        '<hh:tabPr id="2" autoTabLeft="0" autoTabRight="1"/>'
        "</hh:tabProperties>"
    )
    return (
        f'{XML_HEAD}<hh:head {NS_DECL} version="1.5" secCnt="1">'
        '<hh:beginNum page="1" footnote="1" endnote="1" pic="1" tbl="1" equation="1"/>'
        "<hh:refList>"
        f"{_fontfaces()}{_border_fills()}{_char_properties()}{tab_props}{_numberings()}"
        f"{_para_properties()}{_styles()}"
        "</hh:refList>"
        '<hh:compatibleDocument targetProgram="HWP201X"><hh:layoutCompatibility/></hh:compatibleDocument>'
        '<hh:docOption><hh:linkinfo path="" pageInherit="0" footnoteInherit="0"/></hh:docOption>'
        '<hh:trackchageConfig flags="56"/>'
        "</hh:head>"
    )


# --------------------------------------------------------------------------
# section0.xml 생성
# --------------------------------------------------------------------------
class IdGen:
    """문단·표 id를 순서대로 매긴다(결정적)."""

    def __init__(self) -> None:
        self._next = 0

    def __call__(self) -> int:
        value = self._next
        self._next += 1
        return value


def _sec_pr() -> str:
    # 첫 문단 첫 run에 들어가는 구역 설정(용지 A4 세로, 여백, 각주/미주, 쪽 테두리)
    note_common = (
        '<hp:autoNumFormat type="DIGIT" userChar="" prefixChar="" suffixChar=")" supscript="0"/>'
    )
    page_border = "".join(
        f'<hp:pageBorderFill type="{kind}" borderFillIDRef="{BF_PAGE}" textBorder="PAPER" headerInside="0" '
        'footerInside="0" fillArea="PAPER"><hp:offset left="1417" right="1417" top="1417" bottom="1417"/>'
        "</hp:pageBorderFill>"
        for kind in ("BOTH", "EVEN", "ODD")
    )
    return (
        '<hp:secPr id="" textDirection="HORIZONTAL" spaceColumns="1134" tabStop="8000" tabStopVal="4000" '
        'tabStopUnit="HWPUNIT" outlineShapeIDRef="1" memoShapeIDRef="0" textVerticalWidthHead="0" '
        'masterPageCnt="0">'
        '<hp:grid lineGrid="0" charGrid="0" wonggojiFormat="0"/>'
        '<hp:startNum pageStartsOn="BOTH" page="0" pic="0" tbl="0" equation="0"/>'
        '<hp:visibility hideFirstHeader="0" hideFirstFooter="0" hideFirstMasterPage="0" border="SHOW_ALL" '
        'fill="SHOW_ALL" hideFirstPageNum="0" hideFirstEmptyLine="0" showLineNumber="0"/>'
        '<hp:lineNumberShape restartType="0" countBy="0" distance="0" startNumber="0"/>'
        f'<hp:pagePr landscape="WIDELY" width="{PAGE_W}" height="{PAGE_H}" gutterType="LEFT_ONLY">'
        f'<hp:margin header="{MARGIN_HF}" footer="{MARGIN_HF}" gutter="0" left="{MARGIN_LR}" '
        f'right="{MARGIN_LR}" top="{MARGIN_TOP}" bottom="{MARGIN_BOTTOM}"/></hp:pagePr>'
        f"<hp:footNotePr>{note_common}"
        '<hp:noteLine length="-1" type="SOLID" width="0.12 mm" color="#000000"/>'
        '<hp:noteSpacing betweenNotes="283" belowLine="567" aboveLine="850"/>'
        '<hp:numbering type="CONTINUOUS" newNum="1"/>'
        '<hp:placement place="EACH_COLUMN" beneathText="0"/></hp:footNotePr>'
        f"<hp:endNotePr>{note_common}"
        '<hp:noteLine length="14692344" type="SOLID" width="0.12 mm" color="#000000"/>'
        '<hp:noteSpacing betweenNotes="0" belowLine="567" aboveLine="850"/>'
        '<hp:numbering type="CONTINUOUS" newNum="1"/>'
        '<hp:placement place="END_OF_DOCUMENT" beneathText="0"/></hp:endNotePr>'
        f"{page_border}"
        "</hp:secPr>"
        '<hp:ctrl><hp:colPr id="" type="NEWSPAPER" layout="LEFT" colCount="1" sameSz="1" sameGap="0"/></hp:ctrl>'
    )


def _p_open(ids: IdGen, para_pr: int, page_break: bool = False) -> str:
    return (
        f'<hp:p id="{ids()}" paraPrIDRef="{para_pr}" styleIDRef="0" pageBreak="{int(page_break)}" '
        'columnBreak="0" merged="0">'
    )


def _run(text: str, char_pr: int) -> str:
    # <hp:t> 안에는 글자만 넣는다(탭·줄바꿈 요소 금지: 추출기가 뒤 글자를 잃음).
    if not text:
        return f'<hp:run charPrIDRef="{char_pr}"><hp:t/></hp:run>'
    return f'<hp:run charPrIDRef="{char_pr}"><hp:t>{escape(text)}</hp:t></hp:run>'


def para(ids: IdGen, text: str, para_pr: int = PP_BODY, char_pr: int = CP_BODY, page_break: bool = False) -> str:
    return _p_open(ids, para_pr, page_break) + _run(text, char_pr) + "</hp:p>"


class Cell:
    """표 한 칸. lines는 칸 안 문단(한 줄씩)."""

    def __init__(self, lines: list[str] | str, *, label: bool = False, col_span: int = 1, row_span: int = 1,
                 align_center: bool | None = None) -> None:
        self.lines = [lines] if isinstance(lines, str) else list(lines)
        self.label = label
        self.col_span = col_span
        self.row_span = row_span
        self.align_center = label if align_center is None else align_center


def table(ids: IdGen, col_widths: list[int], rows: list[list[Cell]], row_heights: list[int]) -> str:
    """hp:tbl/hp:tr/hp:tc/hp:subList/hp:p 정식 구조의 표를 한 문단으로 만든다.

    rows의 각 행에는 그 행에서 '시작하는' 칸만 넣는다(위 행에서 세로로 합쳐진 칸은 생략).
    """
    assert sum(col_widths) == TEXT_W, sum(col_widths)
    n_rows, n_cols = len(rows), len(col_widths)
    occupied = [[False] * n_cols for _ in range(n_rows)]
    tr_xml: list[str] = []
    for r, row in enumerate(rows):
        c = 0
        cells_xml: list[str] = []
        for cell in row:
            while occupied[r][c]:
                c += 1
            for dr in range(cell.row_span):
                for dc in range(cell.col_span):
                    assert not occupied[r + dr][c + dc], (r, c)
                    occupied[r + dr][c + dc] = True
            width = sum(col_widths[c:c + cell.col_span])
            height = sum(row_heights[r:r + cell.row_span])
            pp = PP_CELL_CENTER if cell.align_center else PP_CELL_LEFT
            cp = CP_LABEL if cell.label else CP_VALUE
            bf = BF_LABEL if cell.label else BF_CELL
            paras = "".join(para(ids, line, pp, cp) for line in cell.lines)
            cells_xml.append(
                f'<hp:tc name="" header="0" hasMargin="0" protect="0" editable="0" dirty="0" borderFillIDRef="{bf}">'
                '<hp:subList id="" textDirection="HORIZONTAL" lineWrap="BREAK" vertAlign="CENTER" '
                'linkListIDRef="0" linkListNextIDRef="0" textWidth="0" textHeight="0" hasTextRef="0" hasNumRef="0">'
                f"{paras}</hp:subList>"
                f'<hp:cellAddr colAddr="{c}" rowAddr="{r}"/>'
                f'<hp:cellSpan colSpan="{cell.col_span}" rowSpan="{cell.row_span}"/>'
                f'<hp:cellSz width="{width}" height="{height}"/>'
                '<hp:cellMargin left="510" right="510" top="141" bottom="141"/>'
                "</hp:tc>"
            )
            c += cell.col_span
        tr_xml.append("<hp:tr>" + "".join(cells_xml) + "</hp:tr>")
    assert all(all(row) for row in occupied), "표에 빈 칸 주소가 있습니다"
    tbl = (
        f'<hp:tbl id="{1000 + ids()}" zOrder="0" numberingType="TABLE" textWrap="TOP_AND_BOTTOM" '
        'textFlow="BOTH_SIDES" lock="0" dropcapstyle="None" pageBreak="CELL" repeatHeader="0" '
        f'rowCnt="{n_rows}" colCnt="{n_cols}" cellSpacing="0" borderFillIDRef="{BF_CELL}" noAdjust="0">'
        f'<hp:sz width="{TEXT_W}" widthRelTo="ABSOLUTE" height="{sum(row_heights)}" heightRelTo="ABSOLUTE" protect="0"/>'
        '<hp:pos treatAsChar="1" affectLSpacing="0" flowWithText="1" allowOverlap="0" holdAnchorAndSO="0" '
        'vertRelTo="PARA" horzRelTo="COLUMN" vertAlign="TOP" horzAlign="LEFT" vertOffset="0" horzOffset="0"/>'
        '<hp:outMargin left="0" right="0" top="0" bottom="0"/>'
        '<hp:inMargin left="510" right="510" top="141" bottom="141"/>'
        + "".join(tr_xml)
        + "</hp:tbl>"
    )
    return _p_open(ids, PP_TABLE) + f'<hp:run charPrIDRef="{CP_BODY}">{tbl}</hp:run></hp:p>'


def heading(ids: IdGen, text: str) -> str:
    return para(ids, text, PP_HEADING, CP_HEADING)


def build_section_xml() -> tuple[str, list[str]]:
    """section0.xml 본문과 미리보기용 텍스트 줄을 함께 돌려준다."""
    ids = IdGen()
    W = TEXT_W
    p = PERSONAL
    body: list[str] = []
    preview: list[str] = []

    # 제목 문단: 첫 run에 구역 설정(secPr)과 단 설정을 넣는다.
    body.append(
        _p_open(ids, PP_CENTER)
        + f'<hp:run charPrIDRef="{CP_BODY}">{_sec_pr()}</hp:run>'
        + _run("이 력 서", CP_TITLE)
        + "</hp:p>"
    )
    preview.append("이 력 서")

    # 1) 인적사항: 사진 칸(세로 4칸 합침) + 라벨/값 쌍
    body.append(heading(ids, "인적사항"))
    photo_w, label_w = 8500, 6300
    value_w = (W - photo_w - 2 * label_w) // 2
    cols = [photo_w, label_w, value_w, label_w, W - photo_w - 2 * label_w - value_w]
    L = lambda s: Cell(s, label=True)  # noqa: E731
    V = Cell
    rows = [
        [Cell([""], row_span=4), L("성명"), V(NAME), L("영문 성명"), V(p["name_en"])],
        [L("생년월일"), V(p["birth"]), L("병역"), V(p["military"])],
        [L("지원 분야"), V(p["target_role"]), L("신입/경력"), V(p["career_level"])],
        [L("휴대전화"), V(p["phone"]), L("이메일"), V(p["email"])],
        [Cell("주소", label=True, col_span=2), Cell(p["address"], col_span=3)],
        [Cell("GitHub", label=True, col_span=2), V(p["github"]), L("블로그"), V(p["blog"])],
    ]
    body.append(table(ids, cols, rows, [2400, 2400, 2400, 2400, 1500, 1500]))
    preview += ["인적사항", f"성명 {NAME}", f"지원 분야 {p['target_role']}"]

    # 2) 학력사항
    body.append(heading(ids, "학력사항"))
    cols = [10500, 11000, 10500, 8000, W - 40000]
    rows = [[L("재학 기간"), L("학교명"), L("전공"), L("학점"), L("구분")]]
    for period, school, major, gpa, kind in EDUCATION:
        rows.append([Cell(period, align_center=True), Cell(school, align_center=True),
                     Cell(major, align_center=True), Cell(gpa, align_center=True), Cell(kind, align_center=True)])
    body.append(table(ids, cols, rows, [1500] * len(rows)))
    preview += ["학력사항"] + [f"{e[0]} {e[1]} {e[2]} {e[4]}" for e in EDUCATION]

    # 3) 경력사항: 담당 업무는 한 줄씩 별도 문단
    body.append(heading(ids, "경력사항"))
    cols = [8800, 7000, 8000, W - 23800]
    rows = [[L("근무 기간"), L("회사명"), L("부서 / 직위"), L("담당 업무")]]
    for period, org, role_lines, duties in EXPERIENCES:
        rows.append([Cell(period, align_center=True), Cell(org, align_center=True),
                     Cell(role_lines, align_center=True), Cell([f"- {d}" for d in duties])])
    body.append(table(ids, cols, rows, [1500] + [4000] * len(EXPERIENCES)))
    preview += ["경력사항"] + [f"{e[0]} {e[1]}" for e in EXPERIENCES]

    # 4) 자격·어학 + 보유 기술(한 칸에 쉼표 나열)
    body.append(heading(ids, "자격·어학"))
    cols = [8000, 16000, 10000, W - 34000]
    rows = [[L("구분"), L("자격·어학명"), L("등급·점수"), L("취득일")]]
    for kind, cert, grade, date in CERTIFICATIONS:
        rows.append([Cell(kind, align_center=True), Cell(cert, align_center=True),
                     Cell(grade, align_center=True), Cell(date, align_center=True)])
    rows.append([L("보유 기술"), Cell(SKILLS_CELL, col_span=3)])
    body.append(table(ids, cols, rows, [1500] * len(rows)))
    preview += ["자격·어학"] + [c[1] for c in CERTIFICATIONS] + [f"보유 기술 {SKILLS_CELL}"]

    # 5) 대외활동 (프로젝트·수상·동아리)
    body.append(heading(ids, "대외활동"))
    cols = [5500, 8800, 10500, W - 24800]
    rows = [[L("구분"), L("기간"), L("활동명"), L("주요 내용")]]
    heights = [1500]
    for kind, period, title_lines, details in ACTIVITIES:
        rows.append([Cell(kind, align_center=True), Cell(period, align_center=True),
                     Cell(title_lines, align_center=True), Cell([f"- {d}" for d in details])])
        heights.append(1500 if len(details) == 1 else 3000)
    body.append(table(ids, cols, rows, heights))
    preview += ["대외활동"] + [f"{a[1]} {a[2][0]}" for a in ACTIVITIES]

    # 확인 문구와 서명
    body.append(para(ids, STATEMENT, PP_STATEMENT, CP_BODY))
    body.append(para(ids, SIGN_DATE, PP_CENTER, CP_BODY))
    body.append(para(ids, SIGN_NAME, PP_RIGHT, CP_BODY))

    # 6) 자기소개서: 새 쪽에서 시작, 소제목 + 긴 문단 4개
    body.append(para(ids, "자기소개서", PP_CENTER, CP_TITLE, page_break=True))
    preview.append("자기소개서")
    for title, text in COVER_LETTER:
        body.append(para(ids, title, PP_CL_HEAD, CP_CL_HEAD))
        body.append(para(ids, text, PP_CL_BODY, CP_CL_BODY))
        preview.append(title)

    xml = f"{XML_HEAD}<hs:sec {NS_DECL}>" + "".join(body) + "</hs:sec>"
    return xml, preview


# --------------------------------------------------------------------------
# 패키지 부속 파일
# --------------------------------------------------------------------------
def build_version_xml() -> str:
    return (
        f'{XML_HEAD}<hv:HCFVersion xmlns:hv="http://www.hancom.co.kr/hwpml/2011/version" '
        'tagetApplication="WORDPROCESSOR" major="5" minor="1" micro="1" buildNumber="0" os="1" '
        'xmlVersion="1.5" application="Hancom Office Hangul" appVersion="13, 0, 0, 1408 WIN32LEWindows_10"/>'
    )


def build_settings_xml() -> str:
    return (
        f'{XML_HEAD}<ha:HWPApplicationSetting xmlns:ha="http://www.hancom.co.kr/hwpml/2011/app" '
        'xmlns:config="urn:oasis:names:tc:opendocument:xmlns:config:1.0">'
        '<ha:CaretPosition listIDRef="0" paraIDRef="0" pos="0"/></ha:HWPApplicationSetting>'
    )


def build_container_xml() -> str:
    return (
        f'{XML_HEAD}<ocf:container xmlns:ocf="urn:oasis:names:tc:opendocument:xmlns:container" '
        'xmlns:hpf="http://www.hancom.co.kr/schema/2011/hpf"><ocf:rootfiles>'
        '<ocf:rootfile full-path="Contents/content.hpf" media-type="application/hwpml-package+xml"/>'
        '<ocf:rootfile full-path="Preview/PrvText.txt" media-type="text/plain"/>'
        '<ocf:rootfile full-path="META-INF/container.rdf" media-type="application/rdf+xml"/>'
        "</ocf:rootfiles></ocf:container>"
    )


def build_manifest_xml() -> str:
    return f'{XML_HEAD}<odf:manifest xmlns:odf="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0"/>'


def build_container_rdf() -> str:
    pkg = "http://www.hancom.co.kr/hwpml/2016/meta/pkg#"
    parts = [("Contents/header.xml", "HeaderFile"), ("Contents/section0.xml", "SectionFile")]
    body = "".join(
        f'<rdf:Description rdf:about=""><ns0:hasPart xmlns:ns0="{pkg}" rdf:resource="{path}"/></rdf:Description>'
        f'<rdf:Description rdf:about="{path}"><rdf:type rdf:resource="{pkg}{kind}"/></rdf:Description>'
        for path, kind in parts
    )
    return (
        f'{XML_HEAD}<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">{body}'
        f'<rdf:Description rdf:about=""><rdf:type rdf:resource="{pkg}Document"/></rdf:Description></rdf:RDF>'
    )


def build_content_hpf() -> str:
    return (
        f"{XML_HEAD}<opf:package {NS_DECL} version=\"\" unique-identifier=\"\" id=\"\">"
        "<opf:metadata>"
        f"<opf:title>{NAME} 이력서</opf:title><opf:language>ko</opf:language>"
        '<opf:meta name="creator" content="text">synthetic-data-generator</opf:meta>'
        '<opf:meta name="subject" content="text">가상 지원자 p01 이력서 (테스트용 합성 데이터)</opf:meta>'
        '<opf:meta name="description" content="text"/>'
        '<opf:meta name="lastsaveby" content="text">synthetic-data-generator</opf:meta>'
        f'<opf:meta name="CreatedDate" content="text">{FIXED_ISO_TIME}</opf:meta>'
        f'<opf:meta name="ModifiedDate" content="text">{FIXED_ISO_TIME}</opf:meta>'
        '<opf:meta name="date" content="text">2026년 12월 15일 화요일 오전 9:00:00</opf:meta>'
        '<opf:meta name="keyword" content="text"/>'
        "</opf:metadata>"
        "<opf:manifest>"
        '<opf:item id="header" href="Contents/header.xml" media-type="application/xml"/>'
        '<opf:item id="section0" href="Contents/section0.xml" media-type="application/xml"/>'
        '<opf:item id="settings" href="settings.xml" media-type="application/xml"/>'
        "</opf:manifest>"
        '<opf:spine><opf:itemref idref="header" linear="yes"/><opf:itemref idref="section0" linear="yes"/></opf:spine>'
        "</opf:package>"
    )


def build_package() -> list[tuple[str, bytes]]:
    """zip에 넣을 (경로, 바이트) 목록. 순서는 한글이 저장하는 순서를 따른다."""
    section_xml, preview = build_section_xml()
    return [
        ("mimetype", b"application/hwp+zip"),
        ("version.xml", build_version_xml().encode("utf-8")),
        ("Contents/header.xml", build_header_xml().encode("utf-8")),
        ("Contents/section0.xml", section_xml.encode("utf-8")),
        ("Preview/PrvText.txt", "\r\n".join(preview).encode("utf-8")),
        ("settings.xml", build_settings_xml().encode("utf-8")),
        ("META-INF/container.rdf", build_container_rdf().encode("utf-8")),
        ("Contents/content.hpf", build_content_hpf().encode("utf-8")),
        ("META-INF/container.xml", build_container_xml().encode("utf-8")),
        ("META-INF/manifest.xml", build_manifest_xml().encode("utf-8")),
    ]


def write_hwpx(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as zf:
        for name, data in build_package():
            info = zipfile.ZipInfo(name, date_time=FIXED_ZIP_TIME)
            # mimetype은 첫 항목·무압축이어야 한다(OCF 규칙). 나머지는 deflate.
            info.compress_type = zipfile.ZIP_STORED if name == "mimetype" else zipfile.ZIP_DEFLATED
            info.create_system = 0  # 실행 OS와 무관하게 같은 바이트
            info.external_attr = 0
            zf.writestr(info, data, compresslevel=6 if name != "mimetype" else None)


# --------------------------------------------------------------------------
# 정답지 (CPA-45 Resume 스키마)
# --------------------------------------------------------------------------
def build_gold() -> dict:
    def details(lines: list[str]) -> tuple[list[str], list[str]]:
        tech: list[str] = []
        highlights: list[str] = []
        for line in lines:
            if line.startswith("사용 기술: "):
                tech = [t.strip() for t in line[len("사용 기술: "):].split(",")]
            else:
                highlights.append(line)
        return tech, highlights

    projects, awards, activities = [], [], []
    for kind, period, title_lines, lines in ACTIVITIES:
        if kind == "프로젝트":
            tech, highlights = details(lines)
            projects.append({
                "name": title_lines[0],
                "period": period,
                "role": title_lines[1].strip("()"),
                "tech": tech,
                "highlights": highlights,
            })
        elif kind == "수상":
            awards.append(title_lines[0])
        else:
            activities.append(title_lines[0])

    # skills: 보유 기술 칸만. AWS(EC2·RDS·S3)는 AWS, EC2, RDS, S3로 나눈다(§7).
    skills: list[str] = []
    for item in SKILLS_CELL.split(", "):
        if item.startswith("AWS(") and item.endswith(")"):
            skills.append("AWS")
            skills += item[4:-1].split("·")
        else:
            skills.append(item)

    return {
        "name": NAME,
        "target_role": PERSONAL["target_role"],  # 원문 '지원 분야' 칸에 글자 그대로 있음
        "career_level": PERSONAL["career_level"],  # 원문 '신입/경력' 칸에 글자 그대로 있음
        "summary": GOLD_SUMMARY,
        "skills": skills,
        "experiences": [
            {
                "organization": org,
                "role": " ".join(role_lines).replace(" / ", " "),
                "period": period,
                "highlights": duties,
            }
            for period, org, role_lines, duties in EXPERIENCES
        ],
        "projects": projects,
        "education": [
            {
                "school": school,
                "major": "" if major == "-" else major,
                "degree": kind,
                "period": period,
                "gpa": "" if gpa == "-" else gpa,
            }
            for period, school, major, gpa, kind in EDUCATION
        ],
        "certifications": [f"{name} {grade}" if kind == "어학" else name for kind, name, grade, _ in CERTIFICATIONS],
        "awards": awards,
        "activities": activities,
        "links": [PERSONAL["github"], PERSONAL["blog"]],
        "unclear": [],
    }


def write_gold(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(build_gold(), ensure_ascii=False, indent=2) + "\n"
    path.write_bytes(text.encode("utf-8"))


def main() -> None:
    parser = argparse.ArgumentParser(description="p01 한도윤 가상 이력서(.hwpx)와 정답지 생성")
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR, help="출력 폴더 (기본: data/resumes/p01)")
    args = parser.parse_args()
    write_hwpx(args.out_dir / HWPX_NAME)
    write_gold(args.out_dir / GOLD_NAME)
    print(f"wrote {args.out_dir / HWPX_NAME}")
    print(f"wrote {args.out_dir / GOLD_NAME}")


if __name__ == "__main__":
    main()
