"""
EZ-USB FX2 firmware loader for the Agilent 82357B USB-GPIB adapter.

Protocol (ported from ezusb.m / ezusb_load_ram, GPL-2.0):
  1. Halt CPU: write 0x01 to CPUCS register (0xe600) via vendor control transfer
  2. Download firmware: write each HEX segment via vendor control transfer (0xA0)
  3. Start CPU: write 0x00 to CPUCS register (0xe600)
  4. Wait for device to re-enumerate with the operational PID

For the 82357B the HEX file is measat_releaseX1.8.hex (FX2 chip, internal RAM
only, single-stage load with stage=False).
"""

from __future__ import annotations

import time
import usb.core
import usb.util

from .constants import (
    USB_VENDOR_ID_AGILENT,
    USB_DEVICE_ID_82357B_PREINIT,
    USB_DEVICE_ID_82357B,
    EZUSB_RW_INTERNAL,
    EZUSB_FX2_CPUCS_ADDR,
    CTRL_OUT,
)
from .hex_parser import parse_hex_file


# FX2 internal RAM address range: 0x0000-0x1fff and 0xe000-0xe1ff
def _fx2_is_internal(addr: int, length: int) -> bool:
    end = addr + length
    if addr <= 0x1fff:
        return end <= 0x2000
    if 0xe000 <= addr <= 0xe1ff:
        return end <= 0xe200
    return False


def _ctrl_write(dev: usb.core.Device, addr: int, data: bytes) -> None:
    """Write data to EZ-USB internal RAM at the given address."""
    n = dev.ctrl_transfer(
        bmRequestType=CTRL_OUT,
        bRequest=EZUSB_RW_INTERNAL,
        wValue=addr,
        wIndex=0,
        data_or_wLength=data,
        timeout=1000,
    )
    if n != len(data):
        raise IOError(
            f"Firmware write: expected {len(data)} bytes at 0x{addr:04x}, sent {n}"
        )


def _cpu_halt(dev: usb.core.Device) -> None:
    """Stop the EZ-USB CPU (write 0x01 to CPUCS)."""
    _ctrl_write(dev, EZUSB_FX2_CPUCS_ADDR, bytes([0x01]))


def _cpu_run(dev: usb.core.Device) -> None:
    """Start the EZ-USB CPU (write 0x00 to CPUCS)."""
    _ctrl_write(dev, EZUSB_FX2_CPUCS_ADDR, bytes([0x00]))


def load_firmware(hex_path: str, timeout: float = 10.0) -> usb.core.Device:
    """
    Load firmware into an un-initialized 82357B (PID=0x0518) and return
    the initialized device object (PID=0x0718).

    Parameters
    ----------
    hex_path : str
        Path to measat_releaseX1.8.hex
    timeout : float
        Seconds to wait for device re-enumeration after firmware upload.

    Returns
    -------
    usb.core.Device
        Initialized device with PID=0x0718, with the kernel driver detached
        and the first configuration set.

    Raises
    ------
    usb.core.NoBackendError
        If libusb is not installed.
    RuntimeError
        If the pre-init device is not found, or the device does not
        re-enumerate within timeout.
    """
    # Find the pre-firmware device
    dev = usb.core.find(
        idVendor=USB_VENDOR_ID_AGILENT,
        idProduct=USB_DEVICE_ID_82357B_PREINIT,
    )
    if dev is None:
        raise RuntimeError(
            "82357B pre-firmware device (PID=0x0518) not found. "
            "Is the adapter connected and not already initialized?"
        )

    # NOTE: Do NOT call set_configuration() or claim any interface here.
    # Control transfers to EP0 work without configuration, and calling
    # set_configuration() on macOS leaves IOKit state that prevents libusb
    # from discovering the re-enumerated PID=0x0718 device in the poll loop.

    # Parse the HEX file
    segments = parse_hex_file(hex_path)

    # Halt CPU before writing
    _cpu_halt(dev)

    # Write only internal-RAM segments
    for addr, data in segments:
        if _fx2_is_internal(addr, len(data)):
            _ctrl_write(dev, addr, data)

    # Start CPU – device will disconnect and re-enumerate as PID=0x0718
    _cpu_run(dev)

    # Explicitly release the USB handle BEFORE the device disconnects.
    # Calling dispose_resources() here (immediately after _cpu_run) allows
    # libusb to close the handle cleanly while the device is still present.
    # This is essential on macOS: if we keep the handle open, libusb's internal
    # device list does not update when the device re-enumerates as PID=0x0718,
    # so subsequent find() calls never see the new PID.
    # Note: debug_firmware.py uses the same approach (dispose_resources before
    # polling) and reliably finds PID=0x0718.
    try:
        usb.util.dispose_resources(dev)
    except Exception:
        pass
    del dev

    # Wait for device to re-enumerate with operational PID.
    # Poll frequently (0.2 s) so we don't miss the brief enumeration window
    # that macOS sometimes offers before IOKit reclaims the device.
    print("  Waiting for device to re-enumerate ...", end="", flush=True)
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        all_devs = usb.core.find(idVendor=USB_VENDOR_ID_AGILENT, find_all=True) or []
        for d in all_devs:
            if d.idProduct == USB_DEVICE_ID_82357B:
                print(" OK")
                return _setup_device(d)
        time.sleep(0.2)
        print(".", end="", flush=True)

    print(" TIMEOUT")
    raise RuntimeError(
        f"82357B did not re-enumerate with PID=0x0718 within {timeout:.0f} s. "
        "Check USB connection and firmware file."
    )


