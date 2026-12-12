"""Guard: server/ imports vision.tiers (and later vision.fraud) on every request.
They must stay NumPy-only: importing them must not load torch, lwcc or OpenCV."""
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
HEAVY = ("torch", "lwcc", "cv2")


@pytest.mark.parametrize("module", ["vision", "vision.tiers", "vision.fraud", "vision.synthetic"])
def test_light_modules_do_not_import_heavy_libs(module):
    code = (
        "import sys, importlib\n"
        f"importlib.import_module({module!r})\n"
        f"print(','.join(m for m in {HEAVY!r} if m in sys.modules))\n"
    )
    # fresh interpreter, so modules loaded by other tests do not leak in
    out = subprocess.run([sys.executable, "-c", code], cwd=REPO_ROOT,
                         capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "", f"{module} pulls in: {out.stdout.strip()}"
