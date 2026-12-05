"""Reusable screens: matrix boot intro + legal/ethics warning."""
from __future__ import annotations

import random

from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding
from textual.screen import ModalScreen, Screen
from textual.widgets import Static

from .matrix import MatrixRain

BOX_CSS = """
#box {
    layer: top;
    width: auto;
    height: auto;
    padding: 1 4;
    background: #000000 90%;
    border: heavy #39ff14;
    color: #39ff14;
}
"""


class IntroScreen(Screen[bool]):
    """Matrix rain, then a logo box that 'types' boot lines. Any key skips."""

    CSS = """
    IntroScreen { layers: base top; align: center middle; background: #000000; }
    """ + BOX_CSS

    def __init__(self, logo: str, boot_lines: list[str], rain_seconds: float = 2.0) -> None:
        super().__init__()
        self.logo = logo
        self.boot_lines = boot_lines
        self.rain_seconds = rain_seconds
        self._typed = ""
        self._full = "\n".join(boot_lines)
        self._pos = 0
        self._timer = None
        self._done = False

    def compose(self) -> ComposeResult:
        yield MatrixRain(density=0.6)
        box = Static(id="box")
        box.display = False
        yield box

    def on_mount(self) -> None:
        self.set_timer(self.rain_seconds, self._show_box)

    def _show_box(self) -> None:
        box = self.query_one("#box", Static)
        box.display = True
        self._render_box()
        self._timer = self.set_interval(0.018, self._type_char)

    def _type_char(self) -> None:
        if self._pos >= len(self._full):
            if self._timer:
                self._timer.stop()
            self.set_timer(1.2, self._finish)
            return
        self._pos += 1
        self._render_box(cursor=True)

    def _render_box(self, cursor: bool = False) -> None:
        t = Text(self.logo, style="bold #39ff14")
        t.append("\n\n")
        typed = self._full[: self._pos]
        for line in typed.split("\n"):
            style = "bold #ff3355" if "WARN" in line else "#9dff8a"
            t.append(line, style=style)
            t.append("\n")
        if cursor:
            t.append("█", style="blink #39ff14")
        self.query_one("#box", Static).update(t)

    def _finish(self) -> None:
        # Note: don't *return* dismiss()'s awaitable from a handler/timer.
        if not self._done:
            self._done = True
            self.dismiss(True)

    def on_key(self) -> None:
        self._finish()


class WarningScreen(Screen[bool]):
    """Ethics notice. Y = continue, Q/Esc = quit."""

    BINDINGS = [
        Binding("y", "accept", "I understand"),
        Binding("q,escape", "decline", "Quit"),
    ]
    CSS = """
    WarningScreen { layers: base top; align: center middle; background: #000000; }
    """ + BOX_CSS.replace("#39ff14", "#ff3355", 2)

    def __init__(self, lines: list[str]) -> None:
        super().__init__()
        self.lines = lines

    def compose(self) -> ComposeResult:
        yield MatrixRain(density=0.25)
        t = Text("⚠  LEGAL & ETHICS NOTICE  ⚠\n\n", style="bold #ff3355")
        for line in self.lines:
            t.append(line + "\n", style="#ffd6dc")
        t.append("\n[Y] I understand and this is MY network     [Q] Quit", style="bold #39ff14")
        yield Static(t, id="box")

    def action_accept(self) -> None:
        self.dismiss(True)

    def action_decline(self) -> None:
        self.dismiss(False)


GLITCH = "#$%&@!?/\\|<>=+*01"


class AlertScreen(ModalScreen[None]):
    """Red glitching alert popup. Any key closes it; it also closes by itself."""

    CSS = """
    AlertScreen { align: center middle; background: #000000 60%; }
    #alertbox {
        width: 72; height: auto; padding: 1 3;
        border: heavy #ff3355; background: #140006;
    }
    """

    def __init__(self, title: str, subtitle: str, lines: list[str], seconds: float = 7.0) -> None:
        super().__init__()
        self.title_text, self.subtitle, self.lines, self.seconds = title, subtitle, lines, seconds
        self._frame = 0
        self._typed = 0
        self._body = "\n".join(lines)
        self._closed = False

    def compose(self) -> ComposeResult:
        yield Static(id="alertbox")

    def on_mount(self) -> None:
        self.set_interval(0.05, self._tick)
        self.set_timer(self.seconds, self._close)

    def _tick(self) -> None:
        self._frame += 1
        if self._frame > 14:  # after the glitch, type the body
            self._typed = min(len(self._body), self._typed + 3)
        self._draw()

    def _draw(self) -> None:
        t = Text(justify="center")
        if self._frame <= 14:  # glitch phase: scrambled, flickering title
            for ch in self.title_text:
                if ch != " " and random.random() < 0.45:
                    t.append(random.choice(GLITCH), style=random.choice(["bold #ff3355", "bold #ffffff", "bold #00e5ff"]))
                else:
                    t.append(ch, style="bold #ff3355")
        else:
            flash = (self._frame // 6) % 2 == 0
            t.append(f"  {self.title_text}  ", style="bold #000000 on #ff3355" if flash else "bold #ff3355")
        t.append("\n" + self.subtitle + "\n\n", style="#ffd6dc")
        body = Text(self._body[: self._typed], style="#ffe9a3", justify="left")
        if self._typed < len(self._body):
            body.append("█", style="#ff3355")
        out = Text()
        out.append_text(t)
        out.append_text(body)
        out.append("\n\n[any key] close", style="dim #ff8899")
        self.query_one("#alertbox", Static).update(out)

    def _close(self) -> None:
        if not self._closed:
            self._closed = True
            self.dismiss(None)

    def on_key(self) -> None:
        self._close()
