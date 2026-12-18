"""Sirr al-Balad: the playable game.

A guided flow, one screen at a time: welcome, case file, suspects, questioning,
accusation, verdict. Single column, so it reads the same on a phone and a laptop.

Run:  python app.py   then open http://127.0.0.1:7860
"""

from __future__ import annotations

import html
import logging
import os
import pathlib

import gradio as gr

from mystery import config
from mystery.case import load_case
from mystery.game import Game
from mystery.llm import QuotaExhausted
from mystery.prompts import DIALECT_UI

logging.basicConfig(level=logging.WARNING)

ROOT = pathlib.Path(__file__).resolve().parent
ASSETS = ROOT / "assets"
BANNER = next((p for ext in ("jpg", "jpeg", "png", "webp") for p in ASSETS.glob(f"banner.{ext}")), None)
if BANNER:
    gr.set_static_paths(paths=[str(ASSETS)])

CASE = load_case()
MODELS = config.game_models()
LIMIT = config.QUESTION_LIMIT
IDS = list(CASE.suspects)
FIRST = IDS[0]
SHORT = {sid: (s.name.split('"')[1] if '"' in s.name else s.name.split()[0]) for sid, s in CASE.suspects.items()}
FULL = {sid: (f"{SHORT[sid]} {s.name.split()[-1]}" if '"' in s.name else s.name) for sid, s in CASE.suspects.items()}
MONO = {sid: (s.name_ar.split('"')[1] if '"' in s.name_ar else s.name_ar)[0] for sid, s in CASE.suspects.items()}
PALETTE = ["#2f5d9a", "#7b4b6a", "#a8641f", "#2f6b5f", "#6b4f2a", "#5b5f97", "#8a3f3f"]
COLOR = {sid: PALETTE[i % len(PALETTE)] for i, sid in enumerate(IDS)}
N_CHIPS = 3


def esc(text: str) -> str:
    return html.escape(text or "").replace("\n", "<br>")


def dialect(sid: str) -> dict:
    return DIALECT_UI.get(CASE.suspects[sid].dialect, {"name": CASE.suspects[sid].dialect.title(),
                                                       "name_ar": "", "markers": []})


def city(sid: str) -> str:
    return CASE.suspects[sid].origin.split(",")[0] if CASE.suspects[sid].origin else ""


# ---------- pieces ----------

def banner_html(compact: bool = False) -> str:
    if compact:
        return ('<div class="topbar"><span class="t-ar" dir="rtl">سرّ البلد</span>'
                '<span class="t-en">Sirr al-Balad · The Missing Oud</span></div>')
    title = ('<div class="welcome-title"><div class="t-ar big" dir="rtl">سرّ البلد</div>'
             '<div class="t-en big">Sirr al-Balad <i>· The Missing Oud</i></div></div>')
    if not BANNER:
        return '<div class="banner-gap"></div>' + title
    return (f'<div class="hero"><img src="/gradio_api/file={BANNER.as_posix()}" '
            f'alt="Amman at night, the lights of the city on the hills">{title}</div>')


WELCOME = """<div class="lead-text">
<p><b>Al-Qamar</b>, an oud built in 1927, has vanished from a small music shop in downtown Amman,
the night before it was to be played at the Roman Theatre.</p>
<p>Five suspects. Five Arabic dialects. Each one is played by its own AI, with its own memory and secrets.
You have <b>{limit} questions</b> to find out who took it.</p>
<p dir="rtl" class="ar-line">عود القمر اختفى من محل في وسط البلد. خمسة مشتبه فيهم، خمس لهجات، و{limit} سؤال بس.</p>
</div>"""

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


def case_folder() -> str:
    return f"""
<details class="folder">
  <summary>
    <div class="cover">
      <div class="tab">Case No. 1927 · <span dir="rtl">ملف رقم ١٩٢٧</span></div>
      <div class="stamp">سرّي<small>CONFIDENTIAL</small></div>
      <div class="cover-title">The Missing Oud<span dir="rtl">العود المفقود</span></div>
      <div class="open-hint">Tap to open · <span dir="rtl">افتح الملف</span></div>
    </div>
    <div class="cover-open">Case No. 1927 · The Missing Oud <span>close</span></div>
  </summary>
  <div class="papers">
    <div class="polaroid">{OUD_SVG}<div class="cap">Al-Qamar · 1927</div></div>
    <div class="paper typed"><div class="paper-head">REPORT</div><p>{esc(CASE.brief)}</p></div>
    <div class="paper typed"><div class="paper-head">TIMELINE</div>
      <p><b>Thu 9:00 pm</b> Abu Sami locks the shop.<br><b>Fri 7:30 am</b> The display case is found empty.<br>
      <b>Fri 8:00 pm</b> The concert at the Roman Theatre.</p></div>
    <div class="paper ar-paper" dir="rtl"><div class="paper-head">الملخّص</div><p>{esc(CASE.brief_ar)}</p></div>
  </div>
</details>"""


