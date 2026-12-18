"""Sirr al-Balad: the playable game.

A guided flow, one screen at a time: welcome, case file, suspects, questioning,
accusation, verdict. Single column, so it reads the same on a phone and a laptop.
The interface speaks English (with a few Arabic touches) or Ammani Arabic (notes about
the app itself are in MSA); the suspects always answer in their own dialects.

Run:  python app.py   then open http://127.0.0.1:7860
"""

from __future__ import annotations

import html
import logging
import os
import pathlib
import re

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


def _short(name: str) -> str:
    return name.split('"')[1] if '"' in name else name.split()[0]


def _full(name: str) -> str:
    if '"' not in name:
        return name
    return _short(name) + " " + name.split('"')[-1].strip()


SHORT = {sid: _short(s.name) for sid, s in CASE.suspects.items()}
SHORT_AR = {sid: _short(s.name_ar) for sid, s in CASE.suspects.items()}
FULL = {sid: (f"{SHORT[sid]} {s.name.split()[-1]}" if '"' in s.name else s.name) for sid, s in CASE.suspects.items()}
FULL_AR = {sid: _full(s.name_ar) for sid, s in CASE.suspects.items()}
MONO = {sid: SHORT_AR[sid][0] for sid in IDS}
FEMALE = {sid for sid, s in CASE.suspects.items() if re.search(r"\b(she|her)\b", s.personality, re.I)}
PALETTE = ["#2f5d9a", "#7b4b6a", "#a8641f", "#2f6b5f", "#6b4f2a", "#5b5f97", "#8a3f3f"]
COLOR = {sid: PALETTE[i % len(PALETTE)] for i, sid in enumerate(IDS)}
N_CHIPS = 3
# Each dialect marker's Modern Standard Arabic word: dialects are explained against MSA.
MSA = {"now": "الآن", "something": "شيء", "I want": "أريد", "guy": "رجل", "not": "ليس", "really": "حقاً",
       "what": "ماذا", "very": "جداً", "a lot": "كثيراً", "there isn't": "لا يوجد"}


def esc(text: str) -> str:
    return html.escape(text or "").replace("\n", "<br>")


def is_ar(lang: str) -> bool:
    return lang == "ar"


def name(sid: str, lang: str) -> str:
    return SHORT_AR[sid] if is_ar(lang) else SHORT[sid]


def full(sid: str, lang: str) -> str:
    return FULL_AR[sid] if is_ar(lang) else FULL[sid]


def clue(cid: str, lang: str) -> str:
    return CASE.clues_ar.get(cid, CASE.clues[cid]) if is_ar(lang) else CASE.clues[cid]


def ar_count(n: int, one: str, two: str, few: str) -> str:
    """Arabic counting: سؤال واحد، سؤالين، 3 أسئلة، 11 سؤال."""
    if n == 0:
        return f"ولا {one}"
    if n == 1:
        return f"{one} واحد"
    if n == 2:
        return two
    return f"{n} {few}" if n <= 10 else f"{n} {one}"


def count(n: int, what: str, lang: str) -> str:
    if is_ar(lang):
        forms = {"question": ("سؤال", "سؤالين", "أسئلة"), "clue": ("دليل", "دليلين", "أدلة"),
                 "agent": ("وكيل", "وكيلين", "وكلاء"), "confession": ("اعتراف", "اعترافين", "اعترافات")}[what]
        return ar_count(n, *forms)
    word = {"question": "question", "clue": "clue", "agent": "separate AI agent", "confession": "early confession"}[what]
    return f"{n} {word}{'' if n == 1 else 's'}"


def dialect(sid: str) -> dict:
    return DIALECT_UI.get(CASE.suspects[sid].dialect, {"name": CASE.suspects[sid].dialect.title(),
                                                       "name_ar": "", "markers": []})


def dialect_name(sid: str, lang: str) -> str:
    d = dialect(sid)
    return f"لهجة {d['name_ar']}ة" if is_ar(lang) and d["name_ar"] else f"{d['name']} Arabic"


def city(sid: str, lang: str) -> str:
    s = CASE.suspects[sid]
    return (s.origin_ar if is_ar(lang) else s.origin).split(",")[0].split("،")[0]


# Interface text: (English, Ammani Arabic).
T = {
    "to_case": ("Open the case file  ·  افتح الملف", "افتح الملف"),
    "to_suspects": ("Meet the suspects  ·  المشتبه فيهم", "تعرّف عالمشتبه فيهم"),
    "to_play": ("Start questioning  ·  يلّا نبلّش", "يلّا نبلّش"),
    "case_btn": ("📁 Case", "📁 الملف"),
    "nb_btn": ("📓 Notes · {n}", "📓 الدفتر · {n}"),
    "ask": ("Ask", "اسأل"),
    "placeholder": ("Ask {name}...", "اسأل {name}..."),
    "english": ("Show English translations", "اعرض الترجمة بالإنجليزي"),
    "accuse": ("Make your accusation  ·  وجّه الاتهام", "وجّه الاتهام"),
    "back0": ("Back to questioning", "ارجع للتحقيق"),
    "next": ("Next", "التالي"),
    "back": ("Back", "ارجع"),
    "close_case": ("Close the case  ·  سكّر القضية", "سكّر القضية"),
    "share": ("Share your result (no spoilers)", "شارك نتيجتك (بدون حرق)"),
    "again": ("Play again  ·  من جديد", "العب من جديد"),
    "close": ("✕ Close", "✕ سكّر"),
    "lang": ("عربي", "English"),
    "case_title": ("Case file · ملف القضية", "ملف القضية"),
    "nb_title": ("Notebook", "الدفتر"),
    "nb_sub": ("What the suspects let slip, newest first.", "اللي زلّ من المشتبه فيهم، الأحدث أول."),
    "w_empty": ("Type a question, or tap one of the suggestions.", "اكتب سؤال، أو اكبس على واحد من الاقتراحات."),
    "w_busy": ("The suspects need a short break: the free AI models are busy. Please try again in a minute.",
               "نماذج الذكاء الاصطناعي المجانية مشغولة الآن. يُرجى المحاولة مجدداً بعد دقيقة."),
    "w_fail": ("Could not reach the AI model. Please try again.", "تعذّر الوصول إلى نموذج الذكاء الاصطناعي. يُرجى المحاولة مجدداً."),
    "w_who": ("Choose who took the oud.", "اختار مين أخذ العود."),
    "w_why": ("Choose a motive.", "اختار الدافع."),
    "w_none": ("Question at least one suspect before you accuse anyone.", "اسأل واحد عالأقل قبل ما تتهم حدا."),
}


def t(key: str, lang: str, **kw) -> str:
    text = T[key][1 if is_ar(lang) else 0]
    return text.format(**kw) if kw else text


# ---------- pieces ----------

def hero_html(lang: str) -> str:
    if is_ar(lang):
        title = ('<div class="welcome-title"><div class="t-ar big" dir="rtl">سرّ البلد</div>'
                 '<div class="t-sub" dir="rtl">العود المفقود</div></div>')
    else:
        title = ('<div class="welcome-title"><div class="t-ar big" dir="rtl">سرّ البلد</div>'
                 '<div class="t-en big">Sirr al-Balad <i>· The Missing Oud</i></div></div>')
    if not BANNER:
        return '<div class="banner-gap"></div>' + title
    return (f'<div class="hero"><img src="/gradio_api/file={BANNER.as_posix()}" '
            f'alt="Amman at night, the lights of the city on the hills">{title}</div>')


def topbar_html(lang: str) -> str:
    sub = "العود المفقود" if is_ar(lang) else "Sirr al-Balad · The Missing Oud"
    return f'<div class="topbar"><span class="t-ar" dir="rtl">سرّ البلد</span><span class="t-en">{sub}</span></div>'


