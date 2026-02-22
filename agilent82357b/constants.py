"""
Protocol constants for the Agilent 82357B USB-GPIB adapter.

Derived from Agilent_82357_AB.h, ezusb.h, and tms9914.h
(macosx-gpib-lib by Frank Mori Hess / Guilhem Vavelin, GPL-2.0).
"""

# ---------------------------------------------------------------------------
# USB VID / PID
# ---------------------------------------------------------------------------
USB_VENDOR_ID_AGILENT = 0x0957

USB_DEVICE_ID_82357A_PREINIT = 0x0007   # 82357A before firmware
USB_DEVICE_ID_82357A         = 0x0107   # 82357A after firmware
USB_DEVICE_ID_82357B_PREINIT = 0x0518   # 82357B before firmware
USB_DEVICE_ID_82357B         = 0x0718   # 82357B after firmware

# ---------------------------------------------------------------------------
# 82357B endpoint addresses (as USB addresses, not pipe indices)
# ---------------------------------------------------------------------------
EP_BULK_OUT   = 0x06   # Bulk OUT
EP_BULK_IN    = 0x82   # Bulk IN
EP_INTR_IN    = 0x88   # Interrupt IN

# ---------------------------------------------------------------------------
# Bulk command codes (first byte of bulk-out packet)
# ---------------------------------------------------------------------------
CMD_WRITE    = 0x01   # DATA_PIPE_CMD_WRITE
CMD_READ     = 0x03   # DATA_PIPE_CMD_READ
CMD_WR_REGS  = 0x04   # DATA_PIPE_CMD_WR_REGS
CMD_RD_REGS  = 0x05   # DATA_PIPE_CMD_RD_REGS

# ---------------------------------------------------------------------------
# GPIB Write Flags  (AWF_*)
# ---------------------------------------------------------------------------
AWF_SEND_EOI                 = 0x01
AWF_NO_FAST_TALKER_FIRST_BYTE = 0x02
AWF_NO_FAST_TALKER           = 0x04
AWF_NO_ADDRESS               = 0x08
AWF_ATN                      = 0x10
AWF_SEPARATE_HEADER          = 0x80

# ---------------------------------------------------------------------------
# GPIB Read Flags  (ARF_*)
# ---------------------------------------------------------------------------
ARF_END_ON_EOI     = 0x01
ARF_NO_ADDRESS     = 0x02
ARF_END_ON_EOS     = 0x04
ARF_SPOLL          = 0x08

# ---------------------------------------------------------------------------
# GPIB Trailing Read Flags  (ATRF_*)
# ---------------------------------------------------------------------------
ATRF_EOI         = 0x01
ATRF_ATN         = 0x02
ATRF_IFC         = 0x04
ATRF_EOS         = 0x08
ATRF_ABORT       = 0x10
ATRF_COUNT       = 0x20
ATRF_DEAD_BUS    = 0x40
ATRF_UNADDRESSED = 0x80

# ---------------------------------------------------------------------------
# Interrupt flag bit numbers  (AIF_*_BN)
# ---------------------------------------------------------------------------
AIF_SRQ_BN            = 0
AIF_WRITE_COMPLETE_BN = 1
AIF_READ_COMPLETE_BN  = 2

# ---------------------------------------------------------------------------
# Control transfer values (wValue)
# ---------------------------------------------------------------------------
CTRL_XFER_ABORT  = 0xa0
CTRL_XFER_STATUS = 0xb0
CTRL_REQUEST     = 0x04   # bRequest for all control messages

# Control transfer bmRequestType
CTRL_IN  = 0xC0   # USB_DIR_IN | USB_TYPE_VENDOR | USB_RECIP_DEVICE
CTRL_OUT = 0x40   # USB_TYPE_VENDOR | USB_RECIP_DEVICE

# XFER_STATUS byte-0 bits
XS_COMPLETED = 0x01
XS_READ      = 0x02

# XFER_ABORT type
XA_FLUSH = 0x01

# ---------------------------------------------------------------------------
# Firmware / hardware registers (addresses sent in WR_REGS / RD_REGS)
# ---------------------------------------------------------------------------
REG_HW_CONTROL      = 0x0a
REG_LED_CONTROL     = 0x0b
REG_RESET_TO_POWERUP = 0x0c
REG_PROTOCOL_CONTROL = 0x0d
REG_FAST_TALKER_T1  = 0x0e

