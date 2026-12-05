# MohixCode Cyber Series 🔐

Python tools from the **"Hacking & Security from Zero"** series on the [MohixCode YouTube channel](https://www.youtube.com/@Mohixcode).
Every part is a small, real tool with a hacker-style terminal UI (matrix rain, radar, alarms) that teaches one networking/security concept.

> ⚠️ **For education only.** Scan only networks you own or have written permission to test. Scanning other people's networks can be illegal.

---

## Part 01 · Who is on my Wi-Fi? — `MOHIX NET SCANNER`

📺 **Watch the episode:** https://youtu.be/AWpLoHDabis

A real-time network scanner that finds every device connected to your local network using **ARP**, and raises an alarm when an unknown device joins.

### Features
- 🟢 Matrix-rain intro and a live ASCII **radar** (or press `N` for a **network map**)
- 📡 **ARP scan** of your whole subnet (`/24` → 254 addresses)
- 🏷️ Vendor lookup from the MAC address (OUI) and **random/private MAC** detection (phones)
- 📱 Device type guess: `PHONE`, `PC`, `TV`, `IOT`, `ROUTER`…
- 📶 Response time (RTT) per device, measured from the ARP reply
- 🚨 **Watch mode** (`W`): rescans every 30 s and alarms when a new device connects
- 📋 Device dossier (`Enter`) with a short lesson for each field
- ✅ Trusted-device list (`T`), MAC masking for recording (`M`), sound effects (`S`)
- 🧪 `--demo` mode with fake devices (no admin rights, nothing is scanned)

### Requirements
- Windows 10/11 (Linux/macOS work with `sudo python3 main.py`)
- Python **3.9+**
- [Npcap](https://npcap.com/#download) — tick **"Install Npcap in WinPcap API-compatible Mode"** (not needed for `--demo`)
- Windows Terminal recommended for the best look

### Quick start (Windows)
```bat
git clone https://github.com/mhmdrzanouriyani/cyber-script.git
cd cyber-script\cyber-script
install.bat              :: one-time setup: checks Python, creates .venv, installs packages, checks Npcap
run_part01.bat --demo    :: safe demo with fake devices
run_part01.bat           :: real scan of YOUR network (asks for Administrator)
```

### Manual run
```bash
cd cyber-script
python -m pip install -r requirements.txt
cd part01_wifi_scanner
python main.py --demo        # fake devices
python main.py               # real scan (run as Administrator / sudo)
```

| Option | Description |
|---|---|
| `--demo` | Fake devices, no admin rights needed |
| `--watch` | Start in watch mode (alarm on new devices) |
| `--fast` | Skip the dramatic pauses |
| `--no-intro` | Skip the matrix intro |
| `--mute` | No sound effects |
| `--cidr 192.168.0.0/24` | Scan a specific range of your own network |

### Keys
| Key | Action |
|---|---|
| `R` | Rescan |
| `W` | Toggle watch mode |
| `N` | Switch radar / network map |
| `Enter` | Device dossier |
| `T` | Trust / untrust the selected device (saved to `known_devices.json`) |
| `M` | Mask MAC addresses and hostnames |
| `S` | Sound on/off |
| `Q` | Quit |

### How it works (in 4 steps)
1. **Where am I?** Finds your interface, IP address and router (gateway).
2. **Who is there?** Broadcasts ARP requests: *"Who has 192.168.1.x? Tell me your MAC!"* Every device that wants internet access must answer — that's why they can't hide.
3. **What is it?** The first 3 bytes of a MAC (OUI) reveal the manufacturer. If the 2nd hex digit is `2`, `6`, `A` or `E`, the MAC is random (usually a phone).
4. **Keep watching.** Watch mode compares each scan with the previous one and alarms on new devices.

### Project structure
```
cyber-script/
├── mohix_core/            # shared UI: matrix rain, intro, warning, alarm popup, sounds
├── part01_wifi_scanner/
│   ├── main.py            # Textual UI
│   ├── scanner.py         # network logic (ARP, vendor, device type) — no UI code
│   ├── radar.py           # ASCII radar
│   └── netmap.py          # network map
├── requirements.txt
├── install.bat            # one-click installer
└── run_part01.bat         # launcher
```

---

### ❓ Episode question
Why does the program check only the **second hex digit** of the MAC address to decide it's random? Answer in the YouTube comments 👇

### 📌 Next part
**Part 02 — Ports:** the hidden doors of every device.

---

Made by **Mohammadreza Nouriyani** · [YouTube](https://www.youtube.com/@Mohixcode) · [Instagram](https://www.instagram.com/mohix_code) · [Telegram](https://t.me/Mohix_code) · [LinkedIn](https://www.linkedin.com/in/mohammadreza-nouriyani-5b2919245)
