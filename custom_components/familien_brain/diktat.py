"""Diktieren über die Spracheingabe der Home-Assistant-App.

Über http sperrt der Browser das Mikrofon, die App selbst darf es benutzen. Die Seite öffnet deshalb deren Sprachassistenten mit einem
Assistenten, dessen Gesprächspartner das Familien Brain ist. Was dort ankommt, geht an die Seite zurück, die gefragt hat.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
import time
from typing import Any, Literal

from homeassistant.components import conversation
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import intent

DAUER = 300


@dataclass
class Wunsch:
    """Ein Feld, das auf Text wartet."""

    kennung: str
    bis: float
    texte: list[str] = field(default_factory=list)
    melde: Callable[[dict[str, Any]], None] | None = None


class Diktat(conversation.AbstractConversationAgent):
    """Nimmt Gesprochenes an und reicht es unverändert weiter."""

    def __init__(self) -> None:
        """Noch wartet niemand."""
        self._wuensche: dict[str, Wunsch] = {}

    @property
    def supported_languages(self) -> list[str] | Literal["*"]:
        """Der Text wird nur weitergereicht."""
        return "*"

    @callback
    def warte(self, person: str, kennung: str, melde: Callable[[dict[str, Any]], None]) -> Callable[[], None]:
        """Die Seite wartet auf Text. Meldet sie sich nach einem Abbruch erneut, bekommt sie alles seit dem Antippen noch einmal, mit Nummern."""
        w = self._wuensche.get(person)
        if w is None or w.kennung != kennung:
            w = self._wuensche[person] = Wunsch(kennung, time.monotonic() + DAUER)
        w.melde = melde
        for n, t in enumerate(w.texte):
            melde({"nr": n, "text": t})

        @callback
        def ab() -> None:
            if w.melde is melde:
                w.melde = None

        return ab

    async def async_process(self, user_input: conversation.ConversationInput) -> conversation.ConversationResult:
        """Text an die wartende Seite derselben Person geben."""
        w = self._wuensche.get(user_input.context.user_id or "")
        text = user_input.text.strip()
        if w is None or w.bis < time.monotonic():
            satz = "Tippe zuerst im Familien Brain auf das Mikrofon."
        else:
            w.bis = time.monotonic() + DAUER
            w.texte.append(text)
            if w.melde:
                w.melde({"nr": len(w.texte) - 1, "text": text})
            satz = "Steht im Familien Brain. Du kannst das hier schließen."
        r = intent.IntentResponse(language=user_input.language)
        r.async_set_speech(satz)
        return conversation.ConversationResult(response=r, conversation_id=user_input.conversation_id)


@callback
def starte(hass: HomeAssistant, entry: ConfigEntry) -> Diktat:
    """Als Gesprächspartner anmelden, bis die Integration anhält."""
    d = Diktat()
    conversation.async_set_agent(hass, entry, d)
    entry.async_on_unload(lambda: conversation.async_unset_agent(hass, entry))
    return d
