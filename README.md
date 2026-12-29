# iPixels

Control cheap iPixels LED matrix panels (Android app `com.wifiled.ipixels`,
Bluetooth name `LED_BLE_*`) from Python, without the app.

```
pip install -r requirements.txt      # video and stream also need ffmpeg

./ipixel.py scan
./ipixel.py image  -a AA:BB:CC:DD:EE:FF picture.png
./ipixel.py video  -a AA:BB:CC:DD:EE:FF video.mp4    # upload, the panel loops it alone
./ipixel.py stream -a AA:BB:CC:DD:EE:FF video.mp4    # play live until Ctrl+C
```

`image` and `video` show without saving; add `--slot 1` to save. `--only` permanently
**erases everything stored on the panel** first. See `./ipixel.py COMMAND -h` for all options.

- `ipixels/`: the Python modules behind the commands
- `PROTOCOL.md`: the protocol, reverse engineered from the app
- `make_dvd.py`: renders the demo video `dvd.mp4`