# TMS9914-compatible registers (write)
REG_IMR0 = 0x00   # interrupt mask 0
REG_IMR1 = 0x01   # interrupt mask 1
REG_AUXCR = 0x03  # auxiliary command
REG_ADR  = 0x04   # address register
REG_SPMR = 0x05   # serial poll mode register
REG_PPR  = 0x06   # parallel poll register
REG_CDOR = 0x07   # data out register

# TMS9914-compatible registers (read)
REG_ISR0 = 0x00   # interrupt status 0
REG_ISR1 = 0x01   # interrupt status 1
REG_ADSR = 0x02   # address status
REG_BSR  = 0x03   # bus status
REG_CPTR = 0x06   # command pass thru
REG_DIR  = 0x07   # data in register

# ---------------------------------------------------------------------------
# HW_CONTROL bits
# ---------------------------------------------------------------------------
HWC_NOT_TI_RESET    = 0x01
HWC_SYSTEM_CONTROLLER = 0x02
HWC_NOT_PARALLEL_POLL = 0x04
HWC_OSCILLATOR_5V_ON  = 0x08
HWC_OUTPUT_5V_ON      = 0x20
HWC_CPLD_3V_ON        = 0x80

# ---------------------------------------------------------------------------
# LED_CONTROL bits
# ---------------------------------------------------------------------------
LED_FIRMWARE_LED_CONTROL = 0x01
LED_FAIL_LED_ON          = 0x20
LED_READY_LED_ON         = 0x40
LED_ACCESS_LED_ON        = 0x80

# ---------------------------------------------------------------------------
# RESET_TO_POWERUP bits
# ---------------------------------------------------------------------------
RESET_SPACEBALL = 0x01

# ---------------------------------------------------------------------------
# PROTOCOL_CONTROL bits
# ---------------------------------------------------------------------------
PROTOCOL_WRITE_COMPLETE_IRQ_EN = 0x01

# ---------------------------------------------------------------------------
# TMS9914 AUX command bits
# ---------------------------------------------------------------------------
AUX_CS        = 0x80   # set instead of clear
AUX_CHIP_RESET = 0x00
AUX_INVAL     = 0x01
AUX_RHDF      = 0x02
AUX_HLDE      = 0x04
AUX_NBAF      = 0x05
AUX_LON       = 0x09
AUX_TON       = 0x0a
AUX_GTS       = 0x0b
AUX_TCA       = 0x0c
AUX_TCS       = 0x0d
AUX_RPP       = 0x0e
AUX_SIC       = 0x0f
AUX_SRE       = 0x10
AUX_RQC       = 0x11
AUX_RLC       = 0x12
AUX_STDL      = 0x15
AUX_VSTDL     = 0x17
AUX_RSV2      = 0x18

# ---------------------------------------------------------------------------
# IMR0 bits
# ---------------------------------------------------------------------------
IMR0_BOIE = 0x10
IMR0_BIIE = 0x20

# ---------------------------------------------------------------------------
# IMR1 bits
# ---------------------------------------------------------------------------
IMR1_SRQIE = 0x02

# ---------------------------------------------------------------------------
# ADR bits
# ---------------------------------------------------------------------------
ADDRESS_MASK = 0x1f

# ---------------------------------------------------------------------------
# GPIB bus commands (sent over ATN)
# ---------------------------------------------------------------------------
GPIB_UNL = 0x3f   # unlisten
GPIB_UNT = 0x5f   # untalk
GPIB_GTL = 0x01   # go to local
GPIB_SDC = 0x04   # selective device clear
GPIB_GET = 0x08   # group execute trigger
GPIB_TCT = 0x09   # take control

def gpib_lad(pad: int) -> int:
    """Listen Address (0x20 + pad)."""
    return 0x20 + (pad & 0x1f)

def gpib_tad(pad: int) -> int:
    """Talk Address (0x40 + pad)."""
    return 0x40 + (pad & 0x1f)

# ---------------------------------------------------------------------------
# EZ-USB firmware loading opcodes
# ---------------------------------------------------------------------------
EZUSB_RW_INTERNAL = 0xA0   # write internal EZ-USB RAM (hardware loader)
EZUSB_RW_MEMORY   = 0xA3   # write external memory (software loader)

# FX2 CPU control register address
EZUSB_FX2_CPUCS_ADDR = 0xe600
