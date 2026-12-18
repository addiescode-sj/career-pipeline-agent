"""레포 경로 상수 (CLAUDE.md '현재 남은 중복': 다른 모듈의 WORKSPACE도 건드릴 때 여기로 옮긴다)."""
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
WORKSPACE = REPO / "workspace"