def suspects_list() -> str:
    rows = []
    for sid, s in CASE.suspects.items():
        d = dialect(sid)
        now = next((w for w, gl in d["markers"] if gl == "now"), "")
        rows.append(
            f'<div class="srow" style="--c:{COLOR[sid]}"><div class="mono">{MONO[sid]}</div>'
            f'<div class="sinfo"><div class="sname">{esc(FULL[sid])} <span dir="rtl">{esc(s.name_ar.replace(chr(34), ""))}</span></div>'
            f'<div class="srole">{esc(s.role)}</div>'
            f'<div class="sdia">{esc(d["name"])} Arabic, from {esc(city(sid))}'
            + (f' · says "now" as <b dir="rtl">{now}</b>' if now else "") + '</div></div></div>')
    return ('<div class="screen-head"><h2>The suspects</h2><p>Each one speaks their own dialect. '
            'You can ask in Arabic or English.</p></div><div class="slist">' + "".join(rows) + "</div>")


def progress_html(game: Game | None) -> str:
    q = len(game.history) if game else 0
    c = len(game.notebook) if game else 0
    left = max(0, LIMIT - q)
    return (f'<div class="progress"><div class="ptext"><span><b>{left}</b> question{"" if left == 1 else "s"} left</span>'
            f'<span dir="rtl">ضايل {left} سؤال</span><span><b>{c}</b> clue{"" if c == 1 else "s"}</span></div>'
            f'<div class="bar"><i style="width:{100 * q / LIMIT:.0f}%"></i></div></div>')


def who_html(sid: str) -> str:
    s = CASE.suspects[sid]
    d = dialect(sid)
    words = " · ".join(f'<b dir="rtl">{w}</b> {gl}' for w, gl in d["markers"][:3])
    return (f'<div class="who" style="--c:{COLOR[sid]}"><div class="wname">{esc(FULL[sid])} '
            f'<span dir="rtl">{esc(s.name_ar.replace(chr(34), ""))}</span></div>'
            f'<div class="wmeta">{esc(s.role)}. Speaks {esc(d["name"])} Arabic. Listen for: {words}</div></div>')


def _found_leads(game: Game | None, sid: str) -> list[dict]:
    found = set(game.notebook) if game else set()
    asked = {e.question.strip() for e in (game.history if game else []) if e.suspect == sid}
    leads = [ld for ld in CASE.suspects[sid].leads
             if all(any(a in found for a in n.split("|")) for n in ld.get("needs", []))
             and ld.get("hides_when") not in found and ld["ar"] not in asked]
    return sorted(leads, key=lambda ld: -len(ld.get("needs", [])))


def guide_html(game: Game | None, sid: str) -> str:
    """One line that tells the player what to do next."""
    hist = game.history if game else []
    left = LIMIT - len(hist)
    name = SHORT[sid]
    found = set(game.notebook) if game else set()
    if left <= 0:
        tip = "Time is up: the concert is starting. Make your accusation below."
    elif CASE.solution.get("confession") in found:
        tip = "You have a confession. Close the case: tap Make your accusation below."
    elif _found_leads(game, sid):
        tip = f"Your notebook has evidence to press {name} with. Try the red question."
    elif other := next((o for o in IDS if o != sid and _found_leads(game, o)), None):
        tip = f"Your notebook has something to confront {SHORT[other]} with. Tap {SHORT[other]} above."
    elif not hist:
        tip = f"Start here: ask {name} where they were on Thursday night. Tap a question or type your own."
    elif left <= 5:
        tip = f"Only {plural(left, 'question')} left. When you are ready, make your accusation below."
    elif not any(e.suspect == sid for e in hist):
        tip = f"Ask {name} anything, in Arabic or English, or tap a question."
    elif sum(e.suspect == sid for e in hist) < 3 and chips(game, sid)[0]:
        tip = f"Keep going with {name}: tap another question or type your own. Tap a face above to switch suspects."
    elif unseen := [o for o in IDS if not any(e.suspect == o for e in hist)]:
        tip = f"Talk to everyone. You have not questioned {SHORT[unseen[0]]} yet: tap them above."
    else:
        tip = "Look for the person whose story does not match the clues in your notebook."
    return f'<div class="guide"><b>Next step</b>{tip}</div>'


def chat_html(game: Game | None, sid: str, english: bool, pending: str = "") -> str:
    s = CASE.suspects[sid]
    c = COLOR[sid]

    def sus(ar: str, en: str, extra: str = "") -> str:
        eng = f'<div class="en">{esc(en)}</div>' if english and en else ""
        return (f'<div class="msg sus" style="--c:{c}"><div class="mono sm">{MONO[sid]}</div><div class="bubble">'
                f'<div class="ar" dir="rtl">{esc(ar)}</div>{eng}{extra}</div></div>')

    out = ['<div class="thread">']
    hist = game.history if game else []
    mine = [i for i, ex in enumerate(hist) if ex.suspect == sid]
    older = mine[:-2]  # show the last two exchanges; fold the rest away
    if older:
        out.append(f'<details class="earlier"><summary>Show {len(older)} earlier question{"s" if len(older) != 1 else ""}</summary>')
    elif s.greeting:
        out.append(sus(s.greeting, s.greeting_en))
    gossip_after = {g.after: g for g in (game.overheard if game else [])}
    for i, ex in enumerate(hist):
        if ex.suspect != sid:
            continue
        if older and i == mine[len(older)]:
            out.append("</details>")
        out.append(f'<div class="msg me"><div class="bubble"><div class="q" dir="auto">{esc(ex.question)}</div></div></div>')
        extra = "".join(f'<div class="newclue"><b>New clue</b>{esc(CASE.clues[cid])}</div>' for cid in ex.clues)
        if "gate" in ex.notes:
            extra += (f'<div class="agent">Behind the scenes: the secret gate stopped {esc(SHORT[sid])} from giving '
                      'a secret away without evidence, so this is a second answer.</div>')
        elif "continuity" in ex.notes:
            extra += '<div class="agent">Behind the scenes: the first answer broke the facts of the case and was rewritten.</div>'
        out.append(sus(ex.reply, ex.english, extra))
        if (g := gossip_after.get(i)) is not None:
            lines = "".join(
                f'<div class="gl"><b>{esc(SHORT[spk])}:</b> <span dir="rtl" class="ar">{esc(ar)}</span>'
                + (f'<div class="en">{esc(en)}</div>' if english and en else "") + "</div>"
                for spk, ar, en in g.lines)
            out.append(f'<div class="overheard"><div class="oh-head">Later, in the alley, you overhear '
                       f'{esc(SHORT[g.a])} and {esc(SHORT[g.b])}</div>{lines}</div>')
    if pending:
        out.append(f'<div class="msg me"><div class="bubble"><div class="q" dir="auto">{esc(pending)}</div></div></div>')
        out.append(f'<div class="msg sus" style="--c:{c}"><div class="mono sm">{MONO[sid]}</div>'
                   '<div class="bubble typing"><span></span><span></span><span></span></div></div>')
    out.append("</div>")
    return "".join(out)


