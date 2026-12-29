#!/usr/bin/env python3
"""Control an iPixels LED matrix.

    pip install -r requirements.txt             # video and stream also need ffmpeg
    ./ipixel.py scan
    ./ipixel.py image -a AA:BB:CC:DD:EE:FF picture.png
    ./ipixel.py video -a AA:BB:CC:DD:EE:FF video.mp4      # upload, the panel loops it alone
    ./ipixel.py stream -a AA:BB:CC:DD:EE:FF video.mp4     # play live until Ctrl+C

Use --wifi instead of -a after joining a panel's LED_WIFI_* network.
"""
import argparse
import asyncio
import sys

from ipixels import image, scan, stream, video
from ipixels.options import resolve_slot

COMMANDS = {
    "scan": (scan, "list panels in Bluetooth range"),
    "image": (image, "show a still image"),
    "video": (video, "upload a video or GIF, the panel then loops it on its own"),
    "stream": (stream, "loop a video live from this computer, nothing is stored"),
}


def main():
    parser = argparse.ArgumentParser(description="Control an iPixels LED matrix")
    commands = parser.add_subparsers(dest="command", required=True, metavar="COMMAND")
    for name, (module, text) in COMMANDS.items():
        p = commands.add_parser(name, help=text, description=module.__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
        module.add_arguments(p)
        p.set_defaults(run=module.run, parser=p)
    args = parser.parse_args()
    if hasattr(args, "slot"):
        resolve_slot(args.parser, args)
    asyncio.run(args.run(args))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
    except Exception as e:
        sys.exit(f"error: {e or type(e).__name__}")
