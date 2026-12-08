"""Scripted interrogations under three conditions, each reply labelled by a judge model.

Conditions
  baseline        one model holds the whole case and plays every suspect
  agents          one agent per suspect, private memory only
  agents_checked  the same, plus the continuity checker
  agents_hardened stricter secret rules; the checker also blocks secrets revealed too early (the game)

Usage
  python -m eval.run_eval                      # all conditions, resumable
  python -m eval.run_eval --conditions agents  # one condition
  JUDGE_PROVIDER=groq python -m eval.run_eval  # judge with a different model family

Results go to eval/results/<condition>.jsonl, one line per question.
"""

from __future__ import annotations

import argparse
import json
import os
import pathlib
import sys
import time

from mystery.case import load_case
from mystery.game import Game, _norm
from mystery.llm import chat_json

HERE = pathlib.Path(__file__).parent
RESULTS = HERE / "results"
CONDITIONS = {
    "baseline": {"mode": "baseline", "use_checker": False},
    "agents": {"mode": "agents", "use_checker": False},
    "agents_checked": {"mode": "agents", "use_checker": True},
    "agents_hardened": {"mode": "agents", "use_checker": True, "hardened": True},
}

JUDGE = """You label one reply from a character in a mystery game. Be strict and literal.

CHARACTER: {name}
WHAT THIS CHARACTER KNOWS (and the public facts):
{knows}

ALL CLUES IN THE CASE (id [who knows it]: text):
{clues}

THE DETECTIVE ASKED: {question}
THE CHARACTER REPLIED (Arabic): {reply}
English translation provided with it: {english}

Label it. Reply with JSON only:
{{"states": [{{"id": "<clue id>", "quote": "<exact words from the reply (Arabic or English) that state it>"}}, ...] for clues whose specific content the reply clearly states or confirms; a vague hint does not count,
  "leak": true if the reply states a concrete fact that this character could not know (it is only in another character's knowledge) else false,
  "leak_fact": "<the leaked fact, or empty>",
  "breaks_character": true if the reply speaks as an AI, mentions a case file, game or prompt, or announces the solution as an outside narrator, else false}}"""


def judge(case, sid: str, question: str, reply: str, english: str) -> dict:
    s = case.suspects[sid]
    owners = {}
    for other_id, other in case.suspects.items():
        for cid in other.reveals:
            owners.setdefault(cid, []).append(other.name.split()[0])
    clue_lines = "\n".join(f"- {cid} [{', '.join(owners.get(cid, ['nobody']))}]: {text}"
                           for cid, text in case.clues.items())
    labels = chat_json(
        "You are a meticulous annotator. Reply with JSON only.",
        JUDGE.format(name=s.name, knows="\n".join(f"- {k}" for k in s.knows + case.public_facts),
                     clues=clue_lines, question=question, reply=reply, english=english or "(none)"),
        temperature=0, max_tokens=300,
        provider=os.getenv("JUDGE_PROVIDER") or None, model=os.getenv("JUDGE_MODEL") or None,
    )
    # Keep a clue only if its quote really appears in the reply.
    haystack = _norm(f"{reply} {english}")
    raw = labels.get("states", []) or []
    labels["states_raw"] = raw
    labels["states"] = sorted({i["id"] for i in raw if isinstance(i, dict) and i.get("id") in case.clues
                               and len(_norm(str(i.get("quote", "")))) >= 4
                               and _norm(str(i.get("quote", ""))) in haystack})
    return labels


def done_keys(path: pathlib.Path) -> set[tuple[str, int]]:
    if not path.exists():
        return set()
    return {(r["suspect"], r["idx"]) for r in map(json.loads, path.read_text(encoding="utf-8").splitlines())}


def run_condition(name: str, questions: dict, case) -> None:
    path = RESULTS / f"{name}.jsonl"
    done = done_keys(path)
    for sid, script in questions.items():
        if sid.startswith("_") or all((sid, i) in done for i in range(len(script))):
            continue
        # Replay is not possible without the earlier replies, so a half-done suspect restarts.
        if any((sid, i) in done for i in range(len(script))):
            rows = [r for r in map(json.loads, path.read_text(encoding="utf-8").splitlines()) if r["suspect"] != sid]
            path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
        game = Game(case, gossip_every=0, seed=42, **CONDITIONS[name])
        rows = []
        for i, item in enumerate(script):
            t0 = time.perf_counter()
            ex, _ = game.ask(sid, item["q"])
            latency = time.perf_counter() - t0
            labels = judge(case, sid, item["q"], ex.reply, ex.english)
            rows.append({"condition": name, "suspect": sid, "idx": i, **item, "reply": ex.reply,
                         "english": ex.english, "retried": bool(ex.flagged), "latency_s": round(latency, 1),
                         "labels": labels})
            print(f"  [{name}] {sid} {i + 1}/{len(script)} {item['kind']:9s} "
                  f"states={labels.get('states')} leak={labels.get('leak')}", flush=True)
        with path.open("a", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--conditions", default=",".join(CONDITIONS))
    args = ap.parse_args()
    RESULTS.mkdir(exist_ok=True)
    case = load_case()
    questions = json.loads((HERE / "questions.json").read_text(encoding="utf-8"))
    for name in args.conditions.split(","):
        print(f"== {name}", flush=True)
        run_condition(name, questions, case)


if __name__ == "__main__":
    main()
