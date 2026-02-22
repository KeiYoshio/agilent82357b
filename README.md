# agilent82357b

Python driver for the **Agilent / Keysight 82357B USB-GPIB adapter**.

Implements the full USB–GPIB protocol in pure Python (PyUSB / libusb),
with a PyVISA-compatible `ResourceManager` / `GPIBResource` API.
Developed and tested on **macOS** (Apple Silicon & Intel).

---

## Features

- Firmware upload to the EZ-USB FX2 chip on first connect
- Full GPIB bus control (write, read, IFC, REN, system controller)
- PyVISA-compatible `ResourceManager` and `GPIBResource` classes
- Interactive demo CLI (`demo/demo.py`)

---

## Requirements

| Requirement | Notes |
|---|---|
| Python 3.9+ | Tested with Python 3.13 |
| [PyUSB](https://github.com/pyusb/pyusb) | `pip install pyusb` |
| [libusb 1.0](https://libusb.info/) | `brew install libusb` (macOS) |
| Agilent 82357B firmware | **See below – not included** |

---

## Obtaining the firmware file

The 82357B requires a proprietary firmware file (`measat_releaseX1.8.hex`)
to be uploaded to the adapter on every power cycle.
This file is **not included** in this repository for licensing reasons.

You can obtain it from either of the following sources:

### Option A – Agilent / Keysight GPIB driver package (recommended)

1. Download the **Agilent IO Libraries Suite** or **Keysight IO Libraries Suite**
   from the Keysight website:
   <https://www.keysight.com/find/iosuites>
2. Install it on a Windows PC (a virtual machine works fine).
3. Locate `measat_releaseX1.8.hex` inside the installation directory
   (typically `C:\Program Files\Agilent\IO Libraries Suite\drivers\usb\`
   or similar).
4. Copy the file to this project's `firmware/` directory.

### Option B – linux-gpib project

The file is also distributed as part of **linux-gpib**:

```bash
# Clone the linux-gpib repository
git clone https://git.code.sf.net/p/linux-gpib/code linux-gpib

# The firmware file is located at:
#   linux-gpib/linux-gpib-kernel/drivers/gpib/agilent_82357a/
# (the 82357B shares the same firmware as the 82357A variant)
```

Copy `measat_releaseX1.8.hex` to the `firmware/` directory of this project.

---

## Installation

```bash
# 1. Clone this repository
git clone https://github.com/<your-username>/agilent82357b.git
cd agilent82357b

# 2. Place the firmware file (see above)
mkdir -p firmware
cp /path/to/measat_releaseX1.8.hex firmware/

# 3. Create a virtual environment and install dependencies
python3 -m venv venv
source venv/bin/activate
pip install pyusb

# 4. Install the package in editable mode
pip install -e .
```

### macOS note

libusb requires root privileges for USB device access on macOS:

```bash
sudo python demo/demo.py
```

Alternatively, configure a `sudoers` entry or a `com.apple.security` entitlement.

---

## Usage

### Interactive demo

```bash
sudo python demo/demo.py
```

```
============================================================
  Agilent 82357B USB-GPIB – Interactive Demo
============================================================
Opening ResourceManager ...
ResourceManager ready.

Enter GPIB address (0-30, or 'quit'): 22
  Connected to GPIB0::22::INSTR
  [22]> *IDN?
  < HEWLETT-PACKARD,34401A,0,9-5-2
  [22]> MEAS:VOLT:DC?
  < +1.23456789E-03
  [22]> quit
```

### Non-interactive (single command)

```bash
sudo python demo/demo.py --addr 22 --cmd '*IDN?'
```

### Python API

```python
import agilent82357b

rm   = agilent82357b.ResourceManager()
inst = rm.open_resource('GPIB0::22::INSTR')
print(inst.query('*IDN?'))
inst.close()
rm.close()
```

---

## Firmware loading behaviour (macOS)

On macOS, the first firmware upload attempt may time out due to IOKit
enumeration latency. The driver automatically retries immediately; the
second attempt typically succeeds within 3–4 seconds.

Expected output on first connect:

```
Loading 82357B firmware from '.../firmware/measat_releaseX1.8.hex' ...
  Waiting for device to re-enumerate ......................... TIMEOUT
  Firmware load attempt 2 ...
  Waiting for device to re-enumerate ......... OK
ResourceManager ready.
```

On subsequent connects (device already has firmware loaded):

```
ResourceManager ready.
```

---

## Project structure

```
agilent82357b/
├── agilent82357b/
│   ├── constants.py        # USB/GPIB protocol constants
│   ├── hex_parser.py       # Intel HEX firmware parser
│   ├── firmware_loader.py  # EZ-USB FX2 firmware upload & device open
│   ├── usb_driver.py       # Low-level USB bulk/control transfers
│   ├── gpib_controller.py  # GPIB bus operations (write, read, IFC, REN …)
│   └── resource_manager.py # PyVISA-compatible ResourceManager / GPIBResource
├── demo/
│   └── demo.py             # Interactive CLI demo
├── firmware/               # Place measat_releaseX1.8.hex here (not included)
├── pyproject.toml
└── README.md
```

---

## License

GPL-2.0 – protocol implementation ported from
[macosx-gpib-lib](https://github.com/fmhess/macosx-gpib-lib)
by Frank Mori Hess / Guilhem Vavelin.
