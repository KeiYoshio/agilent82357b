"""
GPIB operation layer for the Agilent 82357B.

Implements the GPIB bus operations (write, read, command, IFC, REN, addressing)
by translating them into bulk USB transfers via USBDriver.

Protocol ported from Agilent_82357_AB.m (GPL-2.0,
Frank Mori Hess / Guilhem Vavelin).
"""

from __future__ import annotations

import struct
import time

from .usb_driver import USBDriver
from .constants import (
    # Bulk commands
    CMD_WRITE,
    CMD_READ,
    # Write flags
    AWF_SEND_EOI,
    AWF_NO_FAST_TALKER_FIRST_BYTE,
    AWF_NO_FAST_TALKER,
    AWF_NO_ADDRESS,
    AWF_ATN,
    # Read flags
    ARF_END_ON_EOI,
    ARF_NO_ADDRESS,
    ARF_END_ON_EOS,
    # Trailing read flags
    ATRF_EOI,
    ATRF_EOS,
    # Registers
    REG_AUXCR,
    REG_ADR,
    REG_PPR,
    REG_SPMR,
    REG_IMR0,
    REG_IMR1,
    REG_HW_CONTROL,
    REG_LED_CONTROL,
    REG_RESET_TO_POWERUP,
    REG_PROTOCOL_CONTROL,
    REG_FAST_TALKER_T1,
    # HW_CONTROL bits
    HWC_NOT_TI_RESET,
    HWC_SYSTEM_CONTROLLER,
    HWC_NOT_PARALLEL_POLL,
    HWC_OSCILLATOR_5V_ON,
    HWC_OUTPUT_5V_ON,
    HWC_CPLD_3V_ON,
    # LED bits
    LED_FAIL_LED_ON,
    LED_FIRMWARE_LED_CONTROL,
    # RESET bits
    RESET_SPACEBALL,
    # PROTOCOL bits
    PROTOCOL_WRITE_COMPLETE_IRQ_EN,
    # AUX commands
    AUX_CS,
    AUX_CHIP_RESET,
    AUX_NBAF,
    AUX_HLDE,
    AUX_TON,
    AUX_LON,
    AUX_RSV2,
    AUX_INVAL,
    AUX_RPP,
    AUX_STDL,
    AUX_VSTDL,
    AUX_SIC,
    AUX_SRE,
    AUX_RQC,
    AUX_GTS,
    AUX_TCA,
    # IMR bits
    IMR0_BOIE,
    IMR0_BIIE,
    IMR1_SRQIE,
    # Address constants
    ADDRESS_MASK,
    # GPIB bus commands
    GPIB_UNL,
    GPIB_UNT,
    gpib_lad,
    gpib_tad,
)

# Fast-talker T1 conversion constants (from source)
_FT_NANOSEC_PER_BIT = 21
_FT_MAX_VALUE = 0x72
_FT_MIN_VALUE = 0x11