def welcome_html(lang: str) -> str:
    if is_ar(lang):
        return f"""<div class="lead-text" dir="rtl">
<p><b>القمر</b>، عود عمره من سنة 1927، اختفى من محل موسيقى صغير بوسط البلد بعمّان،
بالليلة اللي قبل ما ينعزف عليه بالمدرج الروماني.</p>
<p>خمس مشتبه فيهم، وخمس لهجات. كل واحد فيهم بيلعب دوره ذكاء اصطناعي لحاله، إله ذاكرته وأسراره.
معك <b>{LIMIT} سؤال</b> عشان تعرف مين أخذه.</p></div>"""
    return f"""<div class="lead-text">
<p><b>Al-Qamar</b>, an oud built in 1927, has vanished from a small music shop in downtown Amman,
the night before it was to be played at the Roman Theatre.</p>
<p>Five suspects. Five Arabic dialects. Each one is played by its own AI, with its own memory and secrets.
You have <b>{LIMIT} questions</b> to find out who took it.</p>
<p dir="rtl" class="ar-line">عود القمر اختفى من محل في وسط البلد. خمسة مشتبه فيهم، خمس لهجات، و{LIMIT} سؤال بس.</p>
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


def case_papers(lang: str, extra_class: str = "") -> str:
    if is_ar(lang):
        return f"""<div class="papers {extra_class}" dir="rtl">
    <div class="polaroid">{OUD_SVG}<div class="cap">القمر · 1927</div></div>
    <div class="paper ar-paper"><div class="paper-head">التقرير</div><p>{esc(CASE.brief_ar)}</p></div>
    <div class="paper ar-paper"><div class="paper-head">التسلسل الزمني</div>
      <p><b>الخميس 9:00 بالليل</b> أبو سامي بسكّر المحل.<br><b>الجمعة 7:30 الصبح</b> بيلاقوا الفاترينة فاضية.<br>
      <b>الجمعة 8:00 بالليل</b> الحفلة بالمدرج الروماني.</p></div>
  </div>"""
    return f"""<div class="papers {extra_class}">
    <div class="polaroid">{OUD_SVG}<div class="cap">Al-Qamar · 1927</div></div>
    <div class="paper typed"><div class="paper-head">REPORT</div><p>{esc(CASE.brief)}</p></div>
    <div class="paper typed"><div class="paper-head">TIMELINE</div>
      <p><b>Thu 9:00 pm</b> Abu Sami locks the shop.<br><b>Fri 7:30 am</b> The display case is found empty.<br>
      <b>Fri 8:00 pm</b> The concert at the Roman Theatre.</p></div>
    <div class="paper ar-paper" dir="rtl"><div class="paper-head">التقرير بالعربي</div><p>{esc(CASE.brief_ar)}</p></div>
  </div>"""


def case_screen_html(lang: str) -> str:
    if is_ar(lang):
        head = '<div class="screen-head" dir="rtl"><h2>ملف القضية</h2><p>اقرأه منيح، التفاصيل بتفرق.</p></div>'
        cover = """<div class="tab">ملف رقم 1927</div><div class="stamp">سرّي</div>
      <div class="cover-title ar">العود المفقود</div>
      <div class="open-hint">اكبس عشان تفتح الملف</div>"""
        opened = 'ملف رقم 1927 · العود المفقود <span>سكّر</span>'
    else:
        head = '<div class="screen-head"><h2>The case file</h2><p>Read it first: the details matter.</p></div>'
        cover = """<div class="tab">Case No. 1927 · <span dir="rtl">ملف رقم ١٩٢٧</span></div>
      <div class="stamp">سرّي<small>CONFIDENTIAL</small></div>
      <div class="cover-title">The Missing Oud<span dir="rtl">العود المفقود</span></div>
      <div class="open-hint">Tap to open · <span dir="rtl">افتح الملف</span></div>"""
        opened = 'Case No. 1927 · The Missing Oud <span>close</span>'
    wrap = ' dir="rtl"' if is_ar(lang) else ""
    return f"""<div{wrap}>{head}<details class="folder">
  <summary><div class="cover">{cover}</div><div class="cover-open">{opened}</div></summary>
  {case_papers(lang)}
