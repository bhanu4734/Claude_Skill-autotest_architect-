import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
FIXTURES = ROOT / "tests" / "fixtures"

PARAM_RE = re.compile(r"\{[^}]*\}|:\w+|<[^>]*>|\[[^\]]*\]")


def norm_path(path: str) -> str:
    return PARAM_RE.sub("{}", path).rstrip("/") or "/"
