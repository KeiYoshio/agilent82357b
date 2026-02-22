#!/usr/bin/env python3
"""
GPIB動作の詳細診断スクリプト。
*IDN? クエリの各USB操作を個別にトレースし、
次のコマンドが失敗する原因を特定します。
"""
import sys
import os
import struct
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import usb.core
from agilent82357b.firmware_loader import open_device, _setup_device
from agilent82357b.usb_driver import USBDriver
from agilent82357b.gpib_controller import GPIBController
from agilent82357b.constants import (
    CMD_WRITE, CMD_READ, CMD_WR_REGS,
    AWF_NO_ADDRESS, AWF_NO_FAST_TALKER_FIRST_BYTE, AWF_ATN, AWF_NO_FAST_TALKER,
    AWF_SEND_EOI,
    ARF_NO_ADDRESS, ARF_END_ON_EOI,
    ATRF_EOI, ATRF_ATN, ATRF_IFC, ATRF_EOS, ATRF_ABORT, ATRF_COUNT,
    ATRF_DEAD_BUS, ATRF_UNADDRESSED,
    EP_BULK_OUT, EP_BULK_IN, EP_INTR_IN,
    GPIB_UNL, GPIB_UNT, gpib_lad, gpib_tad,
)

ADDR = 6  # HP 34401A のGPIBアドレス


def decode_atrf(flags: int) -> str:
    """トレーリングフラグのデコード"""
    bits = []
    if flags & ATRF_EOI:       bits.append("EOI")
    if flags & ATRF_ATN:       bits.append("ATN")
    if flags & ATRF_IFC:       bits.append("IFC")
    if flags & ATRF_EOS:       bits.append("EOS")
    if flags & ATRF_ABORT:     bits.append("ABORT")
    if flags & ATRF_COUNT:     bits.append("COUNT")
    if flags & ATRF_DEAD_BUS:  bits.append("DEAD_BUS")
    if flags & ATRF_UNADDRESSED: bits.append("UNADDRESSED")
    return "|".join(bits) if bits else "none"


def drain_all_interrupts(dev, label=""):
    """EP 0x88 の全ペンディング割り込みをドレイン"""
    count = 0
    while True:
        try:
            data = dev.read(EP_INTR_IN, 8, timeout=100)
            if len(data) >= 1:
                bits = []
                if data[0] & 0x01: bits.append("SRQ")
                if data[0] & 0x02: bits.append("WRITE_COMPLETE")
                if data[0] & 0x04: bits.append("READ_COMPLETE")
                print(f"  {label}interrupt[{count}]: 0x{data[0]:02x} ({'+'.join(bits) if bits else 'none'})")
                count += 1
            else:
                break
        except usb.core.USBError:
            break
    if count == 0:
        print(f"  {label}interrupt: (none pending)")
    return count


def send_gpib_command(drv, cmd_bytes, label):
    """ATNコマンドを送信してWRITE_COMPLETEを待つ"""
    print(f"\n[{label}]")
    out = bytearray([CMD_WRITE, 0, 0,
                     AWF_NO_ADDRESS | AWF_NO_FAST_TALKER_FIRST_BYTE |
                     AWF_ATN | AWF_NO_FAST_TALKER])
    out += struct.pack("<I", len(cmd_bytes))
    out += bytes(cmd_bytes)
    print(f"  send_bulk: CMD_WRITE+ATN {list(cmd_bytes)}", end=" ... ", flush=True)
    drv.send_bulk(bytes(out))
    print("OK")
    ok = drv.wait_write_complete(timeout_ms=5000)
    print(f"  wait_write_complete: {ok}")
    status, nbytes = drv.xfer_status()
    print(f"  xfer_status: status=0x{status:02x}, nbytes={nbytes}")
    return ok


