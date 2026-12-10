"""Wheel-shaped zips for the install-proof gate.

``write_wheel(path, with_package=False)`` writes a valid wheel layout with the
``dist-info`` directory but no ``nocap`` package. A checker that only proves
"pip installed something" accepts it; the gate must reject it because the
import would have to come from somewhere else.

Run as ``python gutted_wheel.py OUT.whl`` to write the gutted wheel for
``receipts/evidence/step-1/gates.sh``.
"""

from __future__ import annotations

import sys
import zipfile
from pathlib import Path

METADATA = """Metadata-Version: 2.3
Name: nocap
Version: 0.0.0
Summary: fixture
"""

WHEEL = """Wheel-Version: 1.0
Generator: fixture
Root-Is-Purelib: true
Tag: py3-none-any
"""

RECORD = """nocap-0.0.0.dist-info/METADATA,,
nocap-0.0.0.dist-info/WHEEL,,
nocap-0.0.0.dist-info/RECORD,,
"""

INIT = '__version__ = "0.0.0"\n'


def write_wheel(destination: Path, *, with_package: bool) -> Path:
    """Write a wheel zip. ``with_package`` decides whether ``nocap`` is inside."""
    with zipfile.ZipFile(destination, "w") as archive:
        if with_package:
            archive.writestr("nocap/__init__.py", INIT)
        archive.writestr("nocap-0.0.0.dist-info/METADATA", METADATA)
        archive.writestr("nocap-0.0.0.dist-info/WHEEL", WHEEL)
        archive.writestr("nocap-0.0.0.dist-info/RECORD", RECORD)
    return destination


if __name__ == "__main__":
    write_wheel(Path(sys.argv[1]), with_package=False)
