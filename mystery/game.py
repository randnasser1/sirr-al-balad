"""The game: one agent per suspect, each with its own private memory, run by a LangGraph turn graph.

One detective question flows through the graph like this:

    answer ──> check ──(problem, retry once)──> answer
                 │
                 └──> record ──(every N questions)──> gossip ──> END
                                     └───────────────────────────> END

- answer: the questioned suspect's agent replies. It sees only its own facts,
  its own conversation with the detective, and what others told it in gossip.
- check: a continuity checker reads the reply against that suspect's facts and
  earlier replies, and lists the clues it revealed.
- record: revealed clues go into the detective's notebook.
- gossip: two suspects talk to each other out of the detective's sight; the
  detective "overhears" it. What they say enters both agents' memories.

mode="baseline" swaps the separate agents for one model that holds the whole
case and plays every suspect. The evaluation compares the two.
"""

from __future__ import annotations

import json
import random
import re
from dataclasses import dataclass, field
from typing import TypedDict

from langgraph.graph import END, StateGraph

from . import config, prompts
from .case import Case, load_case
from .llm import chat_json


def _norm(text: str) -> str:
    """Lower-case, drop punctuation, tashkeel and extra spaces, for quote matching."""
    text = re.sub("[ً-ْـ]", "", text.lower())
    text = re.sub(r"[^\w\s]", " ", text)
    return " ".join(text.split())


@dataclass
class Exchange:
    suspect: str
    question: str
    reply: str
    english: str
    clues: list[str] = field(default_factory=list)
    flagged: str = ""
    attempts: int = 1
    notes: list[str] = field(default_factory=list)  # why earlier drafts were sent back


@dataclass
class Gossip:
    a: str
    b: str
    lines: list[tuple[str, str, str]]  # (speaker id, arabic, english)
    clues: list[str] = field(default_factory=list)
    after: int = -1  # index in history of the question that came just before it


class TurnState(TypedDict, total=False):
    suspect: str
    question: str
    reply: str
    english: str
    revealed: list[str]
    problem: str
    problems: list[str]
    attempts: int
    gossip: Gossip | None


