"""Connections to a panel and the protocol parts that every command needs."""
import asyncio
import struct
import time
import zlib

WRITE_UUID = "0000fa02-0000-1000-8000-00805f9b34fb"
WIFI_ADDR = ("192.168.4.1", 80)
PREVIEW_SLOT = 101  # the app uses this to show an image without saving it

# Device type byte (from the hello reply) -> (width, height)
SIZES = {
    0x00: (64, 64), 0x80: (64, 64), 0x81: (32, 32), 0x82: (32, 16),
    0x83: (64, 16), 0x84: (96, 16), 0x85: (64, 20), 0x86: (128, 32),
    0x87: (144, 16), 0x88: (192, 16), 0x89: (48, 24), 0x8A: (64, 32),
    0x8B: (96, 32), 0x8C: (128, 32), 0x8D: (96, 32), 0x8E: (160, 32),
    0x8F: (192, 32), 0x90: (256, 32), 0x91: (320, 32), 0x92: (384, 32),
    0x93: (448, 32), 0x94: (16, 16), 0x95: (64, 64), 0x96: (96, 64),
    0x97: (128, 64), 0x98: (160, 64), 0x99: (192, 64), 0x9A: (256, 64),
    0x9B: (320, 64), 0x9C: (384, 64), 0x9D: (448, 64), 0x9E: (512, 64),
    0x9F: (576, 64), 0xA0: (640, 64), 0xA2: (28, 40),
}
BIG_BLOCK_TYPES = {0x00, 0x80, 0x81}  # 12 KiB blocks, all others 4 KiB
RAW_RGB_TYPES = {0x90, 0x99}          # the app sends these raw RGB, not PNG


class PanelError(Exception):
    pass


def hello_frame():
    t = time.localtime()
    return bytes([8, 0, 0x01, 0x80, t.tm_hour, t.tm_min, t.tm_sec, 0])


def password_frame(pwd):
    pairs = [int(pwd[i:i + 2]) for i in range(0, len(pwd), 2)]
    return bytes([7, 0, 0x05, 0x02, *pairs, *[0] * (3 - len(pairs))])


def upload_frames(data, dev_type, slot, gif=False):
    crc = zlib.crc32(data)
    block_size = 12288 if dev_type in BIG_BLOCK_TYPES else 4096
    for off in range(0, len(data), block_size):
        block = data[off:off + block_size]
        yield struct.pack("<HBBBIIBB", len(block) + 15, 0x03 if gif else 0x02, 0x00,
                          2 if off else 0, len(data), crc, 2 if gif else 0, slot) + block


class BlePanel:
    fast = False  # True: do not wait for the Bluetooth stack's confirmation of each write

    def __init__(self, address=None):
        self.address, self.replies = address, asyncio.Queue()

    async def __aenter__(self):
        from bleak import BleakClient, BleakScanner
        if self.address:
            dev = await BleakScanner.find_device_by_address(self.address, timeout=15)
        else:
            dev = await BleakScanner.find_device_by_filter(
                lambda d, ad: "LED_BLE" in (ad.local_name or d.name or ""), timeout=15)
        if dev is None:
            raise PanelError("no panel found (powered on? phone app disconnected?)")
        print(f"connecting to {dev.name} [{dev.address}]")
        self.client = BleakClient(dev)
        await self.client.connect()
        try:
            self.char = self.client.services.get_characteristic(WRITE_UUID)
            if self.char is None:
                raise PanelError("characteristic fa02 missing, not an iPixels panel?")
            service = self.client.services.get_service(self.char.service_uuid)
            # The app subscribes to everything that can notify in this service.
            for c in service.characteristics:
                if {"notify", "indicate"} & set(c.properties):
                    await self.client.start_notify(c, lambda _, d: self.replies.put_nowait(bytes(d)))
        except BaseException:
            await self.client.disconnect()
            raise
        return self

    async def __aexit__(self, *_):
        await self.client.disconnect()

    async def write(self, frame):
        n = max(20, min(self.char.max_write_without_response_size, 509))
        props = self.char.properties
        with_response = "write" in props and not (self.fast and "write-without-response" in props)
        for i in range(0, len(frame), n):
            await self.client.write_gatt_char(self.char, frame[i:i + n], response=with_response)

    async def read(self):
        return await self.replies.get()


class WifiPanel:
    def __init__(self, host, port):
        self.addr = host, port

    async def __aenter__(self):
        self.reader, self.writer = await asyncio.wait_for(asyncio.open_connection(*self.addr), 10)
        return self

    async def __aexit__(self, *_):
        self.writer.close()

    async def write(self, frame):
        self.writer.write(frame)
        await self.writer.drain()

    async def read(self):
        # Like the app: one TCP read is one reply. Unrelated data, such as the
        # 36 byte message some panels send, is skipped by wait_reply().
        data = await self.reader.read(1024)
        if not data:
            raise PanelError("panel closed the connection")
        return data


async def request(panel, frame, timeout=8):
    """Send a frame and return the reply that carries the same command bytes."""
    await panel.write(frame)
    return await wait_reply(panel, frame[2:4], timeout)


async def wait_reply(panel, command, timeout):
    async def loop():
        while True:
            reply = await panel.read()
            if len(reply) >= 5 and reply[2:4] == command:
                return reply
    try:
        return await asyncio.wait_for(loop(), timeout)
    except asyncio.TimeoutError:
        raise PanelError(f"panel did not answer command {command.hex()}") from None


async def erase_all(panel, slot):
    """Delete all saved content and make `slot` the only one played (app order and delays)."""
    if (await request(panel, bytes([4, 0, 0x03, 0x80]), 15))[4] != 1:
        raise PanelError("panel refused to erase its content")
    print("erased all saved content")
    await asyncio.sleep(1)
    # The app skips this on older panels, so a missing reply is not an error.
    await panel.write(bytes([7, 0, 0x08, 0x80, 1, 0, slot]))
    await asyncio.sleep(1.3)


async def identify(panel, args):
    """Say hello, unlock if needed, and return (type byte, (width, height))."""
    info = await request(panel, hello_frame())
    dev_type = info[4]
    if dev_type not in SIZES and not args.size:
        raise PanelError(f"unknown panel type 0x{dev_type:02x}, pass --size WxH")
    size = args.size or SIZES[dev_type]
    print(f"panel type 0x{dev_type:02x}, {size[0]}x{size[1]}")

    if len(info) >= 11 and info[10] == 1:
        if not args.password:
            raise PanelError("panel is password protected, pass --password")
        if (await request(panel, password_frame(args.password)))[4] != 1:
            raise PanelError("panel rejected the password")
    return dev_type, size


async def upload(panel, frames):
    for i, frame in enumerate(frames, 1):
        status = (await request(panel, frame))[4]
        if status == 0:
            raise PanelError("panel rejected the data (invalid command or CRC)")
        if status == 2:
            raise PanelError("panel storage is full")
        if status == 3:
            break
        print(f"block {i}/{len(frames)} ok")
    else:
        # The last block was only acknowledged with 1; "3" means everything arrived.
        if (await wait_reply(panel, frames[-1][2:4], 5))[4] != 3:
            raise PanelError("panel did not confirm the complete upload")
    print("done")


def make_panel(args):
    if args.wifi:
        host, _, port = args.wifi.partition(":")
        return WifiPanel(host, int(port or WIFI_ADDR[1]))
    panel = BlePanel(args.address)
    panel.fast = args.fast
    return panel