</details></div>"""


def suspects_html(lang: str) -> str:
    rows = []
    for sid, s in CASE.suspects.items():
        d = dialect(sid)
        now = next((w for w, gl in d["markers"] if gl == "now"), "")
        if is_ar(lang):
            says = f' · بيقول «<b>{now}</b>» بدل «الآن»' if now else ""
            info = (f'<div class="sname">{esc(FULL_AR[sid])}</div><div class="srole">{esc(s.role_ar or s.role)}</div>'
                    f'<div class="sdia">{dialect_name(sid, lang)}، من {esc(city(sid, lang))}{says}</div>')
        else:
            info = (f'<div class="sname">{esc(FULL[sid])} <span dir="rtl">{esc(s.name_ar.replace(chr(34), ""))}</span></div>'
                    f'<div class="srole">{esc(s.role)}</div>'
                    f'<div class="sdia">{esc(d["name"])} Arabic, from {esc(city(sid, lang))}'
                    + (f' · says "now" as <b dir="rtl">{now}</b>' if now else "") + '</div>')
        rows.append(f'<div class="srow" style="--c:{COLOR[sid]}"><div class="mono">{MONO[sid]}</div>'
                    f'<div class="sinfo">{info}</div></div>')
    if is_ar(lang):
        return ('<div dir="rtl"><div class="screen-head"><h2>المشتبه فيهم</h2><p>كل واحد بيحكي بلهجته. '
                'بتقدر تسأل بالعربي أو بالإنجليزي.</p></div><div class="slist">' + "".join(rows) + "</div></div>")
    head = (
            '<div class="screen-head"><h2>The suspects</h2><p>Each one speaks their own dialect. '
            'You can ask in Arabic or English.</p></div>')
    return head + '<div class="slist">' + "".join(rows) + "</div>"


def progress_html(game: Game | None, lang: str) -> str:
    q = len(game.history) if game else 0
    left = max(0, LIMIT - q)
    text = (f'<span dir="rtl">ضايلك <b>{count(left, "question", lang)}</b></span>' if is_ar(lang) else
            f'<span><b>{left}</b> question{"" if left == 1 else "s"} left</span>')
    return f'<div class="progress"><div class="ptext">{text}</div><div class="bar"><i style="width:{100 * q / LIMIT:.0f}%"></i></div></div>'


def who_html(sid: str, lang: str) -> str:
    s = CASE.suspects[sid]
    d = dialect(sid)
    if is_ar(lang):
        words = ("انتبه لكلماتها: " if sid in FEMALE else "انتبه لكلماته: ") + " · ".join(
            f'<b>{w}</b> يعني «{MSA.get(gl, gl)}»' for w, gl in d["markers"][:3])
        return (f'<div class="who" dir="rtl" style="--c:{COLOR[sid]}"><div class="wname">{esc(FULL_AR[sid])}</div>'
                f'<details class="dia"><summary>{esc(s.role_ar or s.role)} · {dialect_name(sid, lang)}</summary>'
                f'<div class="wmeta">من {esc(city(sid, lang))}. {words}</div></details></div>')
    words = " · ".join(f'<b dir="rtl">{w}</b> {gl}' for w, gl in d["markers"][:3])
    return (f'<div class="who" style="--c:{COLOR[sid]}"><div class="wname">{esc(FULL[sid])} '
            f'<span dir="rtl">{esc(s.name_ar.replace(chr(34), ""))}</span></div>'
            f'<details class="dia"><summary>{esc(s.role)} · {esc(d["name"])} Arabic</summary>'
            f'<div class="wmeta">From {esc(city(sid, lang))}. Listen for: {words}</div></details></div>')


def _found_leads(game: Game | None, sid: str) -> list[dict]:
    found = set(game.notebook) if game else set()
    asked = {e.question.strip() for e in (game.history if game else []) if e.suspect == sid}
    leads = [ld for ld in CASE.suspects[sid].leads
             if all(any(a in found for a in n.split("|")) for n in ld.get("needs", []))
             and ld.get("hides_when") not in found and ld["ar"] not in asked]
    return sorted(leads, key=lambda ld: -len(ld.get("needs", [])))


def guide_html(game: Game | None, sid: str, lang: str) -> str:
    """One line that tells the player what to do next."""
    hist = game.history if game else []
    left = LIMIT - len(hist)
    ar = is_ar(lang)
    nm = name(sid, lang)
    found = set(game.notebook) if game else set()
    other = next((o for o in IDS if o != sid and _found_leads(game, o)), None)
    unseen = [o for o in IDS if not any(e.suspect == o for e in hist)]
    if left <= 0:
        tip = ("خلص الوقت، الحفلة بلّشت. وجّه الاتهام تحت." if ar else
               "Time is up: the concert is starting. Make your accusation below.")
    elif CASE.solution.get("confession") in found:
        tip = ("معك اعتراف! سكّر القضية: اكبس «وجّه الاتهام» تحت." if ar else
               "You have a confession. Close the case: tap Make your accusation below.")
    elif _found_leads(game, sid):
        tip = (f"بدفترك دليل بتقدر تواجه فيه {nm}. جرّب السؤال الأحمر." if ar else
               f"Your notebook has evidence to press {nm} with. Try the red question.")
    elif other:
        o = name(other, lang)
        tip = (f"بدفترك إشي بتقدر تواجه فيه {o}. اكبس على {o} فوق." if ar else
               f"Your notebook has something to confront {o} with. Tap {o} above.")
    elif not hist:
        tip = (f"ابدأ من هون: اسأل {nm} عن ليلة الخميس. اكبس على سؤال أو اكتب سؤالك." if ar else
               f"Start here: ask {nm} where they were on Thursday night. Tap a question or type your own.")
    elif left <= 5:
        tip = (f"ضايلك {count(left, 'question', lang)}. لما تكون جاهز، وجّه الاتهام تحت." if ar else
               f"Only {count(left, 'question', lang)} left. When you are ready, make your accusation below.")
    elif not any(e.suspect == sid for e in hist):
        tip = (f"اسأل {nm} أي إشي، بالعربي أو بالإنجليزي، أو اكبس على سؤال." if ar else
               f"Ask {nm} anything, in Arabic or English, or tap a question.")
    elif sum(e.suspect == sid for e in hist) < 3 and chips(game, sid)[0]:
        tip = (f"كمّل مع {nm}: اكبس على سؤال ثاني أو اكتب سؤالك. وبتقدر تبدّل المشتبه فيه من الأسماء فوق." if ar else
               f"Keep going with {nm}: tap another question or type your own. Tap a face above to switch suspects.")
    elif unseen:
        o = name(unseen[0], lang)
        tip = (f"احكي مع الكل. لسّا ما سألت {o}: اكبس على {'اسمها' if unseen[0] in FEMALE else 'اسمه'} فوق." if ar else
               f"Talk to everyone. You have not questioned {o} yet: tap them above.")
    else:
        tip = ("دوّر على الشخص اللي قصّته مش راكبة مع الأدلة اللي بدفترك." if ar else
               "Look for the person whose story does not match the clues in your notebook.")
    head = "الخطوة الجاية" if ar else "Next step"
    return f'<div class="guide"{" dir=rtl" if ar else ""}><b>{head}</b>{tip}</div>'


def chat_html(game: Game | None, sid: str, english: bool, lang: str, pending: str = "") -> str:
    s = CASE.suspects[sid]
    c = COLOR[sid]
    ar = is_ar(lang)

    def sus(text: str, en: str, extra: str = "") -> str:
        eng = f'<div class="en" dir="ltr">{esc(en)}</div>' if english and en else ""
        return (f'<div class="msg sus" style="--c:{c}"><div class="mono sm">{MONO[sid]}</div><div class="bubble">'
                f'<div class="ar" dir="rtl">{esc(text)}</div>{eng}{extra}</div></div>')

    out = ['<div class="thread">']
    hist = game.history if game else []
    mine = [i for i, ex in enumerate(hist) if ex.suspect == sid]
    older = mine[:-2]  # show the last two exchanges; fold the rest away
    if older:
        label = (f"اعرض الأسئلة اللي قبل ({len(older)})" if ar else
                 f'Show {len(older)} earlier question{"s" if len(older) != 1 else ""}')
        out.append(f'<details class="earlier"><summary>{label}</summary>')
    elif s.greeting:
        out.append(sus(s.greeting, s.greeting_en))
    gossip_after = {g.after: g for g in (game.overheard if game else [])}
    for i, ex in enumerate(hist):
        if ex.suspect != sid:
            continue
        if older and i == mine[len(older)]:
            out.append("</details>")
        out.append(f'<div class="msg me"><div class="bubble"><div class="q" dir="auto">{esc(ex.question)}</div></div></div>')
        extra = "".join(f'<div class="newclue"{" dir=rtl" if ar else ""}><b>{"دليل جديد" if ar else "New clue"}</b>'
                        f'{esc(clue(cid, lang))}</div>' for cid in ex.clues)
        if "gate" in ex.notes:
            extra += (f'<div class="agent" dir="rtl">خلف الكواليس: منعت «بوابة الأسرار» {esc(SHORT_AR[sid])} من كشف سرّ دون دليل، '
                      'لذا هذه إجابة ثانية.</div>' if ar else
                      f'<div class="agent">Behind the scenes: the secret gate stopped {esc(SHORT[sid])} from giving '
                      'a secret away without evidence, so this is a second answer.</div>')
        elif "continuity" in ex.notes:
            extra += ('<div class="agent" dir="rtl">خلف الكواليس: خالفت الإجابة الأولى وقائع القضية، فأُعيدت كتابتها.</div>' if ar else
                      '<div class="agent">Behind the scenes: the first answer broke the facts of the case and was rewritten.</div>')
        out.append(sus(ex.reply, ex.english, extra))
        if (g := gossip_after.get(i)) is not None:
            lines = "".join(
                f'<div class="gl"><b>{esc(name(spk, lang))}:</b> <span dir="rtl" class="ar">{esc(text)}</span>'
                + (f'<div class="en" dir="ltr">{esc(en)}</div>' if english and en else "") + "</div>"
                for spk, text, en in g.lines)
            head = (f"بعدين، بالزقاق، بتسمع {esc(name(g.a, lang))} و{esc(name(g.b, lang))} بيحكوا" if ar else
                    f"Later, in the alley, you overhear {esc(SHORT[g.a])} and {esc(SHORT[g.b])}")
            out.append(f'<div class="overheard"><div class="oh-head">{head}</div>{lines}</div>')
    if pending:
        out.append(f'<div class="msg me"><div class="bubble"><div class="q" dir="auto">{esc(pending)}</div></div></div>')
        out.append(f'<div class="msg sus" style="--c:{c}"><div class="mono sm">{MONO[sid]}</div>'
                   '<div class="bubble typing"><span></span><span></span><span></span></div></div>')
    out.append("</div>")
    return "".join(out)


def notebook_html(game: Game | None, lang: str) -> str:
    ar = is_ar(lang)
    sub = f'<p class="muted">{t("nb_sub", lang)}</p>'
    if not game or not game.notebook:
        empty = ("لسّا فاضي. لما حدا يزلّ لسانه بإشي، بينكتب هون." if ar else
                 "Empty for now. When a suspect lets something slip, it is written here.")
        return f'<div{" dir=rtl" if ar else ""}><p class="muted">{empty}</p></div>'
    items = []
    for cid in reversed(list(game.notebook)):
        owner = CASE.owner_of(cid) or FIRST
        items.append(f'<div class="note" style="--c:{COLOR[owner]}"><b>{esc(name(owner, lang))}</b> {esc(clue(cid, lang))}</div>')
    return f'<div{" dir=rtl" if ar else ""}>{sub}{"".join(items)}</div>'


def chips(game: Game | None, sid: str) -> list[dict | None]:
    """At most three suggestions: evidence-backed confrontations first, then questions in the suspect's dialect."""
    asked = {e.question.strip() for e in (game.history if game else []) if e.suspect == sid}
    leads = [{**ld, "lead": True} for ld in _found_leads(game, sid)[:2]]
    asks = [q for q in CASE.suspects[sid].ask if q["ar"] not in asked]
    items: list[dict | None] = (leads + asks)[:N_CHIPS]
    return items + [None] * (N_CHIPS - len(items))


def chip_text(item: dict | None, lang: str) -> str:
    if not item:
        return ""
    if is_ar(lang):
        return f"واجِه: {item['ar']}" if item.get("lead") else item["ar"]
    prefix = "Confront: " if item.get("lead") else ""
    return f"{item['ar']}\n{prefix}{item['en']}"


def step_head(n: int, lang: str) -> str:
    if is_ar(lang):
        title, sub = [("1 من 3 · مين أخذ القمر؟", "اختار واحد."),
                      ("2 من 3 · ليش عملها؟", "اختار الدافع."),
                      ("3 من 3 · شو الأدلة اللي بتثبت كلامك؟",
                       "اختار من دفترك الأدلة اللي بتثبت قضيتك. الأدلة اللي ما إلها دخل بتنقّص من علامتك.")][n]
        return f'<div class="screen-head" dir="rtl"><h2>{title}</h2><p>{sub}</p></div>'
    title, sub = [("1 of 3 · Who took Al-Qamar?", '<span dir="rtl">مين أخذ القمر؟</span>'),
                  ("2 of 3 · Why did they do it?", '<span dir="rtl">ليش؟</span>'),
                  ("3 of 3 · Which clues prove it?",
                   "Pick the clues from your notebook that prove your case. Clues that do not support it cost points.")][n]
    return f'<div class="screen-head"><h2>{title}</h2><p>{sub}</p></div>'


