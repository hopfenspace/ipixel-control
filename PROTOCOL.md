# iPixels LED matrix protocol

Source: static analysis of `ipixels.apk` (`com.wifiled.ipixels` 3.8.2). Not yet
checked against a physical panel.

## Transport

The app supports both, with identical frames:

| | Bluetooth LE | WiFi |
|---|---|---|
| Find | name contains `LED_BLE` | join network `LED_WIFI_*` |
| Endpoint | service `00fa`, write `fa02`, replies by notification | TCP `192.168.4.1:80` (raw, not HTTP) |
| Chunking | writes of MTU-3 (max 512) | none |

UUIDs expand to `0000xxxx-0000-1000-8000-00805f9b34fb`. The app subscribes to every
notifying characteristic in the service instead of naming one. There is no BLE
pairing or encryption in the app's protocol.

WiFi is probably limited to certain models: the app sets its "has WiFi" flag for
panel type `0x00`.

## Frame

    u16 total length (including itself) | 2 command bytes | payload

All integers are little endian. Upload and password replies are
`05 00 <2 command bytes> <status>`.

## Commands

| Bytes | Meaning |
|---|---|
| `08 00 01 80 hh mm ss lang` | hello, sets the clock; reply byte 4 = panel type, byte 10 = 1 if password set |
| `07 00 05 02 p1 p2 p3` | password, two digits per byte; status 1 = ok |
| `05 00 07 01 on` | power 0/1 |
| `05 00 04 80 level` | brightness |
| `04 00 03 80` | delete all saved content; status 1 = ok. Also used by the app's reset, so it may clear the password |
| `len 02 01 n(u16) slots...` | delete the listed slots (`len` = 6 + n, u16) |
| `len 08 80 n(u16) slots...` | list of slots to play (`len` = 6 + n, u16) |
| `05 00 04 01 on` | drawing mode: 1 = enter and clear the display, 0 = leave without saving |
| `04 00 01 01` | leave the camera/game mode |
| `.. .. 00 00 ...` | live frame, see below |
| `.. .. 02 00 ...` | image, see below |
| `.. .. 03 00 ...` | GIF animation, see below |

To replace everything, the app sends delete all, waits 1 s, sends the slot list
(newer panels only), waits 1.3 s, then uploads to the slots, numbered from 1.

## Image upload

The file is split into blocks of 12288 bytes (panel types `00`, `80`, `81`) or 4096
bytes (all others). Each block is one frame:

| Offset | Size | Value |
|---|---|---|
| 0 | 2 | block length + 15 |
| 2 | 2 | `02 00` |
| 4 | 1 | 0 = first block, 2 = following block |
| 5 | 4 | size of the whole file |
| 9 | 4 | CRC-32 (zlib) of the whole file |
| 13 | 1 | 0 |
| 14 | 1 | slot; 101 = show without saving |
| 15 | n | block data |

Wait for the status before sending the next block: 0 = invalid/CRC error,
1 = send next, 2 = storage full, 3 = image complete.

The data is a normal PNG in panel resolution. The app sends raw RGB888 instead for
types `90` and `99`, and for gallery images whose PNG is larger than width*height*3.

Panel types and sizes are listed in `SIZES` in `ipixels/panel.py`.

### GIF

Same frames and status codes as an image, with command `03 00` and byte 13 set to 2.
The data is a GIF in panel resolution. The app converts videos to GIF (10 s at most)
and uploads those; there is no upload of real video files. The header has no duration
or frame count, so the only limit is the panel's storage (status 2 = full).

## Live frames

Shown directly, without a slot or CRC. Blocks of up to 12288 bytes for all types:

| Offset | Size | Value |
|---|---|---|
| 0 | 2 | block length + 9 |
| 2 | 2 | `00 00` |
| 4 | 1 | 0 = first block, 2 = following block |
| 5 | 4 | constant: 12288 for types `00`, `80`, `81`, otherwise 4096 (not the data size) |
| 9 | n | block data |

The app's drawing screen sends raw RGB888 after entering drawing mode. Its camera
and games send JPEG, without drawing mode. Status 0 = invalid.

## How the APK was unpacked

The app code is packed with Baidu Protect. `assets/baiduprotect{1..5}.jar` are
zlib-compressed DEX files with only the first 256 bytes encrypted (AES-128-CTR).

- Key and nonce: HKDF-SHA256, salt `83d4e5534f4e330e`, info `97f3a59f2ae61f3a`
  (ASCII); output bytes 0-15 = key, 16-27 = nonce, 32-bit counter from 0.
- `assets/baiduprotect.md` is decrypted with the input key `assets/baiduprotect.md`
  (its own path).
- The jars are decrypted with bytes `0x14..0x23` of that decrypted file as input key.
