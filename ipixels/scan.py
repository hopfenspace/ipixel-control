"""List panels in Bluetooth range, strongest signal first.

A panel that is connected to something else, such as the phone app, may not show up.
"""
from .panel import SIZES

COMPANY_ID = 0x5254  # panels advertise 00 72, 2 bytes customer, product, side, type  # panels advertise 00 72, 2 bytes customer, product, side, type


def panel_size(adv):
    data = adv.manufacturer_data.get(COMPANY_ID, b"")
    size = SIZES.get(data[6]) if len(data) > 6 else None
    return "%dx%d" % size if size else "unknown"


def add_arguments(p):
    p.add_argument("-t", "--time", type=float, default=10, help="seconds to scan (default %(default)s)")


async def run(args):
    from bleak import BleakScanner
    found = await BleakScanner.discover(args.time, return_adv=True)
    panels = [(adv.rssi, dev.address, adv.local_name or dev.name or "", panel_size(adv))
              for dev, adv in found.values()]
    panels = sorted((x for x in panels if "LED_BLE" in x[2]), reverse=True)
    for rssi, address, name, size in panels:
        print(f"{address}  {size:<8} {name}  {rssi} dBm")
    if not panels:
        print("no LED_BLE_* panels found")
