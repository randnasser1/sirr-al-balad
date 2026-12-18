"""Load a case file: the ground truth the agents and the evaluation share."""

from __future__ import annotations

import json
import pathlib
from dataclasses import dataclass, field

from . import config


@dataclass
class Suspect:
    id: str
    name: str
    name_ar: str
    age: int
    role: str
    dialect: str
    personality: str
    knows: list[str]
    reveals: dict[str, str]
    lies: str
    # Shown in the game, never sent to the model unless noted.
    origin: str = ""  # also in the suspect's prompt
    origin_ar: str = ""
    role_ar: str = ""
    greeting: str = ""
    greeting_en: str = ""
    ask: list[dict] = field(default_factory=list)  # suggested questions in the suspect's dialect
    leads: list[dict] = field(default_factory=list)  # questions unlocked by clues in the notebook


@dataclass
class Case:
    id: str
    title: str
    title_ar: str
    setting: str
    brief: str
    brief_ar: str
    public_facts: list[str]
    clues: dict[str, str]
    solution: dict
    suspects: dict[str, Suspect] = field(default_factory=dict)
    motives: list[dict] = field(default_factory=list)
    clues_ar: dict[str, str] = field(default_factory=dict)  # the game's Arabic interface

    def owner_of(self, clue_id: str) -> str | None:
        for sid, s in self.suspects.items():
            if clue_id in s.reveals:
                return sid
        return None


def load_case(path: pathlib.Path | str = config.CASE_PATH) -> Case:
    data = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    suspects = {sid: Suspect(id=sid, **s) for sid, s in data.pop("suspects").items()}
    return Case(**data, suspects=suspects)
