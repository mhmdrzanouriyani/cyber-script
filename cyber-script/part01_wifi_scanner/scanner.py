"""Network logic for Part 1 — no UI code here, so it's easy to explain on video.

Flow:
  1. network_info()   -> which interface / IP / router (gateway) / range we're on
  2. arp_scan_chunk() -> broadcast "Who has 192.168.1.X?" and collect replies
  3. enrich()         -> vendor from the MAC prefix (OUI) + hostname via reverse DNS
"""
from __future__ import annotations

import ctypes
import ipaddress
import json
import os
import random
import socket
from concurrent.futures import ThreadPoolExecutor, wait
from dataclasses import dataclass
from pathlib import Path

KNOWN_FILE = Path(__file__).with_name("known_devices.json")


@dataclass
class Device:
    ip: str
    mac: str
    vendor: str = "Unknown"
    hostname: str = ""
    random_mac: bool = False
    is_self: bool = False
    is_gateway: bool = False
    trusted: bool = False
    rtt_ms: float | None = None   # ARP round-trip time (how fast it answered)
    dtype: str = "DEVICE"          # PHONE / PC / TV / ... (best guess)
    online: bool = True
    misses: int = 0                # watch mode: scans in a row it didn't answer
    first_seen: str = ""

    @property
    def last_octet(self) -> int:
        return int(self.ip.rsplit(".", 1)[-1])


@dataclass
class NetInfo:
    iface: str
    ip: str
    mac: str
    gateway: str
    cidr: str

    @property
    def hosts(self) -> list[str]:
        return [str(h) for h in ipaddress.ip_network(self.cidr).hosts()]


# ---------------------------------------------------------------- helpers
def is_admin() -> bool:
    """Raw packets need admin (Windows) / root (Linux, macOS)."""
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())  # type: ignore[attr-defined]
    except AttributeError:
        return os.geteuid() == 0


def is_random_mac(mac: str) -> bool:
    """Modern phones use a random ("private") MAC per Wi-Fi network.
    Those MACs have the 'locally administered' bit set: 2nd hex digit is 2, 6, A or E."""
    return mac[1].lower() in "26ae"


def lookup_vendor(mac: str) -> str:
    """The first 3 bytes of a MAC (the OUI) identify the manufacturer. Scapy ships that list."""
    if is_random_mac(mac):
        return "Private MAC (phone?)"
    try:
        from scapy.config import conf
        short = conf.manufdb._get_short_manuf(mac)
        if short.lower() == mac.lower():
            return "Unknown"
        long_name = conf.manufdb._get_manuf(mac) or short
        # "Samsung Electronics Co.,Ltd" -> "Samsung Electronics"
        return long_name.split(",")[0].replace(" Inc.", "")[:20].strip() or short
    except Exception:
        return "Unknown"


def resolve_hostnames(ips: list[str], timeout: float = 2.0) -> dict[str, str]:
    """Reverse DNS for many IPs in parallel; give up after `timeout` seconds total."""
    def one(ip: str) -> str:
        try:
            return socket.gethostbyaddr(ip)[0]
        except OSError:
            return ""

    pool = ThreadPoolExecutor(max_workers=32)
    futures = {pool.submit(one, ip): ip for ip in ips}
    done, _ = wait(futures, timeout=timeout)
    pool.shutdown(wait=False, cancel_futures=True)
    return {futures[f]: f.result() for f in done}


# ---------------------------------------------------------------- scanning
def network_info(cidr_override: str | None = None) -> NetInfo:
    from scapy.all import conf, get_if_hwaddr

    iface, ip, gateway = conf.route.route("0.0.0.0")
    if ip in ("0.0.0.0", "127.0.0.1") or gateway == "0.0.0.0":
        raise RuntimeError("No active network found. Are you connected to Wi-Fi?")
    iface_name = friendly_iface_name(iface)
    try:
        mac = get_if_hwaddr(iface)
    except Exception:
        mac = "00:00:00:00:00:00"
    # Most home routers use a /24 (255.255.255.0) network: 254 usable addresses.
    cidr = cidr_override or str(ipaddress.ip_network(f"{ip}/24", strict=False))
    return NetInfo(iface=iface_name, ip=ip, mac=mac, gateway=gateway, cidr=cidr)


def friendly_iface_name(iface) -> str:
    """On Windows, Npcap names cards like '\\Device\\NPF_{C3F4...}'.
    Scapy also knows the friendly name ('Wi-Fi') and the hardware description
    ('Intel(R) Wi-Fi 6 AX201'), so show those instead."""
    try:
        from scapy.interfaces import resolve_iface
        dev = resolve_iface(iface)
    except Exception:
        return str(iface)
    name = getattr(dev, "name", "") or ""
    desc = getattr(dev, "description", "") or ""
    if name.startswith("\\Device") or not name:
        name = desc or str(iface)
    if desc and desc != name:
        name = f"{name} ({desc})"
    return name if len(name) <= 42 else name[:41] + "…"


