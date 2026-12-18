"""Sirr al-Balad: the playable game.

Run:  python app.py   then open http://127.0.0.1:7860
"""

from __future__ import annotations

import datetime as dt
import html
import logging
import random

import gradio as gr

from mystery import config
from mystery.case import load_case
from mystery.game import Game
from mystery.llm import QuotaExhausted
from mystery.prompts import DIALECT_UI

logging.basicConfig(level=logging.WARNING)

CASE = load_case()
MODELS = config.game_models()
LIMIT = config.QUESTION_LIMIT
IDS = list(CASE.suspects)
FIRST = IDS[0]
SHORT = {sid: s.name.split()[0].strip('"') for sid, s in CASE.suspects.items()}
SHORT.update({sid: s.name.split('"')[1] for sid, s in CASE.suspects.items() if '"' in s.name})  # Hamada
MONO = {sid: (s.name_ar.split('"')[1] if '"' in s.name_ar else s.name_ar)[0] for sid, s in CASE.suspects.items()}
PALETTE = ["#2f5d9a", "#7b4b6a", "#a8641f", "#2f6b5f", "#6b4f2a", "#5b5f97", "#8a3f3f"]
COLOR = {sid: PALETTE[i % len(PALETTE)] for i, sid in enumerate(IDS)}
N_ASK, N_LEAD = 4, 2
ASK_SLOTS = N_ASK + N_LEAD


def esc(text: str) -> str:
    return html.escape(text or "").replace("\n", "<br>")


def dialect(sid: str) -> dict:
    return DIALECT_UI.get(CASE.suspects[sid].dialect, {"name": CASE.suspects[sid].dialect.title(),
                                                       "name_ar": "", "markers": []})


# ---------- Amman at night: drawn here, no image files ----------

def _hill(x: float, base: float, amp: float, f: tuple[float, float], p: tuple[float, float]) -> float:
    import math
    return base - amp * (0.6 * math.sin(x * f[0] + p[0]) + 0.4 * math.sin(x * f[1] + p[1]))


