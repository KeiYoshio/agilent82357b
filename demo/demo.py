#!/usr/bin/env python3
"""
Demo / interactive CLI for the Agilent 82357B USB-GPIB driver.

Usage
-----
    # Non-interactive: query a specific instrument
    python demo/demo.py --addr 22 --cmd '*IDN?'

    # Interactive REPL
    python demo/demo.py

Requirements
------------
    pip install pyusb
    brew install libusb   # if not already installed
    pip install -e .      # from the agilent82357b/ project directory

macOS note
----------
    libusb may require root for device access on macOS:
        sudo python demo/demo.py
    Or add a sudoers entry / use a udev-equivalent tool.
"""

import argparse
import sys
import os
import traceback

# Allow running from the project root without install
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import agilent82357b


def non_interactive(addr: int, command: str, timeout_ms: int) -> None:
    """Send one command and print the response."""
    print(f"Opening ResourceManager (controller GPIB address = 0) ...")
    rm = agilent82357b.ResourceManager(timeout_ms=timeout_ms)
    try:
        resource = f"GPIB0::{addr}::INSTR"
        print(f"Connecting to {resource} ...")
        inst = rm.open_resource(resource)
        print(f"Sending: {command!r}")
        response = inst.query(command)
        print(f"Response: {response!r}")
    finally:
        rm.close()


def interactive(timeout_ms: int) -> None:
    """Interactive GPIB command REPL."""
    print("=" * 60)
    print("  Agilent 82357B USB-GPIB – Interactive Demo")
    print("=" * 60)
    print("Opening ResourceManager ...")
    rm = agilent82357b.ResourceManager(timeout_ms=timeout_ms)
    print("ResourceManager ready.\n")

    try:
        while True:
            try:
                addr_str = input("Enter GPIB address (0-30, or 'quit'): ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break

            if addr_str.lower() in ("q", "quit", "exit"):
                break

            try:
                addr = int(addr_str)
                if not 0 <= addr <= 30:
                    raise ValueError
            except ValueError:
                print("  Invalid address. Enter a number 0-30.")
                continue

            resource_name = f"GPIB0::{addr}::INSTR"
            inst = rm.open_resource(resource_name)
            print(f"  Connected to {resource_name}")
            print("  Commands: type SCPI commands, 'back' to change address, 'quit' to exit.")

            while True:
                try:
                    cmd = input(f"  [{addr}]> ").strip()
                except (EOFError, KeyboardInterrupt):
                    print()
                    addr_str = "quit"
                    break

                if cmd.lower() in ("back", "b"):
                    break
                if cmd.lower() in ("q", "quit", "exit"):
                    addr_str = "quit"
                    break
                if not cmd:
                    continue

                # Commands ending with '?' expect a response
                if "?" in cmd:
                    try:
                        resp = inst.query(cmd)
                        print(f"  < {resp}")
                    except Exception as exc:
                        traceback.print_exc()
                        print(f"  ERROR: {exc}")
                else:
                    try:
                        inst.write(cmd)
                        print("  OK")
                    except Exception as exc:
                        traceback.print_exc()
                        print(f"  ERROR: {exc}")

            if addr_str.lower() in ("q", "quit", "exit"):
                break

    finally:
        print("\nClosing ResourceManager ...")
        rm.close()
        print("Done.")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Agilent 82357B USB-GPIB demo",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "--addr", "-a",
        type=int,
        default=None,
        metavar="N",
        help="GPIB primary address (0-30)",
    )
    parser.add_argument(
        "--cmd", "-c",
        type=str,
        default="*IDN?",
        metavar="SCPI",
        help="SCPI command to send (default: '*IDN?')",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=5000,
        metavar="MS",
        help="USB timeout in milliseconds (default: 5000)",
    )
    args = parser.parse_args()

    if args.addr is not None:
        non_interactive(args.addr, args.cmd, args.timeout)
    else:
        interactive(args.timeout)


if __name__ == "__main__":
    main()
