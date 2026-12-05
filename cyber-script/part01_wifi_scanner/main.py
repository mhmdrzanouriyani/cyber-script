"""MOHIX NET SCANNER — Part 01: "Who is on my Wi-Fi?"

Run (as Administrator on Windows):
    python main.py            real scan of YOUR network
    python main.py --demo     fake devices, safe for recording / no admin needed
    python main.py --watch    keep watching: alarm when a new device joins
    python main.py --fast     skip the dramatic pauses
    python main.py --no-intro skip matrix intro
    python main.py --mute     no sound effects
    python main.py --cidr 192.168.0.0/24   scan a specific range of your own network
"""
from __future__ import annotations

import argparse
import ipaddress
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # find mohix_core

from rich.text import Text
from textual import work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import DataTable, Digits, Footer, ProgressBar, RichLog, Static

from mohix_core import AlertScreen, IntroScreen, Sound, WarningScreen
from netmap import MapRow, NetMap
from radar import Radar
import scanner as sc

WATCH_INTERVAL = 30  # seconds between scans in watch mode

LOGO = r"""
███╗   ███╗ ██████╗ ██╗  ██╗██╗██╗  ██╗
████╗ ████║██╔═══██╗██║  ██║██║╚██╗██╔╝
██╔████╔██║██║   ██║███████║██║ ╚███╔╝
██║╚██╔╝██║██║   ██║██╔══██║██║ ██╔██╗
██║ ╚═╝ ██║╚██████╔╝██║  ██║██║██╔╝ ██╗
╚═╝     ╚═╝ ╚═════╝ ╚═╝  ╚═╝╚═╝╚═╝  ╚═╝
      N E T   S C A N N E R   v1.1
   PART 01 // WHO IS ON MY WI-FI?"""

BOOT = [
    "[ OK ] Loading packet engine (scapy)",
    "[ OK ] ARP module ready",
    "[ OK ] OUI vendor database loaded",
    "[ OK ] Radar online",
    "[WARN] Authorized use only: your own network",
    "> READY.",
]

WARNING = [
    "This tool scans ONLY the local network you are connected to.",
    "Scanning networks you don't own, or don't have written",
    "permission to test, can be illegal in many countries.",
    "Use it on your home Wi-Fi or a lab you control.",
]

LOG_STYLES = {
    ">": ("[>]", "bold #00e5ff"),
    "learn": ("[LEARN]", "bold #ffd400"),
    "ok": ("[✓]", "bold #39ff14"),
    "warn": ("[!]", "bold #ff3355"),
}
KIND_STYLE = {
    "self": ("YOU", "#00e5ff"), "gateway": ("ROUTER", "#ffd400"),
    "trusted": ("TRUSTED", "#39ff14"), "unknown": ("UNKNOWN", "#ff3355"),
    "offline": ("OFFLINE", "#666666"),
}
TYPE_COLORS = {"PHONE": "#ff9de2", "PC": "#00e5ff", "TV": "#c58bff", "TABLET": "#ff9de2",
               "ROUTER": "#ffd400", "IOT": "#7fffd4", "PRINTER": "#cccccc",
               "CONSOLE": "#ff8c42", "NETWORK": "#ffd400", "DEVICE": "#9dff8a"}


def mask_mac(mac: str, masked: bool) -> str:
    return mac[:8] + ":xx:xx:xx" if masked else mac


def rtt_text(rtt: float | None) -> Text:
    bars = sc.signal_bars(rtt)
    color = {4: "#39ff14", 3: "#9dff8a", 2: "#ffd400", 1: "#ff8c42", 0: "#555555"}[bars]
    t = Text("▂▄▆█"[:bars], style=color)
    t.append("▂▄▆█"[bars:], style="#1a3a12")
    t.append(f" {rtt:>4.0f}ms" if rtt is not None else "    -  ", style="#c8ffc0")
    return t


