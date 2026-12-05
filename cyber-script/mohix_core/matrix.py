"""Matrix 'digital rain' widget for Textual.

How it works:
  - Every terminal column gets one "drop" with a head position and a tail length.
  - A timer moves every head down one row ~20 times per second.
  - render() turns that state into a Rich Text: bright head, fading green tail.
"""
from __future__ import annotations

import random
from dataclasses import dataclass

from rich.text import Text
from textual.widget import Widget

# Half-width katakana + digits: all single-cell wide, so columns stay aligned.
GLYPHS = "ｱｲｳｴｵｶｷｸｹｺｻｼｽｾｿﾀﾁﾂﾃﾄﾅﾆﾇﾈﾉﾊﾋﾌﾍﾎﾏﾐﾑﾒﾓﾔﾕﾖﾗﾘﾙﾚﾛﾜﾝ0123456789:.=*+<>"
TAIL_STYLES = ["bold #e8ffe8", "bold #39ff14", "#2bd40f", "#1fa30b", "#147008", "#0b4004"]


@dataclass
class Drop:
    head: float
    speed: float
    length: int


class MatrixRain(Widget):
    """Full-size animated matrix rain. Set `density` (0..1) for how many columns rain."""

    DEFAULT_CSS = """
    MatrixRain { width: 100%; height: 100%; background: #000000; }
    """

    def __init__(self, density: float = 0.55, fps: int = 20, **kwargs) -> None:
        super().__init__(**kwargs)
        self.density = density
        self.fps = fps
        self._drops: list[Drop | None] = []

    def on_mount(self) -> None:
        self.set_interval(1 / self.fps, self._tick)

    def _new_drop(self, height: int, start_above: bool = True) -> Drop | None:
        if random.random() > self.density:
            return None
        head = -random.randint(0, height) if start_above else random.randint(0, height)
        return Drop(head=head, speed=random.uniform(0.4, 1.2), length=random.randint(5, 18))

    def _ensure_columns(self) -> None:
        w, h = self.size.width, max(self.size.height, 1)
        if len(self._drops) != w:
            self._drops = [self._new_drop(h, start_above=False) for _ in range(w)]

    def _tick(self) -> None:
        self._ensure_columns()
        h = self.size.height
        for i, d in enumerate(self._drops):
            if d is None:
                if random.random() < 0.01:  # empty columns occasionally start raining
                    self._drops[i] = self._new_drop(h)
                continue
            d.head += d.speed
            if d.head - d.length > h:  # tail left the screen -> respawn
                self._drops[i] = self._new_drop(h)
        self.refresh()

    def render(self) -> Text:
        self._ensure_columns()
        w, h = self.size.width, self.size.height
        out = Text(no_wrap=True, overflow="crop")
        for row in range(h):
            for col in range(w):
                d = self._drops[col]
                if d is None:
                    out.append(" ")
                    continue
                dist = int(d.head) - row
                if 0 <= dist < d.length:
                    idx = min(dist * len(TAIL_STYLES) // d.length, len(TAIL_STYLES) - 1)
                    out.append(random.choice(GLYPHS), style=TAIL_STYLES[idx])
                else:
                    out.append(" ")
            if row < h - 1:
                out.append("\n")
        return out