def _nanosec_to_ft_bits(nanosec: int) -> int:
    bits = (nanosec + _FT_NANOSEC_PER_BIT // 2) // _FT_NANOSEC_PER_BIT
    return max(_FT_MIN_VALUE, min(_FT_MAX_VALUE, bits))


class GPIBController:
    """
    High-level GPIB controller built on top of USBDriver.

    Parameters
    ----------
    driver : USBDriver
    pad : int
        Primary address of the controller (usually 0).
    """

    def __init__(self, driver: USBDriver, pad: int = 0) -> None:
        self._drv = driver
        self._pad = pad
        self._hw_control_bits: int = 0
        self._eos_char: int = 0
        self._eos_mode: int = 0   # bit 2 = REOS

    # ------------------------------------------------------------------
    # Initialization
    # ------------------------------------------------------------------

    def initialize(self) -> None:
        """
        Full hardware initialization sequence (ported from init_interface).

        Must be called once after the USB device is opened.
        """
        drv = self._drv

        # Phase 1: firmware soft reset
        drv.write_registers([
            (REG_LED_CONTROL,      LED_FAIL_LED_ON),
            (REG_RESET_TO_POWERUP, RESET_SPACEBALL),
        ])
        time.sleep(0.002)   # 2 ms reset settling

        # Release TI hardware reset BEFORE configuring the TMS9914.
        # go_idle() clears HWC_NOT_TI_RESET (asserts hardware reset on the
        # TMS9914).  While the TMS9914 is held in hardware reset it ignores
        # all AUXCR writes, so Phase 2's AUX_CHIP_RESET (software-reset
        # release) would be silently discarded.  The chip would come out of
        # hardware reset later (when request_system_control() writes
        # REG_HW_CONTROL) but remain stuck in software reset, causing every
        # subsequent GPIB bus operation to hang.
        hw = drv.read_register(REG_HW_CONTROL)
        self._hw_control_bits = (hw & ~0x07) | HWC_NOT_TI_RESET | HWC_NOT_PARALLEL_POLL
        drv.write_register(REG_HW_CONTROL, self._hw_control_bits)
        time.sleep(0.001)   # let TMS9914 come out of hardware reset

        # Phase 2: configure TMS9914 and firmware registers
        ft_bits = _nanosec_to_ft_bits(800)

        drv.write_registers([
            (REG_AUXCR,            AUX_NBAF),
            (REG_AUXCR,            AUX_HLDE),
            (REG_AUXCR,            AUX_TON),
            (REG_AUXCR,            AUX_LON),
            (REG_AUXCR,            AUX_RSV2),
            (REG_AUXCR,            AUX_INVAL),
            (REG_AUXCR,            AUX_RPP),
            (REG_AUXCR,            AUX_STDL),
            (REG_AUXCR,            AUX_VSTDL),
            (REG_FAST_TALKER_T1,   ft_bits),
            (REG_ADR,              self._pad & ADDRESS_MASK),
            (REG_PPR,              0),
            (REG_SPMR,             0),
            (REG_PROTOCOL_CONTROL, PROTOCOL_WRITE_COMPLETE_IRQ_EN),
            (REG_IMR0,             IMR0_BOIE | IMR0_BIIE),
            (REG_IMR1,             IMR1_SRQIE),
            (REG_AUXCR,            AUX_CHIP_RESET),  # release software reset
            (REG_LED_CONTROL,      LED_FIRMWARE_LED_CONTROL),
        ])

    # ------------------------------------------------------------------
    # Bus control
    # ------------------------------------------------------------------

    def interface_clear(self, assert_ifc: bool = True) -> None:
        """Assert (or de-assert) the IFC line."""
        value = AUX_SIC
        if assert_ifc:
            value |= AUX_CS
        self._drv.write_register(REG_AUXCR, value)

    def remote_enable(self, enable: bool) -> None:
        """Assert or de-assert the REN line."""
        value = AUX_SRE
        if enable:
            value |= AUX_CS
        self._drv.write_register(REG_AUXCR, value)

    def go_to_standby(self) -> None:
        """Release active controller (GTS)."""
        self._drv.write_register(REG_AUXCR, AUX_GTS)

    def take_control(self, synchronous: bool = False) -> None:
        """Become active controller (TCA or TCS)."""
        value = AUX_TCA if not synchronous else (AUX_TCA | 0x01)
        self._drv.write_register(REG_AUXCR, value)

    def request_system_control(self, request: bool) -> None:
        """Request or release system controller status."""
        drv = self._drv
        if request:
            aux_val = AUX_RQC
            self._hw_control_bits |= HWC_SYSTEM_CONTROLLER
        else:
            aux_val = 0x12   # AUX_RLC
            self._hw_control_bits &= ~HWC_SYSTEM_CONTROLLER
        drv.write_registers([
            (REG_AUXCR,     aux_val),
            (REG_HW_CONTROL, self._hw_control_bits),
        ])

    # ------------------------------------------------------------------
    # Addressing
    # ------------------------------------------------------------------

    def address_instrument(self, pad: int, sad: int = 0) -> None:
        """
        Address the instrument at *pad* as listener, controller as talker.

        Sends: UNL + LAD(pad) [+ SAD(sad)] + MTA(controller)
        under ATN.
        """
        cmd = bytearray()
        cmd.append(GPIB_UNL)
        cmd.append(gpib_lad(pad))
        if sad:
            cmd.append(0x60 + (sad & 0x1f))
        cmd.append(gpib_tad(self._pad))
        self.gpib_command(bytes(cmd))

    def address_instrument_as_talker(self, pad: int, sad: int = 0) -> None:
        """
        Address the instrument at *pad* as talker, controller as listener.

        Sends: UNT + MLA(controller) + TAD(pad) [+ SAD(sad)]
        under ATN.
        """
        cmd = bytearray()
        cmd.append(GPIB_UNT)
        cmd.append(gpib_lad(self._pad))
        cmd.append(gpib_tad(pad))
        if sad:
            cmd.append(0x60 + (sad & 0x1f))
        self.gpib_command(bytes(cmd))

    # ------------------------------------------------------------------
    # Data transfer
    # ------------------------------------------------------------------

    def gpib_write(self, data: bytes | str, send_eoi: bool = True) -> int:
        """
        Write data to the currently-addressed GPIB instrument.

        Parameters
        ----------
        data : bytes or str
            Data to send.  Strings are encoded as ASCII.
        send_eoi : bool
            If True (default), EOI is asserted with the last byte.

        Returns
        -------
        int
            Number of bytes accepted by the instrument.
        """
        if isinstance(data, str):
            data = data.encode("ascii")

        out = bytearray()
        out.append(CMD_WRITE)
        out.append(0)    # primary address (unused when AWF_NO_ADDRESS set)
        out.append(0)    # secondary address
        flags = AWF_NO_ADDRESS | AWF_NO_FAST_TALKER_FIRST_BYTE
        if send_eoi:
            flags |= AWF_SEND_EOI
        out.append(flags)
        out += struct.pack("<I", len(data))
        out += data

        self._drv.send_bulk(bytes(out))

        # Wait for WRITE_COMPLETE interrupt, then get byte count via XFER_STATUS
        self._drv.wait_write_complete(timeout_ms=self._drv.timeout_ms)
        _status, nbytes = self._drv.xfer_status()
        return nbytes

    def gpib_read(
        self,
        max_len: int = 4096,
        eos_char: int | None = None,
    ) -> tuple[bytes, bool]:
        """
        Read data from the currently-addressed GPIB instrument.

        Parameters
        ----------
        max_len : int
            Maximum number of data bytes to read.
        eos_char : int or None
            If given, reading terminates on this EOS character.

        Returns
        -------
        (data, end)
            data : bytes – received payload (without trailing flag byte)
            end  : bool  – True if EOI or EOS was seen
        """
        out = bytearray()
        out.append(CMD_READ)
        out.append(0)    # primary address (unused)
        out.append(0)    # secondary address
        flags = ARF_NO_ADDRESS | ARF_END_ON_EOI
        if eos_char is not None:
            flags |= ARF_END_ON_EOS
        out.append(flags)
        out += struct.pack("<I", max_len)
        eos = eos_char if eos_char is not None else self._eos_char
        out.append(eos & 0xff)

        self._drv.send_bulk(bytes(out))

        # Response: up to max_len data bytes + 1 trailing flag byte
        try:
            raw = self._drv.recv_bulk(max_len + 1)
        except Exception:
            # recv_bulk timed out: the firmware stays stuck in CMD_READ state
            # and will reject the next CMD_READ on EP_BULK_OUT.  Abort the
            # pending operation now so subsequent commands are not blocked.
            self._drv.recover_read_timeout()
            raise

        if len(raw) >= 1:
            trailing = raw[-1]
            payload  = raw[:-1]
            end = bool(trailing & (ATRF_EOI | ATRF_EOS))
        else:
            payload = b""
            end = False

        return bytes(payload), end

    def gpib_command(self, data: bytes) -> int:
        """
        Send GPIB bus commands (ATN asserted).

        Used for addressing, IFC commands, etc.
        """
        out = bytearray()
        out.append(CMD_WRITE)
        out.append(0)
        out.append(0)
        flags = AWF_NO_ADDRESS | AWF_NO_FAST_TALKER_FIRST_BYTE | AWF_ATN | AWF_NO_FAST_TALKER
        out.append(flags)
        out += struct.pack("<I", len(data))
        out += data

        self._drv.send_bulk(bytes(out))
        # Wait for WRITE_COMPLETE before returning (ATN commands need
        # to fully complete on the GPIB bus before the next operation)
        self._drv.wait_write_complete(timeout_ms=self._drv.timeout_ms)
        _status, nbytes = self._drv.xfer_status()
        return nbytes

    # ------------------------------------------------------------------
    # EOS
    # ------------------------------------------------------------------

    def enable_eos(self, eos_byte: int) -> None:
        """Enable EOS-termination on reads."""
        self._eos_char = eos_byte & 0xff
        self._eos_mode = 0x04   # REOS bit

    def disable_eos(self) -> None:
        """Disable EOS-termination on reads."""
        self._eos_mode = 0

    # ------------------------------------------------------------------
    # Cleanup
    # ------------------------------------------------------------------

    def go_idle(self) -> None:
        """Put the hardware in a low-power idle state (called on close)."""
        drv = self._drv
        self._hw_control_bits &= ~HWC_NOT_TI_RESET
        drv.write_registers([
            (REG_AUXCR,            AUX_CS | AUX_CHIP_RESET),
            (REG_HW_CONTROL,       self._hw_control_bits),
            (REG_PROTOCOL_CONTROL, 0),
            (REG_IMR0,             0),
            (REG_IMR1,             0),
            (REG_LED_CONTROL,      0),
        ])
