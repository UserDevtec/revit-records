"""Decode the synthetic lab from scratch and check independent C# exports."""

from pathlib import Path
import json, sys
from collections import Counter
from revit_records.reader import run
from tools.validation.validate_lab import audit
from tools.validation.project_coverage import coverage


def build(source, out):
    inputs = sorted([*source.glob("*.rfa"), *source.glob("*.rvt")])
    if not inputs:
        raise ValueError("No Revit samples found")
    totals = Counter()
    for path in inputs:
        folder = out / path.stem
        run(path, folder)
        coverage(folder, path.with_suffix(".jsonl"))
        result = json.loads((folder / "coverage.json").read_text())["totals"]
        if (
            result.get("missing")
            or result.get("different")
            or result.get("custom_values_matched", 0)
            != result.get("reference_custom_values", 0)
        ):
            raise ValueError((path, result))
        totals.update(result)
        if path.suffix == ".rfa":
            counts, errors = audit(
                json.loads(
                    (folder / "family_structure.json").read_text(encoding="utf8")
                ),
                json.loads(
                    path.with_suffix(".family.json").read_text(encoding="utf-8-sig")
                ),
            )
            if errors:
                raise ValueError((path, errors[:5]))
            totals.update(counts)
    print(totals)
    (out / "totals.json").write_text(json.dumps(totals, indent=2))


if __name__ == "__main__":
    build(Path(sys.argv[1]), Path(sys.argv[2]))