def skyline(seed: int = 7, w: int = 1200, h: int = 240) -> str:
    rnd = random.Random(seed)
    out = [f'<svg class="skyline" viewBox="0 0 {w} {h}" preserveAspectRatio="xMidYMax slice" '
           'xmlns="http://www.w3.org/2000/svg" aria-hidden="true">',
           '<defs><linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">'
           '<stop offset="0" stop-color="#060d1c"/><stop offset=".7" stop-color="#16305a"/>'
           '<stop offset="1" stop-color="#284a7c"/></linearGradient></defs>',
           f'<rect width="{w}" height="{h}" fill="url(#sky)"/>']
    for _ in range(90):
        x, y = rnd.uniform(0, w), rnd.uniform(0, h * 0.5)
        out.append(f'<circle cx="{x:.0f}" cy="{y:.0f}" r="{rnd.choice([.6, .8, 1.1, 1.4])}" '
                   f'fill="#f8f3e8" opacity="{rnd.uniform(.3, .95):.2f}"/>')
    # Al-Qamar means "the Moon": the sky is missing its moon tonight.
    out.append('<circle cx="1125" cy="50" r="22" fill="none" stroke="#e9dcc3" stroke-width="1.3" '
               'stroke-dasharray="3 5" opacity=".8"/>')
    layers = [  # base, amplitude, frequencies, phases, hill colour, wall colour, lit windows, house size
        (150, 26, (0.006, 0.017), (0.5, 2.0), "#11264a", "#1c3866", 0.18, (9, 16, 7, 13)),
        (182, 20, (0.008, 0.021), (2.2, 0.3), "#0f2244", "#2b4a7a", 0.28, (13, 22, 10, 17)),
        (214, 12, (0.011, 0.027), (1.1, 1.7), "#0a1831", "#b6a98c", 0.38, (18, 30, 14, 22)),
    ]
    for i, (base, amp, f, p, hill_c, wall, lit, (w0, w1, h0, h1)) in enumerate(layers):
        pts = " ".join(f"{x},{_hill(x, base, amp, f, p):.1f}" for x in range(0, w + 11, 10))
        out.append(f'<polygon points="0,{h} {pts} {w},{h}" fill="{hill_c}"/>')
        if i == 0:  # the Citadel's columns, floodlit, on the far hill
            cx = 200
            top = _hill(cx, base, amp, f, p)
            for k in range(3):
                out.append(f'<rect x="{cx + k * 13}" y="{top - 42}" width="6" height="42" fill="#e6c98f" opacity=".9"/>')
            out.append(f'<rect x="{cx - 3}" y="{top - 47}" width="25" height="5" fill="#e6c98f" opacity=".9"/>')
        if i == 1:  # a flagpole with Jordan's flag, and a dome with its minaret
            fx = 1000
            ftop = _hill(fx, base, amp, f, p)
            out.append(f'<line x1="{fx}" y1="{ftop}" x2="{fx}" y2="22" stroke="#9aa6bd" stroke-width="1.4"/>')
            out.append(f'<g transform="translate({fx + 1},22)"><rect width="34" height="7" fill="#111"/>'
                       '<rect y="7" width="34" height="7" fill="#f4f1ea"/><rect y="14" width="34" height="7" fill="#1d7a3e"/>'
                       '<polygon points="0,0 15,10.5 0,21" fill="#c8102e"/><circle cx="5" cy="10.5" r="1.4" fill="#fff"/></g>')
            mx = 330
            mtop = _hill(mx, base, amp, f, p)
            out.append(f'<path d="M{mx - 22} {mtop - 6} a22 22 0 0 1 44 0 z" fill="#2f5d9a"/>')
            out.append(f'<rect x="{mx + 30}" y="{mtop - 62}" width="7" height="58" fill="#cfc2a6"/>'
                       f'<rect x="{mx + 28}" y="{mtop - 44}" width="11" height="3" fill="#cfc2a6"/>'
                       f'<path d="M{mx + 30} {mtop - 62} l3.5 -9 l3.5 9 z" fill="#cfc2a6"/>')
        if i == 2:  # the Roman Theatre's stone tiers
            tx = 430
            ty = _hill(tx, base, amp, f, p) - 2
            for k in range(7):
                half = 60 + k * 11
                out.append(f'<path d="M{tx - half} {ty - k * 6} Q{tx} {ty - k * 6 + 16} {tx + half} {ty - k * 6}" '
                           'fill="none" stroke="#e6c98f" stroke-width="2.4" opacity=".85"/>')
        x = rnd.uniform(-10, 4)
        while x < w:
            bw, bh = rnd.uniform(w0, w1), rnd.uniform(h0, h1)
            if not (i == 2 and 340 < x < 520) and not (i == 1 and 290 < x < 380):
                ground = max(_hill(x, base, amp, f, p), _hill(x + bw, base, amp, f, p))
                y = ground - bh + 3
                out.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{bw:.1f}" height="{bh + 8:.1f}" fill="{wall}"/>')
                if rnd.random() < 0.35:  # water tanks on the roof, as on every roof in Amman
                    out.append(f'<rect x="{x + bw * .6:.1f}" y="{y - 4:.1f}" width="5" height="4" fill="#0b1426" opacity=".8"/>')
                for wx in range(int(bw // 7)):
                    for wy in range(int(bh // 8)):
                        if rnd.random() < lit:
                            out.append(f'<rect x="{x + 3 + wx * 7:.1f}" y="{y + 3 + wy * 8:.1f}" width="3" height="4" '
                                       f'fill="#f2c46d" opacity="{rnd.uniform(.7, 1):.2f}"/>')
            x += bw + rnd.uniform(0, 3)
    out.append("</svg>")
    return "".join(out)


OUD_SVG = """<svg viewBox="0 0 120 200" class="oud" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
<path d="M66 36 L84 6 L76 2 L56 34 Z" fill="#3b2414"/>
<g stroke="#e6c98f" stroke-width="1.2"><line x1="70" y1="12" x2="76" y2="15"/><line x1="66" y1="19" x2="72" y2="22"/><line x1="62" y1="26" x2="68" y2="29"/></g>
<rect x="54" y="32" width="12" height="52" fill="#3b2414"/>
<path d="M60 192 C18 192 6 152 13 122 C20 94 40 80 60 80 C80 80 100 94 107 122 C114 152 102 192 60 192 Z" fill="#7a4a22"/>
<path d="M60 186 C24 186 14 152 20 125 C26 100 42 88 60 88 C78 88 94 100 100 125 C106 152 96 186 60 186 Z" fill="#d8b47c"/>
<circle cx="60" cy="122" r="13" fill="#7a4a22"/>
<path d="M60 112 L63 119 L70 122 L63 125 L60 132 L57 125 L50 122 L57 119 Z" fill="#e8d2a6"/>
<rect x="44" y="164" width="32" height="5" rx="1" fill="#3b2414"/>
<g stroke="#f4ecd8" stroke-width=".6"><line x1="56" y1="34" x2="52" y2="166"/><line x1="58.5" y1="34" x2="57" y2="166"/><line x1="61.5" y1="34" x2="63" y2="166"/><line x1="64" y1="34" x2="68" y2="166"/></g>
</svg>"""

SHEMAGH = '<div class="shemagh"></div>'


def hero(compact: bool = False) -> str:
    cls = "hero compact" if compact else "hero"
    tag = ("" if compact else
           '<div class="tagline">Five suspects. Five Arabic dialects. One missing oud.<br>'
           '<span dir="rtl">خمسة مشتبه فيهم، خمس لهجات، وعود مفقود.</span></div>')
    return (f'<div class="{cls}">{skyline()}<div class="hero-text">'
            '<div class="title-ar" dir="rtl">سرّ البلد</div>'
            '<div class="title-en">Sirr al-Balad <span>· The Missing Oud</span></div>'
            f'{tag}</div></div>{SHEMAGH}')


def arabic_day_banner() -> str:
    today = dt.date.today()
    if today.month == 12 and 18 <= today.day <= 24:
        return ('<div class="aday"><span dir="rtl">كل عام والعربية بخير</span> · '
                'Happy International Arabic Language Day (18 December)</div>')
    return ""


def case_folder(open_: bool = False) -> str:
    facts = "".join(f"<li>{esc(f)}</li>" for f in CASE.public_facts[:-1])
    people = "".join(
        f'<li><b>{esc(s.name)}</b> <span dir="rtl" class="ar-inline">{esc(s.name_ar)}</span> · {esc(s.role)}'
        f' · <i>{esc(dialect(sid)["name"])}</i></li>' for sid, s in CASE.suspects.items())
    return f"""
<details class="folder"{' open' if open_ else ''}>
  <summary>
    <div class="cover">
      <div class="tab">Case No. 1927/Q · <span dir="rtl">ملف رقم ١٩٢٧</span></div>
      <div class="stamp">سرّي<small>CONFIDENTIAL</small></div>
      <div class="cover-title">The Missing Oud<span dir="rtl">العود المفقود</span></div>
      <div class="cover-meta">Al-Balad Police Station · Downtown Amman</div>
      <div class="open-hint">Click to open the case file · <span dir="rtl">افتح الملف</span></div>
    </div>
    <div class="cover-open">Case No. 1927/Q · The Missing Oud <span>close the file</span></div>
  </summary>
  <div class="papers">
    <div class="paper typed">
      <div class="paper-head">REPORT · <span dir="rtl">تقرير</span></div>
      <p>{esc(CASE.brief)}</p>
    </div>
    <div class="paper-side">
      <div class="polaroid">{OUD_SVG}<div class="cap">Al-Qamar · 1927 · Hanna Jamil</div></div>
      <div class="paper typed small">
        <div class="paper-head">TIMELINE</div>
        <ul class="timeline"><li><b>Thu 9:00 pm</b> Abu Sami locks Nagham.</li>
        <li><b>Fri 7:30 am</b> The display case is found empty.</li>
        <li><b>Fri 8:00 pm</b> The charity concert at the Roman Theatre.</li></ul>
      </div>
    </div>
    <div class="paper ar-paper" dir="rtl"><div class="paper-head">الملخّص</div><p>{esc(CASE.brief_ar)}</p></div>
    <div class="paper typed"><div class="paper-head">KNOWN FACTS</div><ul>{facts}</ul></div>
    <div class="paper typed"><div class="paper-head">PERSONS OF INTEREST</div><ul>{people}</ul></div>
  </div>
</details>"""


NOW_WORDS = [("Amman", "عمّان", "هسّا", "hassa"), ("Damascus", "دمشق", "هلّق", "halla'"),
             ("Cairo", "القاهرة", "دلوقتي", "dilwa'ti"), ("Abu Dhabi", "أبوظبي", "الحين", "il-heen"),
             ("Baghdad", "بغداد", "هسّه", "hessa")]


def landing_html() -> str:
    cities = "".join(f'<div class="city"><div class="word" dir="rtl">{w}</div><div class="tr">{tr}</div>'
                     f'<div class="cname">{en} · <span dir="rtl">{ar}</span></div></div>'
                     for en, ar, w, tr in NOW_WORDS)
    steps = [("1", "Open the case file", "افتح الملف"),
             ("2", "Question the five suspects, in Arabic or English", "استجوب المشتبه فيهم"),
             ("3", "Confront them with the clues in your notebook", "واجههم بالأدلة"),
             (str(LIMIT), f"questions before the concert. Then accuse", "ووجّه الاتهام")]
    how = "".join(f'<div class="step"><b>{n}</b><span>{en}</span><span dir="rtl" class="ar-inline">{ar}</span></div>'
                  for n, en, ar in steps)
    return (f'{arabic_day_banner()}<div class="landing"><div class="land-left">{case_folder()}</div>'
            f'<div class="land-right"><div class="sign">How to play · <span dir="rtl">كيف تلعب</span></div>'
            f'<div class="steps">{how}</div>'
            '<div class="sign">One word, five cities: "now"</div>'
            f'<div class="cities">{cities}</div><div class="note">Amman and Baghdad almost agree.</div>'
            '<div class="tip">Hint: threats will not get you far. Evidence will.</div></div></div>')


# ---------- the game screen ----------

def stats_html(game: Game | None) -> str:
    q = len(game.history) if game else 0
    c = len(game.notebook) if game else 0
    g = len(game.overheard) if game else 0
    left = max(0, LIMIT - q)
    pct = 100 * q / LIMIT
    nxt = ""
    if game and config.GOSSIP_EVERY > 0 and left:
        n = config.GOSSIP_EVERY - (q % config.GOSSIP_EVERY)
        nxt = f'<div class="stat small">Next alley talk in {n}</div>'
    return (f'<div class="stats"><div class="clock"><div class="clock-top"><b>{left}</b> questions left before the concert'
            f'<span dir="rtl">ضايل {left} سؤال</span></div><div class="bar"><i style="width:{pct:.0f}%"></i></div></div>'
            f'<div class="stat"><b>{c}</b> / {len(CASE.clues)} clues</div><div class="stat"><b>{g}</b> overheard</div>{nxt}</div>')


def profile_html(sid: str) -> str:
    s = CASE.suspects[sid]
    d = dialect(sid)
    markers = "".join(f'<span class="mk"><b dir="rtl">{w}</b>{gl}</span>' for w, gl in d["markers"])
    origin = f'<span class="tag">From {esc(s.origin)}</span>' if s.origin else ""
    return (f'<div class="profile" style="--c:{COLOR[sid]}"><div class="mono big">{MONO[sid]}</div>'
            f'<div class="who"><div class="pname">{esc(s.name)} <span dir="rtl">{esc(s.name_ar)}</span></div>'
            f'<div class="pmeta">{s.age} · {esc(s.role)}</div>'
            f'<div class="tags"><span class="tag dia">{esc(d["name"])} Arabic · <span dir="rtl">{esc(d["name_ar"])}</span></span>{origin}</div></div>'
            f'<div class="listen"><div class="lh">Listen for</div>{markers}</div></div>')


def _bubble_sus(sid: str, ar: str, en: str, english: bool, extra: str = "") -> str:
    eng = f'<div class="en">{esc(en)}</div>' if english and en else ""
    return (f'<div class="msg sus" style="--c:{COLOR[sid]}"><div class="mono">{MONO[sid]}</div>'
            f'<div class="bubble"><div class="who">{esc(SHORT[sid])}</div><div class="ar" dir="rtl">{esc(ar)}</div>{eng}{extra}</div></div>')


def _bubble_me(q: str) -> str:
    return (f'<div class="msg me"><div class="bubble"><div class="who">You · المحقق</div>'
            f'<div class="q" dir="auto">{esc(q)}</div></div></div>')


def _agent_note(sid: str, ex) -> str:
    name = SHORT[sid]
    parts = [f"Answered by {name}'s own agent, which only knows {name}'s side of the story."]
    if "gate" in ex.notes:
        parts.append(f"<b>Secret gate:</b> the first draft gave a secret away without real evidence, so {name} had to answer again.")
    if "continuity" in ex.notes:
        parts.append("<b>Continuity check:</b> the first draft contradicted the facts, so it was rewritten.")
    if not ex.notes:
        parts.append("Continuity check passed.")
    return f'<div class="agent">{" ".join(parts)}</div>'


def chat_html(game: Game | None, sid: str, english: bool, behind: bool, pending: str = "") -> str:
    s = CASE.suspects[sid]
    out = ['<div class="thread">']
    if s.greeting:
        out.append(_bubble_sus(sid, s.greeting, s.greeting_en, english))
    for ex in (game.history if game else []):
        if ex.suspect != sid:
            continue
        out.append(_bubble_me(ex.question))
        extra = "".join(f'<div class="newclue"><span>New clue</span>{esc(CASE.clues[c])}</div>' for c in ex.clues)
        if behind:
            extra += _agent_note(sid, ex)
        out.append(_bubble_sus(sid, ex.reply, ex.english, english, extra))
    if pending:
        out.append(_bubble_me(pending))
        out.append(f'<div class="msg sus" style="--c:{COLOR[sid]}"><div class="mono">{MONO[sid]}</div>'
                   f'<div class="bubble typing"><div class="who">{esc(SHORT[sid])} is thinking</div>'
                   '<span></span><span></span><span></span></div></div>')
    elif not game or not any(e.suspect == sid for e in game.history):
        out.append(f'<div class="empty">Ask {esc(SHORT[sid])} anything, in Arabic or English, or pick a question below.</div>')
    out.append("</div>")
    return "".join(out)


def notebook_html(game: Game | None) -> str:
    if not game or not game.notebook:
        return ('<div class="nb-empty">Your notebook is empty. When a suspect lets something slip, '
                'it is written here automatically. Use these clues to confront people.</div>')
    cards = []
    for i, (cid, text) in enumerate(reversed(list(game.notebook.items()))):
        owner = CASE.owner_of(cid) or FIRST
        cards.append(f'<div class="clue{" fresh" if i == 0 else ""}" style="--c:{COLOR[owner]}">'
                     f'<div class="mono sm">{MONO[owner]}</div><div><div class="src">From {esc(SHORT[owner])}</div>'
                     f'{esc(text)}</div></div>')
    return f'<div class="nb-count">{len(game.notebook)} of {len(CASE.clues)} clues found</div>' + "".join(cards)


def overheard_html(game: Game | None, english: bool) -> str:
    if not game or not game.overheard:
        return (f'<div class="nb-empty">Every {config.GOSSIP_EVERY} questions, two suspects slip into the alley '
                'behind Nagham to talk. You will overhear them here.</div>')
    scenes = []
    for n, g in enumerate(reversed(game.overheard)):
        lines = "".join(
            f'<div class="gl" style="--c:{COLOR[sid]}"><div class="mono sm">{MONO[sid]}</div><div>'
            f'<div class="ar" dir="rtl">{esc(ar)}</div>{f"<div class=en>{esc(en)}</div>" if english and en else ""}</div></div>'
            for sid, ar, en in g.lines)
        scenes.append(f'<div class="scene"><div class="scene-h">{esc(SHORT[g.a])} and {esc(SHORT[g.b])}, '
                      f'in the alley</div>{lines}</div>')
    return "".join(scenes)


def _met(need: str, found: set[str]) -> bool:
    return any(alt in found for alt in need.split("|"))


def suggestions(game: Game | None, sid: str) -> list[dict | None]:
    s = CASE.suspects[sid]
    asked = {e.question.strip() for e in (game.history if game else []) if e.suspect == sid}
    found = set(game.notebook) if game else set()
    ask = [q for q in s.ask if q["ar"] not in asked][:N_ASK]
    leads = [ld for ld in s.leads
             if all(_met(n, found) for n in ld.get("needs", []))
             and ld.get("hides_when") not in found and ld["ar"] not in asked]
    leads.sort(key=lambda ld: -len(ld.get("needs", [])))
    slots: list[dict | None] = ask + [None] * (N_ASK - len(ask)) + leads[:N_LEAD]
    return slots + [None] * (ASK_SLOTS - len(slots))


# ---------- the verdict ----------

def rank(r: dict) -> tuple[str, str]:
    if not r["correct_culprit"]:
        return "The oud is still missing", "العود لسّا ضايع"
    if r["score"] >= 100:
        return "Chief Inspector of Al-Balad", "كبير محققي البلد"
    if r["score"] >= 80:
        return "Eyes like a falcon", "عينك صقر"
    return "Right hunch, thin file", "حدسك صح، بس الملف ناقص"


def verdict_html(game: Game, accused: str, motive: str, r: dict) -> str:
    sol = CASE.solution
    en, ar = rank(r)
    solved = r["correct_culprit"]
    motive_txt = next((m["en"] for m in CASE.motives if m["id"] == motive), motive)
    gates = sum("gate" in e.notes for e in game.history)
    rewrites = sum("continuity" in e.notes for e in game.history)
    talked = len({e.suspect for e in game.history})
    agents = (f"Behind the scenes: your {len(game.history)} questions went to {talked} separate AI agents, one per suspect, "
              f"each with its own memory and dialect. The secret gate stopped {gates} early confession{'s' if gates != 1 else ''}, "
              f"the continuity checker sent back {rewrites} repl{'ies' if rewrites != 1 else 'y'}, "
              f"and you overheard {len(game.overheard)} private conversation{'s' if len(game.overheard) != 1 else ''}.")
    culprit = CASE.suspects[sol["culprit"]]
    return f"""
<div class="verdict {'solved' if solved else 'unsolved'}">
  <div class="v-top">
    <div class="stamp big">{'القضية مغلقة' if solved else 'القضية مفتوحة'}<small>{'CASE CLOSED' if solved else 'UNSOLVED'}</small></div>
    <div class="v-score"><b>{r['score']}</b><span>/100</span></div>
    <div class="v-rank">{esc(en)}<span dir="rtl">{esc(ar)}</span></div>
  </div>
  <div class="v-break">
    <div><b>{r['culprit_pts']}</b>/50<span>Culprit</span></div>
    <div><b>{r['motive_pts']}</b>/20<span>Motive</span></div>
    <div><b>{r['evidence_pts']}</b>/30<span>Evidence</span></div>
    <div><b>{r['questions']}</b>/{LIMIT}<span>Questions</span></div>
  </div>
  {proofs_html(r)}
  <div class="v-you">You accused <b>{esc(CASE.suspects[accused].name)}</b>, motive: {esc(motive_txt)}.
    {'' if solved else f'The thief was <b>{esc(culprit.name)}</b>.'}</div>
  <div class="paper typed story"><div class="paper-head">WHAT REALLY HAPPENED</div><p>{esc(sol.get('story_en', sol['method']))}</p>
    <p class="ending">{esc(sol.get('ending_solved_en' if solved else 'ending_unsolved_en', ''))}</p></div>
  <div class="paper ar-paper story" dir="rtl"><div class="paper-head">شو اللي صار</div><p>{esc(sol.get('story_ar', ''))}</p>
    <p class="ending">{esc(sol.get('ending_solved_ar' if solved else 'ending_unsolved_ar', ''))}</p></div>
  <div class="agent big">{agents}</div>
</div>"""


def proofs_html(r: dict) -> str:
    if not r["correct_culprit"] or not r.get("proven"):
        return ""
    names = {g["id"]: (g["en"], g["ar"]) for g in CASE.solution.get("proof", [])}
    items = "".join(f'<div class="proof {"ok" if ok else "no"}"><b>{"Proven" if ok else "Missing"}</b>{esc(names[k][0])}'
                    f'<span dir="rtl">{esc(names[k][1])}</span></div>' for k, ok in r["proven"].items())
    extra = '<div class="proof ok"><b>Bonus</b>You got a confession</div>' if r.get("confessed") else ""
    bad = (f'<div class="proof no"><b>-{5 * len(r["bad"])}</b>{len(r["bad"])} clue{"s" if len(r["bad"]) != 1 else ""} '
           'that do not support your case</div>') if r["bad"] else ""
    return f'<div class="proofs">{items}{extra}{bad}</div>'


def share_text(r: dict) -> str:
    if r["correct_culprit"]:
        en, _ = rank(r)
        return (f"I solved Sirr al-Balad (سرّ البلد) in {r['questions']} questions and scored {r['score']}/100: {en}. "
                f"Five suspects, five Arabic dialects, one missing oud. Can you find who took it? {config.PUBLIC_URL}")
    return ("Sirr al-Balad (سرّ البلد) got the better of me. Five suspects, five Arabic dialects, one missing oud. "
            f"Can you find who took it? {config.PUBLIC_URL}")


# ---------- styles ----------

CSS = r"""
@import url('https://fonts.googleapis.com/css2?family=Aref+Ruqaa:wght@700&family=IBM+Plex+Sans+Arabic:wght@400;600&family=Inter:wght@400;500;600;700&family=Noto+Naskh+Arabic:wght@400;600&family=Playfair+Display:ital,wght@0,600;1,500&family=Special+Elite&display=swap');
:root { --navy:#0b1730; --navy2:#172d52; --navy3:#1f3a68; --stone:#f3ecdd; --stone2:#e6dac0; --paper:#fbf8f1;
  --ink:#1c2433; --muted:#5d6678; --brass:#b08d57; --amber:#f2c46d; --red:#9e2a2b; --manila:#dcc184; }
.gradio-container { background: var(--stone) !important; max-width: 1280px !important; font-family: Inter, 'IBM Plex Sans Arabic', sans-serif; }
footer { display:none !important; }
[dir=rtl], .ar, .ar-inline { font-family: 'Noto Naskh Arabic', 'IBM Plex Sans Arabic', serif; }

/* hero: Amman at night */
.hero { position:relative; border-radius:16px 16px 0 0; overflow:hidden; height:260px; background:var(--navy); }
.hero.compact { height:132px; border-radius:14px 14px 0 0; }
.hero .skyline { position:absolute; inset:0; width:100%; height:100%; }
.hero-text { position:absolute; left:0; right:0; top:22px; text-align:center; color:#f8f3e8 !important; text-shadow:0 2px 14px rgba(0,0,0,.7); }
.hero-text *, .aday *, .sign *, .open-hint *, .msg.me .bubble *, .tag.dia *, #accuse-btn *, .suspect-btn.primary * { color:inherit !important; }
.hero.compact .hero-text { top:0; bottom:0; right:auto; text-align:left; padding:10px 60px 0 22px;
  background:linear-gradient(90deg, rgba(6,13,28,.92) 60%, rgba(6,13,28,0)); }
.title-ar { font-family:'Aref Ruqaa', serif; font-size:64px; line-height:1.1; color:#f6e7c4; }
.hero.compact .title-ar { font-size:40px; display:inline-block; margin-right:14px; }
.title-en { font-family:'Playfair Display', serif; font-size:24px; letter-spacing:.5px; color:#f8f3e8 !important; }
.hero.compact .title-en { display:inline-block; font-size:19px; }
.title-en span { font-style:italic; color:#e6c98f !important; }
.tagline { margin-top:8px; font-size:15px; color:#dfe6f3 !important; }
.shemagh { height:12px; border-radius:0 0 8px 8px; margin-bottom:12px;
  background-color:#f8f3e8; border-top:2px solid var(--red); border-bottom:2px solid var(--red);
  background-image:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='12' height='12'%3E%3Cpath d='M0 6 L6 0 L12 6 L6 12 Z' fill='none' stroke='%239e2a2b' stroke-width='1.3'/%3E%3Ccircle cx='6' cy='6' r='1.5' fill='%239e2a2b'/%3E%3C/svg%3E"); }
.aday { text-align:center; background:var(--navy2); color:#f6e7c4; border-radius:10px; padding:7px; margin-bottom:12px; font-size:14px; }

/* landing */
.landing { display:grid; grid-template-columns: 1.25fr 1fr; gap:22px; align-items:start; }
@media (max-width: 860px) { .landing { grid-template-columns: 1fr; } .title-ar { font-size:48px; } .hero { height:220px; } }
.sign { display:inline-block; background:var(--navy3); color:#fff; border-radius:6px; padding:5px 12px; font-weight:600;
  font-size:14px; margin:4px 0 10px; box-shadow: inset 0 0 0 2px rgba(255,255,255,.25); }
.steps .step { display:flex; gap:10px; align-items:baseline; padding:8px 0; border-bottom:1px dashed var(--stone2); color:var(--ink); }
.steps .step b { min-width:30px; height:30px; display:inline-flex; align-items:center; justify-content:center; border-radius:50%;
  background:var(--brass); color:#fff; font-size:13px; }
.steps .step .ar-inline { margin-left:auto; color:var(--muted); }
.cities { display:grid; grid-template-columns:repeat(5, 1fr); gap:8px; }
@media (max-width: 560px) { .cities { grid-template-columns:repeat(3, 1fr); } }
.city { background:var(--paper); border:1px solid var(--stone2); border-radius:10px; padding:10px 6px; text-align:center; }
.city .word { font-family:'Aref Ruqaa', serif; font-size:26px; color:var(--navy3); }
.city .tr { font-size:12px; color:var(--brass); font-style:italic; }
.city .cname { font-size:11px; color:var(--muted); margin-top:3px; }
.note { font-size:12px; color:var(--muted); margin-top:6px; }
.tip { margin-top:14px; padding:10px 14px; border-left:4px solid var(--red); background:var(--paper); border-radius:6px; color:var(--ink); font-size:14px; }

/* the case folder */
.folder { margin:0; }
.folder summary { list-style:none; cursor:pointer; }
.folder summary::-webkit-details-marker { display:none; }
.folder .cover { position:relative; background:linear-gradient(160deg, #e5cd93, var(--manila)); border-radius:4px 14px 14px 14px;
  min-height:300px; padding:62px 28px 24px; box-shadow:0 10px 26px rgba(11,23,48,.25), inset 0 0 0 1px rgba(0,0,0,.08);
  transition: transform .25s ease; }
.folder summary:hover .cover { transform: rotate(-.6deg) translateY(-2px); }
.folder .tab { position:absolute; top:-16px; left:0; background:#d4b672; border-radius:8px 8px 0 0; padding:6px 16px;
  font-family:'Special Elite', monospace; font-size:13px; color:#3d2f12; }
.folder .stamp { position:absolute; right:26px; top:30px; }
.stamp { display:inline-flex; flex-direction:column; align-items:center; border:3px double var(--red); color:var(--red);
  border-radius:8px; padding:4px 14px; transform:rotate(-9deg); font-family:'Aref Ruqaa', serif; font-size:30px; line-height:1;
  background:rgba(255,255,255,.08); }
.stamp small { font-family:'Special Elite', monospace; font-size:11px; letter-spacing:2px; margin-top:4px; }
.folder .cover-title { font-family:'Special Elite', monospace; font-size:30px; color:#2b2108; margin-top:34px; }
.folder .cover-title span { display:block; font-family:'Aref Ruqaa', serif; font-size:34px; color:#5a4413; }
.folder .cover-meta { font-family:'Special Elite', monospace; color:#5a4413; margin-top:10px; font-size:13px; }
.folder .open-hint { position:absolute; bottom:18px; right:22px; background:var(--navy3); color:#fff; border-radius:999px;
  padding:7px 14px; font-size:13px; animation: pulse 2.2s infinite; }
@keyframes pulse { 0%,100% { box-shadow:0 0 0 0 rgba(31,58,104,.45);} 50% { box-shadow:0 0 0 8px rgba(31,58,104,0);} }
.folder .cover-open { display:none; background:var(--manila); border-radius:10px 10px 0 0; padding:9px 16px;
  font-family:'Special Elite', monospace; color:#3d2f12; }
.folder .cover-open span { float:right; font-family:Inter, sans-serif; font-size:12px; color:var(--navy3); text-decoration:underline; }
.folder[open] .cover { display:none; }
.folder[open] .cover-open { display:block; }
.folder .papers { background:var(--manila); padding:14px; border-radius:0 0 14px 14px; display:grid; grid-template-columns: 1.4fr 1fr; gap:12px;
  animation: open .45s ease; }
@media (max-width: 700px) { .folder .papers { grid-template-columns: 1fr; } }
@keyframes open { from { opacity:0; transform: translateY(-8px) rotateX(12deg); } to { opacity:1; transform:none; } }
.paper { background:var(--paper); border-radius:3px; padding:14px 16px; box-shadow:0 2px 6px rgba(0,0,0,.15); color:var(--ink); }
.paper.typed { font-family:'Special Elite', monospace; font-size:14px; line-height:1.55;
  background-image: repeating-linear-gradient(transparent, transparent 25px, rgba(31,58,104,.07) 26px); }
.paper.typed.small { font-size:13px; }
.paper ul { margin:4px 0 0 18px; padding:0; } .paper li { margin:3px 0; }
.paper-head { font-family:Inter, sans-serif; font-weight:700; font-size:11px; letter-spacing:2px; color:var(--red); margin-bottom:6px; }
.ar-paper { font-size:17px; line-height:1.9; }
.ar-paper .paper-head { font-family:'IBM Plex Sans Arabic', sans-serif; letter-spacing:0; font-size:13px; }
.paper-side { display:flex; flex-direction:column; gap:12px; }
.polaroid { background:#fff; padding:10px 10px 6px; box-shadow:0 4px 10px rgba(0,0,0,.25); transform:rotate(2.5deg); position:relative; align-self:center; width:170px; }
.polaroid::before { content:""; position:absolute; top:-6px; left:50%; width:14px; height:14px; border-radius:50%; background:var(--red);
  box-shadow:0 2px 3px rgba(0,0,0,.4); }
.polaroid .oud { width:100%; height:200px; background:radial-gradient(circle at 50% 60%, #2b4a7a, #0b1730); }
.polaroid .cap { font-family:'Special Elite', monospace; font-size:12px; text-align:center; margin-top:4px; color:#333; }
.timeline { list-style:none; margin-left:0 !important; } .timeline b { color:var(--navy3); }

/* game screen */
.stats { display:flex; gap:10px; align-items:stretch; flex-wrap:wrap; }
.stats .clock { flex:1 1 320px; background:var(--paper); border:1px solid var(--stone2); border-radius:10px; padding:8px 12px; }
.clock-top { display:flex; justify-content:space-between; gap:10px; color:var(--ink); font-size:14px; }
.clock-top b { font-size:18px; color:var(--navy3); }
.bar { height:6px; background:var(--stone2); border-radius:9px; margin-top:6px; overflow:hidden; }
.bar i { display:block; height:100%; background:linear-gradient(90deg, var(--brass), var(--red)); }
.stat { background:var(--paper); border:1px solid var(--stone2); border-radius:10px; padding:8px 14px; color:var(--muted); font-size:14px; display:flex; align-items:center; gap:6px; }
.stat b { color:var(--navy3); font-size:18px; } .stat.small { font-size:12px; }

#suspect-row { gap:10px !important; flex-wrap:nowrap !important; overflow-x:auto; padding:4px 2px 8px; }
.suspect-btn { min-width:170px !important; display:flex !important; flex-wrap:nowrap !important; align-items:center !important; justify-content:flex-start !important; text-align:left !important; white-space:pre-line !important;
  background:var(--paper) !important; color:var(--ink) !important; border:1px solid var(--stone2) !important; border-radius:12px !important;
  padding:10px 12px !important; font-weight:600 !important; line-height:1.3 !important; box-shadow:none !important; }
.suspect-btn::before { content:attr(data-m); flex:0 0 38px; height:38px; border-radius:50%; display:inline-flex; align-items:center; justify-content:center;
  color:#fff; font-family:'Aref Ruqaa', serif; font-size:22px; margin-right:10px; background:var(--c, var(--navy3)); }
.suspect-btn.primary { background:var(--navy3) !important; color:#fff !important; border-color:var(--navy3) !important;
  box-shadow:0 6px 16px rgba(31,58,104,.35) !important; }
.suspect-btn.primary::before { box-shadow:0 0 0 2px #fff; }
""" + "".join(f'#sus-{sid}::before {{ content:"{MONO[sid]}"; background:{COLOR[sid]}; }}\n' for sid in IDS) + r"""
.profile { display:grid; grid-template-columns:auto 1fr auto; gap:14px; align-items:center; background:var(--paper);
  border:1px solid var(--stone2); border-left:5px solid var(--c); border-radius:12px; padding:12px 16px; }
@media (max-width: 760px) { .profile { grid-template-columns:auto 1fr; } .profile .listen { grid-column: 1 / -1; } }
.mono { width:36px; height:36px; flex:0 0 36px; border-radius:50%; background:var(--c, var(--navy3)); color:#fff; display:flex; align-items:center;
  justify-content:center; font-family:'Aref Ruqaa', serif; font-size:20px; }
.mono.big { width:58px; height:58px; font-size:32px; } .mono.sm { width:28px; height:28px; flex-basis:28px; font-size:16px; }
.pname { font-family:'Playfair Display', serif; font-size:21px; color:var(--ink); }
.pname span { font-family:'Noto Naskh Arabic', serif; font-size:17px; color:var(--muted); margin-left:6px; display:inline-block; unicode-bidi:isolate; }
.pmeta { color:var(--muted); font-size:14px; }
.tags { margin-top:5px; display:flex; gap:6px; flex-wrap:wrap; }
.tag { background:var(--stone); border:1px solid var(--stone2); border-radius:999px; padding:2px 10px; font-size:12px; color:var(--ink); }
.tag.dia { background:var(--c); color:#fff; border-color:var(--c); }
.listen { text-align:right; } .listen .lh { font-size:11px; letter-spacing:1.5px; text-transform:uppercase; color:var(--muted); margin-bottom:4px; }
.mk { display:inline-flex; flex-direction:column; align-items:center; margin-left:8px; font-size:11px; color:var(--muted); }
.mk b { font-size:18px; color:var(--c); font-weight:600; }

#chat { background:var(--paper); border:1px solid var(--stone2); border-radius:12px; margin-top:10px; }
.thread { padding:14px; display:flex; flex-direction:column; gap:12px; min-height:220px; }
.msg { display:flex; gap:10px; align-items:flex-end; }
.msg.me { justify-content:flex-end; }
.bubble { max-width:82%; border-radius:16px; padding:10px 14px; }
.msg.sus .bubble { background:#fff; border:1px solid var(--stone2); border-bottom-left-radius:4px; }
.msg.me .bubble { background:var(--navy3); color:#fff; border-bottom-right-radius:4px; }
.bubble .who { font-size:11px; font-weight:700; letter-spacing:.5px; text-transform:uppercase; opacity:.7; margin-bottom:3px; }
.bubble .ar { font-size:19px; line-height:1.75; color:var(--ink); }
.bubble .en { font-size:14px; color:var(--muted); font-style:italic; margin-top:5px; border-top:1px dashed var(--stone2); padding-top:5px; }
.bubble .q { font-size:16px; unicode-bidi:plaintext; }
.newclue { margin-top:8px; background:#fbf3df; border:1px solid #ecd9a8; border-radius:8px; padding:6px 10px; font-size:13px; color:#4a3a14; }
.newclue span { display:inline-block; background:var(--brass); color:#fff; border-radius:4px; padding:0 6px; margin-right:6px; font-size:11px; font-weight:700; text-transform:uppercase; }
.agent { margin-top:7px; font-size:12px; color:#41506b; background:#eef2f8; border-radius:8px; padding:6px 10px; }
.agent.big { font-size:14px; padding:12px 14px; margin-top:12px; }
.typing span { display:inline-block; width:7px; height:7px; border-radius:50%; background:var(--c); margin-right:4px; animation: blink 1.2s infinite; }
.typing span:nth-child(3) { animation-delay:.2s; } .typing span:nth-child(4) { animation-delay:.4s; }
@keyframes blink { 0%,100% { opacity:.25; } 50% { opacity:1; } }
.empty { text-align:center; color:var(--muted); font-size:14px; padding:10px; }

.sugg-label { font-size:12px; font-weight:700; letter-spacing:1px; text-transform:uppercase; color:var(--muted); margin:10px 0 2px; }
.sugg-label.lead { color:var(--red); }
.chip { white-space:pre-line !important; text-align:start !important; unicode-bidi:plaintext; display:block !important; line-height:1.45 !important;
  background:#fff !important; border:1px solid var(--stone2) !important; color:var(--ink) !important; border-radius:12px !important;
  font-weight:500 !important; font-size:15px !important; box-shadow:none !important; font-family:Inter, 'Noto Naskh Arabic', sans-serif !important; }
.chip:hover { border-color:var(--navy3) !important; background:#f4f7fc !important; }
.chip.lead { border:1px solid #d9a5a5 !important; background:#fdf6f4 !important; }
.chip.lead:hover { border-color:var(--red) !important; }
#question textarea { font-size:17px !important; unicode-bidi:plaintext; font-family:'IBM Plex Sans Arabic', Inter, sans-serif !important; }
#ask-btn, #accuse-btn, #start-btn, #submit-accuse { font-weight:700 !important; }
#accuse-btn { background:var(--red) !important; border-color:var(--red) !important; color:#fff !important; margin-top:10px; }
#start-btn { font-size:18px !important; padding:14px !important; }

.side-tabs { background:var(--paper); border-radius:12px; }
.nb-count { font-size:13px; color:var(--muted); margin-bottom:8px; }
.nb-empty { color:var(--muted); font-size:14px; padding:10px; line-height:1.6; }
.clue { display:flex; gap:10px; background:#fff; border:1px solid var(--stone2); border-left:4px solid var(--c); border-radius:8px;
  padding:9px 10px; margin-bottom:8px; font-size:14px; color:var(--ink); }
.clue.fresh { animation: fresh 1.6s ease; }
@keyframes fresh { from { background:#fbf0cf; } to { background:#fff; } }
.clue .src { font-size:11px; font-weight:700; text-transform:uppercase; letter-spacing:.5px; color:var(--c); }
.scene { background:#fff; border:1px solid var(--stone2); border-radius:10px; padding:10px; margin-bottom:10px;
  background-image: linear-gradient(180deg, rgba(31,58,104,.05), transparent 40px); }
.scene-h { font-size:12px; font-weight:700; text-transform:uppercase; letter-spacing:.5px; color:var(--navy3); margin-bottom:6px; }
.gl { display:flex; gap:8px; margin:6px 0; } .gl .ar { font-size:16px; line-height:1.7; } .gl .en { font-size:13px; color:var(--muted); font-style:italic; }

/* accusation and verdict */
.charge { background:var(--paper); border:1px solid var(--stone2); border-top:5px solid var(--red); border-radius:12px; padding:16px 20px; color:var(--ink); }
.charge h2 { font-family:'Playfair Display', serif; margin:0; } .charge p { color:var(--muted); margin:6px 0 0; }
.verdict { background:var(--paper); border-radius:14px; padding:20px; border:1px solid var(--stone2); }
.v-top { display:flex; align-items:center; gap:24px; flex-wrap:wrap; }
.stamp.big { font-size:42px; padding:6px 18px; }
.verdict.solved .stamp { color:#1f6b4a; border-color:#1f6b4a; }
.v-score b { font-family:'Playfair Display', serif; font-size:64px; color:var(--navy3); line-height:1; } .v-score span { color:var(--muted); font-size:20px; }
.v-rank { font-family:'Playfair Display', serif; font-size:24px; color:var(--ink); display:flex; flex-direction:column; }
.v-rank span { font-family:'Aref Ruqaa', serif; color:var(--brass); font-size:28px; }
.v-break { display:grid; grid-template-columns:repeat(4, 1fr); gap:10px; margin:16px 0; }
.v-break div { background:#fff; border:1px solid var(--stone2); border-radius:10px; padding:10px; text-align:center; color:var(--muted); }
.v-break b { color:var(--navy3); font-size:24px; } .v-break span { display:block; font-size:12px; text-transform:uppercase; letter-spacing:1px; }
.v-you { margin-bottom:12px; color:var(--ink); }
.proofs { display:flex; gap:8px; flex-wrap:wrap; margin:-4px 0 14px; }
.proof { background:#fff; border:1px solid var(--stone2); border-radius:999px; padding:5px 12px; font-size:13px; color:var(--ink); display:flex; gap:8px; align-items:center; }
.proof b { font-size:11px; text-transform:uppercase; letter-spacing:.5px; border-radius:999px; padding:1px 8px; color:#fff; }
.proof.ok b { background:#1f6b4a; } .proof.no b { background:var(--red); } .proof span { color:var(--muted); }
@media (max-width: 600px) { .suspect-btn { min-width:205px !important; } .v-break { grid-template-columns:repeat(2, 1fr); } .title-ar { font-size:40px; } }
.story { margin-top:10px; } .story .ending { font-weight:700; color:var(--navy3); }
.foot { text-align:center; color:var(--muted); font-size:12px; margin-top:16px; line-height:1.6; }
.foot a { color:var(--navy3); }
"""

# The navy and limestone palette is designed for the light theme.
FORCE_LIGHT = """() => {
  const url = new URL(window.location);
  if (url.searchParams.get('__theme') !== 'light') {
    url.searchParams.set('__theme', 'light');
    window.location.replace(url);
  }
}"""

NAVY = gr.themes.Color(
    c50="#eef2f8", c100="#d5deec", c200="#aebfdb", c300="#7f97c2", c400="#5370a6",
    c500="#33528a", c600="#1f3a68", c700="#172d52", c800="#10213d", c900="#0b1730",
    c950="#070f20",
)
THEME = gr.themes.Base(
    primary_hue=NAVY, secondary_hue=NAVY, neutral_hue="stone",
    font=[gr.themes.GoogleFont("Inter"), "IBM Plex Sans Arabic", "Segoe UI", "sans-serif"],
).set(button_primary_background_fill="#1f3a68", button_primary_background_fill_hover="#172d52",
      button_primary_text_color="#ffffff", body_background_fill="#f3ecdd", block_background_fill="#fbf8f1",
      block_border_color="#e6dac0")

FOOT = (f'<div class="foot">Each suspect is a separate AI agent with its own memory, secrets and dialect '
        f'(LangGraph, on Google\'s free Gemini models). Your questions are sent to the Gemini API. '
        f'All characters, shops and events are fictional. '
        f'<a href="https://github.com/randnasser1/sirr-al-balad" target="_blank">Code and evaluation on GitHub</a></div>')


def suspect_label(sid: str) -> str:
    s = CASE.suspects[sid]
    name = f"{s.name.split(chr(34))[1]} {s.name.split()[-1]}" if '"' in s.name else s.name
    return f"{name}\n{dialect(sid)['name']} · {s.origin.split(',')[0] if s.origin else ''}"


def chip_text(item: dict | None) -> str:
    return f"{item['ar']}\n{item['en']}" if item else ""


# ---------- layout ----------

with gr.Blocks(title="Sirr al-Balad · سرّ البلد: an Arabic detective game") as demo:
    game_state = gr.State(None)
    selected = gr.State(FIRST)
    sugg_state = gr.State([])

    # landing
    with gr.Column(visible=True) as start_screen:
        gr.HTML(hero(), padding=False, js_on_load=None)
        gr.HTML(landing_html(), padding=False, js_on_load=None)
        start_btn = gr.Button("Start the investigation  ·  يلّا نبلّش", variant="primary", elem_id="start-btn")
        gr.HTML(FOOT, js_on_load=None)

    # questioning
    with gr.Column(visible=False) as game_screen:
        gr.HTML(hero(compact=True), padding=False, js_on_load=None)
        stats = gr.HTML(stats_html(None), js_on_load=None)
        with gr.Row(elem_id="suspect-row"):
            sus_btns = [gr.Button(suspect_label(sid), elem_id=f"sus-{sid}", elem_classes="suspect-btn",
                                  variant="primary" if sid == FIRST else "secondary", min_width=170)
                        for sid in IDS]
        with gr.Row(equal_height=False):
            with gr.Column(scale=7, min_width=340):
                profile = gr.HTML(profile_html(FIRST), js_on_load=None)
                chat = gr.HTML(chat_html(None, FIRST, True, True), elem_id="chat", autoscroll=True,
                               max_height=560, js_on_load=None)
                ask_label = gr.HTML(f'<div class="sugg-label">Ask {SHORT[FIRST]} in {dialect(FIRST)["name"]} Arabic</div>',
                                    js_on_load=None)
                with gr.Row():
                    ask_chips = [gr.Button("", elem_classes="chip", size="sm", visible=False, min_width=300) for _ in range(N_ASK)]
                lead_label = gr.HTML('<div class="sugg-label lead">Leads from your notebook: confront them</div>',
                                     visible=False, js_on_load=None)
                with gr.Row():
                    lead_chips = [gr.Button("", elem_classes=["chip", "lead"], size="sm", visible=False, min_width=260)
                                  for _ in range(N_LEAD)]
                with gr.Row(equal_height=True):
                    question = gr.Textbox(show_label=False, lines=1, max_lines=4, scale=6, elem_id="question",
                                          max_length=config.MAX_QUESTION_CHARS,
                                          placeholder=f"Ask {SHORT[FIRST]} in Arabic or English, then press Enter")
                    ask_btn = gr.Button("Ask · اسأل", variant="primary", scale=1, min_width=110, elem_id="ask-btn")
                with gr.Row():
                    english = gr.Checkbox(label="English translations", value=True)
                    behind = gr.Checkbox(label="Show the AI agents at work", value=True)
            with gr.Column(scale=4, min_width=300):
                with gr.Tabs(elem_classes="side-tabs"):
                    with gr.Tab("Notebook · الدفتر"):
                        notebook = gr.HTML(notebook_html(None), js_on_load=None)
                    with gr.Tab("Overheard · بالزقاق"):
                        overheard = gr.HTML(overheard_html(None, True), js_on_load=None)
                    with gr.Tab("Case file · الملف"):
                        gr.HTML(case_folder(open_=True), js_on_load=None)
                accuse_btn = gr.Button("Make your accusation · وجّه الاتهام", elem_id="accuse-btn")
                new_btn = gr.Button("Start over", size="sm", variant="secondary")
        gr.HTML(FOOT, js_on_load=None)

    # accusation
    with gr.Column(visible=False) as accuse_screen:
        gr.HTML(hero(compact=True), padding=False, js_on_load=None)
        accuse_intro = gr.HTML(js_on_load=None)
        accused = gr.Radio([(f"{s.name.replace(chr(34), '')} · {s.name_ar.replace(chr(34), '')}", sid)
                            for sid, s in CASE.suspects.items()], label="Who took Al-Qamar? · مين أخذ القمر؟")
        motive = gr.Radio([(f"{m['en']} · {m['ar']}", m["id"]) for m in CASE.motives], label="Why? · ليش؟")
        evidence = gr.CheckboxGroup([], label="Which clues from your notebook prove it? · شو الدليل؟")
        with gr.Row():
            back_btn = gr.Button("Back to questioning", variant="secondary")
            submit_btn = gr.Button("Close the case · سكّر القضية", variant="primary", elem_id="submit-accuse")

    # verdict
    with gr.Column(visible=False) as verdict_screen:
        gr.HTML(hero(compact=True), padding=False, js_on_load=None)
        verdict = gr.HTML(js_on_load=None)
        share = gr.Textbox(label="Share your result (no spoilers)", buttons=["copy"], interactive=False, lines=3)
        again_btn = gr.Button("Play again · من جديد", variant="primary")
        gr.HTML(FOOT, js_on_load=None)

    SCREENS = [start_screen, game_screen, accuse_screen, verdict_screen]
    VIEW = [chat, stats, notebook, overheard, profile, *sus_btns, *ask_chips, *lead_chips, sugg_state,
            ask_label, lead_label, question]

    def show(screen) -> dict:
        return {s: gr.update(visible=s is screen) for s in SCREENS}

    def view(game: Game | None, sid: str, english_on: bool, behind_on: bool, *, pending: str = "",
             keep_question: str | None = None) -> dict:
        slots = suggestions(game, sid)
        out = {
            chat: chat_html(game, sid, english_on, behind_on, pending), stats: stats_html(game),
            notebook: notebook_html(game), overheard: overheard_html(game, english_on), profile: profile_html(sid),
            sugg_state: slots,
            ask_label: f'<div class="sugg-label">Ask {SHORT[sid]} in {dialect(sid)["name"]} Arabic · '
                       f'<span dir="rtl">اسأل بالـ{dialect(sid)["name_ar"]}</span></div>',
            lead_label: gr.update(visible=any(slots[N_ASK:])),
            question: gr.update(placeholder=f"Ask {SHORT[sid]} in Arabic or English, then press Enter",
                                **({} if keep_question is None else {"value": keep_question})),
        }
        for b, other in zip(sus_btns, IDS):
            out[b] = gr.update(variant="primary" if other == sid else "secondary")
        for b, item in zip(ask_chips + lead_chips, slots):
            out[b] = gr.update(value=chip_text(item), visible=item is not None)
        return out

    def start(english_on, behind_on):
        game = Game(hardened=True, model=MODELS)
        return {game_state: game, selected: FIRST, **show(game_screen),
                **view(game, FIRST, english_on, behind_on, keep_question="")}

    def pick(sid):
        def handler(game, english_on, behind_on):
            return {selected: sid, **view(game, sid, english_on, behind_on)}
        return handler

    def ask(game, sid, q, english_on, behind_on):
        q = (q or "").strip()[: config.MAX_QUESTION_CHARS]
        game = game or Game(hardened=True, model=MODELS)
        if not q:
            gr.Warning("Type a question, or pick one of the suggestions.")
            yield {game_state: game}
            return
        if len(game.history) >= LIMIT:
            gr.Warning("No questions left: the concert is starting. Time to make your accusation.")
            yield {game_state: game, **open_accuse(game)}
            return
        yield {game_state: game, ask_btn: gr.update(interactive=False),
               **view(game, sid, english_on, behind_on, pending=q, keep_question="")}
        before = set(game.notebook)
        try:
            ex, gossip = game.ask(sid, q)
        except QuotaExhausted:
            gr.Warning("The suspects need a short break: the free AI models are busy or today's free quota is used up. "
                       "Please try again in a minute.")
            yield {game_state: game, ask_btn: gr.update(interactive=True), **view(game, sid, english_on, behind_on, keep_question=q)}
            return
        except Exception as exc:  # noqa: BLE001 - any model or network error
            logging.exception("ask failed")
            gr.Warning(f"Something went wrong reaching the AI model. Please try again. ({type(exc).__name__})")
            yield {game_state: game, ask_btn: gr.update(interactive=True), **view(game, sid, english_on, behind_on, keep_question=q)}
            return
        new = [c for c in game.notebook if c not in before]
        if new:
            gr.Info(f"{len(new)} new clue{'s' if len(new) > 1 else ''} in your notebook.")
        if gossip:
            gr.Info(f"You overheard {SHORT[gossip.a]} and {SHORT[gossip.b]} in the alley. See the Overheard tab.")
        out = {game_state: game, ask_btn: gr.update(interactive=True), **view(game, sid, english_on, behind_on)}
        if len(game.history) >= LIMIT:
            gr.Info("That was your last question. The concert is about to start: make your accusation.")
            out.update(open_accuse(game))
        yield out

    def open_accuse(game):
        found = list(game.notebook.items()) if game else []
        left = LIMIT - (len(game.history) if game else 0)
        intro = ('<div class="charge"><h2>File your accusation · <span dir="rtl">وجّه الاتهام</span></h2>'
                 '<p>Name the thief, the motive, and the clues from your notebook that prove it. '
                 'Clues that do not support your case cost points.'
                 + (f' You still have {left} question{"s" if left != 1 else ""} if you want to go back.' if left > 0 else '')
                 + '</p></div>')
        return {**show(accuse_screen), accuse_intro: intro,
                evidence: gr.update(choices=[(text, cid) for cid, text in found], value=[],
                                    label="Which clues from your notebook prove it? · شو الدليل؟" if found
                                    else "Your notebook is empty: you can still accuse, but without evidence."),
                back_btn: gr.update(visible=left > 0)}

    def submit(game, who, why, clues):
        if not game or not game.history:
            gr.Warning("Question at least one suspect before you accuse anyone.")
            return {}
        if not who or not why:
            gr.Warning("Choose who did it and why.")
            return {}
        r = game.score_accusation(who, why, clues or [])
        return {**show(verdict_screen), verdict: verdict_html(game, who, why, r), share: share_text(r)}

    def again(english_on, behind_on):
        out = start(english_on, behind_on)
        out.update({accused: None, motive: None, evidence: gr.update(choices=[], value=[])})
        return out

    ALL = [game_state, selected, ask_btn, accuse_intro, evidence, back_btn, accused, motive, verdict, share,
           *SCREENS, *VIEW]
    start_btn.click(start, [english, behind], ALL)
    for sid, b in zip(IDS, sus_btns):
        b.click(pick(sid), [game_state, english, behind], ALL)
    for i, b in enumerate(ask_chips + lead_chips):
        b.click(lambda slots, i=i: slots[i]["ar"] if i < len(slots) and slots[i] else gr.update(), sugg_state, question)
    ask_io = dict(inputs=[game_state, selected, question, english, behind], outputs=ALL)
    ask_btn.click(ask, **ask_io)
    question.submit(ask, **ask_io)
    for box in (english, behind):
        box.change(lambda g, s, e, b: {chat: chat_html(g, s, e, b), overheard: overheard_html(g, e)},
                   [game_state, selected, english, behind], ALL)
    accuse_btn.click(open_accuse, game_state, ALL)
    back_btn.click(lambda: show(game_screen), None, ALL)
    submit_btn.click(submit, [game_state, accused, motive, evidence], ALL)
    new_btn.click(again, [english, behind], ALL)
    again_btn.click(again, [english, behind], ALL)


if __name__ == "__main__":
    demo.queue(default_concurrency_limit=8).launch(css=CSS, theme=THEME, js=FORCE_LIGHT)
