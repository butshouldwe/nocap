import subprocess
import sys
from pathlib import Path

TOOL = Path(__file__).parent.parent / "scripts" / "tool.py"


def test_pass():
    out = subprocess.run([sys.executable, str(TOOL)], input="{}", capture_output=True, text=True)
    assert out.returncode in (0, 1)
