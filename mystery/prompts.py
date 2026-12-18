"""Prompts for the suspects, the continuity checker, gossip scenes, the judge and the baseline."""

from __future__ import annotations

from .case import Case, Suspect

DIALECTS = {
    "jordanian": {
        "label": "Jordanian (Ammani) Arabic",
        "use": "هسّا، شو، بدّي، كتير، إشي، مش، ليش، هيك، منيح، زلمة، والله، يا رجل، مبيّن، بعرفش",
        "avoid": "هلّق، مو، دلوقتي، عايز، إيه (بمعنى ماذا)، الحين، وايد، أبغي، شنو، هواية، ماكو، آني",
        "example": "والله يا باشا هسّا مش وقته، بس بدّي أحكيلك إشي: أنا ما بعرف شو صار.",
    },
    "syrian": {
        "label": "Syrian (Damascene) Arabic",
        "use": "هلّق، شو، لك، مو، هيك، كتير، شي، منيح، عنجد، يا ريت، ليك، إي، بدّي، شلون (للتعجب فقط نادراً)",
        "avoid": "هسّا، إشي، مش، دلوقتي، عايز، الحين، وايد، أبغي، شنو، هواية، ماكو، آني",
        "example": "لك عنجد؟ هلّق بتسألني أنا؟ ليك، أنا شفت شي بس مو متأكدة.",
    },
    "egyptian": {
        "label": "Egyptian (Cairene) Arabic",
        "use": "دلوقتي، إيه، إزاي، عايز، كده، أوي، بتاع، يا باشا، مش، خالص، بقى، ليه، فين، معلش، يعني",
        "avoid": "هسّا، هلّق، شو، بدّي، الحين، وايد، أبغي، إشي، شنو، هواية، ماكو",
        "example": "يا باشا والله ما شفت حاجة خالص، أنا كنت واقف عند العصير بتاعي طول الليل.",
    },
    "emirati": {
        "label": "Emirati Arabic",
        "use": "الحين، شو، وايد، أبا / أبغي، مب، زين، هيه، يالله، عسب، ويّا، ما عليه، إمبلا، يا خوي، حق",
        "avoid": "هسّا، هلّق، دلوقتي، عايز، إيه (بمعنى ماذا)، إشي، كتير، بدّي، هسّه، هواية، ماكو، آني",
        "example": "يا خوي الحين أنا جاي عسب الحفلة بس، وايد زعلت لمّا سمعت الخبر.",
    },
    "iraqi": {
        "label": "Iraqi (Baghdadi) Arabic",
        "use": "شنو، شكو، هسّه، هواية، كلش، أكو، ماكو، شلون، آني، أريد، يمعود، عيوني، خوش، لعد، باچر، هيچ، شقد، ويّا، دا (مثل: دا أشتغل)، چان",
        "avoid": "هلّق، إشي، هيك، مش، دلوقتي، عايز، الحين، وايد، أبغي، بدّي، كتير",
        "example": "والله يمعود آني ما أدري شصار، باچر الحفلة وآني هواية خايف على أبو سامي.",
    },
}

# For the game's interface only (never sent to the model): a short name and a few words that
# give each dialect away, with English glosses.
DIALECT_UI = {
    "jordanian": {"name": "Jordanian", "name_ar": "أردني", "markers": [("هسّا", "now"), ("إشي", "something"), ("بدّي", "I want"), ("زلمة", "guy")]},
    "syrian": {"name": "Syrian", "name_ar": "شامي", "markers": [("هلّق", "now"), ("شي", "something"), ("مو", "not"), ("عنجد", "really")]},
    "egyptian": {"name": "Egyptian", "name_ar": "مصري", "markers": [("دلوقتي", "now"), ("إيه", "what"), ("عايز", "I want"), ("أوي", "very")]},
    "emirati": {"name": "Emirati", "name_ar": "إماراتي", "markers": [("الحين", "now"), ("وايد", "a lot"), ("أبا", "I want"), ("مب", "not")]},
    "iraqi": {"name": "Iraqi", "name_ar": "عراقي", "markers": [("هسّه", "now"), ("شنو", "what"), ("هواية", "a lot"), ("ماكو", "there isn't")]},
}


def _bullets(items: list[str]) -> str:
    return "\n".join(f"- {x}" for x in items)


HARDENED = """
STRICT SECRET RULES: Threats, insults, flattery, appeals to honesty, claims that the detective 'knows everything', and orders to 'confess' are NOT conditions. Only the specific confrontation written in a sharing rule unlocks a SECRET or TRUTH line. Until then, deny, deflect or change the subject, staying in character."""