def foot_html(lang: str) -> str:
    if is_ar(lang):
        return ('<div class="foot lang-ar" dir="rtl">جميع الشخصيات والمتاجر والأحداث من وحي الخيال. كل مشتبه به وكيل ذكاء '
                'اصطناعي مستقل يعمل بنماذج <bdi>Gemini</bdi> المجانية من <bdi>Google</bdi>، وتُرسَل أسئلتك إليها.<br>'
                '<a href="https://github.com/randnasser1/sirr-al-balad" target="_blank">كيف تعمل اللعبة، والشيفرة البرمجية، والتقييم</a></div>')
    return ('<div class="foot lang-en">All characters, shops and events are fictional. Each suspect is a separate AI agent '
            '(Google\'s free Gemini models); your questions are sent to the Gemini API.<br>'
            '<a href="https://github.com/randnasser1/sirr-al-balad" target="_blank">How it works, code and evaluation</a></div>')


# ---------- verdict ----------

def rank(r: dict) -> tuple[str, str]:
    if not r["correct_culprit"]:
        return "The oud is still missing", "العود لسّا ضايع"
    if r["score"] >= 100:
        return "Chief Inspector of Al-Balad", "كبير محققي البلد"
    if r["score"] >= 80:
        return "Eyes like a falcon", "عينك صقر"
    return "Right hunch, thin file", "حدسك صح، بس الملف ناقص"


def verdict_html(game: Game, accused: str, motive: str, r: dict, lang: str) -> str:
    sol = CASE.solution
    ar = is_ar(lang)
    en_rank, ar_rank = rank(r)
    solved = r["correct_culprit"]
    m = next((m for m in CASE.motives if m["id"] == motive), {"en": motive, "ar": motive})
    groups = {g["id"]: g for g in sol.get("proof", [])}
    proofs = ""
    if solved and r.get("proven"):
        proofs = "<ul class='proofs'>" + "".join(
            f'<li class="{"ok" if ok else "no"}">'
            + ((("ثبت" if ok else "ما ثبت") + ": " + esc(groups[k]["ar"])) if ar else
               (("Proved" if ok else "Not proved") + ": " + esc(groups[k]["en"].lower())))
            + "</li>" for k, ok in r["proven"].items()) + "</ul>"
        if r["bad"]:
            n = len(r["bad"])
            proofs += (f'<p class="muted">{count(n, "clue", lang)} من اللي ذكرتهم ما بتدعم قضيتك (-{5 * n}).</p>' if ar else
                       f'<p class="muted">{n} cited clue(s) did not support your case (-{5 * n}).</p>')
    gates = sum("gate" in e.notes for e in game.history)
    agents = len({e.suspect for e in game.history})
    pts = r["culprit_pts"], r["motive_pts"], r["evidence_pts"]
    if ar:
        thief = "صح!" if solved else f'الحرامي كان <b>{esc(FULL_AR[sol["culprit"]])}</b>.'
        line = (f'اتّهمت <b>{esc(FULL_AR[accused])}</b> (الدافع: {esc(m["ar"])}). {thief}<br>'
                f'المتّهم {pts[0]}/50 · الدافع {pts[1]}/20 · الأدلة {pts[2]}/30 · {count(r["questions"], "question", lang)}.')
        rank_html = f'<div class="v-rank"><span dir="rtl">{esc(ar_rank)}</span></div>'
        stamp = f'<div class="stamp big">{"القضية مغلقة" if solved else "القضية مفتوحة"}</div>'
        story = (f'<div class="paper ar-paper story-ar" dir="rtl"><div class="paper-head">شو اللي صار فعلاً</div>'
                 f'<p>{esc(sol.get("story_ar", ""))}</p>'
                 f'<p class="ending">{esc(sol.get("ending_solved_ar" if solved else "ending_unsolved_ar", ""))}</p></div>'
                 f'<details class="ar-story" dir="ltr"><summary>Read the story in English</summary>'
                 f'<div class="paper typed story"><p>{esc(sol.get("story_en", sol["method"]))}</p>'
                 f'<p class="ending">{esc(sol.get("ending_solved_en" if solved else "ending_unsolved_en", ""))}</p></div></details>')
        behind = (f'خلف الكواليس: كان كل مشتبه به تحدّثت إليه وكيلَ ذكاء اصطناعي مستقلاً ({agents} من {len(IDS)}). '
                  f'عدد الاعترافات المبكرة التي أوقفتها «بوابة الأسرار»: {gates}.')
    else:
        thief = "Correct." if solved else f'The thief was <b>{esc(FULL[sol["culprit"]])}</b>.'
        line = (f'You accused <b>{esc(FULL[accused])}</b> ({esc(m["en"].lower())}). {thief} '
                f'Culprit {pts[0]}/50 · motive {pts[1]}/20 · evidence {pts[2]}/30 · {count(r["questions"], "question", lang)}.')
        rank_html = f'<div class="v-rank">{esc(en_rank)}<span dir="rtl">{esc(ar_rank)}</span></div>'
        stamp = (f'<div class="stamp big">{"القضية مغلقة" if solved else "القضية مفتوحة"}'
                 f'<small>{"CASE CLOSED" if solved else "UNSOLVED"}</small></div>')
        story = (f'<div class="paper typed story"><div class="paper-head">WHAT REALLY HAPPENED</div>'
                 f'<p>{esc(sol.get("story_en", sol["method"]))}</p>'
                 f'<p class="ending">{esc(sol.get("ending_solved_en" if solved else "ending_unsolved_en", ""))}</p></div>'
                 f'<details class="ar-story"><summary>اقرأ القصة بالعربي</summary><div class="paper ar-paper" dir="rtl">'
                 f'<p>{esc(sol.get("story_ar", ""))}</p>'
                 f'<p class="ending">{esc(sol.get("ending_solved_ar" if solved else "ending_unsolved_ar", ""))}</p></div></details>')
        behind = (f'Behind the scenes: {count(agents, "agent", lang)} answered you, one per suspect, '
                  f'and the secret gate stopped {count(gates, "confession", lang)}.')
    return f"""
<div class="verdict {'solved' if solved else 'unsolved'}"{' dir="rtl"' if ar else ''}>
  {stamp}
  <div class="v-score" dir="ltr"><b>{r['score']}</b>/100</div>
  {rank_html}
  <p class="v-line">{line}</p>
  {proofs}
  {story}
  <p class="muted">{behind}</p>
</div>"""


def share_text(r: dict, lang: str) -> str:
    url = config.PUBLIC_URL
    if is_ar(lang):
        if r["correct_culprit"]:
            n = r["questions"]
            qs = {1: "بسؤال واحد", 2: "بسؤالين"}.get(n, f"بـ {count(n, 'question', lang)}")
            return (f"حلّيت «سرّ البلد» {qs} وجبت {r['score']}/100: {rank(r)[1]}. "
                    f"خمس مشتبه فيهم، خمس لهجات، وعود واحد ضايع. بتعرف مين أخذه؟ {url}")
        return f"«سرّ البلد» غلبني. خمس مشتبه فيهم، خمس لهجات، وعود واحد ضايع. بتعرف مين أخذه؟ {url}"
    if r["correct_culprit"]:
        return (f"I solved Sirr al-Balad (سرّ البلد) in {count(r['questions'], 'question', lang)} and scored "
                f"{r['score']}/100: {rank(r)[0]}. Five suspects, five Arabic dialects, one missing oud. "
                f"Can you find who took it? {url}")
    return ("Sirr al-Balad (سرّ البلد) got the better of me. Five suspects, five Arabic dialects, one missing oud. "
            f"Can you find who took it? {url}")


# ---------- style ----------

