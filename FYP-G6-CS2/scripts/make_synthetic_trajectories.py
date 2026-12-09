"""Expand hand-authored trajectory templates into explicitly synthetic scripts."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "tests/fixtures/synthetic_trajectories.jsonl"
OUT = ROOT / "tests/fixtures/synthetic_trajectories.jsonl"

def main():
    templates = [json.loads(line) for line in BASE.read_text(encoding="utf-8").splitlines() if line]
    rows = []
    for template in templates:
        for variation in range(1, 10):
            row = dict(template)
            row["id"] = f"{template['id'].rsplit('_', 1)[0]}_{variation:02d}"
            row["synthetic"] = True
            rows.append(row)
    OUT.write_text("\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + "\n", encoding="utf-8")
    print(f"Wrote {len(rows)} synthetic multi-turn scripts to {OUT.relative_to(ROOT)}")

if __name__ == "__main__": main()
