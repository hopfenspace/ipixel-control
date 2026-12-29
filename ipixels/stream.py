"""Loop a video by streaming live frames, without storing anything on the panel.

Frames the panel is too slow for are dropped, so the video keeps its normal speed.
"""
import asyncio
import io
import os
import signal
import struct
import time

from PIL import Image

from .ffmpeg import fit_filter
from .options import add_panel_options, add_video_options, existing_file
from .panel import BIG_BLOCK_TYPES, PanelError, identify, make_panel, request, wait_reply

BLOCK = 12288


def live_frames(data, dev_type):
    # Like the app, the size field is a per-panel constant, not len(data).
    size_field = 12288 if dev_type in BIG_BLOCK_TYPES else 4096
    for off in range(0, len(data), BLOCK):
        block = data[off:off + BLOCK]
        yield struct.pack("<HBBBI", len(block) + 9, 0, 0, 2 if off else 0, size_field) + block


def encode(rgb, size, fmt):
    if fmt == "raw":
        return rgb
    buf = io.BytesIO()
    Image.frombytes("RGB", size, rgb).save(buf, "JPEG", quality=95)
    return buf.getvalue()


class Video:
    """Decodes in real time, forever, and keeps only the newest frame."""

    def __init__(self, path, size, fps, fit):
        self.cmd = ["ffmpeg", "-nostdin", "-v", "error", "-stream_loop", "-1", "-re",
                    "-i", os.path.abspath(path), "-map", "0:v:0", "-vf", f"fps={fps},{fit_filter(size, fit)}",
                    "-pix_fmt", "rgb24", "-f", "rawvideo", "-"]
        self.nbytes = size[0] * size[1] * 3
        self.newest, self.ready = None, asyncio.Event()

    async def __aenter__(self):
        try:
            # Own session, so that Ctrl+C reaches only this script.
            self.proc = await asyncio.create_subprocess_exec(
                *self.cmd, stdout=asyncio.subprocess.PIPE, start_new_session=True)
        except FileNotFoundError:
            raise PanelError("ffmpeg not found, please install it") from None
        self.task = asyncio.create_task(self._pump())
        return self

    async def __aexit__(self, *_):
        self.task.cancel()
        if self.proc.returncode is None:
            self.proc.kill()
        await self.proc.wait()

    async def _pump(self):
        try:
            while True:
                self.newest = await self.proc.stdout.readexactly(self.nbytes)
                self.ready.set()
        except asyncio.IncompleteReadError:
            self.newest = None
            self.ready.set()

    async def next(self):
        await self.ready.wait()
        if self.newest is None:
            raise PanelError("ffmpeg stopped, cannot play this video")
        self.ready.clear()
        return self.newest


async def stream(panel, video, size, dev_type, fmt, stop):
    use_replies, replies, rejected = True, 0, 0
    count, since = 0, time.monotonic()
    stopped = asyncio.create_task(stop.wait())
    try:
        while not stop.is_set():
            frame = asyncio.create_task(video.next())
            await asyncio.wait({frame, stopped}, return_when=asyncio.FIRST_COMPLETED)
            if not frame.done():
                frame.cancel()
                break
            # From here on always finish the frame: the panel must not be left mid-frame.
            for block in live_frames(encode(frame.result(), size, fmt), dev_type):
                await panel.write(block)
                if not use_replies:
                    continue
                try:
                    status = (await wait_reply(panel, b"\0\0", 2))[4]
                except PanelError:
                    if replies:
                        raise PanelError("panel stopped answering") from None
                    print("panel does not confirm live frames, sending without waiting")
                    use_replies = False
                    continue
                replies += 1
                rejected = rejected + 1 if status == 0 else 0
                if rejected == 5:
                    other = "jpeg" if fmt == "raw" else "raw"
                    raise PanelError(f"panel rejects live frames, try --format {other}")
            count += 1
            now = time.monotonic()
            if now - since >= 5:
                print(f"{count / (now - since):.1f} fps")
                count, since = 0, now
    finally:
        stopped.cancel()


async def play(panel, args, stop):
    dev_type, size = await identify(panel, args)
    fmt = args.format or ("jpeg" if args.wifi else "raw")
    # The app's drawing screen (raw) switches to a drawing mode, its camera (JPEG) does not.
    enter = bytes([5, 0, 0x04, 0x01, 1]) if fmt == "raw" else None
    leave = bytes([5, 0, 0x04, 0x01, 0]) if fmt == "raw" else bytes([4, 0, 0x01, 0x01])
    async with Video(args.video, size, args.fps, args.fit) as video:
        await video.ready.wait()  # do not touch the display if the file is unusable
        if video.newest is None:
            raise PanelError("ffmpeg cannot play this video")
        if enter:
            try:
                await request(panel, enter, 2)
            except PanelError:
                pass  # not every panel answers this
        print(f"looping {args.video} as {fmt}, Ctrl+C to stop")
        try:
            await stream(panel, video, size, dev_type, fmt, stop)
        finally:
            try:
                await panel.write(leave)
                await asyncio.sleep(0.3)
            except Exception:
                pass  # connection is gone, keep the original error


def add_arguments(p):
    p.add_argument("video", type=existing_file, help="any video that ffmpeg can read")
    add_panel_options(p)
    add_video_options(p)
    p.add_argument("--format", choices=("raw", "jpeg"),
                   help="frame format (default: raw on Bluetooth, jpeg on WiFi)")


async def run(args):
    stop, loop = asyncio.Event(), asyncio.get_running_loop()
    async with make_panel(args) as panel:
        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                loop.add_signal_handler(sig, stop.set)
            except NotImplementedError:  # Windows: Ctrl+C raises KeyboardInterrupt instead
                pass
        await play(panel, args, stop)