class DetailScreen(ModalScreen[None]):
    """Device dossier + a short lesson about what each field means."""

    BINDINGS = [Binding("escape,enter,q,space", "close", "Close")]
    CSS = """
    DetailScreen { align: center middle; background: #000000 60%; }
    #dossier { width: 78; height: auto; padding: 1 3; border: heavy #39ff14; background: #020c02; }
    """

    def __init__(self, d: sc.Device, kind: str, masked: bool) -> None:
        super().__init__()
        self.d, self.kind, self.masked = d, kind, masked

    def compose(self) -> ComposeResult:
        d = self.d
        label, color = KIND_STYLE[self.kind]
        t = Text(f"DEVICE DOSSIER // {d.ip}\n\n", style="bold #39ff14")
        host = (d.hostname[:3] + "******") if (self.masked and d.hostname) else (d.hostname or "-")
        rows = [
            ("STATUS", label), ("TYPE", d.dtype), ("IP", d.ip),
            ("MAC", mask_mac(d.mac, self.masked)), ("VENDOR", d.vendor), ("HOSTNAME", host),
            ("RTT", f"{d.rtt_ms:.1f} ms" if d.rtt_ms is not None else "-"),
            ("FIRST SEEN", d.first_seen or "-"),
        ]
        for k, v in rows:
            t.append(f"{k:<11}", style="#1fa30b")
            t.append(f"{v}\n", style=f"bold {color}" if k == "STATUS" else "bold #e8ffe8")
        t.append("\n[LEARN]\n", style="bold #ffd400")
        for line in self._lessons():
            t.append(f"• {line}\n", style="#ffe9a3")
        t.append("\n[Esc] close", style="dim #9dff8a")
        yield Static(t, id="dossier")

    def _lessons(self) -> list[str]:
        d, out = self.d, []
        if d.random_mac:
            out.append("Random 'private' MAC: the 2nd hex digit is 2/6/A/E. Phones invent a new "
                       "MAC per Wi-Fi network so they can't be tracked. That's why the vendor is hidden.")
        else:
            out.append(f"OUI: the first 3 bytes ({d.mac[:8]}) are assigned to the manufacturer. "
                       f"That's how we know it's {d.vendor}.")
        out.append("RTT = how long the device took to answer our ARP request. "
                   "Sleeping phones answer slowly (100ms+), wired devices in a few ms.")
        if d.is_gateway:
            out.append("This is your router (gateway): all internet traffic passes through it.")
        elif self.kind == "unknown":
            out.append("Don't recognize it? Turn devices off one by one and rescan. "
                       "Still a mystery? Change your Wi-Fi password.")
        out.append(f"TYPE '{d.dtype}' is a best guess from hostname, MAC and vendor.")
        return out

    def action_close(self) -> None:
        self.dismiss(None)


