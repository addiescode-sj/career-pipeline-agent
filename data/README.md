# data

가상 지원자 이력서 원본입니다. 사람·회사·학교·연락처는 모두 가상이고, 도메인은 `.example`만 씁니다. 주민번호 형식은 넣지 않습니다.

| 지원자 | 분야 | 원본 형식 |
| --- | --- | --- |
| p01 한도윤 | 백엔드 | 한글 `.hwpx` (국내 표준 표 양식 + 자기소개서) |
| p02 서지안 | 프론트엔드 + 백엔드 | Word `.docx` (2단, 프로젝트 중심) |
| p03 문채원 | 데이터 + AI + 리서처 | PDF (영문 학술 CV 2쪽) |

- `resumes/<id>/`: 원본 이력서와 정답지 `expected_resume.json`(CPA-45 `Resume` 형식)
- `resumes/fit_expectation.md`: 지원자 × 분야 기대 핏
- `generators/`: 생성 스크립트. 레포 루트에서 실행하면 같은 파일이 다시 만들어집니다.

```bash
python data/generators/gen_p01_hwpx.py   # 표준 라이브러리만 사용
python data/generators/gen_p02_docx.py   # python-docx
python data/generators/gen_p03_pdf.py    # reportlab, generators/fonts/ 나눔고딕(OFL)
pytest tests/test_resume_fixtures.py     # 추출·개인정보 가림·정답지 검증
```

이력서를 `resume.md`로 바꾸려면 `python -m ingest data/resumes/p01/p01_한도윤_이력서.hwpx`를 실행합니다(CPA-45).