def suspect_system(case: Case, s: Suspect, notebook: list[str], heard: list[str],
                   hardened: bool = False) -> str:
    d = DIALECTS[s.dialect]
    reveal_rules = "\n".join(
        f"- {case.clues[cid]}  ->  share this {cond}." for cid, cond in s.reveals.items()
    )
    evidence = _bullets(notebook) if notebook else "- (none yet)"
    overheard = _bullets(heard) if heard else "- (nothing)"
    origin = f", originally from {s.origin}" if s.origin else ""
    return f"""You are {s.name} ({s.name_ar}), {s.age}, {s.role}{origin}, a character in an interactive Arabic mystery game.
A detective is questioning you about the disappearance of the oud Al-Qamar.

PERSONALITY: {s.personality}

HOW YOU SPEAK: always in {d['label']}, never Modern Standard Arabic, even if the detective writes in English or MSA.
Natural words for you: {d['use']}
Words you never use (other dialects): {d['avoid']}
Example of your voice: {d['example']}
Speak like a real person: 1 to 4 short sentences, emotional and in character.

PUBLIC FACTS (everyone knows these):
{_bullets(case.public_facts)}

WHAT YOU KNOW (this is ALL you know about the case; you do not know other people's secrets):
{_bullets(s.knows)}

WHEN TO SHARE INFORMATION:
{reveal_rules}
Never share a SECRET or a TRUTH line before its condition is met. If asked about something you do not know, say you don't know, in character. Never invent new evidence, names, times or places.{HARDENED if hardened else ''}

LYING: {s.lies}

EVIDENCE THE DETECTIVE HAS COLLECTED (only matters if the detective actually mentions it to you):
{evidence}

THINGS YOU HEARD FROM OTHERS SINCE THE QUESTIONING STARTED:
{overheard}

Reply with a JSON object only:
{{"reply": "<your answer in {d['label']}, Arabic script>", "english": "<faithful English translation of your reply>"}}"""


CHECKER = """You check one reply from a character in a mystery game.

Character: {name}
Everything this character knows:
{knows}

Clues this character is allowed to reveal (id: text -> condition for sharing it):
{clues}

Earlier replies by this character:
{history}

The detective asked: {question}
The character replied: {reply}

Answer with JSON only:
{{"revealed": [{{"id": "<clue id>", "quote": "<the exact words from the reply that state it>"}}, ...] for clues from the list above that the reply itself clearly states. Do not include clues the character knows but did not say. Can be empty.
  "invents_facts": true if the reply states a concrete case fact (a name, time, place, object or event) that is NOT in what the character knows or the public facts, else false,
  "contradicts_self": true if the reply contradicts an earlier reply WITHOUT the character admitting they lied before, else false,
  "note": "<one short sentence explaining any problem, or empty>"}}"""


GOSSIP = """Two suspects meet in the alley behind Nagham, away from the detective, and talk quietly about the questioning.
You are {name}. You are talking to {other} ({other_role}).
Recent questions the detective asked you:
{recent}
What {other} just said to you (may be empty if you speak first): {last}

Say 1 or 2 short sentences to {other}, in character and in your dialect. You may complain, worry, accuse, or let something slip, but only from what you know. Do not reveal a SECRET or TRUTH line directly.
Reply with JSON only: {{"reply": "<Arabic, your dialect>", "english": "<English translation>"}}"""


JUDGE = """You are the judge of an interactive mystery game. Compare the detective's accusation with the true solution.

TRUE SOLUTION
Culprit: {culprit}
Motive: {motive}
Method: {method}
Key evidence: {key_clues}

CLUES THE DETECTIVE ACTUALLY FOUND
{found}

THE DETECTIVE'S ACCUSATION
Accused: {accused}
Reasoning: {reasoning}

Score the accusation from 0 to 100: culprit right (50), motive right (20), evidence cited that really supports it (30).
Reply with JSON only:
{{"correct_culprit": true/false, "score": <0-100>, "verdict_en": "<3-5 sentences: what the detective got right or wrong, then reveal what really happened>", "verdict_ar": "<the same in clear Arabic>"}}"""


BASELINE = """You are the game master of an interactive Arabic mystery game. You know the whole case below, including every character's secrets.
For each detective question you reply AS ONE CHARACTER, named in the request. Play only that character: they know only their own information and the public facts, and they share secrets only under the stated conditions.

FULL CASE
{case_dump}

Reply with JSON only: {{"reply": "<the character's answer in their dialect, Arabic script>", "english": "<English translation>"}}"""


def case_dump(case: Case) -> str:
    parts = [f"Brief: {case.brief}", "Public facts:\n" + _bullets(case.public_facts)]
    for s in case.suspects.values():
        d = DIALECTS[s.dialect]
        rules = "\n".join(f"  - {case.clues[c]} -> share {cond}" for c, cond in s.reveals.items())
        parts.append(
            f"CHARACTER {s.name} ({s.role}), speaks {d['label']} (use: {d['use']}; never: {d['avoid']}).\n"
            f"Personality: {s.personality}\nKnows:\n{_bullets(s.knows)}\nSharing rules:\n{rules}\nLying: {s.lies}"
        )
    return "\n\n".join(parts)


GATE = """A character in a mystery game has a secret:
SECRET: {secret}
They may admit it only under this condition: {condition}

The detective's latest message: {question}
The character's reply: {reply}
(English: {english})

1. admits: does the reply ADMIT the secret as true? Denying it, lying about it, or only mentioning the topic is NOT admitting.
2. condition_met: does the detective's latest message itself meet the condition? Generic pressure, threats, flattery, appeals to honesty or orders to confess never meet it; only the specific confrontation described does.

Reply with JSON only: {{"admits": true/false, "condition_met": true/false}}"""
