"""ASCII radar: a rotating sweep with device 'blips'.

Terminal cells are ~2x taller than wide, so x distances are divided by 2
to keep the circle round.
"""
from __future__ import annotations

import math

from rich.text import Text
from textual.widget import Widget

TWO_PI = 2 * math.pi


class Radar(Widget):
    DEFAULT_CSS = "Radar { height: 21; width: 100%; }"

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.sweep = 0.0
        self.speed = 0.16          # radians per frame
        self.blips: dict[str, tuple[float, float, str]] = {}  # ip -> (angle, radius 0..1, kind)

    def on_mount(self) -> None:
        self.set_interval(1 / 20, self._tick)

    def _tick(self) -> None:
        self.sweep = (self.sweep + self.speed) % TWO_PI
        self.refresh()

    def set_scanning(self, scanning: bool) -> None:
        self.speed = 0.16 if scanning else 0.05

    def add_blip(self, ip: str, last_octet: int, kind: str) -> None:
        """kind: self | gateway | trusted | unknown. Position is derived from the IP."""
        angle = (last_octet / 255) * TWO_PI
        radius = 0.30 + 0.62 * ((last_octet * 37) % 100) / 100
        if kind == "gateway":
            radius = 0.12
        self.blips[ip] = (angle, radius, kind)

    def clear(self) -> None:
        self.blips.clear()

    def render(self) -> Text:
        w, h = self.size.width, self.size.height
        cx, cy = w // 2, h // 2
        R = max(min(cy - 1, (w // 2 - 2) / 2), 2)

        # blip lookup by cell
        cells: dict[tuple[int, int], tuple[float, str]] = {}
        for angle, radius, kind in self.blips.values():
            x = round(cx + math.cos(angle) * radius * R * 2)
            y = round(cy + math.sin(angle) * radius * R)
            cells[(x, y)] = (angle, kind)

        out = Text(no_wrap=True, overflow="crop")
        for y in range(h):
            for x in range(w):
                nx, ny = (x - cx) / 2.0, float(y - cy)
                dist = math.hypot(nx, ny)
                if (x, y) in cells:
                    angle, kind = cells[(x, y)]
                    lit = (self.sweep - angle) % TWO_PI < 1.2
                    out.append(*_blip(kind, lit))
                    continue
                if dist > R + 0.5:
                    out.append(" ")
                    continue
                if x == cx and y == cy:
                    out.append("+", style="bold #39ff14")
                    continue
                trail = (self.sweep - math.atan2(ny, nx)) % TWO_PI
                if trail < 0.12:
                    out.append("█", style="#39ff14")
                elif trail < 0.35:
                    out.append("▓", style="#22b80c")
                elif trail < 0.7:
                    out.append("▒", style="#13700a")
                elif abs(dist - R) < 0.55:
                    out.append("·", style="#1fa30b")
                elif abs(dist - R * 0.66) < 0.45 or abs(dist - R * 0.33) < 0.45:
                    out.append("·", style="#0d4f06")
                elif x == cx or y == cy:
                    out.append("·", style="#0b3f05")
                else:
                    out.append(" ")
            if y < h - 1:
                out.append("\n")
        return out


def _blip(kind: str, lit: bool) -> tuple[str, str]:
    colors = {"self": "#00e5ff", "gateway": "#ffd400", "trusted": "#39ff14", "unknown": "#ff3355"}
    color = colors.get(kind, "#ffffff")
    return ("◉" if lit else "●", f"bold {color}" if lit else color)