def arp_scan_chunk(ips: list[str], timeout: float = 1.2) -> list[tuple[str, str, float | None]]:
    """Send one broadcast ARP request per IP; return (ip, mac, rtt_ms) for everyone who answered.
    rtt_ms = time between our request leaving and the reply arriving."""
    from scapy.all import ARP, Ether, srp

    packet = Ether(dst="ff:ff:ff:ff:ff:ff") / ARP(pdst=ips)
    answered, _ = srp(packet, timeout=timeout, retry=1, verbose=False)
    out = []
    for snd, rcv in answered:
        sent = getattr(snd, "sent_time", None)
        rtt = max((rcv.time - sent) * 1000, 0.0) if sent else None
        out.append((rcv.psrc, rcv.hwsrc.lower(), rtt))
    return out


# ---------------------------------------------------------------- device type
_HOST_RULES = [
    ("iphone", "PHONE"), ("android", "PHONE"), ("galaxy", "PHONE"), ("pixel", "PHONE"),
    ("redmi", "PHONE"), ("phone", "PHONE"), ("ipad", "TABLET"), ("tab", "TABLET"),
    ("tv", "TV"), ("roku", "TV"), ("chromecast", "TV"), ("firestick", "TV"),
    ("macbook", "PC"), ("imac", "PC"), ("laptop", "PC"), ("desktop", "PC"), ("pc", "PC"),
    ("printer", "PRINTER"), ("xbox", "CONSOLE"), ("playstation", "CONSOLE"), ("ps5", "CONSOLE"),
    ("raspberry", "IOT"), ("echo", "IOT"), ("router", "ROUTER"),
]
_VENDOR_RULES = [
    ("asustek computer", "PC"), ("intel", "PC"), ("dell", "PC"), ("lenovo", "PC"),
    ("micro-star", "PC"), ("gigabyte", "PC"), ("acer", "PC"), ("microsoft", "PC"),
    ("samsung", "TV"), ("lg electronics", "TV"), ("tcl", "TV"), ("hisense", "TV"), ("roku", "TV"),
    ("espressif", "IOT"), ("tuya", "IOT"), ("raspberry", "IOT"), ("amazon", "IOT"),
    ("google", "IOT"), ("xiaomi", "IOT"), ("shelly", "IOT"),
    ("canon", "PRINTER"), ("epson", "PRINTER"), ("brother", "PRINTER"),
    ("nintendo", "CONSOLE"), ("sony interactive", "CONSOLE"),
    ("tp-link", "NETWORK"), ("netgear", "NETWORK"), ("d-link", "NETWORK"), ("ubiquiti", "NETWORK"),
]


def guess_type(d: Device) -> str:
    """Best guess from hostname first, then the MAC tricks, then the vendor."""
    if d.is_gateway:
        return "ROUTER"
    host, vendor = d.hostname.lower(), d.vendor.lower()
    for key, kind in _HOST_RULES:
        if key in host:
            return kind
    if d.random_mac:
        return "PHONE"  # random 'private' MACs are almost always phones/tablets
    for key, kind in _VENDOR_RULES:
        if key in vendor:
            return kind
    return "PC" if d.is_self else "DEVICE"


def signal_bars(rtt_ms: float | None) -> int:
    """0..4 bars: faster answer = more bars."""
    if rtt_ms is None:
        return 0
    for bars, limit in ((4, 10), (3, 40), (2, 120)):
        if rtt_ms < limit:
            return bars
    return 1


# ---------------------------------------------------------------- trust list
def load_known() -> dict[str, str]:
    try:
        return json.loads(KNOWN_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_known(known: dict[str, str]) -> None:
    KNOWN_FILE.write_text(json.dumps(known, indent=2, ensure_ascii=False), encoding="utf-8")


# ---------------------------------------------------------------- demo data
def demo_network() -> NetInfo:
    return NetInfo(iface="Wi-Fi", ip="192.168.1.34", mac="3c:22:fb:9a:41:07",
                   gateway="192.168.1.1", cidr="192.168.1.0/24")


def demo_replies() -> list[tuple[str, str, float]]:
    """Fake but realistic devices, for recording without exposing your real network."""
    rows = [
        ("192.168.1.1", "50:c7:bf:12:aa:01", 2.1),    # TP-Link router
        ("192.168.1.12", "f0:18:98:44:10:2c", 6.4),   # Apple
        ("192.168.1.17", "da:4f:91:0e:77:31", 88.0),  # random MAC phone
        ("192.168.1.23", "8c:79:f5:61:9d:e2", 14.2),  # Samsung TV
        ("192.168.1.41", "b8:27:eb:3a:00:5f", 3.9),   # Raspberry Pi
        ("192.168.1.58", "7a:11:c3:9f:20:aa", 151.0), # random MAC phone
        ("192.168.1.77", "a4:5e:60:d2:13:88", 22.7),  # Apple
        ("192.168.1.103", "44:65:0d:8e:52:19", 9.8),  # Amazon Echo
    ]
    random.shuffle(rows)
    return rows


DEMO_NEWCOMER = ("192.168.1.66", "e6:2b:7f:10:c4:9a", 47.0)  # "joins" in watch mode