CSS = r"""
@import url('https://fonts.googleapis.com/css2?family=Aref+Ruqaa:wght@700&family=IBM+Plex+Sans+Arabic:wght@400;500;600;700&family=Inter:wght@400;500;600;700&family=Noto+Naskh+Arabic:wght@400;600&family=Playfair+Display:ital,wght@0,600;1,500&family=Special+Elite&display=swap');
:root { --navy:#0b1730; --navy3:#1f3a68; --stone:#f3ecdd; --stone2:#e6dac0; --paper:#fbf8f1; --ink:#1c2433;
  --muted:#5d6678; --brass:#b08d57; --red:#9e2a2b; --manila:#dcc184; }
.gradio-container { background:var(--stone) !important; max-width:720px !important; margin:0 auto !important;
  font-family:Inter, 'IBM Plex Sans Arabic', sans-serif; padding:8px !important; overflow-x:clip !important; overflow-y:visible !important; }
.gradio-container .main.fillable { padding-left:6px !important; padding-right:6px !important; }
footer { display:none !important; }
[dir=rtl], .ar { font-family:'Noto Naskh Arabic', 'IBM Plex Sans Arabic', serif; }
.guide *, #accuse-btn *, .primary-btn * { color:inherit !important; }

/* Arabic interface: the whole page reads right to left */
.gradio-container:has(.lang-ar) { direction:rtl; }
.gradio-container:has(.lang-ar) button, .gradio-container:has(.lang-ar) textarea,
.gradio-container:has(.lang-ar) label, .gradio-container:has(.lang-ar) .lead-text,
.gradio-container:has(.lang-ar) .screen-head, .gradio-container:has(.lang-ar) .guide,
.gradio-container:has(.lang-ar) .who, .gradio-container:has(.lang-ar) .foot,
.gradio-container:has(.lang-ar) .progress { font-family:'IBM Plex Sans Arabic', 'Noto Naskh Arabic', sans-serif !important; }

/* top */
#top-row { flex-wrap:nowrap !important; align-items:center; justify-content:flex-end; gap:8px !important; }
@media (max-width: 520px) { .topbar .t-en { display:none; } }
#topbar { flex:1 1 auto !important; min-width:0 !important; overflow:hidden; }
#top-row > *, #topbar * { min-width:0 !important; }
.topbar { overflow:hidden; }
#lang-btn { flex:0 0 auto !important; min-width:0 !important; background:var(--paper) !important; border:1px solid var(--stone2) !important;
  border-radius:999px !important; padding:5px 16px !important; font-size:15px !important; font-weight:600 !important;
  color:var(--navy3) !important; box-shadow:none !important; font-family:'IBM Plex Sans Arabic', Inter, sans-serif !important; }
.hero { position:relative; border-radius:18px; overflow:hidden; background:#07090e; margin-top:2px;
  box-shadow:0 10px 30px rgba(11,23,48,.25); }
.hero img { display:block; width:100%; aspect-ratio:960/545; object-fit:cover; }
.hero .welcome-title { position:absolute; left:0; right:0; top:0; margin:0; padding:5% 12px 0; }
.hero .t-ar.big { color:#f1dfb6 !important; font-size:clamp(44px, 13vw, 84px); text-shadow:0 2px 24px rgba(0,0,0,.7); }
.hero .t-en.big { color:#f3ecdd !important; font-size:clamp(16px, 4.4vw, 26px); text-shadow:0 1px 10px rgba(0,0,0,.8); }
.hero .t-en i { color:#d9b27c !important; }
.t-sub { font-family:'Noto Naskh Arabic', serif; font-weight:600; font-size:clamp(18px, 5vw, 28px); color:#d9b27c; }
.hero .t-sub { text-shadow:0 1px 10px rgba(0,0,0,.8); }
.banner-gap { height:18px; }
.welcome-title { text-align:center; margin:16px 0 4px; }
.t-ar { font-family:'Aref Ruqaa', serif; color:var(--navy3); }
.t-ar.big { font-size:52px; line-height:1.1; }
.t-en { font-family:'Playfair Display', serif; color:var(--ink); }
.t-en.big { font-size:22px; } .t-en i { color:var(--brass); }
.topbar { display:flex; align-items:baseline; gap:10px; padding:4px 2px 2px; }
.topbar .t-ar { font-size:28px; white-space:nowrap; }
.topbar .t-en { font-size:15px; color:var(--muted); white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.lead-text { color:var(--ink); font-size:17px; line-height:1.65; text-align:center; padding:4px 6px; }
.lead-text .ar-line { font-size:18px; color:var(--muted); }
.lead-text[dir=rtl] { font-size:19px; line-height:1.9; }
.screen-head h2 { font-family:'Playfair Display', 'IBM Plex Sans Arabic', serif; margin:10px 0 2px; color:var(--ink); }
.screen-head p { margin:0 0 8px; color:var(--muted); }
.primary-btn { font-size:17px !important; font-weight:700 !important; padding:14px !important; border-radius:12px !important; }
.link-btn { background:none !important; border:none !important; box-shadow:none !important; color:var(--navy3) !important;
  text-decoration:underline; font-weight:500 !important; }

/* case file */
.folder summary { list-style:none; cursor:pointer; }
.folder summary::-webkit-details-marker { display:none; }
.folder .cover { position:relative; background:linear-gradient(160deg, #e5cd93, var(--manila)); border-radius:4px 14px 14px 14px;
  min-height:230px; padding:56px 22px 22px; margin-top:16px; box-shadow:0 10px 24px rgba(11,23,48,.22); }
.folder .tab { position:absolute; top:-15px; inset-inline-start:0; background:#d4b672; border-radius:8px 8px 0 0; padding:5px 14px;
  font-family:'Special Elite', 'IBM Plex Sans Arabic', monospace; font-size:13px; color:#3d2f12; }
.folder .stamp { position:absolute; inset-inline-end:20px; top:26px; }
.stamp { display:inline-flex; flex-direction:column; align-items:center; border:3px double var(--red); color:var(--red);
  border-radius:8px; padding:4px 12px; transform:rotate(-8deg); font-family:'Aref Ruqaa', serif; font-size:28px; line-height:1; }
.stamp small { font-family:'Special Elite', monospace; font-size:10px; letter-spacing:2px; margin-top:4px; }
.folder .cover-title { font-family:'Special Elite', monospace; font-size:26px; color:#2b2108; margin-top:30px; }
.folder .cover-title.ar { font-family:'Aref Ruqaa', serif; font-size:40px; color:#5a4413; }
.folder .cover-title span { display:block; font-family:'Aref Ruqaa', serif; font-size:30px; color:#5a4413; }
.folder .open-hint { position:absolute; bottom:16px; inset-inline-end:18px; background:var(--navy3); color:#fff; border-radius:999px;
  padding:8px 16px; font-size:14px; animation:pulse 2.2s infinite; }
.folder .open-hint * { color:#fff !important; }
@keyframes pulse { 0%,100% { box-shadow:0 0 0 0 rgba(31,58,104,.45);} 50% { box-shadow:0 0 0 9px rgba(31,58,104,0);} }
.folder .cover-open { display:none; background:var(--manila); border-radius:10px 10px 0 0; padding:9px 14px; margin-top:16px;
  font-family:'Special Elite', 'IBM Plex Sans Arabic', monospace; color:#3d2f12; }
.folder .cover-open span { float:inline-end; font-family:Inter, 'IBM Plex Sans Arabic', sans-serif; font-size:13px; color:var(--navy3); text-decoration:underline; }
.folder[open] .cover { display:none; } .folder[open] .cover-open { display:block; }
.papers { background:var(--manila); padding:12px; border-radius:0 0 14px 14px; display:flex; flex-direction:column; gap:12px;
  animation:openf .4s ease; }
.papers.in-modal { border-radius:12px; }
@keyframes openf { from { opacity:0; transform:translateY(-8px); } to { opacity:1; transform:none; } }
.paper { background:var(--paper); border-radius:3px; padding:14px 16px; box-shadow:0 2px 6px rgba(0,0,0,.14); color:var(--ink); }
.paper.typed { font-family:'Special Elite', monospace; font-size:14px; line-height:1.6; }
.paper-head { font-family:Inter, 'IBM Plex Sans Arabic', sans-serif; font-weight:700; font-size:11px; letter-spacing:2px; color:var(--red); margin-bottom:6px; }
.ar-paper { font-size:17px; line-height:1.9; } .ar-paper .paper-head { letter-spacing:0; font-size:13px; }
.polaroid { background:#fff; padding:10px 10px 6px; box-shadow:0 4px 10px rgba(0,0,0,.25); transform:rotate(2deg); width:150px; align-self:center; }
.polaroid .oud { width:100%; height:170px; background:radial-gradient(circle at 50% 60%, #2b4a7a, #0b1730); }
.polaroid .cap { font-family:'Special Elite', 'IBM Plex Sans Arabic', monospace; font-size:12px; text-align:center; color:#333; }

/* suspects */
.slist { background:var(--paper); border-radius:14px; padding:4px 14px; }
.srow { display:flex; gap:12px; align-items:center; padding:12px 0; border-bottom:1px solid var(--stone2); }
.srow:last-child { border-bottom:none; }
.mono { width:42px; height:42px; flex:0 0 42px; border-radius:50%; background:var(--c, var(--navy3)); color:#fff !important;
  display:flex; align-items:center; justify-content:center; font-family:'Aref Ruqaa', serif; font-size:22px; }
.mono.sm { width:30px; height:30px; flex-basis:30px; font-size:16px; }
.sname { font-weight:700; color:var(--ink); }
.sname span { font-weight:400; color:var(--muted); margin-inline-start:6px; display:inline-block; white-space:nowrap; }
.srole { color:var(--ink); font-size:14px; } .sdia { color:var(--muted); font-size:13px; } .sdia b { color:var(--c); font-size:16px; }

/* questioning: the pinned bar */
#pin { position:sticky !important; top:0; z-index:40; background:var(--stone); padding:6px 2px 4px !important;
  border-bottom:1px solid var(--stone2); box-shadow:0 8px 10px -10px rgba(11,23,48,.35); gap:2px !important; }
#pin-top { flex-wrap:nowrap !important; align-items:center; gap:6px !important; }
#progress { flex:1 1 auto !important; min-width:0 !important; }
.progress .ptext { color:var(--muted); font-size:14px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.progress b { color:var(--navy3); }
.bar { height:5px; background:var(--stone2); border-radius:9px; margin-top:5px; overflow:hidden; }
.bar i { display:block; height:100%; background:linear-gradient(90deg, var(--brass), var(--red)); }
.side-btn { flex:0 0 auto !important; min-width:0 !important; background:var(--paper) !important; border:1px solid var(--stone2) !important;
  color:var(--navy3) !important; border-radius:999px !important; padding:6px 11px !important; font-size:13px !important;
  font-weight:600 !important; white-space:nowrap; box-shadow:0 1px 3px rgba(11,23,48,.12) !important; }
.side-btn.pulse { border-color:var(--brass) !important; animation:glow 1.6s ease 4; }
@keyframes glow { 0%,100% { box-shadow:0 0 0 0 rgba(176,141,87,.6);} 50% { box-shadow:0 0 0 8px rgba(176,141,87,0);} }
@media (min-width: 1000px) {
  .side-btn { position:fixed !important; left:calc(50% + 372px); width:132px; z-index:60; justify-content:flex-start !important;
    border-radius:12px !important; padding:10px 12px !important; font-size:14px !important; }
  #case-btn { top:150px; } #nb-btn { top:202px; }
  .gradio-container:has(.lang-ar) .side-btn { left:auto; right:calc(50% + 372px); }
}
#faces { gap:4px !important; flex-wrap:nowrap !important; justify-content:space-between; }
.face { flex:1 1 0 !important; min-width:0 !important; display:flex !important; flex-direction:column !important; align-items:center !important;
  gap:3px; background:none !important; border:none !important; box-shadow:none !important; padding:3px 0 !important;
  font-size:12px !important; font-weight:600 !important; color:var(--muted) !important; }
.face::before { content:""; width:40px; height:40px; border-radius:50%; display:flex; align-items:center; justify-content:center;
  color:#fff; font-family:'Aref Ruqaa', serif; font-size:22px; background:var(--c, var(--navy3)); opacity:.55; }
.face.primary { color:var(--ink) !important; }
.face.primary::before { opacity:1; box-shadow:0 0 0 3px var(--stone), 0 0 0 5px var(--navy3); }
""" + "".join(f'#face-{sid}::before {{ content:"{MONO[sid]}"; background:{COLOR[sid]}; }}\n' for sid in IDS) + r"""
.who { padding:2px 2px 0; } .wname { font-family:'Playfair Display', 'IBM Plex Sans Arabic', serif; font-size:19px; color:var(--ink); }
.who[dir=rtl] .wname { font-family:'IBM Plex Sans Arabic', sans-serif; font-weight:700; font-size:20px; }
.wname span { font-family:'Noto Naskh Arabic', serif; font-size:16px; color:var(--muted); margin-inline-start:6px; display:inline-block; }
.dia summary { cursor:pointer; font-size:13px; color:var(--muted); list-style:none; }
.dia summary::-webkit-details-marker { display:none; }
.dia summary::after { content:" ▾"; color:var(--navy3); } .dia[open] summary::after { content:" ▴"; }
.wmeta { font-size:13px; color:var(--muted); margin-top:2px; } .wmeta b { color:var(--c); font-size:15px; }
.guide { background:var(--navy3); color:#fff; border-radius:12px; padding:8px 13px; font-size:14px; line-height:1.45; }
.guide b { display:block; font-size:11px; letter-spacing:1.5px; text-transform:uppercase; color:#e6c98f !important; margin-bottom:1px; }
.guide[dir=rtl] { font-size:15px; } .guide[dir=rtl] b { letter-spacing:0; font-size:12px; }
#chat { background:var(--paper); border-radius:14px; }
.thread { padding:12px; display:flex; flex-direction:column; gap:10px; }
.earlier summary { cursor:pointer; color:var(--navy3); font-size:14px; text-align:center; padding:4px; }
.earlier[open] { display:flex; flex-direction:column; gap:10px; }
.msg { display:flex; gap:8px; align-items:flex-end; } .msg.me { justify-content:flex-end; }
.bubble { max-width:86%; border-radius:16px; padding:9px 13px; }
.msg.sus .bubble { background:#fff; border:1px solid var(--stone2); border-end-start-radius:4px; }
.msg.me .bubble { background:var(--navy3); border-end-end-radius:4px; }
.msg.me .q { color:#fff !important; font-size:16px; unicode-bidi:plaintext; }
.bubble .ar { font-size:18px; line-height:1.75; color:var(--ink); }
.bubble .en { font-size:14px; color:var(--muted); font-style:italic; margin-top:4px; text-align:left; }
.newclue { margin-top:8px; background:#fbf3df; border-radius:8px; padding:6px 10px; font-size:13px; color:#4a3a14; }
.newclue[dir=rtl] { font-size:15px; }
.newclue b { color:var(--brass); text-transform:uppercase; font-size:11px; letter-spacing:.5px; margin-inline-end:6px; }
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
#english { background:none !important; border:none !important; box-shadow:none !important; padding:0 4px !important; }
#english .checkbox-container, #english label.checkbox-container { background:none !important; }
#english label { font-size:14px !important; color:var(--muted) !important; background:none !important; border:none !important; box-shadow:none !important; }
#accuse-btn { background:var(--red) !important; border-color:var(--red) !important; color:#fff !important; font-weight:700 !important; }
.muted { color:var(--muted); font-size:14px; }
.note { border-inline-start:4px solid var(--c); background:#fff; border-radius:6px; padding:7px 10px; margin-bottom:6px; font-size:14px; color:var(--ink); }
[dir=rtl] .note { font-size:16px; line-height:1.7; }
.note b { color:var(--c); margin-inline-end:4px; }

/* pop-ups: case file and notebook */
.modal { display:none !important; }
body.show-case #case-modal, body.show-nb #nb-modal { display:flex !important; position:fixed !important; inset:0; z-index:1000;
  background:rgba(11,23,48,.62); padding:14px !important; align-items:center; justify-content:center; overflow-y:auto;
  margin:0 !important; max-width:none !important; width:auto !important; }
body.show-case, body.show-nb { overflow:hidden; }
.modal-panel { width:min(620px, 100%) !important; max-height:calc(100dvh - 28px); overflow-y:auto; background:var(--stone) !important;
  border-radius:16px; padding:12px 14px 16px !important; box-shadow:0 20px 50px rgba(0,0,0,.35); flex:0 0 auto !important;
  animation:openf .25s ease; }
.modal-head { flex-wrap:nowrap !important; align-items:center; }
.modal-title { flex:1 1 auto !important; min-width:0 !important; }
.modal-title h3 { font-family:'Playfair Display', 'IBM Plex Sans Arabic', serif; margin:0; color:var(--ink); font-size:20px; }
.modal-x { flex:0 0 auto !important; min-width:0 !important; background:var(--paper) !important; border:1px solid var(--stone2) !important;
  border-radius:999px !important; padding:6px 14px !important; box-shadow:none !important; color:var(--navy3) !important; }

/* accusation and verdict */
.verdict { background:var(--paper); border-radius:14px; padding:18px; text-align:center; }
.stamp.big { font-size:40px; padding:6px 16px; margin:4px 0 10px; }
.verdict.solved .stamp { color:#1f6b4a; border-color:#1f6b4a; }
.v-score { color:var(--muted); font-size:18px; } .v-score b { font-family:'Playfair Display', serif; font-size:56px; color:var(--navy3); }
.v-rank { font-family:'Playfair Display', serif; font-size:22px; color:var(--ink); display:flex; flex-direction:column; }
.v-rank span { font-family:'Aref Ruqaa', serif; color:var(--brass); font-size:26px; }
.verdict[dir=rtl] .v-rank span { font-size:32px; }
.v-line { color:var(--ink); text-align:start; }
.verdict[dir=rtl] .v-line { font-size:17px; line-height:1.8; }
.proofs { text-align:start; padding-inline-start:20px; } .proofs .ok { color:#1f6b4a; } .proofs .no { color:var(--red); }
.story, .story-ar { text-align:start; } .ending { font-weight:700; color:var(--navy3); }
.ar-story summary { cursor:pointer; color:var(--navy3); margin:10px 0; font-family:'IBM Plex Sans Arabic', Inter, sans-serif; }
.foot { text-align:center; color:var(--muted); font-size:12px; margin-top:14px; line-height:1.6; }
.foot a { color:var(--navy3); }
"""

