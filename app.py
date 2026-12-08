"""Sirr al-Balad: the web demo.

Run:  python app.py   then open http://127.0.0.1:7860
"""

from __future__ import annotations

import logging

import gradio as gr

from mystery import config
from mystery.case import load_case
from mystery.game import Game
from mystery.prompts import DIALECTS

logging.basicConfig(level=logging.WARNING)

CASE = load_case()
SHORT = {sid: s.name.split()[0].strip('"') for sid, s in CASE.suspects.items()}
SHORT["hamada"] = "Hamada"
SUSPECT_CHOICES = [(f"{s.name} · {DIALECTS[s.dialect]['label'].split(' (')[0].replace(' Arabic', '')}", sid)
                   for sid, s in CASE.suspects.items()]
TOTAL_CLUES = len(CASE.clues)

QUICK_QUESTIONS = [
    "Where were you on Thursday night?",
    "What did you see or hear that night?",
    "Who do you think took the oud?",
    "Tell me about the other people around the shop.",
    "Is there anything you haven't told me?",
    "وين كنت ليلة الخميس؟",
]

CSS = """
.message, .message p, #notebook, #overheard, #verdict, #card { unicode-bidi: plaintext; text-align: start; }
#title h1 { margin-bottom: 0.2em; }
#steps { color: #44506a; }
#status { background: #eef2f8; border: 1px solid #d5deec; border-radius: 8px; padding: 8px 14px; }
#status p { margin: 0; color: #172d52; font-weight: 600; }
#card { border-left: 3px solid #1f3a68; padding-left: 12px; }
#notebook, #overheard { border-left: 3px solid #1f3a68; padding-left: 12px; }
.quick button { font-size: 0.85em !important; }
.ar { font-size: 1.08em; }
"""

# Always use the light theme so the navy and neutral palette looks as designed.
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
    font=[gr.themes.GoogleFont("Inter"), "Segoe UI", "sans-serif"],
).set(button_primary_background_fill="#1f3a68", button_primary_background_fill_hover="#172d52",
      button_primary_text_color="#ffffff")


# ---------- rendering ----------

def _card_md(sid: str) -> str:
    s = CASE.suspects[sid]
    return (f"### {s.name}\n<span class='ar' dir='rtl'>{s.name_ar}</span>\n\n"
            f"**Role:** {s.role}  \n**Age:** {s.age}  \n**Speaks:** {DIALECTS[s.dialect]['label']}")


def _status_md(game: Game | None) -> str:
    q = len(game.history) if game else 0
    c = len(game.notebook) if game else 0
    g = len(game.overheard) if game else 0
    nxt = ""
    if game and config.GOSSIP_EVERY > 0:
        left = config.GOSSIP_EVERY - (q % config.GOSSIP_EVERY)
        nxt = f" · next gossip in {left} question{'s' if left != 1 else ''}"
    return f"Questions asked: {q} · Clues found: {c} of {TOTAL_CLUES} · Conversations overheard: {g}{nxt}"


def _notebook_md(game: Game | None) -> str:
    if not game or not game.notebook:
        return "_No clues yet. Question the suspects; clues they reveal are recorded here automatically._"
    items = "\n".join(f"{i}. {t}" for i, t in enumerate(game.notebook.values(), 1))
    return f"**{len(game.notebook)} clues found**\n\n{items}"


def _overheard_md(game: Game | None, english: bool) -> str:
    if not game or not game.overheard:
        return (f"_Every {config.GOSSIP_EVERY} questions, two suspects meet in the alley and talk. "
                "What you overhear appears here, newest first._")
    parts = []
    for g in reversed(game.overheard):
        lines = [f"**{SHORT[g.a]} and {SHORT[g.b]}, in the alley**"]
        for sid, ar, en in g.lines:
            lines.append(f"**{SHORT[sid]}:** {ar}")
            if english and en:
                lines.append(f"_{en}_")
        parts.append("\n\n".join(lines))
    return "\n\n---\n\n".join(parts)


def _reply_md(sid: str, ar: str, en: str, english: bool) -> str:
    text = f"**{CASE.suspects[sid].name}**\n\n{ar}"
    if english and en:
        text += f"\n\n_{en}_"
    return text


def _render_chat(game: Game | None, english: bool) -> list[dict]:
    chat: list[dict] = []
    for ex in (game.history if game else []):
        chat.append({"role": "user", "content": f"**To {SHORT[ex.suspect]}:** {ex.question}"})
        chat.append({"role": "assistant", "content": _reply_md(ex.suspect, ex.reply, ex.english, english)})
    return chat


# ---------- events ----------

def new_game(english: bool):
    game = Game(hardened=True)
    return (game, _render_chat(game, english), _notebook_md(game), _overheard_md(game, english),
            _status_md(game), "", "")