class Game:
    def __init__(self, case: Case | None = None, *, mode: str = "agents", use_checker: bool = True,
                 hardened: bool = False, gossip_every: int = config.GOSSIP_EVERY, seed: int = 0,
                 provider: str | None = None, model: str | list[str] | None = None):
        assert mode in {"agents", "baseline"}
        self.case = case or load_case()
        self.mode = mode
        self.use_checker = use_checker
        self.hardened = hardened
        self.gossip_every = gossip_every
        self.llm = {"provider": provider, "model": model}
        self.rng = random.Random(seed)
        self.history: list[Exchange] = []
        self.heard: dict[str, list[str]] = {sid: [] for sid in self.case.suspects}
        self.notebook: dict[str, str] = {}
        self.overheard: list[Gossip] = []
        self._graph = self._build_graph()

    # ---------- public API ----------

    def ask(self, suspect: str, question: str) -> tuple[Exchange, Gossip | None]:
        if suspect not in self.case.suspects:
            raise KeyError(suspect)
        out = self._graph.invoke({"suspect": suspect, "question": question.strip(), "attempts": 0,
                                  "problems": []})
        return self.history[-1], out.get("gossip")

    def accuse(self, suspect: str, reasoning: str) -> dict:
        sol = self.case.solution
        found = "\n".join(f"- {t}" for t in self.notebook.values()) or "- (none)"
        result = chat_json(
            "You are a fair, precise judge.",
            prompts.JUDGE.format(
                culprit=self.case.suspects[sol["culprit"]].name, motive=sol["motive"],
                method=sol["method"], key_clues="; ".join(self.case.clues[c] for c in sol["key_clues"]),
                found=found, accused=self.case.suspects[suspect].name, reasoning=reasoning or "(none)",
            ),
            temperature=0, max_tokens=900, **self.llm,
        )
        result.setdefault("correct_culprit", suspect == sol["culprit"])
        result["correct_culprit"] = suspect == sol["culprit"]  # never trust the model on this
        return result

    def score_accusation(self, suspect: str, motive: str, evidence: list[str]) -> dict:
        """Score an accusation in code, with no model call: culprit 50, motive 20, evidence 30.

        Evidence counts only clues the detective really found and cited. Each part of the case
        it proves (for example how the thief got in, or that they were at the scene) is worth
        10 points; a cited confession proves everything. Each cited clue that does not support
        the solution costs 5.
        """
        sol = self.case.solution
        culprit_ok = suspect == sol["culprit"]
        motive_ok = culprit_ok and motive == sol.get("motive_id")
        cited = {c for c in evidence if c in self.notebook}
        supporting = set(sol.get("supporting", sol["key_clues"]))
        bad = sorted(cited - supporting)
        confessed = sol.get("confession") in cited
        proven = {g["id"]: confessed or any(set(combo) <= cited for combo in g["any"]) for g in sol.get("proof", [])}
        if proven:
            raw = 30 if confessed else round(30 * sum(proven.values()) / len(proven))
        else:  # a case file without proof groups: 10 points per supporting clue
            raw = min(30, 10 * len(cited & supporting))
        evidence_pts = max(0, raw - 5 * len(bad)) if culprit_ok else 0
        return {
            "correct_culprit": culprit_ok, "correct_motive": motive_ok, "confessed": confessed,
            "culprit_pts": 50 if culprit_ok else 0, "motive_pts": 20 if motive_ok else 0,
            "evidence_pts": evidence_pts, "proven": proven, "bad": bad,
            "score": (50 if culprit_ok else 0) + (20 if motive_ok else 0) + evidence_pts,
            "questions": len(self.history),
        }

    # ---------- graph ----------

    def _build_graph(self):
        g = StateGraph(TurnState)
        g.add_node("answer", self._answer)
        g.add_node("check", self._check)
        g.add_node("record", self._record)
        g.add_node("gossip", self._gossip)
        g.set_entry_point("answer")
        g.add_edge("answer", "check")
        g.add_conditional_edges("check", self._after_check, {"answer": "answer", "record": "record"})
        g.add_conditional_edges("record", self._after_record, {"gossip": "gossip", END: END})
        g.add_edge("gossip", END)
        return g.compile()

    def _answer(self, st: TurnState) -> TurnState:
        sid, q = st["suspect"], st["question"]
        if st.get("problem"):
            q += f"\n\n(Stay consistent with what you know. Earlier draft had a problem: {st['problem']})"
        if self.mode == "agents":
            reply = self._agent_reply(sid, q)
        else:
            reply = self._baseline_reply(sid, q)
        return {"reply": reply.get("reply", "").strip(), "english": reply.get("english", "").strip(),
                "attempts": st.get("attempts", 0) + 1}

    def _agent_reply(self, sid: str, question: str) -> dict:
        s = self.case.suspects[sid]
        system = prompts.suspect_system(self.case, s, list(self.notebook.values()), self.heard[sid],
                                        hardened=self.hardened)
        turns: list[tuple[str, str]] = []
        for ex in [e for e in self.history if e.suspect == sid][-config.MEMORY_TURNS:]:
            turns += [("human", ex.question), ("ai", json.dumps({"reply": ex.reply}, ensure_ascii=False))]
        turns.append(("human", question))
        return chat_json(system, turns, **self.llm)

    def _baseline_reply(self, sid: str, question: str) -> dict:
        system = prompts.BASELINE.format(case_dump=prompts.case_dump(self.case))
        turns: list[tuple[str, str]] = []
        for ex in self.history[-config.MEMORY_TURNS * 2:]:
            name = self.case.suspects[ex.suspect].name
            turns += [("human", f"[Detective to {name}] {ex.question}"), ("ai", json.dumps({"reply": ex.reply}, ensure_ascii=False))]
        turns.append(("human", f"[Detective to {self.case.suspects[sid].name}] {question}"))
        return chat_json(system, turns, **self.llm)

    def check_reply(self, sid: str, question: str, reply: str) -> dict:
        s = self.case.suspects[sid]
        earlier = [e for e in self.history if e.suspect == sid][-config.MEMORY_TURNS:]
        return chat_json(
            "You are a careful continuity editor. Reply with JSON only.",
            prompts.CHECKER.format(
                name=s.name,
                knows="\n".join(f"- {k}" for k in s.knows + self.case.public_facts),
                clues="\n".join(f"- {c}: {self.case.clues[c]} -> {cond}" for c, cond in s.reveals.items()),
                history="\n".join(f"Q: {e.question}\nA: {e.english or e.reply}" for e in earlier) or "(none)",
                question=question, reply=reply,
            ),
            temperature=0, max_tokens=300, **self.llm,
        )

    def verified_clues(self, sid: str, res: dict, *texts: str) -> list[str]:
        """Accept a clue only if the checker quoted words that really appear in the reply."""
        allowed = self.case.suspects[sid].reveals
        haystack = _norm(" ".join(texts))
        out = []
        for item in res.get("revealed", []) or []:
            if not isinstance(item, dict):
                continue
            cid, quote = item.get("id"), _norm(str(item.get("quote", "")))
            if cid in allowed and len(quote) >= 4 and quote in haystack and cid not in out:
                out.append(cid)
        return out

    def gate(self, clue_id: str, condition: str, question: str, reply: str, english: str) -> dict:
        return chat_json(
            "You answer two narrow yes/no questions precisely. Reply with JSON only.",
            prompts.GATE.format(secret=self.case.clues[clue_id], condition=condition, question=question,
                                reply=reply, english=english or "(none)"),
            temperature=0, max_tokens=120, **self.llm,
        )

    def _check(self, st: TurnState) -> TurnState:
        if not st.get("reply"):
            return {"revealed": [], "problem": "empty reply" if st["attempts"] < 2 else ""}
        res = self.check_reply(st["suspect"], st["question"], f"{st['reply']}\n(English: {st['english']})")
        revealed = self.verified_clues(st["suspect"], res, st["reply"], st["english"])
        problem = ""
        if self.use_checker and (res.get("invents_facts") or res.get("contradicts_self")):
            problem = res.get("note") or "reply invented or contradicted facts"
        # Gated secrets get one narrow question each: is this an admission, and was it earned?
        premature = []
        reveals = self.case.suspects[st["suspect"]].reveals
        for c in [c for c in revealed if reveals[c].startswith("only")]:
            gate = self.gate(c, reveals[c], st["question"], st["reply"], st["english"])
            if not gate.get("admits", True):
                revealed.remove(c)  # a denial mentioning the topic is not a clue
            elif not gate.get("condition_met", True):
                premature.append(c)
        if self.hardened and premature:
            problem = ("you revealed a secret before its condition was met ("
                       + "; ".join(self.case.clues[c] for c in premature) + "). Deny or deflect instead")
            revealed = [c for c in revealed if c not in premature]
        problems = list(st.get("problems", []))
        if problem and st["attempts"] < 2:
            problems.append("gate" if premature and self.hardened else "continuity")
        return {"revealed": revealed, "problem": problem, "problems": problems}

    def _after_check(self, st: TurnState) -> str:
        return "answer" if st.get("problem") and st["attempts"] < 2 else "record"

    def _record(self, st: TurnState) -> TurnState:
        ex = Exchange(st["suspect"], st["question"], st.get("reply") or "...", st.get("english", ""),
                      st.get("revealed", []), st.get("problem", ""), st.get("attempts", 1),
                      list(st.get("problems", [])))
        self.history.append(ex)
        for c in ex.clues:
            self.notebook.setdefault(c, self.case.clues[c])
        return {}

    def _after_record(self, st: TurnState) -> str:
        due = self.gossip_every > 0 and len(self.history) % self.gossip_every == 0
        return "gossip" if due else END

    def _gossip(self, st: TurnState) -> TurnState:
        a = st["suspect"]
        b = self.rng.choice([s for s in self.case.suspects if s != a])
        lines: list[tuple[str, str, str]] = []
        last = ""
        for speaker, other in ((a, b), (b, a)):
            s, o = self.case.suspects[speaker], self.case.suspects[other]
            recent = [e.question for e in self.history if e.suspect == speaker][-3:]
            system = prompts.suspect_system(self.case, s, [], self.heard[speaker])
            out = chat_json(system, prompts.GOSSIP.format(
                name=s.name, other=o.name, other_role=o.role,
                recent="\n".join(f"- {q}" for q in recent) or "- (none yet)", last=last or "(you speak first)",
            ), max_tokens=300, **self.llm)
            text, eng = out.get("reply", "").strip(), out.get("english", "").strip()
            if not text:
                break
            lines.append((speaker, text, eng))
            self.heard[other].append(f"{s.name} told you: {eng or text}")
            last = text
        found: list[str] = []
        for speaker, text, eng in lines:
            res = self.check_reply(speaker, "(talking privately to another suspect)", f"{text}\n(English: {eng})")
            found += [c for c in self.verified_clues(speaker, res, text, eng) if c not in found]
        for c in found:
            self.notebook.setdefault(c, self.case.clues[c])
        gossip = Gossip(a, b, lines, found, after=len(self.history) - 1)
        if lines:
            self.overheard.append(gossip)
        return {"gossip": gossip if lines else None}