def notebook_html(game: Game | None) -> str:
    if not game or not game.notebook:
        return '<div class="muted">Empty for now. When a suspect lets something slip, it is written here.</div>'
    items = []
    for cid, text in reversed(list(game.notebook.items())):
        owner = CASE.owner_of(cid) or FIRST
        items.append(f'<div class="note" style="--c:{COLOR[owner]}"><b>{esc(SHORT[owner])}</b> {esc(text)}</div>')
    return "".join(items)


def chips(game: Game | None, sid: str) -> list[dict | None]:
    """At most three suggestions: evidence-backed confrontations first, then questions in the suspect's dialect."""
    asked = {e.question.strip() for e in (game.history if game else []) if e.suspect == sid}
    leads = [{**ld, "lead": True} for ld in _found_leads(game, sid)[:2]]
    asks = [q for q in CASE.suspects[sid].ask if q["ar"] not in asked]
    items: list[dict | None] = (leads + asks)[:N_CHIPS]
    return items + [None] * (N_CHIPS - len(items))


# ---------- verdict ----------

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
    motive_txt = next((m["en"] for m in CASE.motives if m["id"] == motive), motive).lower()
    names = {g["id"]: g["en"] for g in sol.get("proof", [])}
    proofs = ""
    if solved and r.get("proven"):
        proofs = "<ul class='proofs'>" + "".join(
            f'<li class="{"ok" if ok else "no"}">{"Proved" if ok else "Not proved"}: {esc(names[k].lower())}</li>'
            for k, ok in r["proven"].items()) + "</ul>"
        if r["bad"]:
            proofs += f'<p class="muted">{len(r["bad"])} cited clue(s) did not support your case (-{5 * len(r["bad"])}).</p>'
    gates = sum("gate" in e.notes for e in game.history)
    return f"""
<div class="verdict {'solved' if solved else 'unsolved'}">
  <div class="stamp big">{'القضية مغلقة' if solved else 'القضية مفتوحة'}<small>{'CASE CLOSED' if solved else 'UNSOLVED'}</small></div>
  <div class="v-score"><b>{r['score']}</b>/100</div>
  <div class="v-rank">{esc(en)}<span dir="rtl">{esc(ar)}</span></div>
  <p class="v-line">You accused <b>{esc(FULL[accused])}</b> ({esc(motive_txt)}).
    {'Correct.' if solved else f'The thief was <b>{esc(FULL[sol["culprit"]])}</b>.'}
    Culprit {r['culprit_pts']}/50 · motive {r['motive_pts']}/20 · evidence {r['evidence_pts']}/30 · {plural(r['questions'], 'question')}.</p>
  {proofs}
  <div class="paper typed story"><div class="paper-head">WHAT REALLY HAPPENED</div><p>{esc(sol.get('story_en', sol['method']))}</p>
    <p class="ending">{esc(sol.get('ending_solved_en' if solved else 'ending_unsolved_en', ''))}</p></div>
  <details class="ar-story"><summary>اقرأ القصة بالعربي</summary><div class="paper ar-paper" dir="rtl"><p>{esc(sol.get('story_ar', ''))}</p>
    <p class="ending">{esc(sol.get('ending_solved_ar' if solved else 'ending_unsolved_ar', ''))}</p></div></details>
  <p class="muted">Behind the scenes: {plural(len({e.suspect for e in game.history}), 'separate AI agent')} answered you, one per suspect,
    and the secret gate stopped {gates} early confession{'s' if gates != 1 else ''}.</p>
</div>"""


