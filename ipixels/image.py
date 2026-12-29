"""Show a still image."""
import io

from PIL import Image, ImageOps

from .options import add_panel_options, add_slot_options, existing_file
from .panel import RAW_RGB_TYPES, erase_all, identify, make_panel, upload, upload_frames


def load_image(path, size, dev_type, stretch=False):
    img = Image.open(path).convert("RGBA")
    img = Image.alpha_composite(Image.new("RGBA", img.size, "black"), img).convert("RGB")
    if img.size != size:
        # Keep pixel art crisp when enlarging, smooth when shrinking.
        grow = img.width <= size[0] and img.height <= size[1]
        method = Image.Resampling.NEAREST if grow else Image.Resampling.LANCZOS
        img = img.resize(size, method) if stretch else ImageOps.pad(img, size, method, color="black")
    raw = img.tobytes()
    if dev_type in RAW_RGB_TYPES:
        return raw
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    png = buf.getvalue()
    # Like the app: fall back to raw RGB if the PNG would be larger.
    return png if len(png) <= len(raw) else raw


async def show(panel, args):
    dev_type, size = await identify(panel, args)
    # Prepare everything first: a bad image must not leave the panel erased.
    data = load_image(args.image, size, dev_type, args.stretch)
    if args.only:
        await erase_all(panel, args.slot)
    await upload(panel, list(upload_frames(data, dev_type, args.slot)))


def add_arguments(p):
    p.add_argument("image", type=existing_file)
    add_panel_options(p)
    add_slot_options(p)
    p.add_argument("--stretch", action="store_true", help="ignore aspect ratio")


async def run(args):
    async with make_panel(args) as panel:
        await show(panel, args)