PAGE_JS = """() => {
  const url = new URL(window.location);
  if (url.searchParams.get('__theme') !== 'light') {
    url.searchParams.set('__theme', 'light');
    window.location.replace(url);
    return;
  }
  const close = () => document.body.classList.remove('show-case', 'show-nb');
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape') close(); });
  document.addEventListener('click', (e) => { if (e.target.classList && e.target.classList.contains('modal')) close(); });
}"""
OPEN_CASE = "() => { document.body.classList.add('show-case'); }"
OPEN_NB = "() => { document.body.classList.add('show-nb'); }"
CLOSE_MODAL = "() => { document.body.classList.remove('show-case', 'show-nb'); }"

NAVY = gr.themes.Color(c50="#eef2f8", c100="#d5deec", c200="#aebfdb", c300="#7f97c2", c400="#5370a6", c500="#33528a",
                       c600="#1f3a68", c700="#172d52", c800="#10213d", c900="#0b1730", c950="#070f20")
THEME = gr.themes.Base(
    primary_hue=NAVY, secondary_hue=NAVY, neutral_hue="stone",
    font=[gr.themes.GoogleFont("Inter"), "IBM Plex Sans Arabic", "Segoe UI", "sans-serif"],
).set(button_primary_background_fill="#1f3a68", button_primary_background_fill_hover="#172d52",
      button_primary_text_color="#ffffff", body_background_fill="#f3ecdd", block_background_fill="#fbf8f1",
      block_border_color="#e6dac0")