def _safe_dispose(dev: usb.core.Device) -> None:
    """Dispose USB resources without raising (called in a daemon thread)."""
    try:
        usb.util.dispose_resources(dev)
    except Exception:
        pass


def open_device() -> usb.core.Device:
    """
    Open the already-initialized 82357B (PID=0x0718).

    If the device is in pre-firmware state (PID=0x0518) it is
    automatically initialized using the bundled firmware file.

    Returns
    -------
    usb.core.Device

    Raises
    ------
    RuntimeError
        If neither device variant is found.
    """
    import os

    # Try operational device first
    dev = usb.core.find(
        idVendor=USB_VENDOR_ID_AGILENT,
        idProduct=USB_DEVICE_ID_82357B,
    )
    if dev is not None:
        return _setup_device(dev)

    # Try to load firmware
    here = os.path.dirname(__file__)
    fw_path = os.path.join(here, "..", "firmware", "measat_releaseX1.8.hex")
    fw_path = os.path.normpath(fw_path)

    if not os.path.exists(fw_path):
        raise RuntimeError(
            f"Firmware file not found at {fw_path!r}. "
            "Place measat_releaseX1.8.hex in the firmware/ directory."
        )

    print(f"Loading 82357B firmware from {fw_path!r} ...")
    for attempt in range(1, 4):
        if attempt > 1:
            print(f"  Firmware load attempt {attempt} ...")
        try:
            # Use a short timeout: on macOS the first attempt almost always
            # times out (IOKit enumeration is slow).  We retry immediately
            # rather than waiting the full timeout a second time.
            return load_firmware(fw_path, timeout=5.0)
        except RuntimeError:
            # Check if PID=0x0718 appeared after the polling timeout.
            all_devs = list(usb.core.find(idVendor=USB_VENDOR_ID_AGILENT, find_all=True) or [])
            for d in all_devs:
                if d.idProduct == USB_DEVICE_ID_82357B:
                    return _setup_device(d)
            # Retry only if the pre-firmware device (PID=0x0518) is still visible.
            pids = {d.idProduct for d in all_devs}
            if USB_DEVICE_ID_82357B_PREINIT not in pids:
                # Neither PID found – give up.
                raise
            # PID=0x0518 still present; immediately retry firmware load.

    raise RuntimeError(
        "82357B firmware load failed after 3 attempts. "
        "Check USB connection and firmware file."
    )


def _setup_device(dev: usb.core.Device) -> usb.core.Device:
    """Detach kernel driver, set configuration, and clear endpoint stalls."""
    # Detach kernel driver on interface 0 if active
    try:
        if dev.is_kernel_driver_active(0):
            dev.detach_kernel_driver(0)
    except Exception:
        pass

    try:
        dev.set_configuration()
    except Exception:
        pass   # already configured

    # Send XFER_ABORT (with flush) to reset any in-progress or stalled
    # transfers left over from a previous session.  This prevents the
    # bulk OUT endpoint from being permanently NAK'd after a Ctrl-C.
    # wValue=0xa0 (XFER_ABORT), wIndex=0x01 (XA_FLUSH)
    try:
        dev.ctrl_transfer(
            bmRequestType=0xC0,   # CTRL_IN
            bRequest=0x04,        # CTRL_REQUEST
            wValue=0xa0,          # CTRL_XFER_ABORT
            wIndex=0x01,          # XA_FLUSH
            data_or_wLength=2,
            timeout=500,
        )
    except Exception:
        pass

    # Clear any stalled pipes from a previous session
    from .constants import EP_BULK_OUT, EP_BULK_IN, EP_INTR_IN
    for ep in (EP_BULK_OUT, EP_BULK_IN, EP_INTR_IN):
        try:
            dev.clear_halt(ep)
        except Exception:
            pass

    # Drain any pending interrupt packets left over from a previous session.
    # Stale READ_COMPLETE / WRITE_COMPLETE interrupts on EP_INTR_IN can
    # confuse wait_write_complete() on the next open and cause spurious
    # timeouts in gpib_command().
    for _ in range(8):
        try:
            dev.read(EP_INTR_IN, 8, timeout=50)
        except usb.core.USBError:
            break

    return dev
