"""
USB bulk/control communication layer for the Agilent 82357B.

All low-level USB I/O is handled here; the GPIB logic lives in gpib_controller.py.
"""

from __future__ import annotations

import struct
import time
import usb.core
import usb.util

from .constants import (
    EP_BULK_OUT,
    EP_BULK_IN,
    EP_INTR_IN,
    CTRL_IN,
    CTRL_OUT,
    CTRL_REQUEST,
    CTRL_XFER_ABORT,
    CTRL_XFER_STATUS,
    XA_FLUSH,
    CMD_WR_REGS,
    CMD_RD_REGS,
)


class USBDriver:
    """
    Low-level USB driver for the 82357B.

    Parameters
    ----------
    dev : usb.core.Device
        An open, configured usb.core.Device for the 82357B.
    timeout_ms : int
        Default USB transfer timeout in milliseconds.
    """

    def __init__(self, dev: usb.core.Device, timeout_ms: int = 5000) -> None:
        self._dev = dev
        self.timeout_ms = timeout_ms

    # ------------------------------------------------------------------
    # Bulk transfers
    # ------------------------------------------------------------------

    def send_bulk(self, data: bytes | bytearray) -> int:
        """Write data to the bulk-OUT endpoint. Returns bytes written."""
        n = self._dev.write(EP_BULK_OUT, data, timeout=self.timeout_ms)
        if n != len(data):
            raise IOError(f"Bulk OUT: sent {n}/{len(data)} bytes")
        return n

    def recv_bulk(self, length: int) -> bytes:
        """Read up to *length* bytes from the bulk-IN endpoint."""
        data = self._dev.read(EP_BULK_IN, length, timeout=self.timeout_ms)
        return bytes(data)

    # ------------------------------------------------------------------
    # Control transfers
    # ------------------------------------------------------------------

    def recv_control(self, value: int, index: int = 0, length: int = 8) -> bytes:
        """
        Vendor-specific IN control transfer.

        Parameters match the 82357B control protocol:
            bRequest  = 0x04   (CTRL_REQUEST)
            wValue    = XFER_STATUS or XFER_ABORT
        """
        data = self._dev.ctrl_transfer(
            bmRequestType=CTRL_IN,
            bRequest=CTRL_REQUEST,
            wValue=value,
            wIndex=index,
            data_or_wLength=length,
            timeout=self.timeout_ms,
        )
        return bytes(data)

    # ------------------------------------------------------------------
    # Register read/write helpers
    # ------------------------------------------------------------------

    def write_registers(self, pairs: list[tuple[int, int]]) -> None:
        """
        Write one or more firmware/TMS9914 registers.

        Parameters
        ----------
        pairs : list of (address, value) tuples
        """
        if len(pairs) > 31:
            raise ValueError("write_registers: max 31 pairs per call")

        out = bytearray()
        out.append(CMD_WR_REGS)
        out.append(len(pairs))
        for addr, val in pairs:
            out.append(addr & 0xff)
            out.append(val & 0xff)

        self.send_bulk(bytes(out))

        resp = self.recv_bulk(0x20)
        if len(resp) < 2:
            raise IOError("write_registers: short response")
        if resp[0] != ((~CMD_WR_REGS) & 0xff):
            raise IOError(
                f"write_registers: unexpected response byte 0x{resp[0]:02x} "
                f"(expected 0x{(~CMD_WR_REGS)&0xff:02x})"
            )
        if resp[1] != 0:
            raise IOError(f"write_registers: error code 0x{resp[1]:02x}")

    def write_register(self, addr: int, value: int) -> None:
        """Convenience: write a single register."""
        self.write_registers([(addr, value)])

    def read_registers(self, addresses: list[int]) -> list[int]:
        """
        Read one or more firmware/TMS9914 registers.

        Returns a list of values in the same order as *addresses*.
        """
        if len(addresses) > 62:
            raise ValueError("read_registers: max 62 addresses per call")

        out = bytearray()
        out.append(CMD_RD_REGS)
        out.append(len(addresses))
        for addr in addresses:
            out.append(addr & 0xff)

        self.send_bulk(bytes(out))

        resp = self.recv_bulk(0x20)
        if len(resp) < 2 + len(addresses):
            raise IOError(
                f"read_registers: response too short ({len(resp)} bytes)"
            )
        if resp[0] != ((~CMD_RD_REGS) & 0xff):
            raise IOError(
                f"read_registers: unexpected response byte 0x{resp[0]:02x}"
            )
        if resp[1] != 0:
            raise IOError(f"read_registers: error code 0x{resp[1]:02x}")
        return list(resp[2:2 + len(addresses)])

    def read_register(self, addr: int) -> int:
        """Convenience: read a single register."""
        return self.read_registers([addr])[0]

    # ------------------------------------------------------------------
    # Transfer control
    # ------------------------------------------------------------------

    def abort(self, flush: bool = False) -> None:
        """
        Send XFER_ABORT control message.

        If *flush* is True the USB FIFO is flushed (XA_FLUSH flag set).
        """
        index = XA_FLUSH if flush else 0
        resp = self.recv_control(CTRL_XFER_ABORT, index=index, length=2)
        if len(resp) < 2:
            raise IOError("abort: short response")
        if resp[0] != ((~CTRL_XFER_ABORT) & 0xff):
            raise IOError(f"abort: unexpected response 0x{resp[0]:02x}")
        # Error codes 0 (success) and 6 (flushing) are acceptable
        if resp[1] not in (0, 6, 7) and not (flush and resp[1] == 6):
            raise IOError(f"abort: error code 0x{resp[1]:02x}")

    def xfer_status(self) -> tuple[int, int]:
        """
        Query transfer status via XFER_STATUS control message.

        Returns
        -------
        (status_byte, bytes_transferred)
        """
        resp = self.recv_control(CTRL_XFER_STATUS, length=8)
        if len(resp) < 6:
            raise IOError(f"xfer_status: short response ({len(resp)} bytes)")
        status = resp[0]
        count  = struct.unpack_from("<I", resp, 2)[0]
        return status, count

    def wait_write_complete(self, timeout_ms: int | None = None) -> bool:
        """
        Wait for WRITE_COMPLETE interrupt from endpoint 0x88.

        The 82357B signals write completion via its interrupt endpoint.
        Bit 1 of the first byte of the interrupt packet is AIF_WRITE_COMPLETE_BN.

        Returns True if WRITE_COMPLETE was received, False on timeout.
        """
        if timeout_ms is None:
            timeout_ms = self.timeout_ms

        deadline = time.monotonic() + timeout_ms / 1000.0
        while time.monotonic() < deadline:
            remaining_ms = max(10, int((deadline - time.monotonic()) * 1000))
            try:
                data = self._dev.read(EP_INTR_IN, 8, timeout=min(remaining_ms, 200))
                if len(data) >= 1:
                    flags = data[0]
                    if flags & 0x02:   # AIF_WRITE_COMPLETE_BN = bit 1
                        return True
                    # SRQ (bit 0) or READ_COMPLETE (bit 2) arrived instead;
                    # loop and wait for WRITE_COMPLETE
            except usb.core.USBError:
                pass   # timeout on this poll, try again
        return False

    def recover_read_timeout(self) -> None:
        """
        Recovery after recv_bulk times out during a CMD_READ operation.

        After a bulk-IN timeout the 82357B firmware remains in CMD_READ state
        and rejects the next CMD_READ on EP_BULK_OUT.  If that second write
        also times out, AbortPipe() permanently stalls EP_BULK_OUT.

        Sending XFER_ABORT via EP0 cancels the pending firmware operation so
        that subsequent bulk-OUT commands are accepted normally.
        """
        try:
            self.abort(flush=True)
        except Exception:
            pass
        for ep in (EP_BULK_IN, EP_BULK_OUT, EP_INTR_IN):
            try:
                self._dev.clear_halt(ep)
            except Exception:
                pass

    def drain_interrupt(self, timeout_ms: int = 500) -> int:
        """
        Read and discard one pending interrupt packet from EP 0x88.

        After gpib_read() the device sends a READ_COMPLETE interrupt (bit 2).
        If this packet is not consumed the device NAKs the next bulk OUT
        transfer.  Call this once after every recv_bulk() that terminates a
        GPIB read.

        Returns the first flags byte (0 if nothing arrived within timeout_ms).
        """
        try:
            data = self._dev.read(EP_INTR_IN, 8, timeout=timeout_ms)
            return data[0] if len(data) >= 1 else 0
        except usb.core.USBError:
            return 0

    def close(self) -> None:
        """Release the USB device."""
        usb.util.dispose_resources(self._dev)
