"""Network map: the router on top, every device hanging off it.
A bright 'packet' runs along each wire so the map looks alive."""
from __future__ import annotations

from dataclasses import dataclass

from rich.text import Text
from textual.widget import Widget

COLORS = {"self": "#00e5ff", "gateway": "#ffd400", "trusted": "#39ff14",
          "unknown": "#ff3355", "offline": "#555555"}
WIRE = 9


@dataclass
class MapRow:
    ip: str
    dtype: str
    kind: str      # self | gateway | trusted | unknown | offline
    label: str


class NetMap(Widget):
    DEFAULT_CSS = "NetMap { height: 21; width: 100%; }"

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.rows: list[MapRow] = []
        self.phase = 0

    def on_mount(self) -> None:
        self.set_interval(0.09, self._tick)

    def _tick(self) -> None:
        self.phase += 1
        if self.display:
            self.refresh()

    def set_rows(self, rows: list[MapRow]) -> None:
        self.rows = rows
        self.refresh()

    def render(self) -> Text:
        out = Text(no_wrap=True, overflow="crop")
        router = next((r for r in self.rows if r.kind == "gateway"), None)
        out.append(" ◉ ", style="bold #ffd400")
        out.append(f"ROUTER  {router.ip if router else '?'}\n", style="bold #ffd400")
        out.append(" │\n", style="#1fa30b")
        others = [r for r in self.rows if r.kind != "gateway"]
        room = max(self.size.height - 3, 1)
        shown = others if len(others) <= room else others[: room - 1]
        for i, r in enumerate(shown):
            last = i == len(shown) - 1 and len(shown) == len(others)
            color = COLORS.get(r.kind, "#ffffff")
            out.append(" └" if last else " ├", style="#1fa30b")
            pulse = (self.phase + i * 4) % (WIRE + 6)
            for x in range(WIRE):
                if r.kind == "offline":
                    out.append("┄", style="#333333")
                elif x == pulse:
                    out.append("●", style=f"bold {color}")
                else:
                    out.append("─", style="#1fa30b")
            out.append(" ● ", style=f"bold {color}")
            octet = "." + r.ip.rsplit(".", 1)[-1]
            out.append(f"{octet:<5}", style="bold #e8ffe8")
            out.append(f"{r.dtype:<8}", style="#9dff8a")
            out.append(f"{r.label}\n", style=color)
        if len(shown) < len(others):
            out.append(f" └ … +{len(others) - len(shown)} more\n", style="#1fa30b")
        return out