def ask(game: Game | None, suspect: str, question: str, english: bool):
    question = (question or "").strip()
    game = game or Game(hardened=True)
    if not question:
        gr.Warning("Type a question or click one of the suggestions.")
    elif not suspect:
        gr.Warning("Choose a suspect first.")
    else:
        try:
            _, gossip = game.ask(suspect, question)
        except Exception as exc:  # noqa: BLE001 - show any model or key error in the UI
            raise gr.Error(f"The model call failed, please try again. ({exc})") from exc
        if gossip:
            gr.Info(f"You overheard {SHORT[gossip.a]} and {SHORT[gossip.b]} talking. See the Overheard tab.")
        question = ""
    return (game, _render_chat(game, english), _notebook_md(game), _overheard_md(game, english),
            _status_md(game), question)


def toggle_english(game: Game | None, english: bool):
    return _render_chat(game, english), _overheard_md(game, english)


def accuse(game: Game | None, suspect: str, reasoning: str):
    if not game or not game.history:
        gr.Warning("Question some suspects before you accuse anyone.")
        return ""
    if not suspect:
        gr.Warning("Choose who you are accusing.")
        return ""
    try:
        r = game.accuse(suspect, reasoning)
    except Exception as exc:  # noqa: BLE001
        raise gr.Error(f"The model call failed, please try again. ({exc})") from exc
    head = "Case solved" if r["correct_culprit"] else "Not quite"
    return (f"## {head} · score {r.get('score', '?')}/100\n\n{r.get('verdict_en', '')}\n\n"
            f"<div class='ar' dir='rtl'>{r.get('verdict_ar', '')}</div>")


# ---------- layout ----------

with gr.Blocks(title="Sirr al-Balad: An Arabic Multi-Agent Mystery") as demo:
    game_state = gr.State(None)

    gr.Markdown(
        f"# Sirr al-Balad · سرّ البلد\n**{CASE.title}.** Every suspect is a separate AI agent with its own "
        f"memory, secrets and Arabic dialect. Model: `{config.provider_settings()['model']}`.",
        elem_id="title",
    )
    gr.Markdown("**How to play:** 1. Read the case file. 2. Choose a suspect. 3. Ask questions in Arabic or "
                "English, or click a suggestion. 4. Use the clues in your notebook to confront them. "
                "5. When you are sure, make your accusation.", elem_id="steps")
    status = gr.Markdown(_status_md(None), elem_id="status")

    with gr.Row(equal_height=False):
        # Left: case, suspects, notebook
        with gr.Column(scale=3, min_width=280):
            with gr.Tabs():
                with gr.Tab("Suspects"):
                    suspect = gr.Radio(SUSPECT_CHOICES, value="kareem", label="Who are you questioning?")
                    card = gr.Markdown(_card_md("kareem"), elem_id="card")
                with gr.Tab("Case file"):
                    gr.Markdown(CASE.brief)
                    gr.Markdown(f"<div class='ar' dir='rtl'>{CASE.brief_ar}</div>")
                with gr.Tab("Notebook"):
                    notebook = gr.Markdown(_notebook_md(None), elem_id="notebook")

        # Centre: interrogation
        with gr.Column(scale=5, min_width=380):
            chat = gr.Chatbot(label="Interrogation room", height=470, show_label=True)
            with gr.Row(elem_classes="quick"):
                quick = [gr.Button(q, size="sm") for q in QUICK_QUESTIONS]
            question = gr.Textbox(label="Your question", lines=2, show_label=False,
                                  placeholder="Ask in Arabic or English, then press Enter")
            with gr.Row():
                ask_btn = gr.Button("Ask", variant="primary", scale=3)
                english = gr.Checkbox(label="English translations", value=True, scale=2)
                reset_btn = gr.Button("New game", scale=1)

        # Right: overheard and accusation
        with gr.Column(scale=3, min_width=280):
            with gr.Tabs():
                with gr.Tab("Overheard"):
                    overheard = gr.Markdown(_overheard_md(None, True), elem_id="overheard")
                with gr.Tab("Accuse"):
                    accused = gr.Radio(SUSPECT_CHOICES, label="Who took the oud?")
                    reasoning = gr.Textbox(label="Motive and evidence", lines=5,
                                           placeholder="Why did they do it, and which clues prove it?")
                    accuse_btn = gr.Button("Make accusation", variant="primary")
                    verdict = gr.Markdown(elem_id="verdict")

    suspect.change(_card_md, suspect, card)
    for b, q in zip(quick, QUICK_QUESTIONS):
        b.click(lambda q=q: q, None, question)
    ask_io = dict(inputs=[game_state, suspect, question, english],
                  outputs=[game_state, chat, notebook, overheard, status, question])
    ask_btn.click(ask, **ask_io)
    question.submit(ask, **ask_io)
    english.change(toggle_english, [game_state, english], [chat, overheard])
    reset_btn.click(new_game, english, [game_state, chat, notebook, overheard, status, question, verdict])
    accuse_btn.click(accuse, [game_state, accused, reasoning], verdict)


if __name__ == "__main__":
    demo.launch(css=CSS, theme=THEME, js=FORCE_LIGHT)