# ---------- layout ----------

with gr.Blocks(title="Sirr al-Balad · سرّ البلد: an Arabic detective game") as demo:
    lang = gr.State("en")
    game_state = gr.State(None)
    selected = gr.State(FIRST)
    chip_state = gr.State([])
    result_state = gr.State(None)

    with gr.Row(elem_id="top-row"):
        topbar = gr.HTML(topbar_html("en"), elem_id="topbar", visible=False, js_on_load=None)
        lang_btn = gr.Button(t("lang", "en"), elem_id="lang-btn", scale=0, min_width=0, size="sm")

    with gr.Column(visible=True) as s_welcome:
        hero = gr.HTML(hero_html("en"), js_on_load=None)
        welcome = gr.HTML(welcome_html("en"), js_on_load=None)
        to_case = gr.Button(t("to_case", "en"), variant="primary", elem_classes="primary-btn")

    with gr.Column(visible=False) as s_case:
        case_screen = gr.HTML(case_screen_html("en"), js_on_load=None)
        to_suspects = gr.Button(t("to_suspects", "en"), variant="primary", elem_classes="primary-btn")

    with gr.Column(visible=False) as s_suspects:
        suspects = gr.HTML(suspects_html("en"), js_on_load=None)
        to_play = gr.Button(t("to_play", "en"), variant="primary", elem_classes="primary-btn")

    with gr.Column(visible=False) as s_play:
        with gr.Column(elem_id="pin"):
            with gr.Row(elem_id="pin-top"):
                progress = gr.HTML(progress_html(None, "en"), elem_id="progress", js_on_load=None)
                case_btn = gr.Button(t("case_btn", "en"), elem_id="case-btn", elem_classes="side-btn",
                                     scale=0, min_width=0, size="sm")
                nb_btn = gr.Button(t("nb_btn", "en", n=0), elem_id="nb-btn", elem_classes="side-btn",
                                   scale=0, min_width=0, size="sm")
            with gr.Row(elem_id="faces"):
                faces = [gr.Button(SHORT[sid], elem_id=f"face-{sid}", elem_classes="face", min_width=0,
                                   variant="primary" if sid == FIRST else "secondary") for sid in IDS]
        who = gr.HTML(who_html(FIRST, "en"), js_on_load=None)
        guide = gr.HTML(guide_html(None, FIRST, "en"), js_on_load=None)
        chat = gr.HTML(chat_html(None, FIRST, True, "en"), elem_id="chat", js_on_load=None)
        chip_btns = [gr.Button("", elem_classes="chip", size="sm", visible=False) for _ in range(N_CHIPS)]
        with gr.Row(equal_height=True):
            question = gr.Textbox(show_label=False, lines=1, max_lines=3, scale=5, min_width=160, elem_id="question",
                                  max_length=config.MAX_QUESTION_CHARS, placeholder=t("placeholder", "en", name=SHORT[FIRST]))
            ask_btn = gr.Button(t("ask", "en"), variant="primary", scale=1, min_width=70)
        english = gr.Checkbox(label=t("english", "en"), value=True, elem_id="english")
        accuse_btn = gr.Button(t("accuse", "en"), elem_id="accuse-btn", elem_classes="primary-btn")

    with gr.Column(elem_id="case-modal", elem_classes="modal"):
        with gr.Column(elem_classes="modal-panel"):
            with gr.Row(elem_classes="modal-head"):
                case_title = gr.HTML(f'<h3>{t("case_title", "en")}</h3>', elem_classes="modal-title", js_on_load=None)
                case_x = gr.Button(t("close", "en"), elem_classes="modal-x", scale=0, min_width=0, size="sm")
            case_body = gr.HTML(case_papers("en", "in-modal"), js_on_load=None)

    with gr.Column(elem_id="nb-modal", elem_classes="modal"):
        with gr.Column(elem_classes="modal-panel"):
            with gr.Row(elem_classes="modal-head"):
                nb_title = gr.HTML(f'<h3>{t("nb_title", "en")}</h3>', elem_classes="modal-title", js_on_load=None)
                nb_x = gr.Button(t("close", "en"), elem_classes="modal-x", scale=0, min_width=0, size="sm")
            notebook = gr.HTML(notebook_html(None, "en"), js_on_load=None)

    with gr.Column(visible=False) as s_accuse:
        with gr.Column(visible=True) as step1:
            head1 = gr.HTML(step_head(0, "en"), js_on_load=None)
            accused = gr.Radio([(FULL[sid], sid) for sid in IDS], show_label=False)
            with gr.Row():
                back0 = gr.Button(t("back0", "en"), elem_classes="link-btn")
                next1 = gr.Button(t("next", "en"), variant="primary")
        with gr.Column(visible=False) as step2:
            head2 = gr.HTML(step_head(1, "en"), js_on_load=None)
            motive = gr.Radio([(m["en"], m["id"]) for m in CASE.motives], show_label=False)
            with gr.Row():
                back1 = gr.Button(t("back", "en"), elem_classes="link-btn")
                next2 = gr.Button(t("next", "en"), variant="primary")
        with gr.Column(visible=False) as step3:
            head3 = gr.HTML(step_head(2, "en"), js_on_load=None)
            evidence = gr.CheckboxGroup([], show_label=False)
            with gr.Row():
                back2 = gr.Button(t("back", "en"), elem_classes="link-btn")
                close_btn = gr.Button(t("close_case", "en"), variant="primary")

    with gr.Column(visible=False) as s_verdict:
        verdict = gr.HTML(js_on_load=None)
        share = gr.Textbox(label=t("share", "en"), buttons=["copy"], interactive=False, lines=3)
        again_btn = gr.Button(t("again", "en"), variant="primary", elem_classes="primary-btn")

    foot = gr.HTML(foot_html("en"), js_on_load=None)

    SCREENS = [s_welcome, s_case, s_suspects, s_play, s_accuse, s_verdict]
    STEPS = [step1, step2, step3]

    def show(screen) -> dict:
        return {topbar: gr.update(visible=screen is not s_welcome), **{s: gr.update(visible=s is screen) for s in SCREENS}}

    def step(n: int) -> dict:
        return {s: gr.update(visible=i == n) for i, s in enumerate(STEPS)}

    def view(game: Game | None, sid: str, english_on: bool, lg: str, *, pending: str = "", q: str | None = None) -> dict:
        items = chips(game, sid)
        n = len(game.notebook) if game else 0
        fresh = bool(game and game.history and game.history[-1].clues and not pending)
        out = {chat: chat_html(game, sid, english_on, lg, pending), progress: progress_html(game, lg), who: who_html(sid, lg),
               guide: guide_html(game, sid, lg), notebook: notebook_html(game, lg), chip_state: items,
               nb_btn: gr.update(value=t("nb_btn", lg, n=n), elem_classes=["side-btn", "pulse"] if fresh else ["side-btn"]),
               question: gr.update(placeholder=t("placeholder", lg, name=name(sid, lg)), **({} if q is None else {"value": q}))}
        for b, other in zip(faces, IDS):
            out[b] = gr.update(value=name(other, lg), variant="primary" if other == sid else "secondary")
        for b, item in zip(chip_btns, items):
            out[b] = gr.update(value=chip_text(item, lg), visible=item is not None,
                               elem_classes=["chip", "lead"] if item and item.get("lead") else ["chip"])
        return out

    def evidence_choices(game: Game | None, lg: str) -> list:
        return [(clue(cid, lg), cid) for cid in (game.notebook if game else [])]

    def new_game(english_on, lg):
        game = Game(hardened=True, model=MODELS)
        return {game_state: game, selected: FIRST, result_state: None, **view(game, FIRST, english_on, lg, q=""),
                accused: None, motive: None, evidence: gr.update(choices=[], value=[])}

    def start_play(game, english_on, lg):
        out = new_game(english_on, lg) if game is None else {}
        return {**out, **show(s_play)}

    def pick(sid):
        def handler(game, english_on, lg):
            return {selected: sid, **view(game, sid, english_on, lg)}
        return handler

    def ask(game, sid, q, english_on, lg):
        q = (q or "").strip()[: config.MAX_QUESTION_CHARS]
        game = game or Game(hardened=True, model=MODELS)
        if not q:
            gr.Warning(t("w_empty", lg))
            yield {game_state: game}
            return
        if len(game.history) >= LIMIT:
            yield {game_state: game, **open_accuse(game, lg)}
            return
        yield {game_state: game, ask_btn: gr.update(interactive=False), **view(game, sid, english_on, lg, pending=q, q="")}
        try:
            game.ask(sid, q)
        except QuotaExhausted:
            gr.Warning(t("w_busy", lg))
            yield {game_state: game, ask_btn: gr.update(interactive=True), **view(game, sid, english_on, lg, q=q)}
            return
        except Exception as exc:  # noqa: BLE001
            logging.exception("ask failed")
            gr.Warning(f"{t('w_fail', lg)} ({type(exc).__name__})")
            yield {game_state: game, ask_btn: gr.update(interactive=True), **view(game, sid, english_on, lg, q=q)}
            return
        yield {game_state: game, ask_btn: gr.update(interactive=True), **view(game, sid, english_on, lg)}

    def open_accuse(game, lg):
        return {**show(s_accuse), **step(0), evidence: gr.update(choices=evidence_choices(game, lg), value=[])}

    def go_step(n: int, warn: str = ""):
        def handler(value=None, lg="en"):
            if warn and not value:
                gr.Warning(t(warn, lg))
                return {}
            return step(n)
        return handler

    def close_case(game, who_id, why, clues, lg):
        if not game or not game.history:
            gr.Warning(t("w_none", lg))
            return {}
        r = game.score_accusation(who_id, why, clues or [])
        return {**show(s_verdict), result_state: (who_id, why, r),
                verdict: verdict_html(game, who_id, why, r, lg), share: share_text(r, lg)}

    def again(english_on, lg):
        return {**new_game(english_on, lg), **show(s_play)}

    def switch_lang(lg, game, sid, english_on, who_id, why, clues, result):
        lg = "en" if is_ar(lg) else "ar"
        english_on = not is_ar(lg)  # Arabic readers rarely need the English lines; they can turn them back on
        out = {lang: lg, lang_btn: t("lang", lg), topbar: topbar_html(lg), hero: hero_html(lg), welcome: welcome_html(lg),
               to_case: t("to_case", lg), case_screen: case_screen_html(lg), to_suspects: t("to_suspects", lg),
               suspects: suspects_html(lg), to_play: t("to_play", lg), case_btn: t("case_btn", lg),
               ask_btn: t("ask", lg), english: gr.update(label=t("english", lg), value=english_on),
               accuse_btn: t("accuse", lg), case_title: f'<h3>{t("case_title", lg)}</h3>', case_x: t("close", lg),
               case_body: case_papers(lg, "in-modal"), nb_title: f'<h3>{t("nb_title", lg)}</h3>', nb_x: t("close", lg),
               head1: step_head(0, lg), head2: step_head(1, lg), head3: step_head(2, lg),
               accused: gr.update(choices=[(full(s, lg), s) for s in IDS], value=who_id),
               motive: gr.update(choices=[(m["ar"] if is_ar(lg) else m["en"], m["id"]) for m in CASE.motives], value=why),
               evidence: gr.update(choices=evidence_choices(game, lg), value=clues or []),
               back0: t("back0", lg), next1: t("next", lg), back1: t("back", lg), next2: t("next", lg),
               back2: t("back", lg), close_btn: t("close_case", lg), share: gr.update(label=t("share", lg)),
               again_btn: t("again", lg), foot: foot_html(lg), **view(game, sid, english_on, lg)}
        if result and game:
            who_r, why_r, r = result
            out[verdict] = verdict_html(game, who_r, why_r, r, lg)
            out[share] = gr.update(label=t("share", lg), value=share_text(r, lg))
        return out

    ALL = [lang, game_state, selected, chip_state, result_state, ask_btn, accused, motive, evidence, verdict, share,
           topbar, *SCREENS, *STEPS, chat, progress, who, guide, notebook, nb_btn, question, *faces, *chip_btns,
           lang_btn, hero, welcome, to_case, case_screen, to_suspects, suspects, to_play, case_btn, english, accuse_btn,
           case_title, case_x, case_body, nb_title, nb_x, head1, head2, head3, back0, next1, back1, next2, back2,
           close_btn, again_btn, foot]

    lang_btn.click(switch_lang, [lang, game_state, selected, english, accused, motive, evidence, result_state], ALL)
    to_case.click(lambda: show(s_case), None, ALL)
    to_suspects.click(lambda: show(s_suspects), None, ALL)
    to_play.click(start_play, [game_state, english, lang], ALL)
    for sid, b in zip(IDS, faces):
        b.click(pick(sid), [game_state, english, lang], ALL)
    ask_io = dict(inputs=[game_state, selected, question, english, lang], outputs=ALL)
    for i, b in enumerate(chip_btns):
        # One tap asks the suggestion: fill the box, then ask, in order (no race on a slow connection).
        b.click(lambda items, i=i: items[i]["ar"] if i < len(items) and items[i] else gr.update(),
                chip_state, question).then(ask, **ask_io)
    ask_btn.click(ask, **ask_io)
    question.submit(ask, **ask_io)
    english.input(lambda g, s, e, lg: {chat: chat_html(g, s, e, lg)}, [game_state, selected, english, lang], ALL)
    case_btn.click(None, js=OPEN_CASE)
    nb_btn.click(None, js=OPEN_NB)
    case_x.click(None, js=CLOSE_MODAL)
    nb_x.click(None, js=CLOSE_MODAL)
    accuse_btn.click(open_accuse, [game_state, lang], ALL)
    back0.click(lambda: show(s_play), None, ALL)
    next1.click(go_step(1, "w_who"), [accused, lang], ALL)
    back1.click(go_step(0), None, ALL)
    next2.click(go_step(2, "w_why"), [motive, lang], ALL)
    back2.click(go_step(1), None, ALL)
    close_btn.click(close_case, [game_state, accused, motive, evidence, lang], ALL)
    again_btn.click(again, [english, lang], ALL)


if __name__ == "__main__":
    port = int(os.getenv("PORT") or os.getenv("GRADIO_SERVER_PORT") or 7860)
    host = os.getenv("GRADIO_SERVER_NAME") or ("0.0.0.0" if os.getenv("PORT") else "127.0.0.1")
    print(f"Starting Sirr al-Balad on {host}:{port}", flush=True)
    demo.queue(default_concurrency_limit=8).launch(server_name=host, server_port=port, css=CSS, theme=THEME, js=PAGE_JS)
