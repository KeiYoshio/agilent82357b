#!/usr/bin/env python3
"""
ファームウェアローディングの詳細診断スクリプト。
各ステップで何が起きているかを表示します。
"""
import sys, os, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import usb.core, usb.util

VENDOR = 0x0957
PID_PRE  = 0x0518
PID_POST = 0x0718
FW_PATH  = os.path.join(os.path.dirname(__file__), "..", "firmware", "measat_releaseX1.8.hex")

# ── ヘルパー ──────────────────────────────────────────
def list_agilent():
    devs = usb.core.find(idVendor=VENDOR, find_all=True) or []
    for d in devs:
        print(f"    Agilent {d.idVendor:04x}:{d.idProduct:04x} bus={d.bus} addr={d.address}")

def all_pids():
    devs = usb.core.find(idVendor=VENDOR, find_all=True) or []
    return {d.idProduct for d in devs}

# ── HEXファイル解析 ────────────────────────────────────
from agilent82357b.hex_parser import parse_hex_file

print("=== [1] HEXファイル解析 ===")
segments = parse_hex_file(FW_PATH)
print(f"  セグメント数: {len(segments)}")
total = sum(len(d) for _, d in segments)
print(f"  合計バイト数: {total}")
ext_segs = [(a, len(d)) for a, d in segments
            if not (a <= 0x1fff or (0xe000 <= a <= 0xe1ff))]
print(f"  外部メモリセグメント: {len(ext_segs)} 個")
for a, l in ext_segs:
    print(f"    addr=0x{a:04x} len={l}  ← スキップされます")

# ── デバイス探索 ───────────────────────────────────────
print("\n=== [2] 現在のUSBデバイス ===")
list_agilent()

dev = usb.core.find(idVendor=VENDOR, idProduct=PID_PRE)
if dev is None:
    dev = usb.core.find(idVendor=VENDOR, idProduct=PID_POST)
    if dev is not None:
        print(f"  すでに PID=0x0718 で接続済みです。ファームウェアロード不要。")
        sys.exit(0)
    print("  ERROR: Agilent デバイスが見つかりません。USB接続を確認してください。")
    sys.exit(1)
print(f"  PID=0x0518 デバイス発見: bus={dev.bus} addr={dev.address}")

# ── set_configuration ─────────────────────────────────
print("\n=== [3] set_configuration ===")
try:
    dev.set_configuration()
    print("  OK")
except Exception as e:
    print(f"  (無視) {e}")

# ── CPU停止 ───────────────────────────────────────────
print("\n=== [4] CPU停止 (CPUCS=0x01) ===")
try:
    n = dev.ctrl_transfer(0x40, 0xA0, 0xe600, 0, bytes([0x01]), timeout=2000)
    print(f"  OK: {n} バイト書き込み")
except Exception as e:
    print(f"  ERROR: {e}")
    sys.exit(1)

# ── ファームウェア書き込み ────────────────────────────
print("\n=== [5] ファームウェア書き込み ===")
ok_count = 0
skip_count = 0
err_count = 0
for addr, data in segments:
    is_internal = (addr <= 0x1fff) or (0xe000 <= addr <= 0xe1ff)
    if not is_internal:
        skip_count += 1
        continue
    try:
        n = dev.ctrl_transfer(0x40, 0xA0, addr, 0, data, timeout=2000)
        if n != len(data):
            print(f"  WARN: addr=0x{addr:04x} len={len(data)} 送信={n}")
        ok_count += 1
    except Exception as e:
        print(f"  ERROR: addr=0x{addr:04x}: {e}")
        err_count += 1
print(f"  書き込み: {ok_count} セグメント OK, {skip_count} スキップ, {err_count} エラー")

# ── CPU起動 ───────────────────────────────────────────
print("\n=== [6] CPU起動 (CPUCS=0x00) ===")
try:
    n = dev.ctrl_transfer(0x40, 0xA0, 0xe600, 0, bytes([0x00]), timeout=2000)
    print(f"  OK: {n} バイト書き込み")
except Exception as e:
    print(f"  (デバイス切断の場合は正常) {e}")

# ── リソース解放 ──────────────────────────────────────
usb.util.dispose_resources(dev)
print("  デバイスリソース解放")

# ── 再接続待ち ────────────────────────────────────────
print("\n=== [7] 再接続待ち (最大20秒) ===")
print("  時間    PID=0x0518  PID=0x0718  全Agilent PID")
for i in range(40):
    time.sleep(0.5)
    pids = all_pids()
    has_pre  = PID_PRE  in pids
    has_post = PID_POST in pids
    print(f"  {i*0.5:5.1f}s  {'○' if has_pre else '×'}           {'○' if has_post else '×'}           {sorted(hex(p) for p in pids)}")
    if has_post:
        print("\n  ✓ PID=0x0718 で再接続を確認!")
        break
else:
    print("\n  ✗ タイムアウト: デバイスが再接続されませんでした")
    print("  最後に見つかったAgilentデバイス:")
    list_agilent()