def main():
    print("="*60)
    print("  GPIB 診断スクリプト")
    print("="*60)

    # ── デバイスを開く ───────────────────────────────────────
    print("\n[デバイスオープン]")
    dev = open_device()
    drv = USBDriver(dev, timeout_ms=5000)
    ctrl = GPIBController(drv, pad=0)
    ctrl.initialize()
    ctrl.interface_clear(assert_ifc=True)
    time.sleep(0.1)
    ctrl.interface_clear(assert_ifc=False)
    ctrl.remote_enable(True)
    print("  初期化完了")

    # ── 初期割り込みキューをクリア ───────────────────────────
    print("\n[初期割り込みドレイン]")
    drain_all_interrupts(dev, "initial ")

    # ── Step 1: *IDN? クエリ全体 ─────────────────────────────
    print("\n" + "="*40)
    print("  Step 1: *IDN? クエリ")
    print("="*40)

    # 1a. アドレス指定 (UNL+LAD+MTA)
    send_gpib_command(drv,
                      [GPIB_UNL, gpib_lad(ADDR), gpib_tad(0)],
                      "1a. address_instrument(6)")

    # 1b. *IDN? 送信
    print("\n[1b. gpib_write '*IDN?\\n']")
    data = b"*IDN?\n"
    out = bytearray([CMD_WRITE, 0, 0,
                     AWF_NO_ADDRESS | AWF_NO_FAST_TALKER_FIRST_BYTE | AWF_SEND_EOI])
    out += struct.pack("<I", len(data))
    out += data
    print(f"  send_bulk: CMD_WRITE+SEND_EOI {data!r}", end=" ... ", flush=True)
    drv.send_bulk(bytes(out))
    print("OK")
    ok = drv.wait_write_complete(timeout_ms=5000)
    print(f"  wait_write_complete: {ok}")
    status, nbytes = drv.xfer_status()
    print(f"  xfer_status: status=0x{status:02x}, nbytes={nbytes}")

    # 1c. タルカーとしてアドレス指定 (UNT+MLA+TAD)
    send_gpib_command(drv,
                      [GPIB_UNT, gpib_lad(0), gpib_tad(ADDR)],
                      "1c. address_instrument_as_talker(6)")

    # 1d. CMD_READ送信
    print("\n[1d. gpib_read - CMD_READ 送信]")
    out = bytearray([CMD_READ, 0, 0, ARF_NO_ADDRESS | ARF_END_ON_EOI])
    out += struct.pack("<I", 4096)
    out.append(0)  # EOS char
    print(f"  send_bulk: CMD_READ", end=" ... ", flush=True)
    drv.send_bulk(bytes(out))
    print("OK")

    # 1e. データ受信
    print("[1e. gpib_read - recv_bulk]")
    raw = drv.recv_bulk(4097)
    if len(raw) >= 1:
        trailing = raw[-1]
        payload = raw[:-1]
        print(f"  recv_bulk: {len(raw)} bytes")
        print(f"  payload ({len(payload)} bytes): {payload!r}")
        print(f"  trailing: 0x{trailing:02x} ({decode_atrf(trailing)})")
    else:
        print(f"  recv_bulk: EMPTY!")

    # 1f. 割り込みドレイン
    print("\n[1f. drain_interrupt after recv_bulk]")
    drain_all_interrupts(dev, "post-read ")

    # ── Step 2: MEAS:VOLT:DC? への試み ───────────────────────
    print("\n" + "="*40)
    print("  Step 2: MEAS:VOLT:DC? 試行")
    print("="*40)

    # 2a. アドレス指定 (UNL+LAD+MTA) - 失敗するかもしれない箇所
    print("\n[2a. address_instrument(6) - これが失敗する可能性あり]")
    cmd_bytes = bytes([GPIB_UNL, gpib_lad(ADDR), gpib_tad(0)])
    out = bytearray([CMD_WRITE, 0, 0,
                     AWF_NO_ADDRESS | AWF_NO_FAST_TALKER_FIRST_BYTE |
                     AWF_ATN | AWF_NO_FAST_TALKER])
    out += struct.pack("<I", len(cmd_bytes))
    out += bytes(cmd_bytes)
    print(f"  send_bulk: CMD_WRITE+ATN {list(cmd_bytes)}", end=" ... ", flush=True)
    try:
        drv.send_bulk(bytes(out))
        print("OK")
        ok = drv.wait_write_complete(timeout_ms=5000)
        print(f"  wait_write_complete: {ok}")
        status, nbytes = drv.xfer_status()
        print(f"  xfer_status: status=0x{status:02x}, nbytes={nbytes}")
    except usb.core.USBTimeoutError as e:
        print(f"TIMEOUT!")
        print(f"  *** send_bulk 失敗: {e}")

        # ── 回復試みA: abort(flush=True) ────────────────────
        print("\n  [回復A: abort(flush=True)]")
        try:
            resp = dev.ctrl_transfer(0xC0, 0x04, 0xa0, 0x01, 2, timeout=500)
            print(f"  abort: OK, resp={list(resp)}")
        except Exception as e2:
            print(f"  abort: ERROR {e2}")

        # ── 回復試みB: clear_halt ────────────────────────────
        print("\n  [回復B: clear_halt(EP_BULK_OUT)]")
        try:
            dev.clear_halt(EP_BULK_OUT)
            print("  clear_halt: OK")
        except Exception as e2:
            print(f"  clear_halt: {e2}")

        # ── 回復後にリトライ ─────────────────────────────────
        print("\n  [回復後リトライ: send_bulk]")
        try:
            drv.send_bulk(bytes(out))
            print("  send_bulk リトライ: OK")
            ok = drv.wait_write_complete(timeout_ms=5000)
            print(f"  wait_write_complete: {ok}")
            status, nbytes = drv.xfer_status()
            print(f"  xfer_status: status=0x{status:02x}, nbytes={nbytes}")
        except Exception as e2:
            print(f"  リトライも失敗: {e2}")
    except Exception as e:
        print(f"OTHER ERROR: {e}")

    print("\n[完了]")
    try:
        ctrl.go_idle()
    except Exception:
        pass
    drv.close()


if __name__ == "__main__":
    main()