def plural(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def share_text(r: dict) -> str:
    if r["correct_culprit"]:
        return (f"I solved Sirr al-Balad (سرّ البلد) in {plural(r['questions'], 'question')} and scored {r['score']}/100: {rank(r)[0]}. "
                f"Five suspects, five Arabic dialects, one missing oud. Can you find who took it? {config.PUBLIC_URL}")
    return ("Sirr al-Balad (سرّ البلد) got the better of me. Five suspects, five Arabic dialects, one missing oud. "
            f"Can you find who took it? {config.PUBLIC_URL}")


# ---------- style ----------

CSS = r"""
@import url('https://fonts.googleapis.com/css2?family=Aref+Ruqaa:wght@700&family=IBM+Plex+Sans+Arabic:wght@400;600&family=Inter:wght@400;500;600;700&family=Noto+Naskh+Arabic:wght@400;600&family=Playfair+Display:ital,wght@0,600;1,500&family=Special+Elite&display=swap');
:root { --navy:#0b1730; --navy3:#1f3a68; --stone:#f3ecdd; --stone2:#e6dac0; --paper:#fbf8f1; --ink:#1c2433;
  --muted:#5d6678; --brass:#b08d57; --red:#9e2a2b; --manila:#dcc184; }
.gradio-container { background:var(--stone) !important; max-width:720px !important; margin:0 auto !important;
  font-family:Inter, 'IBM Plex Sans Arabic', sans-serif; padding:8px !important; }
.gradio-container .main.fillable { padding-left:6px !important; padding-right:6px !important; }
footer { display:none !important; }
[dir=rtl], .ar { font-family:'Noto Naskh Arabic', 'IBM Plex Sans Arabic', serif; }
.guide *, #accuse-btn *, .primary-btn * { color:inherit !important; }

/* top */
.hero { position:relative; border-radius:18px; overflow:hidden; background:#07090e; margin-top:4px;
  box-shadow:0 10px 30px rgba(11,23,48,.25); }
.hero img { display:block; width:100%; aspect-ratio:960/545; object-fit:cover; }
.hero .welcome-title { position:absolute; left:0; right:0; top:0; margin:0; padding:5% 12px 0; }
.hero .t-ar.big { color:#f1dfb6 !important; font-size:clamp(44px, 13vw, 84px); text-shadow:0 2px 24px rgba(0,0,0,.7); }
.hero .t-en.big { color:#f3ecdd !important; font-size:clamp(16px, 4.4vw, 26px); text-shadow:0 1px 10px rgba(0,0,0,.8); }
.hero .t-en i { color:#d9b27c !important; }
.banner-gap { height:18px; }
.welcome-title { text-align:center; margin:16px 0 4px; }
.t-ar { font-family:'Aref Ruqaa', serif; color:var(--navy3); }
.t-ar.big { font-size:52px; line-height:1.1; }
.t-en { font-family:'Playfair Display', serif; color:var(--ink); }
.t-en.big { font-size:22px; } .t-en i { color:var(--brass); }
.topbar { display:flex; align-items:baseline; gap:10px; padding:6px 2px 2px; border-bottom:2px solid var(--stone2); }
.topbar .t-ar { font-size:28px; white-space:nowrap; } .topbar .t-en { font-size:15px; color:var(--muted); white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.lead-text { color:var(--ink); font-size:17px; line-height:1.65; text-align:center; padding:4px 6px; }
.lead-text .ar-line { font-size:18px; color:var(--muted); }
.screen-head h2 { font-family:'Playfair Display', serif; margin:10px 0 2px; color:var(--ink); }
.screen-head p { margin:0 0 8px; color:var(--muted); }
.primary-btn { font-size:17px !important; font-weight:700 !important; padding:14px !important; border-radius:12px !important; }
.link-btn { background:none !important; border:none !important; box-shadow:none !important; color:var(--navy3) !important;
  text-decoration:underline; font-weight:500 !important; }

/* case file */
.folder summary { list-style:none; cursor:pointer; }
.folder summary::-webkit-details-marker { display:none; }
.folder .cover { position:relative; background:linear-gradient(160deg, #e5cd93, var(--manila)); border-radius:4px 14px 14px 14px;
  min-height:230px; padding:56px 22px 22px; margin-top:16px; box-shadow:0 10px 24px rgba(11,23,48,.22); }
.folder .tab { position:absolute; top:-15px; left:0; background:#d4b672; border-radius:8px 8px 0 0; padding:5px 14px;
  font-family:'Special Elite', monospace; font-size:13px; color:#3d2f12; }
.folder .stamp { position:absolute; right:20px; top:26px; }
.stamp { display:inline-flex; flex-direction:column; align-items:center; border:3px double var(--red); color:var(--red);
  border-radius:8px; padding:4px 12px; transform:rotate(-8deg); font-family:'Aref Ruqaa', serif; font-size:28px; line-height:1; }
.stamp small { font-family:'Special Elite', monospace; font-size:10px; letter-spacing:2px; margin-top:4px; }
.folder .cover-title { font-family:'Special Elite', monospace; font-size:26px; color:#2b2108; margin-top:30px; }
.folder .cover-title span { display:block; font-family:'Aref Ruqaa', serif; font-size:30px; color:#5a4413; }
.folder .open-hint { position:absolute; bottom:16px; right:18px; background:var(--navy3); color:#fff; border-radius:999px;
  padding:8px 16px; font-size:14px; animation:pulse 2.2s infinite; }
.folder .open-hint * { color:#fff !important; }
@keyframes pulse { 0%,100% { box-shadow:0 0 0 0 rgba(31,58,104,.45);} 50% { box-shadow:0 0 0 9px rgba(31,58,104,0);} }
.folder .cover-open { display:none; background:var(--manila); border-radius:10px 10px 0 0; padding:9px 14px; margin-top:16px;
  font-family:'Special Elite', monospace; color:#3d2f12; }
.folder .cover-open span { float:right; font-family:Inter, sans-serif; font-size:13px; color:var(--navy3); text-decoration:underline; }
.folder[open] .cover { display:none; } .folder[open] .cover-open { display:block; }
.folder .papers { background:var(--manila); padding:12px; border-radius:0 0 14px 14px; display:flex; flex-direction:column; gap:12px;
  animation:openf .4s ease; }
@keyframes openf { from { opacity:0; transform:translateY(-8px); } to { opacity:1; transform:none; } }
.paper { background:var(--paper); border-radius:3px; padding:14px 16px; box-shadow:0 2px 6px rgba(0,0,0,.14); color:var(--ink); }
.paper.typed { font-family:'Special Elite', monospace; font-size:14px; line-height:1.6; }
.paper-head { font-family:Inter, sans-serif; font-weight:700; font-size:11px; letter-spacing:2px; color:var(--red); margin-bottom:6px; }
.ar-paper { font-size:17px; line-height:1.9; } .ar-paper .paper-head { letter-spacing:0; font-size:13px; }
.polaroid { background:#fff; padding:10px 10px 6px; box-shadow:0 4px 10px rgba(0,0,0,.25); transform:rotate(2deg); width:150px; align-self:center; }
.polaroid .oud { width:100%; height:170px; background:radial-gradient(circle at 50% 60%, #2b4a7a, #0b1730); }
.polaroid .cap { font-family:'Special Elite', monospace; font-size:12px; text-align:center; color:#333; }

/* suspects */
.slist { background:var(--paper); border-radius:14px; padding:4px 14px; }
.srow { display:flex; gap:12px; align-items:center; padding:12px 0; border-bottom:1px solid var(--stone2); }
.srow:last-child { border-bottom:none; }
.mono { width:42px; height:42px; flex:0 0 42px; border-radius:50%; background:var(--c, var(--navy3)); color:#fff !important;
  display:flex; align-items:center; justify-content:center; font-family:'Aref Ruqaa', serif; font-size:22px; }
.mono.sm { width:30px; height:30px; flex-basis:30px; font-size:16px; }
.sname { font-weight:700; color:var(--ink); } .sname span { font-weight:400; color:var(--muted); margin-left:6px; display:inline-block; white-space:nowrap; }
.srole { color:var(--ink); font-size:14px; } .sdia { color:var(--muted); font-size:13px; } .sdia b { color:var(--c); font-size:16px; }

/* questioning */
.progress .ptext { display:flex; justify-content:space-between; gap:8px; color:var(--muted); font-size:14px; }
.progress b { color:var(--navy3); }
.bar { height:5px; background:var(--stone2); border-radius:9px; margin-top:5px; overflow:hidden; }
.bar i { display:block; height:100%; background:linear-gradient(90deg, var(--brass), var(--red)); }
#faces { gap:6px !important; flex-wrap:nowrap !important; justify-content:space-between; }
.face { flex:1 1 0 !important; min-width:0 !important; display:flex !important; flex-direction:column !important; align-items:center !important;
  gap:4px; background:none !important; border:none !important; box-shadow:none !important; padding:4px 0 !important;
  font-size:13px !important; font-weight:600 !important; color:var(--muted) !important; }
.face::before { content:""; width:46px; height:46px; border-radius:50%; display:flex; align-items:center; justify-content:center;
  color:#fff; font-family:'Aref Ruqaa', serif; font-size:24px; background:var(--c, var(--navy3)); opacity:.55; }
.face.primary { color:var(--ink) !important; }
.face.primary::before { opacity:1; box-shadow:0 0 0 3px var(--stone), 0 0 0 5px var(--navy3); }
""" + "".join(f'#face-{sid}::before {{ content:"{MONO[sid]}"; background:{COLOR[sid]}; }}\n' for sid in IDS) + r"""
.who { padding:2px 2px 0; } .wname { font-family:'Playfair Display', serif; font-size:19px; color:var(--ink); }
.wname span { font-family:'Noto Naskh Arabic', serif; font-size:16px; color:var(--muted); margin-left:6px; display:inline-block; }
.wmeta { font-size:13px; color:var(--muted); } .wmeta b { color:var(--c); font-size:15px; }
.guide { background:var(--navy3); color:#fff; border-radius:12px; padding:10px 14px; font-size:15px; line-height:1.45; }
.guide b { display:block; font-size:11px; letter-spacing:1.5px; text-transform:uppercase; color:#e6c98f !important; margin-bottom:2px; }
#chat { background:var(--paper); border-radius:14px; }
.thread { padding:12px; display:flex; flex-direction:column; gap:10px; }
.earlier summary { cursor:pointer; color:var(--navy3); font-size:14px; text-align:center; padding:4px; }
.earlier[open] { display:flex; flex-direction:column; gap:10px; }
.msg { display:flex; gap:8px; align-items:flex-end; } .msg.me { justify-content:flex-end; }
.bubble { max-width:86%; border-radius:16px; padding:9px 13px; }
.msg.sus .bubble { background:#fff; border:1px solid var(--stone2); border-bottom-left-radius:4px; }
.msg.me .bubble { background:var(--navy3); border-bottom-right-radius:4px; }
.msg.me .q { color:#fff !important; font-size:16px; unicode-bidi:plaintext; }
.bubble .ar { font-size:18px; line-height:1.75; color:var(--ink); }
.bubble .en { font-size:14px; color:var(--muted); font-style:italic; margin-top:4px; }
.newclue { margin-top:8px; background:#fbf3df; border-radius:8px; padding:6px 10px; font-size:13px; color:#4a3a14; }
.newclue b { color:var(--brass); text-transform:uppercase; font-size:11px; letter-spacing:.5px; margin-right:6px; }
.agent { margin-top:6px; font-size:12px; color:#41506b; }
.overheard { border:1px dashed var(--brass); border-radius:12px; padding:10px 12px; background:#fffaf0; }
.oh-head { font-size:12px; font-weight:700; color:var(--brass); text-transform:uppercase; letter-spacing:.5px; margin-bottom:4px; }
.gl { margin:4px 0; color:var(--ink); } .gl .ar { font-size:16px; } .gl .en { font-size:13px; }
.typing span { display:inline-block; width:7px; height:7px; border-radius:50%; background:var(--c); margin-right:4px; animation:blink 1.2s infinite; }
.typing span:nth-child(2) { animation-delay:.2s; } .typing span:nth-child(3) { animation-delay:.4s; }
@keyframes blink { 0%,100% { opacity:.25; } 50% { opacity:1; } }
.chip { white-space:pre-line !important; text-align:start !important; unicode-bidi:plaintext; display:block !important; width:100%;
  line-height:1.45 !important; background:#fff !important; border:1px solid var(--stone2) !important; color:var(--ink) !important;
  border-radius:12px !important; font-weight:500 !important; font-size:15px !important; box-shadow:none !important; padding:8px 12px !important; }
.chip.lead { border:2px solid var(--red) !important; background:#fdf6f4 !important; }
#question textarea { font-size:17px !important; unicode-bidi:plaintext; }
#accuse-btn { background:var(--red) !important; border-color:var(--red) !important; color:#fff !important; font-weight:700 !important; }
.muted { color:var(--muted); font-size:14px; }
.note { border-left:4px solid var(--c); background:#fff; border-radius:6px; padding:7px 10px; margin-bottom:6px; font-size:14px; color:var(--ink); }
.note b { color:var(--c); margin-right:4px; }

/* accusation and verdict */
.verdict { background:var(--paper); border-radius:14px; padding:18px; text-align:center; }
.stamp.big { font-size:40px; padding:6px 16px; margin:4px 0 10px; }
.verdict.solved .stamp { color:#1f6b4a; border-color:#1f6b4a; }
.v-score { color:var(--muted); font-size:18px; } .v-score b { font-family:'Playfair Display', serif; font-size:56px; color:var(--navy3); }
.v-rank { font-family:'Playfair Display', serif; font-size:22px; color:var(--ink); display:flex; flex-direction:column; }
.v-rank span { font-family:'Aref Ruqaa', serif; color:var(--brass); font-size:26px; }
.v-line { color:var(--ink); text-align:left; }
.proofs { text-align:left; padding-left:20px; } .proofs .ok { color:#1f6b4a; } .proofs .no { color:var(--red); }
.story { text-align:left; } .story .ending { font-weight:700; color:var(--navy3); }
.ar-story summary { cursor:pointer; color:var(--navy3); margin:10px 0; font-family:'IBM Plex Sans Arabic', sans-serif; }
.foot { text-align:center; color:var(--muted); font-size:12px; margin-top:14px; line-height:1.6; }
.foot a { color:var(--navy3); }
"""

FORCE_LIGHT = """() => {
  const url = new URL(window.location);
  if (url.searchParams.get('__theme') !== 'light') {
    url.searchParams.set('__theme', 'light');
    window.location.replace(url);
  }
}"""

NAVY = gr.themes.Color(c50="#eef2f8", c100="#d5deec", c200="#aebfdb", c300="#7f97c2", c400="#5370a6", c500="#33528a",
                       c600="#1f3a68", c700="#172d52", c800="#10213d", c900="#0b1730", c950="#070f20")
THEME = gr.themes.Base(
    primary_hue=NAVY, secondary_hue=NAVY, neutral_hue="stone",
    font=[gr.themes.GoogleFont("Inter"), "IBM Plex Sans Arabic", "Segoe UI", "sans-serif"],
).set(button_primary_background_fill="#1f3a68", button_primary_background_fill_hover="#172d52",
      button_primary_text_color="#ffffff", body_background_fill="#f3ecdd", block_background_fill="#fbf8f1",
      block_border_color="#e6dac0")

FOOT = ('<div class="foot">All characters, shops and events are fictional. Each suspect is a separate AI agent '
        '(Google\'s free Gemini models); your questions are sent to the Gemini API.<br>'
        '<a href="https://github.com/randnasser1/sirr-al-balad" target="_blank">How it works, code and evaluation</a></div>')


def chip_text(item: dict | None) -> str:
    if not item:
        return ""
    prefix = "Confront: " if item.get("lead") else ""
    return f"{item['ar']}\n{prefix}{item['en']}"


# ---------- layout ----------

with gr.Blocks(title="Sirr al-Balad · سرّ البلد: an Arabic detective game") as demo:
    game_state = gr.State(None)
    selected = gr.State(FIRST)
    chip_state = gr.State([])

    with gr.Column(visible=True) as s_welcome:
        gr.HTML(banner_html(), js_on_load=None)
        gr.HTML(WELCOME.format(limit=LIMIT), js_on_load=None)
        to_case = gr.Button("Open the case file  ·  افتح الملف", variant="primary", elem_classes="primary-btn")
        gr.HTML(FOOT, js_on_load=None)

    with gr.Column(visible=False) as s_case:
        gr.HTML(banner_html(compact=True), js_on_load=None)
        gr.HTML('<div class="screen-head"><h2>The case file</h2><p>Read it first: the details matter.</p></div>'
                + case_folder(), js_on_load=None)
        to_suspects = gr.Button("Meet the suspects  ·  المشتبه فيهم", variant="primary", elem_classes="primary-btn")

    with gr.Column(visible=False) as s_suspects:
        gr.HTML(banner_html(compact=True), js_on_load=None)
        gr.HTML(suspects_list(), js_on_load=None)
        to_play = gr.Button("Start questioning  ·  يلّا نبلّش", variant="primary", elem_classes="primary-btn")

    with gr.Column(visible=False) as s_play:
        gr.HTML(banner_html(compact=True), js_on_load=None)
        progress = gr.HTML(progress_html(None), js_on_load=None)
        with gr.Row(elem_id="faces"):
            faces = [gr.Button(SHORT[sid], elem_id=f"face-{sid}", elem_classes="face", min_width=0,
                               variant="primary" if sid == FIRST else "secondary") for sid in IDS]
        who = gr.HTML(who_html(FIRST), js_on_load=None)
        guide = gr.HTML(guide_html(None, FIRST), js_on_load=None)
        chat = gr.HTML(chat_html(None, FIRST, True), elem_id="chat", js_on_load=None)
        chip_btns = [gr.Button("", elem_classes="chip", size="sm", visible=False) for _ in range(N_CHIPS)]
        with gr.Row(equal_height=True):
            question = gr.Textbox(show_label=False, lines=1, max_lines=3, scale=5, min_width=160, elem_id="question",
                                  max_length=config.MAX_QUESTION_CHARS, placeholder=f"Ask {SHORT[FIRST]}...")
            ask_btn = gr.Button("Ask", variant="primary", scale=1, min_width=70)
        with gr.Accordion("Notebook · 0 clues", open=False) as nb_acc:
            notebook = gr.HTML(notebook_html(None), js_on_load=None)
        with gr.Accordion("Case file", open=False):
            gr.HTML(case_folder(), js_on_load=None)
        english = gr.Checkbox(label="Show English translations", value=True)
        accuse_btn = gr.Button("Make your accusation  ·  وجّه الاتهام", elem_id="accuse-btn", elem_classes="primary-btn")
        gr.HTML(FOOT, js_on_load=None)

    with gr.Column(visible=False) as s_accuse:
        gr.HTML(banner_html(compact=True), js_on_load=None)
        with gr.Column(visible=True) as step1:
            gr.HTML('<div class="screen-head"><h2>1 of 3 · Who took Al-Qamar?</h2><p dir="rtl">مين أخذ القمر؟</p></div>',
                    js_on_load=None)
            accused = gr.Radio([(FULL[sid], sid) for sid in IDS], show_label=False)
            with gr.Row():
                back0 = gr.Button("Back to questioning", elem_classes="link-btn")
                next1 = gr.Button("Next", variant="primary")
        with gr.Column(visible=False) as step2:
            gr.HTML('<div class="screen-head"><h2>2 of 3 · Why did they do it?</h2><p dir="rtl">ليش؟</p></div>', js_on_load=None)
            motive = gr.Radio([(m["en"], m["id"]) for m in CASE.motives], show_label=False)
            with gr.Row():
                back1 = gr.Button("Back", elem_classes="link-btn")
                next2 = gr.Button("Next", variant="primary")
        with gr.Column(visible=False) as step3:
            gr.HTML('<div class="screen-head"><h2>3 of 3 · Which clues prove it?</h2>'
                    '<p>Pick the clues from your notebook that prove your case. Clues that do not support it cost points.</p></div>',
                    js_on_load=None)
            evidence = gr.CheckboxGroup([], show_label=False)
            with gr.Row():
                back2 = gr.Button("Back", elem_classes="link-btn")
                close_btn = gr.Button("Close the case  ·  سكّر القضية", variant="primary")

    with gr.Column(visible=False) as s_verdict:
        gr.HTML(banner_html(compact=True), js_on_load=None)
        verdict = gr.HTML(js_on_load=None)
        share = gr.Textbox(label="Share your result (no spoilers)", buttons=["copy"], interactive=False, lines=3)
        again_btn = gr.Button("Play again  ·  من جديد", variant="primary", elem_classes="primary-btn")
        gr.HTML(FOOT, js_on_load=None)

    SCREENS = [s_welcome, s_case, s_suspects, s_play, s_accuse, s_verdict]
    STEPS = [step1, step2, step3]

    def show(screen) -> dict:
        return {s: gr.update(visible=s is screen) for s in SCREENS}

    def step(n: int) -> dict:
        return {s: gr.update(visible=i == n) for i, s in enumerate(STEPS)}

    def view(game: Game | None, sid: str, english_on: bool, *, pending: str = "", q: str | None = None) -> dict:
        items = chips(game, sid)
        n = len(game.notebook) if game else 0
        out = {chat: chat_html(game, sid, english_on, pending), progress: progress_html(game), who: who_html(sid),
               guide: guide_html(game, sid), notebook: notebook_html(game), chip_state: items,
               nb_acc: gr.update(label=f"Notebook · {n} clue{'s' if n != 1 else ''}"),
               question: gr.update(placeholder=f"Ask {SHORT[sid]}...", **({} if q is None else {"value": q}))}
        for b, other in zip(faces, IDS):
            out[b] = gr.update(variant="primary" if other == sid else "secondary")
        for b, item in zip(chip_btns, items):
            out[b] = gr.update(value=chip_text(item), visible=item is not None,
                               elem_classes=["chip", "lead"] if item and item.get("lead") else ["chip"])
        return out

    def new_game(english_on):
        game = Game(hardened=True, model=MODELS)
        return {game_state: game, selected: FIRST, **view(game, FIRST, english_on, q=""),
                accused: None, motive: None, evidence: gr.update(choices=[], value=[])}

    def start_play(game, english_on):
        out = new_game(english_on) if game is None else {}
        return {**out, **show(s_play)}

    def pick(sid):
        def handler(game, english_on):
            return {selected: sid, **view(game, sid, english_on)}
        return handler

    def ask(game, sid, q, english_on):
        q = (q or "").strip()[: config.MAX_QUESTION_CHARS]
        game = game or Game(hardened=True, model=MODELS)
        if not q:
            gr.Warning("Type a question, or tap one of the suggestions.")
            yield {game_state: game}
            return
        if len(game.history) >= LIMIT:
            yield {game_state: game, **open_accuse(game)}
            return
        yield {game_state: game, ask_btn: gr.update(interactive=False), **view(game, sid, english_on, pending=q, q="")}
        try:
            game.ask(sid, q)
        except QuotaExhausted:
            gr.Warning("The suspects need a short break: the free AI models are busy. Please try again in a minute.")
            yield {game_state: game, ask_btn: gr.update(interactive=True), **view(game, sid, english_on, q=q)}
            return
        except Exception as exc:  # noqa: BLE001
            logging.exception("ask failed")
            gr.Warning(f"Could not reach the AI model. Please try again. ({type(exc).__name__})")
            yield {game_state: game, ask_btn: gr.update(interactive=True), **view(game, sid, english_on, q=q)}
            return
        yield {game_state: game, ask_btn: gr.update(interactive=True), **view(game, sid, english_on)}

    def open_accuse(game):
        found = list(game.notebook.items()) if game else []
        return {**show(s_accuse), **step(0),
                evidence: gr.update(choices=[(text, cid) for cid, text in found], value=[])}

    def go_step(n: int, need: bool = False, msg: str = ""):
        def handler(value=None):
            if need and not value:
                gr.Warning(msg)
                return {}
            return step(n)
        return handler

    def close_case(game, who_id, why, clues):
        if not game or not game.history:
            gr.Warning("Question at least one suspect before you accuse anyone.")
            return {}
        r = game.score_accusation(who_id, why, clues or [])
        return {**show(s_verdict), verdict: verdict_html(game, who_id, why, r), share: share_text(r)}

    def again(english_on):
        return {**new_game(english_on), **show(s_play)}

    ALL = [game_state, selected, chip_state, ask_btn, accused, motive, evidence, verdict, share, *SCREENS, *STEPS,
           chat, progress, who, guide, notebook, nb_acc, question, *faces, *chip_btns]

    to_case.click(lambda: show(s_case), None, ALL)
    to_suspects.click(lambda: show(s_suspects), None, ALL)
    to_play.click(start_play, [game_state, english], ALL)
    for sid, b in zip(IDS, faces):
        b.click(pick(sid), [game_state, english], ALL)
    for i, b in enumerate(chip_btns):
        b.click(lambda items, i=i: items[i]["ar"] if i < len(items) and items[i] else gr.update(), chip_state, question)
    ask_io = dict(inputs=[game_state, selected, question, english], outputs=ALL)
    ask_btn.click(ask, **ask_io)
    question.submit(ask, **ask_io)
    english.change(lambda g, s, e: {chat: chat_html(g, s, e)}, [game_state, selected, english], ALL)
    accuse_btn.click(open_accuse, game_state, ALL)
    back0.click(lambda: show(s_play), None, ALL)
    next1.click(go_step(1, True, "Choose who took the oud."), accused, ALL)
    back1.click(go_step(0), None, ALL)
    next2.click(go_step(2, True, "Choose a motive."), motive, ALL)
    back2.click(go_step(1), None, ALL)
    close_btn.click(close_case, [game_state, accused, motive, evidence], ALL)
    again_btn.click(again, english, ALL)


if __name__ == "__main__":
    port = int(os.getenv("PORT") or os.getenv("GRADIO_SERVER_PORT") or 7860)
    host = os.getenv("GRADIO_SERVER_NAME") or ("0.0.0.0" if os.getenv("PORT") else "127.0.0.1")
    print(f"Starting Sirr al-Balad on {host}:{port}", flush=True)
    demo.queue(default_concurrency_limit=8).launch(server_name=host, server_port=port, css=CSS, theme=THEME, js=FORCE_LIGHT)
