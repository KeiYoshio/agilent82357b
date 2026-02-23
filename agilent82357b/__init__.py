"""
agilent82357b – Pure-Python PyVISA-compatible driver for the Agilent 82357B
USB-GPIB adapter on macOS arm64 (Apple Silicon).

Quick start
-----------
    import agilent82357b

    rm   = agilent82357b.ResourceManager()
    inst = rm.open_resource('GPIB0::22::INSTR')
    print(inst.query('*IDN?'))
    inst.close()
    rm.close()

Requirements
------------
- Python 3.10+
- pyusb  (pip install pyusb)
- libusb (brew install libusb)
- 82357B firmware file: firmware/measat_releaseX1.8.hex
"""

from .resource_manager import ResourceManager, GPIBResource
from .gpib_controller import GPIBController
from .usb_driver import USBDriver
from .firmware_loader import open_device, load_firmware

__all__ = [
    "ResourceManager",
    "GPIBResource",
    "GPIBController",
    "USBDriver",
    "open_device",
    "load_firmware",
]

__version__ = "1.0.0"
