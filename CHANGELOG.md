# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## [1.0.0] - 2026-02-23

First stable release.

### Added
- Full GPIB bus control via Agilent / Keysight 82357B USB-GPIB adapter
- EZ-USB FX2 firmware upload on first connect (Intel HEX parser included)
- Automatic firmware re-upload detection (device already loaded vs. fresh power-on)
- PyVISA-compatible `ResourceManager` and `GPIBResource` API
- `write()`, `read()`, `query()` methods on `GPIBResource`
- IFC (Interface Clear) and REN (Remote Enable) bus control
- Interactive demo CLI (`demo/demo.py`) with single-command non-interactive mode
- Retry logic for firmware loading (macOS / libusb enumeration latency workaround)

### Fixed
- **GPIB instruments stuck in LOCAL mode** – `request_system_control(True)` was missing
  from `ResourceManager.__init__`.  Without it the TMS9914 chip never became
  Controller-In-Charge, REN line was not driven, and instruments rejected MEAS commands.
- **EP_BULK_OUT permanent stall after read timeout** – when `recv_bulk` timed out the
  82357B firmware remained in CMD_READ state.  A subsequent `AbortPipe` left
  EP_BULK_OUT permanently stalled.  Fixed by adding `recover_read_timeout()` in
  `usb_driver.py` (abort + clear_halt on all endpoints).
- **TMS9914 stuck in software reset after driver restart** – `go_idle()` held the chip
  in hardware reset; on re-initialisation `AUX_CHIP_RESET` was ignored.  Fixed by
  releasing hardware reset (`NOT_TI_RESET=1`) before Phase 2 in `initialize()`.
- **Firmware load first-attempt always timing out (macOS)** – libusb internal device
  list did not update after USB re-enumeration unless the old handle was disposed.
  Fixed by calling `usb.util.dispose_resources(dev)` before polling for the new PID.
  First-attempt timeout reduced from 10 s to 5 s; total load time ~8–9 s vs ~18 s.
