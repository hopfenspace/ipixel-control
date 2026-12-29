"""Command line options shared by several commands."""
import argparse
import os

from .panel import PREVIEW_SLOT, WIFI_ADDR


def parse_size(s):
    try:
        w, h = map(int, s.lower().split("x"))
        if w > 0 and h > 0:
            return w, h
    except ValueError:
        pass
    raise argparse.ArgumentTypeError("expected WxH, e.g. 64x16")


def parse_password(s):
    if s.isascii() and s.isdigit() and len(s) in (4, 6):
        return s
    raise argparse.ArgumentTypeError("expected 4 or 6 digits")


def parse_slot(s):
    if s.isdigit() and 1 <= int(s) <= 255:
        return int(s)
    raise argparse.ArgumentTypeError("expected 1-255")


def parse_fps(s):
    try:
        if 0 < float(s) <= 60:
            return float(s)
    except ValueError:
        pass
    raise argparse.ArgumentTypeError("expected a number up to 60")


def existing_file(s):
    if os.path.isfile(s):
        return s
    raise argparse.ArgumentTypeError(f"no such file: {s}")


def add_panel_options(p):
    where = p.add_mutually_exclusive_group(required=True)
    where.add_argument("-a", "--address", help="Bluetooth address, see the scan command")
    where.add_argument("--wifi", action="store_const", const="%s:%d" % WIFI_ADDR,
                       help="use WiFi instead, after joining the panel's LED_WIFI_* network")
    where.add_argument("--host", dest="wifi", metavar="HOST[:PORT]",
                       help="like --wifi, but with another address than %s:%d" % WIFI_ADDR)
    p.add_argument("--fast", action="store_true",
                   help="Bluetooth: do not wait for each write to be confirmed")
    p.add_argument("--size", type=parse_size, help="override detected size, WxH")
    p.add_argument("--password", type=parse_password, help="4 or 6 digits, if one is set")


def add_slot_options(p):
    p.add_argument("--slot", type=parse_slot,
                   help=f"store in this slot (default {PREVIEW_SLOT} = show without saving; 1 with --only)")
    p.add_argument("--only", action="store_true",
                   help="permanently ERASE all saved content (may also reset the password), "
                        "then save this as the only content")


def add_video_options(p):
    p.add_argument("--fps", type=parse_fps, default=15, help="upper limit (default %(default)s)")
    p.add_argument("--fit", choices=("pad", "crop", "stretch"), default="pad",
                   help="how to fit the panel's shape (default: black bars)")


def resolve_slot(parser, args):
    if args.slot is None:
        args.slot = 1 if args.only else PREVIEW_SLOT
    elif args.only and args.slot == PREVIEW_SLOT:
        parser.error(f"--only needs a slot that is saved, not {PREVIEW_SLOT}")
