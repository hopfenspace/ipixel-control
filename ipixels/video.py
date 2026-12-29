"""Upload a video as a GIF animation, which the panel then loops on its own.

Panels cannot store real video files, so it is converted first, like the app does.
"""
import argparse
import asyncio
import io
import os

from PIL import Image, ImageSequence

from .ffmpeg import fit_filter
from .options import add_panel_options, add_slot_options, add_video_options, existing_file
from .panel import PanelError, erase_all, identify, make_panel, upload, upload_frames


async def video_to_gif(args, size):
    graph = (f"[0:v:0]fps='min({args.fps},source_fps)',{fit_filter(size, args.fit)},split[a][b];"
             f"[a]palettegen=max_colors={args.colors}:reserve_transparent=0[p];"
             "[b][p]paletteuse=dither=none:diff_mode=rectangle")
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-ss", str(args.start)]
    if args.duration:
        cmd += ["-t", str(args.duration)]
    cmd += ["-i", os.path.abspath(args.video), "-filter_complex", graph, "-loop", "0", "-f", "gif", "-"]
    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    except FileNotFoundError:
        raise PanelError("ffmpeg not found, please install it") from None
    try:
        gif, err = await proc.communicate()
    finally:
        if proc.returncode is None:
            proc.kill()
    if proc.returncode or not gif:
        reason = err.decode(errors="replace").strip().splitlines()
        raise PanelError("ffmpeg cannot convert this video: " + (reason[-1] if reason else "no frames"))
    return gif


def describe(gif):
    delays = [f.info.get("duration", 0) for f in ImageSequence.Iterator(Image.open(io.BytesIO(gif)))]
    return f"{len(delays)} frames, {sum(delays) / 1000:.1f} s, {len(gif) / 1024:.0f} KB"


async def send(panel, args):
    dev_type, size = await identify(panel, args)
    # Convert first: a bad video must not leave the panel erased.
    gif = await video_to_gif(args, size)
    print(f"converted to GIF: {describe(gif)}")
    if args.only:
        await erase_all(panel, args.slot)
    await upload(panel, list(upload_frames(gif, dev_type, args.slot, gif=True)))


def parse_seconds(s):
    try:
        if 0 <= float(s) < 1e6:
            return float(s)
    except ValueError:
        pass
    raise argparse.ArgumentTypeError("expected seconds, e.g. 2.5")


def parse_colors(s):
    if s.isdigit() and 4 <= int(s) <= 256:
        return int(s)
    raise argparse.ArgumentTypeError("expected 4-256")


def add_arguments(p):
    p.add_argument("video", type=existing_file, help="any video or GIF that ffmpeg can read")
    add_panel_options(p)
    add_slot_options(p)
    p.add_argument("--start", type=parse_seconds, default=0, help="skip this many seconds")
    p.add_argument("--duration", type=parse_seconds, help="use only this many seconds (default: all)")
    add_video_options(p)
    p.add_argument("--colors", type=parse_colors, default=256, help="fewer = smaller (default %(default)s)")


async def run(args):
    async with make_panel(args) as panel:
        await send(panel, args)
