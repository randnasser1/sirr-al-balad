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
SUSPECT_CHOICES = [(f"{s.name}  ·  {s.role}", sid) for sid, s in CASE.suspects.items()]

CSS = """
.message, .message p, #notebook, #overheard, #verdict { unicode-bidi: plaintext; text-align: start; }
#title h1 { margin-bottom: 0; }
#notebook, #overheard { border-left: 3px solid #1f3a68; padding-left: 12px; }
.ar { font-size: 1.08em; }
"""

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


def _suspects_md() -> str:
    rows = ["| Suspect | Role | Speaks |", "|---|---|---|"]
    for s in CASE.suspects.values():
        rows.append(f"| **{s.name}** ({s.name_ar}) | {s.role} | {DIALECTS[s.dialect]['label']} |")
    return "\n".join(rows)


def _notebook_md(game: Game | None) -> str:
    if not game or not game.notebook:
        return "### Notebook\n_No clues yet. Question the suspects._"
    items = "\n".join(f"{i}. {t}" for i, t in enumerate(game.notebook.values(), 1))
    return f"### Notebook ({len(game.notebook)} clues)\n{items}"


def _overheard_md(game: Game | None, english: bool) -> str:
    if not game or not game.overheard:
        return "### Overheard\n_Every few questions, two suspects talk in the alley. You'll hear it here._"
    parts = ["### Overheard"]
    for g in reversed(game.overheard):
        names = f"{CASE.suspects[g.a].name.split()[0]} and {CASE.suspects[g.b].name.split()[0]}"
        lines = [f"**{names}, in the alley**"]
        for sid, ar, en in g.lines:
            lines.append(f"**{CASE.suspects[sid].name.split()[0]}:** {ar}")
            if english and en:
                lines.append(f"_{en}_")
        parts.append("\n\n".join(lines))
    return "\n\n---\n\n".join(parts)


def _render_reply(sid: str, ar: str, en: str, english: bool) -> str:
    text = f"**{CASE.suspects[sid].name}**\n\n{ar}"
    if english and en:
        text += f"\n\n_{en}_"
    return text


def new_game():
    return Game(), [], _notebook_md(None), _overheard_md(None, True), "", ""


def ask(game: Game | None, chat: list, suspect: str, question: str, english: bool):
    question = (question or "").strip()
    game = game or Game()
    if not question:
        gr.Warning("Type a question first.")
        return game, chat, _notebook_md(game), _overheard_md(game, english), question
    if not suspect:
        gr.Warning("Pick a suspect to question.")
        return game, chat, _notebook_md(game), _overheard_md(game, english), question
    try:
        ex, _ = game.ask(suspect, question)
    except Exception as exc:  # noqa: BLE001 - show any model or key error in the UI
        raise gr.Error(f"The model call failed: {exc}") from exc
    chat = chat + [
        {"role": "user", "content": f"**To {CASE.suspects[suspect].name.split()[0]}:** {question}"},
        {"role": "assistant", "content": _render_reply(suspect, ex.reply, ex.english, english)},
    ]
    return game, chat, _notebook_md(game), _overheard_md(game, english), ""


def accuse(game: Game | None, suspect: str, reasoning: str):
    if not game or not game.history:
        gr.Warning("Question some suspects before you accuse anyone.")
        return ""
    if not suspect:
        gr.Warning("Choose who you are accusing.")
        return ""
    r = game.accuse(suspect, reasoning)
    head = "Case solved" if r["correct_culprit"] else "Wrong suspect"
    return (f"## {head} · score {r.get('score', '?')}/100\n\n{r.get('verdict_en', '')}\n\n"
            f"<div class='ar' dir='rtl'>{r.get('verdict_ar', '')}</div>")


with gr.Blocks(title="Sirr al-Balad: An Arabic Multi-Agent Mystery") as demo:
    game_state = gr.State(None)
    gr.Markdown(
        f"# Sirr al-Balad · سرّ البلد\n"
        f"**{CASE.title} · {CASE.title_ar}.** An interactive mystery in which every suspect is a separate "
        f"LLM agent with its own memory, secrets and Arabic dialect. Model: `{config.provider_settings()['model']}`.",
        elem_id="title",
    )
    with gr.Row():
        with gr.Column(scale=3):
            with gr.Accordion("Case brief", open=True):
                gr.Markdown(CASE.brief)
                gr.Markdown(f"<div class='ar' dir='rtl'>{CASE.brief_ar}</div>")
                gr.Markdown(_suspects_md())
            notebook = gr.Markdown(_notebook_md(None), elem_id="notebook")
        with gr.Column(scale=5):
            chat = gr.Chatbot(label="Interrogation room", height=520)
            with gr.Row():
                suspect = gr.Dropdown(SUSPECT_CHOICES, label="Question", value="kareem", scale=2)
                english = gr.Checkbox(label="Show English translations", value=True, scale=1)
            question = gr.Textbox(label="Your question (Arabic or English)", lines=2,
                                  placeholder="Where were you on Thursday night?  /  وين كنت ليلة الخميس؟")
            with gr.Row():
                ask_btn = gr.Button("Ask", variant="primary")
                reset_btn = gr.Button("New game")
        with gr.Column(scale=3):
            overheard = gr.Markdown(_overheard_md(None, True), elem_id="overheard")
            with gr.Accordion("Make an accusation", open=False):
                accused = gr.Dropdown(SUSPECT_CHOICES, label="Who took the oud?")
                reasoning = gr.Textbox(label="Motive and evidence", lines=4)
                accuse_btn = gr.Button("Accuse", variant="primary")
            verdict = gr.Markdown(elem_id="verdict")

    io = [game_state, chat, suspect, question, english]
    outs = [game_state, chat, notebook, overheard, question]
    ask_btn.click(ask, io, outs)
    question.submit(ask, io, outs)
    reset_btn.click(new_game, None, [game_state, chat, notebook, overheard, question, verdict])
    accuse_btn.click(accuse, [game_state, accused, reasoning], verdict)


if __name__ == "__main__":
    demo.launch(css=CSS, theme=THEME)