class ScannerApp(App):
    TITLE = "MOHIX NET SCANNER"
    CSS = """
    Screen { background: #000000; color: #39ff14; }
    #topbar { height: 4; padding: 0 1; border: heavy #39ff14; }
    #left { width: 54; border: heavy #1fa30b; border-title-color: #39ff14; padding: 0 1; }
    #right { border: heavy #1fa30b; border-title-color: #39ff14; }
    #netmap { display: none; }
    #counter-row { height: 5; margin-top: 1; }
    #count-box { width: 20; height: 5; }
    #count-label { color: #1fa30b; height: 1; }
    #count { color: #39ff14; width: auto; }
    #count.alert { color: #ff3355; }
    #stats { height: 5; padding-left: 2; }
    #progress { margin: 1 0 0 0; }
    ProgressBar Bar > .bar--bar { color: #39ff14; background: #0b3f05; }
    ProgressBar Bar > .bar--complete { color: #39ff14; }
    #legend { height: auto; margin-top: 1; }
    #alert { height: 1; content-align: center middle; text-style: bold; display: none; }
    #alert.show { display: block; color: #ff3355; }
    #alert.show.flash { background: #ff3355; color: #000000; }
    DataTable { height: 1fr; background: #000000; scrollbar-size-horizontal: 0; }
    DataTable > .datatable--header { background: #0b3f05; color: #39ff14; text-style: bold; }
    DataTable > .datatable--cursor { background: #145c0a; }
    #log { height: 12; border-top: heavy #1fa30b; background: #000000; padding: 0 1; }
    Footer { background: #0b3f05; }
    """
    BINDINGS = [
        Binding("r", "rescan", "Rescan"),
        Binding("w", "watch", "Watch mode"),
        Binding("n", "toggle_map", "Radar/Map"),
        Binding("t", "trust", "Trust"),
        Binding("enter", "details", "Details", show=True),
        Binding("m", "mask", "Mask"),
        Binding("s", "sound", "Sound"),
        Binding("q", "quit", "Quit"),
    ]

    def __init__(self, demo: bool, cidr: str | None, intro: bool, fast: bool,
                 watch: bool = False, mute: bool = False) -> None:
        super().__init__()
        self.demo, self.cidr, self.intro = demo, cidr, intro
        self.pace = 0.0 if fast else 1.0
        self.devices: dict[str, sc.Device] = {}
        self.known: dict[str, str] = {} if demo else sc.load_known()
        self.masked = False
        self.scanning = False
        self.scanned_once = False
        self.watching = watch
        self.watch_cycle = 0
        self.next_scan_at: float | None = None
        self.modal_open = False
        self.net: sc.NetInfo | None = None
        self.sound = Sound(enabled=not mute, bell=self._safe_bell)

    # ------------------------------------------------------------ layout
    def compose(self) -> ComposeResult:
        yield Static(id="topbar")
        with Horizontal():
            with Vertical(id="left"):
                yield Radar(id="radar")
                yield NetMap(id="netmap")
                with Horizontal(id="counter-row"):
                    with Vertical(id="count-box"):
                        yield Static("DEVICES FOUND", id="count-label")
                        yield Digits("00", id="count")
                    yield Static(id="stats")
                yield ProgressBar(id="progress", show_eta=False)
                yield Static(self._legend(), id="legend")
            with Vertical(id="right"):
                yield Static(id="alert")
                yield DataTable(id="table", cursor_type="row")
                yield RichLog(id="log", wrap=True, markup=False, highlight=False)
        yield Footer()

    def on_mount(self) -> None:
        self.query_one("#left").border_title = "◉ RADAR"
        self.query_one("#right").border_title = "◉ DEVICES  //  WHAT'S HAPPENING?"
        table = self.query_one(DataTable)
        for label, key, width in [("STATUS", "status", 8), ("TYPE", "type", 8), ("IP ADDRESS", "ip", None),
                                  ("MAC ADDRESS", "mac", None), ("VENDOR", "vendor", None),
                                  ("SIGNAL", "rtt", 11), ("HOSTNAME", "host", None)]:
            table.add_column(label, key=key, width=width)
        self._update_topbar()
        self._update_stats(0, 0)
        self.set_interval(0.5, lambda: self.query_one("#alert").toggle_class("flash"))
        self.set_interval(1.0, self._watch_clock)
        if self.intro:
            self.push_screen(IntroScreen(LOGO, BOOT), callback=lambda _: self._ask_ethics())
        else:
            self._ask_ethics()

    def _ask_ethics(self) -> None:
        self.push_screen(WarningScreen(WARNING), callback=self._after_warning)

    def _after_warning(self, accepted: bool | None) -> None:
        if accepted:
            self.start_scan()
        else:
            self.exit()

    def _safe_bell(self) -> None:
        if threading.current_thread() is threading.main_thread():
            self.bell()
        else:
            self.call_from_thread(self.bell)

    # ------------------------------------------------------------ UI helpers (main thread)
    def _legend(self) -> Text:
        t = Text()
        for label, color in [("YOU", "#00e5ff"), ("ROUTER", "#ffd400"),
                             ("TRUSTED", "#39ff14"), ("UNKNOWN", "#ff3355")]:
            t.append("● ", style=f"bold {color}")
            t.append(f"{label}   ", style=color)
        return t

    def _update_topbar(self, status: str | None = None) -> None:
        if status is not None:
            self._status = status
        status = getattr(self, "_status", "IDLE")
        n = self.net
        t = Text("MOHIX NET SCANNER v1.1", style="bold #39ff14")
        t.append("  //  PART 01: WHO IS ON MY WI-FI?", style="#9dff8a")
        t.append(f"   [{'DEMO' if self.demo else 'LIVE'}]",
                 style="bold #ffd400" if self.demo else "bold #ff3355")
        if self.watching:
            t.append("  [WATCH ON]", style="bold #ff3355")
        t.append("  [SOUND " + ("ON]" if self.sound.enabled else "OFF]"), style="#1fa30b")
        t.append("\n")
        if n:
            for k, v in [("IFACE", n.iface), ("MY IP", n.ip), ("ROUTER", n.gateway), ("RANGE", n.cidr)]:
                t.append(f"{k} ", style="#1fa30b")
                t.append(f"{v}   ", style="bold #e8ffe8")
        t.append("STATUS ", style="#1fa30b")
        t.append(status, style="bold #39ff14" if status == "DONE" else "bold #00e5ff")
        self.query_one("#topbar", Static).update(t)

    def _watch_clock(self) -> None:
        if self.watching and not self.scanning and self.next_scan_at:
            left = max(0, int(self.next_scan_at - time.time()))
            self._update_topbar(f"WATCHING · next scan in {left}s")
            if left == 0 and not self.modal_open:
                self.next_scan_at = None
                self.start_scan(quiet=True)

    def _schedule_watch(self, delay: float = WATCH_INTERVAL) -> None:
        self.next_scan_at = time.time() + delay if self.watching else None

    def _counts(self) -> tuple[int, int]:
        online = [d for d in self.devices.values() if d.online]
        return len(online), sum(1 for d in online if self._kind(d) == "unknown")

    def _update_stats(self, probed: int, total: int, elapsed: float = 0.0) -> None:
        found, unknown = self._counts()
        digits = self.query_one("#count", Digits)
        digits.update(f"{found:02d}")
        digits.set_class(unknown > 0, "alert")
        t = Text()
        for label, value, style in [("PROBED", f"{probed}/{total}", "bold #e8ffe8"),
                                    ("UNKNOWN", str(unknown), "bold #ff3355"),
                                    ("TIME", f"{elapsed:.1f}s", "bold #e8ffe8"),
                                    ("SCANS", str(self.watch_cycle + 1 if self.scanned_once else 0), "bold #e8ffe8")]:
            t.append(f"{label:<9}", style="#1fa30b")
            t.append(value + "\n", style=style)
        self.query_one("#stats", Static).update(t)
        alert = self.query_one("#alert", Static)
        if unknown and not self.scanning:
            alert.update(Text(f"⚠  {unknown} UNKNOWN DEVICE(S)  ⚠   select one: [Enter] details  [T] trust"))
            alert.add_class("show")
        else:
            alert.remove_class("show")

    def log_line(self, kind: str, msg: str) -> None:
        tag, style = LOG_STYLES[kind]
        t = Text(time.strftime("%H:%M:%S "), style="#1a5e10")
        t.append(f"{tag} ", style=style)
        t.append(msg, style="#ffe9a3" if kind == "learn" else "#c8ffc0")
        self.query_one("#log", RichLog).write(t)

    def _kind(self, d: sc.Device) -> str:
        if not d.online:
            return "offline"
        if d.is_self:
            return "self"
        if d.is_gateway:
            return "gateway"
        return "trusted" if d.mac in self.known else "unknown"

    def _cells(self, d: sc.Device) -> dict[str, Text | str]:
        label, color = KIND_STYLE[self._kind(d)]
        host = d.hostname or "-"
        if self.masked and d.hostname:
            host = host[:3] + "*" * 6
        dim = not d.online
        return {
            "status": Text(label, style=f"bold {color}"),
            "type": Text(d.dtype, style="#555555" if dim else TYPE_COLORS.get(d.dtype, "#9dff8a")),
            "ip": Text(d.ip, style="#555555" if dim else "#e8ffe8"),
            "mac": Text(mask_mac(d.mac, self.masked), style="#555555" if dim else "#9dff8a"),
            "vendor": Text(d.vendor, style="#555555" if dim else "#e8ffe8"),
            "rtt": rtt_text(None if dim else d.rtt_ms),
            "host": Text(host, style="#555555" if dim else "#c8ffc0"),
        }

    def add_device(self, d: sc.Device) -> None:
        self.devices[d.ip] = d
        c = self._cells(d)
        self.query_one(DataTable).add_row(c["status"], c["type"], c["ip"], c["mac"],
                                          c["vendor"], c["rtt"], c["host"], key=d.ip)
        self._sync_visuals()

    def refresh_device(self, ip: str) -> None:
        table = self.query_one(DataTable)
        for key, value in self._cells(self.devices[ip]).items():
            table.update_cell(ip, key, value)
        self._sync_visuals()

    def _sync_visuals(self) -> None:
        radar = self.query_one(Radar)
        radar.clear()
        rows = []
        for d in sorted(self.devices.values(), key=lambda x: x.last_octet):
            kind = self._kind(d)
            if d.online:
                radar.add_blip(d.ip, d.last_octet, kind)
            rows.append(MapRow(ip=d.ip, dtype=d.dtype, kind=kind, label=KIND_STYLE[kind][0]))
        self.query_one(NetMap).set_rows(rows)
        found, unknown = self._counts()
        digits = self.query_one("#count", Digits)
        digits.update(f"{found:02d}")
        digits.set_class(unknown > 0, "alert")

    def _reset(self) -> None:
        self.devices.clear()
        self.watch_cycle = 0
        self.query_one(DataTable).clear()
        self.query_one(RichLog).clear()
        self._sync_visuals()

    def _set_scanning(self, on: bool) -> None:
        self.scanning = on
        self.query_one(Radar).set_scanning(on)

    def _open_modal(self, screen: ModalScreen) -> None:
        self.modal_open = True

        def closed(_: object) -> None:
            self.modal_open = False

        self.push_screen(screen, callback=closed)

    def show_intruders(self, devs: list[sc.Device], title: str, subtitle: str) -> None:
        if self.modal_open or not devs:
            return
        lines = [f"{d.ip:<15} {mask_mac(d.mac, self.masked):<18} {d.dtype:<7} {d.vendor[:18]}"
                 for d in devs[:5]]
        if len(devs) > 5:
            lines.append(f"... and {len(devs) - 5} more")
        self.sound.alarm()
        self._open_modal(AlertScreen(title, subtitle, lines))

    # ------------------------------------------------------------ scanning
    def pause(self, seconds: float) -> None:
        time.sleep(seconds * self.pace)

    def start_scan(self, quiet: bool = False) -> None:
        if self.scanning:
            return
        self.scanning = True
        self.next_scan_at = None
        self.run_scan(quiet)

    def _new_device(self, ip: str, mac: str, rtt: float | None) -> sc.Device:
        assert self.net is not None
        d = sc.Device(ip=ip, mac=mac, vendor=sc.lookup_vendor(mac), random_mac=sc.is_random_mac(mac),
                      is_gateway=(ip == self.net.gateway), rtt_ms=rtt,
                      first_seen=time.strftime("%H:%M:%S"))
        d.dtype = sc.guess_type(d)
        return d

    def _chunks(self, demo_pool: list[tuple[str, str, float]], pace: float):
        """Yield (chunk_size, replies) for each block of 32 addresses."""
        assert self.net is not None
        hosts = self.net.hosts
        for i in range(0, len(hosts), 32):
            chunk = hosts[i:i + 32]
            if self.demo:
                time.sleep(0.9 * pace + 0.05)
                wanted = set(chunk)
                replies = [r for r in demo_pool if r[0] in wanted]
            else:
                try:
                    replies = sc.arp_scan_chunk(chunk)
                except Exception as e:
                    self.call_from_thread(self.log_line, "warn", f"Send failed: {e}")
                    replies = []
            yield len(chunk), replies

    def _resolve_names(self) -> None:
        ui = self.call_from_thread
        assert self.net is not None
        ips = [ip for ip, d in self.devices.items() if ip != self.net.ip and not d.hostname]
        if self.demo:
            names = {"192.168.1.1": "router.home", "192.168.1.12": "MacBook-Pro",
                     "192.168.1.23": "Samsung-TV", "192.168.1.41": "raspberrypi",
                     "192.168.1.77": "iPad"}
        else:
            names = sc.resolve_hostnames(ips)
        for ip, name in names.items():
            d = self.devices.get(ip)
            if d and name and not d.hostname:
                d.hostname = name
                d.dtype = sc.guess_type(d)
                ui(self.refresh_device, ip)

    @work(thread=True, exclusive=True)
    def run_scan(self, quiet: bool = False) -> None:
        if quiet and self.net is not None:
            self._watch_scan()
        else:
            self._full_scan()

    def _finish(self, probed: int, total: int, start: float) -> None:
        """Common end of a scan (main thread)."""
        self._set_scanning(False)
        self.scanned_once = True
        self._update_stats(probed, total, time.time() - start)
        self._update_topbar("DONE")
        self._schedule_watch()

    def _full_scan(self) -> None:
        ui = self.call_from_thread
        log = lambda k, m: ui(self.log_line, k, m)
        ui(self._reset)
        ui(self._set_scanning, True)
        ui(self._update_topbar, "INITIALIZING")
        self.sound.boot()

        if not self.demo and not sc.is_admin():
            log("warn", "Not running as Administrator/root. Raw ARP packets need admin rights.")
            log("warn", "Close this, open the terminal with 'Run as administrator', or use --demo.")
            ui(self._set_scanning, False); ui(self._update_topbar, "NEED ADMIN")
            return

        log(">", "Detecting network interface...")
        log("learn", "Your PC talks to the network through an INTERFACE (your Wi-Fi card).")
        self.pause(1.0)
        try:
            self.net = sc.demo_network() if self.demo else sc.network_info(self.cidr)
        except Exception as e:
            log("warn", f"{type(e).__name__}: {e}")
            log("warn", "Windows: install Npcap (npcap.com) with 'WinPcap API-compatible mode' ticked.")
            ui(self._set_scanning, False); ui(self._update_topbar, "ERROR")
            return
        net = self.net
        ui(self._update_topbar, "SCANNING")
        log("ok", f"Interface {net.iface} | my IP {net.ip} | router {net.gateway}")
        log("learn", "IP address = the 'street address' of a device inside your network.")
        log("learn", f"The ROUTER ({net.gateway}) is the gateway: every packet to the internet goes through it.")
        self.pause(1.5)
        hosts = net.hosts
        log(">", f"Target range {net.cidr} -> {len(hosts)} possible addresses")
        log("learn", "/24 means the first 3 numbers are fixed, the last one goes 1..254.")
        self.pause(1.5)
        log(">", "Broadcasting ARP requests: 'Who has 192.168.x.y? Tell me your MAC!'")
        log("learn", "ARP maps an IP to a MAC address. MAC = hardware ID burned into the network card.")
        log("learn", "Every device MUST answer ARP to use the network. That's why they can't hide.")
        self.pause(1.5)

        me = sc.Device(ip=net.ip, mac=net.mac, vendor=sc.lookup_vendor(net.mac), is_self=True,
                       hostname="this computer", rtt_ms=0.0, first_seen=time.strftime("%H:%M:%S"))
        me.dtype = sc.guess_type(me)
        ui(self.add_device, me)

        n_chunks = (len(hosts) + 31) // 32
        ui(self.query_one(ProgressBar).update, total=n_chunks, progress=0)
        start, probed, explained_random = time.time(), 0, False
        for size, replies in self._chunks(sc.demo_replies() if self.demo else [], self.pace):
            probed += size
            for ip, mac, rtt in replies:
                if ip in self.devices:
                    continue
                d = self._new_device(ip, mac, rtt)
                ui(self.add_device, d)
                self.sound.found()
                rtt_s = f"{rtt:.0f}ms" if rtt is not None else "?"
                log("ok", f"{ip:<15} replied in {rtt_s:>6} -> {mac[:8]}:xx:xx:xx  ({d.vendor})")
                if d.random_mac and not explained_random:
                    explained_random = True
                    log("learn", "Random 'private' MAC: modern phones hide their real MAC per Wi-Fi network.")
                self.pause(0.25)
            ui(self.query_one(ProgressBar).advance, 1)
            ui(self._update_stats, probed, len(hosts), time.time() - start)

        log(">", "Resolving hostnames (reverse DNS)...")
        log("learn", "Reverse DNS asks: 'what NAME belongs to this IP?' Routers often know device names.")
        self.pause(1.0)
        self._resolve_names()
        ui(self.query_one(DataTable).sort, "ip", key=lambda v: ipaddress.ip_address(str(v)))

        unknown = [d for d in self.devices.values() if self._kind(d) == "unknown"]
        ui(self._finish, probed, len(hosts), start)
        log("ok", f"Scan complete: {len(self.devices)} devices in {time.time() - start:.1f}s, "
                  f"{len(unknown)} unknown.")
        if unknown:
            log("learn", "Select a device + [Enter] for its dossier, [T] to mark it as TRUSTED.")
            ui(self.show_intruders, unknown, "INTRUDER DETECTED",
               f"{len(unknown)} unknown device(s) on your network")
        if self.watching:
            log(">", f"Watch mode ON: rescanning every {WATCH_INTERVAL}s. New devices trigger an alarm.")

    def _watch_scan(self) -> None:
        """Quiet rescan for watch mode: only report what CHANGED."""
        ui = self.call_from_thread
        log = lambda k, m: ui(self.log_line, k, m)
        assert self.net is not None
        self.watch_cycle += 1
        ui(self._set_scanning, True)
        ui(self._update_topbar, f"WATCH SCAN #{self.watch_cycle}")
        pool = sc.demo_replies() if self.demo else []
        if self.demo and self.watch_cycle >= 1:
            pool.append(sc.DEMO_NEWCOMER)  # simulate someone joining

        start, probed, seen = time.time(), 0, {self.net.ip}
        newcomers: list[sc.Device] = []
        for size, replies in self._chunks(pool, 0.2):
            probed += size
            for ip, mac, rtt in replies:
                seen.add(ip)
                d = self.devices.get(ip)
                if d is None or d.mac != mac:
                    d = self._new_device(ip, mac, rtt)
                    if ip in self.devices:
                        self.devices[ip] = d
                        ui(self.refresh_device, ip)
                    else:
                        ui(self.add_device, d)
                    newcomers.append(d)
                    log("warn", f"NEW DEVICE JOINED: {ip} ({d.vendor}, {d.dtype})")
                else:
                    d.rtt_ms, d.misses = rtt, 0
                    if not d.online:
                        d.online = True
                        log("ok", f"{ip} is back online ({d.vendor})")
                    ui(self.refresh_device, ip)
        # a device must miss 2 scans in a row before we call it offline (phones nap)
        for ip, d in self.devices.items():
            if ip not in seen and d.online:
                d.misses += 1
                if d.misses >= 2:
                    d.online = False
                    log(">", f"{ip} left the network ({d.vendor})")
                    ui(self.refresh_device, ip)

        if newcomers:
            self._resolve_names()
        ui(self._finish, probed, len(self.net.hosts), start)
        if newcomers:
            unknown_new = [d for d in newcomers if self._kind(d) == "unknown"]
            if unknown_new:
                ui(self.show_intruders, unknown_new, "NEW DEVICE JOINED",
                   f"Someone just connected to your Wi-Fi at {time.strftime('%H:%M:%S')}")
        else:
            log(">", f"Watch scan #{self.watch_cycle}: no changes.")

    # ------------------------------------------------------------ actions
    def action_rescan(self) -> None:
        self.start_scan()

    def action_watch(self) -> None:
        self.watching = not self.watching
        if self.watching:
            self.log_line(">", f"Watch mode ON: rescanning every {WATCH_INTERVAL}s.")
            self.log_line("learn", "Leave it running: if a new device connects, you get an alarm.")
            if self.scanned_once and not self.scanning:
                self._schedule_watch(3)
        else:
            self.next_scan_at = None
            self.log_line(">", "Watch mode OFF.")
            if not self.scanning:
                self._update_topbar("DONE" if self.scanned_once else "IDLE")
        self._update_topbar()

    def action_toggle_map(self) -> None:
        radar, netmap = self.query_one(Radar), self.query_one(NetMap)
        show_map = not netmap.display
        netmap.display, radar.display = show_map, not show_map
        self.query_one("#left").border_title = "◉ NETWORK MAP" if show_map else "◉ RADAR"

    def action_mask(self) -> None:
        self.masked = not self.masked
        for ip in self.devices:
            self.refresh_device(ip)
        self.log_line(">", f"MAC / hostname masking {'ON' if self.masked else 'OFF'}")

    def action_sound(self) -> None:
        self.sound.enabled = not self.sound.enabled
        self.log_line(">", f"Sound {'ON' if self.sound.enabled else 'OFF'}")
        self._update_topbar()

    def _selected(self) -> sc.Device | None:
        table = self.query_one(DataTable)
        if not table.row_count:
            return None
        row_key, _ = table.coordinate_to_cell_key(table.cursor_coordinate)
        return self.devices.get(row_key.value)

    def action_details(self) -> None:
        d = self._selected()
        if d and not self.modal_open:
            self._open_modal(DetailScreen(d, self._kind(d), self.masked))

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        self.action_details()

    def action_trust(self) -> None:
        d = self._selected()
        if not d or d.is_self or d.is_gateway or self.scanning:
            return
        if d.mac in self.known:
            del self.known[d.mac]
            self.log_line("warn", f"{d.ip} removed from trusted list")
        else:
            self.known[d.mac] = d.hostname or d.vendor
            self.log_line("ok", f"{d.ip} ({d.vendor}) marked as TRUSTED")
            self.sound.ok()
        if not self.demo:
            sc.save_known(self.known)
        self.refresh_device(d.ip)
        total = len(self.net.hosts) if self.net else 0
        self._update_stats(total, total)


def main() -> None:
    p = argparse.ArgumentParser(description="MOHIX NET SCANNER - who is on my Wi-Fi?")
    p.add_argument("--demo", action="store_true", help="fake devices, no admin needed")
    p.add_argument("--cidr", help="range of YOUR network to scan, e.g. 192.168.0.0/24")
    p.add_argument("--watch", action="store_true", help="keep rescanning and alarm on new devices")
    p.add_argument("--no-intro", action="store_true", help="skip the matrix intro")
    p.add_argument("--fast", action="store_true", help="no dramatic pauses")
    p.add_argument("--mute", action="store_true", help="no sound effects")
    a = p.parse_args()
    ScannerApp(demo=a.demo, cidr=a.cidr, intro=not a.no_intro, fast=a.fast,
               watch=a.watch, mute=a.mute).run()


if __name__ == "__main__":
    main()
