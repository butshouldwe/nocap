"""Refuse release unless the SPDX inventory identifies the built nocap wheel."""

from __future__ import annotations

import argparse
import json
import sys
from email.parser import BytesParser
from pathlib import Path, PurePosixPath
from zipfile import BadZipFile, ZipFile


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate key {key!r}")
        result[key] = value
    return result


def _reject_constant(token: str) -> None:
    raise ValueError(f"invalid JSON constant {token}")


def check(wheel: Path, sbom: Path, version: str) -> None:
    """Require the requested version in the wheel metadata and in the SPDX inventory."""
    try:
        with ZipFile(wheel) as archive:
            metadata = [
                member
                for member in archive.infolist()
                if (path := PurePosixPath(member.filename)).name == "METADATA"
                and len(path.parts) == 2
                and path.parent.suffix == ".dist-info"
            ]
            if len(metadata) != 1:
                raise ValueError(f"{wheel}: expected one .dist-info/METADATA entry")
            headers = BytesParser().parsebytes(archive.read(metadata[0]), headersonly=True)
    except (OSError, BadZipFile) as error:
        raise ValueError(f"cannot read wheel metadata from {wheel}: {error}") from error

    names = headers.get_all("Name", [])
    versions = headers.get_all("Version", [])
    if names != ["nocap"] or versions != [version]:
        raise ValueError(
            f"{wheel}: wheel metadata has Name={names!r}, Version={versions!r}; "
            f"requested nocap {version}"
        )

    try:
        document = json.loads(
            sbom.read_text(encoding="utf-8"),
            object_pairs_hook=_unique_object,
            parse_constant=_reject_constant,
        )
    except (OSError, ValueError) as error:
        raise ValueError(f"cannot read SPDX JSON from {sbom}: {error}") from error
    if not isinstance(document, dict) or document.get("spdxVersion") != "SPDX-2.3":
        raise ValueError(f"{sbom}: expected SPDX-2.3 JSON")
    packages = document.get("packages")
    if not isinstance(packages, list):
        raise ValueError(f"{sbom}: expected a packages list")

    found = False
    for package in packages:
        if not isinstance(package, dict) or not isinstance(package.get("name"), str):
            raise ValueError(f"{sbom}: invalid package entry")
        if package["name"] == "nocap":
            found = True
            if package.get("versionInfo") != version:
                raise ValueError(
                    f"{sbom}: nocap has versionInfo={package.get('versionInfo')!r}; "
                    f"expected wheel version {version}"
                )
    if not found:
        raise ValueError(f"{sbom}: SPDX does not identify nocap")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wheel", type=Path)
    parser.add_argument("sbom", type=Path)
    parser.add_argument("version")
    args = parser.parse_args()
    try:
        check(args.wheel, args.sbom, args.version)
    except ValueError as error:
        print(f"release SBOM FAILED: {error}", file=sys.stderr)
        return 1
    print(f"release SBOM: SPDX identifies nocap {args.version} as built")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
