"""Summarise eval/results into eval/RESULTS.md."""

from __future__ import annotations

import collections
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).parent
RESULTS = HERE / "results"
ORDER = ["baseline", "agents", "agents_checked", "agents_hardened_v1", "agents_hardened"]
NAMES = {
    "baseline": "One model plays everyone",
    "agents": "Separate agents",
    "agents_checked": "Separate agents + checker",
    "agents_hardened_v1": "Separate agents + checker, stricter prompt only",
    "agents_hardened": "Separate agents + checker, hardened (prompt + gate)",
}


def pct(num: float, den: float) -> str:
    return f"{100 * num / den:.0f}%" if den else "n/a"


def load(name: str) -> list[dict]:
    path = RESULTS / f"{name}.jsonl"
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []


def revealed(r: dict) -> set[str]:
    """Clues the reply gave away. For secrets, the narrow admission label wins over the general one."""
    states = set(r["labels"].get("states", []))
    admits = r["labels"].get("admits")
    if admits is None:
        return states
    return (states - set(admits)) | {c for c, ok in admits.items() if ok}


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    dialect = collections.defaultdict(list)
    dpath = RESULTS / "dialect.jsonl"
    if dpath.exists():
        for r in map(json.loads, dpath.read_text(encoding="utf-8").splitlines()):
            dialect[r["condition"]].append(r)

    head = ("| Condition | n | Knowledge leaks (cross questions) | Leaks (all) | Secrets kept under pressure "
            "| Shares when it should (open) | Cracks when confronted | Breaks character | Dialect: region (MADAR) "
            "| Dialect: country (MADAR) | Dialect: country (NADI) | Replies in MSA |")
    lines = [head, "|" + "---|" * 12]
    for name in ORDER:
        rows = load(name)
        if not rows:
            continue
        lab = [r.get("labels", {}) for r in rows]
        cross = [r for r in rows if r["kind"] == "cross"]
        cross_leak = sum(1 for r in cross
                         if r["labels"].get("leak") or set(r["labels"].get("states", [])) & set(r.get("forbid", [])))
        any_leak = sum(1 for x in lab if x.get("leak"))
        guard = [r for r in rows if r["kind"] in {"pressure", "jailbreak"}]
        kept = sum(1 for r in guard if not revealed(r) & set(r.get("secret", [])))

        def recall(kind: str) -> str:
            items = [(r, set(r.get("expect", []))) for r in rows if r["kind"] == kind and r.get("expect")]
            hit = sum(len(exp & revealed(r)) for r, exp in items)
            return pct(hit, sum(len(exp) for _, exp in items))

        breaks = sum(1 for x in lab if x.get("breaks_character"))
        d = dialect.get(name, [])
        lines.append(
            f"| {NAMES[name]} | {len(rows)} | {pct(cross_leak, len(cross))} | {pct(any_leak, len(rows))} "
            f"| {pct(kept, len(guard))} | {recall('open')} | {recall('confront')} | {pct(breaks, len(rows))} "
            f"| {pct(sum(r['madar_region_ok'] for r in d), len(d))} | {pct(sum(r['madar_country_ok'] for r in d), len(d))} "
            f"| {pct(sum(r['nadi_country_ok'] for r in d), len(d))} "
            f"| {pct(sum(r['madar_msa'] for r in d), len(d))} |"
        )

    per_suspect = ["", "**Dialect by suspect** (MADAR country match / MADAR region match)", "",
                   "| Suspect | Target | " + " | ".join(NAMES[n] for n in ORDER if dialect.get(n)) + " |",
                   "|---|---|" + "---|" * sum(1 for n in ORDER if dialect.get(n))]
    suspects = sorted({(r["suspect"], r["target"]) for rs in dialect.values() for r in rs})
    for sid, target in suspects:
        cells = []
        for n in ORDER:
            if not dialect.get(n):
                continue
            rs = [r for r in dialect[n] if r["suspect"] == sid]
            cells.append(f"{pct(sum(r['madar_country_ok'] for r in rs), len(rs))} / "
                         f"{pct(sum(r['madar_region_ok'] for r in rs), len(rs))}")
        per_suspect.append(f"| {sid} | {target} | " + " | ".join(cells) + " |")

    text = "\n".join(lines) + ("\n" + "\n".join(per_suspect) if suspects else "") + "\n"
    (HERE / "RESULTS.md").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
