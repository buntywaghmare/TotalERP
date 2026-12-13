"""Fail-closed validator for Semgrep AC-16 JSON reports.

Used identically by `.github/workflows/semgrep-ac16.yml` and local negative
validator tests so CI enforcement is directly unit-tested.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

EXPECTED_SCANNED_COUNT = 26
SCOPE_DIRS = ("backend/app", "backend/tests", "backend/alembic", "backend/scripts")


def validate_report(
    report_path: Path,
    *,
    root_dir: Path,
    expected_count: int = EXPECTED_SCANNED_COUNT,
) -> dict[str, object]:
    """Validate Semgrep JSON report strictly; raise ValueError on any gap or finding."""
    if not report_path.is_file():
        raise ValueError(f"Missing Semgrep JSON report: {report_path}")

    raw = json.loads(report_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("Semgrep JSON root must be an object.")

    results = raw.get("results")
    if not isinstance(results, list):
        raise ValueError("Semgrep JSON missing array field 'results'.")
    errors = raw.get("errors")
    if not isinstance(errors, list):
        raise ValueError("Semgrep JSON missing array field 'errors'.")
    paths = raw.get("paths")
    if not isinstance(paths, dict):
        raise ValueError("Semgrep JSON missing object field 'paths'.")
    scanned_raw = paths.get("scanned")
    if not isinstance(scanned_raw, list) or not all(isinstance(p, str) for p in scanned_raw):
        raise ValueError("Semgrep JSON missing string-array field 'paths.scanned'.")

    if errors:
        raise ValueError(f"Semgrep reported {len(errors)} scan error(s).")
    if results:
        raise ValueError(f"Semgrep reported {len(results)} blocking finding(s).")

    scanned = sorted(p.replace("\\", "/") for p in scanned_raw)
    all_files = sorted(
        p.relative_to(root_dir).as_posix()
        for d in SCOPE_DIRS
        if (root_dir / d).exists()
        for p in (root_dir / d).rglob("*")
        if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc"
    )
    ignored = sorted(set(all_files) - set(scanned))
    if ignored:
        raise ValueError(f"Semgrep ignored {len(ignored)} in-scope file(s): {ignored}")
    if set(scanned) != set(all_files):
        extra = sorted(set(scanned) - set(all_files))
        raise ValueError(f"Scanned set mismatch; unexpected files: {extra}")
    if len(scanned) != expected_count:
        raise ValueError(f"Expected {expected_count} scanned files, got {len(scanned)}.")

    return {
        "json_valid": True,
        "results": len(results),
        "errors": len(errors),
        "scanned": len(scanned),
        "files_on_disk": len(all_files),
        "ignored": len(ignored),
    }


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    report = Path(args[0]) if args else Path("semgrep-ac16.json")
    try:
        summary = validate_report(report, root_dir=Path.cwd())
    except (ValueError, json.JSONDecodeError, OSError) as exc:
        print(f"VALIDATION_FAILED={exc}")
        return 1
    for key, value in summary.items():
        print(f"SEMGREP_{key.upper()}={value}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
