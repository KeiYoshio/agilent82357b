"""
PyVISA-compatible ResourceManager and GPIBResource.

Usage
-----
    import agilent82357b

    rm   = agilent82357b.ResourceManager()
    inst = rm.open_resource('GPIB0::22::INSTR')
    print(inst.query('*IDN?'))
    inst.close()
    rm.close()
"""

from __future__ import annotations

import re
import time
import usb.core

from .firmware_loader import open_device
from .usb_driver import USBDriver
from .gpib_controller import GPIBController
from .constants import (
    USB_VENDOR_ID_AGILENT,
    USB_DEVICE_ID_82357B,
    USB_DEVICE_ID_82357B_PREINIT,
)

# Default read buffer size
_DEFAULT_CHUNK = 4096


class GPIBResource:
    """
    A single GPIB instrument resource, mimicking the pyvisa Resource API.

    Parameters
    ----------
    controller : GPIBController
    pad : int
        Primary GPIB address of the instrument.
    sad : int
        Secondary address (0 = none).
    timeout_ms : int
        Read/write timeout in milliseconds.
    """

    def __init__(
        self,
        controller: GPIBController,
        pad: int,
        sad: int = 0,
        timeout_ms: int = 5000,
    ) -> None:
        self._ctrl  = controller
        self._pad   = pad
        self._sad   = sad
        self._timeout_ms = timeout_ms
        self._read_termination  = "\n"
        self._write_termination = "\n"

    # ------------------------------------------------------------------
    # Properties
    # ------------------------------------------------------------------

    @property
    def timeout(self) -> int:
        """Timeout in milliseconds."""
        return self._timeout_ms

    @timeout.setter
    def timeout(self, value: int) -> None:
        self._timeout_ms = int(value)
        self._ctrl._drv.timeout_ms = int(value)

    # ------------------------------------------------------------------
    # Core I/O
    # ------------------------------------------------------------------

    def write(self, message: str) -> int:
        """
        Send *message* to the instrument (write terminator appended).

        Returns the number of bytes written.
        """
        payload = message + self._write_termination
        self._ctrl.address_instrument(self._pad, self._sad)
        return self._ctrl.gpib_write(payload.encode("ascii"), send_eoi=True)

    def read(self) -> str:
        """
        Read a response from the instrument (up to _DEFAULT_CHUNK bytes).

        Returns the decoded string with trailing whitespace stripped.
        """
        self._ctrl.address_instrument_as_talker(self._pad, self._sad)
        data, _end = self._ctrl.gpib_read(max_len=_DEFAULT_CHUNK)
        return data.decode("ascii", errors="replace").rstrip()

    def query(self, message: str) -> str:
        """Write *message* and immediately read the response."""
        self.write(message)
        return self.read()

    def read_bytes(self, count: int) -> bytes:
        """Read exactly *count* bytes from the instrument."""
        self._ctrl.address_instrument_as_talker(self._pad, self._sad)
        data, _end = self._ctrl.gpib_read(max_len=count)
        return data

    def write_bytes(self, data: bytes) -> int:
        """Send raw bytes to the instrument."""
        self._ctrl.address_instrument(self._pad, self._sad)
        return self._ctrl.gpib_write(data, send_eoi=True)

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def close(self) -> None:
        """Release this resource (does not close the USB device)."""
        pass   # Shared controller; actual close handled by ResourceManager


class ResourceManager:
    """
    PyVISA-compatible ResourceManager for the Agilent 82357B.

    A single ResourceManager owns one USB device / GPIBController.
    Multiple GPIBResource objects can be opened from it, sharing
    the underlying controller.

    Parameters
    ----------
    controller_pad : int
        GPIB address of the controller (default 0).
    timeout_ms : int
        Default timeout for USB transfers in milliseconds.
    """

    def __init__(
        self,
        controller_pad: int = 0,
        timeout_ms: int = 5000,
    ) -> None:
        self._dev   = open_device()
        self._drv   = USBDriver(self._dev, timeout_ms=timeout_ms)
        self._ctrl  = GPIBController(self._drv, pad=controller_pad)
        self._ctrl.initialize()
        # Become system controller: enables HWC_SYSTEM_CONTROLLER in hardware
        # and sends AUX_RQC so the TMS9914 takes control of the GPIB bus.
        # Without this, AUX_SRE cannot actually drive the REN line, leaving
        # all instruments in LOCAL mode (HP 34401A error 550).
        self._ctrl.request_system_control(True)
        # Assert IFC to reset the bus, then enable remote mode
        self._ctrl.interface_clear(assert_ifc=True)
        time.sleep(0.1)
        self._ctrl.interface_clear(assert_ifc=False)
        self._ctrl.remote_enable(True)
        self._resources: list[GPIBResource] = []

    # ------------------------------------------------------------------
    # Resource operations
    # ------------------------------------------------------------------

    def open_resource(
        self,
        resource_name: str,
        timeout_ms: int | None = None,
    ) -> GPIBResource:
        """
        Open a GPIB instrument resource.

        Parameters
        ----------
        resource_name : str
            VISA resource string, e.g. ``'GPIB0::22::INSTR'``
            or ``'GPIB::22::INSTR'`` or ``'GPIB0::22::0::INSTR'``.
        timeout_ms : int, optional
            Override the default timeout.

        Returns
        -------
        GPIBResource
        """
        pad, sad = _parse_resource_name(resource_name)
        tmo = timeout_ms if timeout_ms is not None else self._drv.timeout_ms
        res = GPIBResource(self._ctrl, pad=pad, sad=sad, timeout_ms=tmo)
        self._resources.append(res)
        return res

    def list_resources(self) -> list[str]:
        """
        Return resource strings for all connected Agilent 82357B adapters.

        This returns the board-level resource; instrument discovery
        requires querying each GPIB address, which is not implemented here.
        """
        found: list[str] = []
        devices = usb.core.find(
            idVendor=USB_VENDOR_ID_AGILENT,
            idProduct=USB_DEVICE_ID_82357B,
            find_all=True,
        )
        for i, _d in enumerate(devices or []):
            found.append(f"GPIB{i}::INTFC")
        return found

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def close(self) -> None:
        """Shut down the controller and release the USB device."""
        try:
            self._ctrl.go_idle()
        except Exception:
            pass
        self._drv.close()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_RESOURCE_RE = re.compile(
    r"GPIB\d*::(\d+)(?:::(\d+))?(?:::INSTR)?$",
    re.IGNORECASE,
)


def _parse_resource_name(name: str) -> tuple[int, int]:
    """
    Parse a GPIB VISA resource name and return (pad, sad).

    Accepted formats:
        GPIB0::22::INSTR
        GPIB::22::INSTR
        GPIB0::22::0::INSTR
        GPIB0::22
    """
    m = re.match(
        r"GPIB\d*::(\d+)(?:::(\d+)(?:::INSTR)?|(?:::INSTR))?$",
        name.strip(),
        re.IGNORECASE,
    )
    if not m:
        raise ValueError(
            f"Cannot parse VISA resource name {name!r}. "
            "Expected format: GPIB0::22::INSTR"
        )
    pad = int(m.group(1))
    sad = int(m.group(2)) if m.group(2) else 0
    return pad, sad
