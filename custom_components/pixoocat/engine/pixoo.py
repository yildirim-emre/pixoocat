"""Minimal LAN client for the Divoom Pixoo 64 (hardware 90/92 on port 80, hardware 96 on port 9000)."""

from __future__ import annotations

import json
import threading
import urllib.request


class PixooError(Exception):
    pass


class Pixoo:
    def __init__(self, host, port=9000, timeout=10):
        self.host, self.port, self.timeout = host, int(port), timeout
        # Hardware 96 serves /divoom_api on 9000; older hardware serves /post on 80.
        self.path = "/post" if self.port == 80 else "/divoom_api"
        self._lock = threading.Lock()       # animations are sent as several requests: never interleave

    def _post(self, payload):
        if self.port != 80:
            payload = {**payload, "ReturnCode": 0}      # hardware 96 ignores requests without it
        body = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            f"http://{self.host}:{self.port}{self.path}", data=body,
            headers={"Content-Type": "application/json; charset=UTF-8"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as res:
                reply = json.loads(res.read().decode("utf-8") or "{}")
        except (OSError, ValueError) as e:
            raise PixooError(f"{payload['Command']} failed: {e}") from e
        codes = [reply[k] for k in ("error_code", "ReturnCode") if k in reply]
        if not codes or any(codes):
            raise PixooError(f"{payload['Command']} rejected: {reply}")
        return reply

    def call(self, command, **fields):
        with self._lock:
            return self._post({"Command": command, **fields})

    def push(self, frames, frame_ms):
        """Replace what is on screen with a looping animation (at most 59 frames).

        The Pixoo shows its loading screen until the last frame has arrived, about 1.4 s per frame
        on hardware 96. A new picture wipes any text drawn with text().

        Once text has been drawn, only ever send animations of two or more frames: in tests on
        hardware 96, swapping to a single still picture after text was in use restarted the
        Pixoo's software 5 times out of 6, while swapping to another animation never did.
        """
        if not 1 <= len(frames) <= 59:
            raise ValueError("an animation needs 1 to 59 frames")
        with self._lock:
            self._post({"Command": "Draw/ResetHttpGifId"})
            for offset, frame in enumerate(frames):
                self._post({"Command": "Draw/SendHttpGif", "PicNum": len(frames), "PicWidth": 64,
                            "PicOffset": offset, "PicID": 1, "PicSpeed": frame_ms,
                            "PicData": frame.b64()})

    def show_frame(self, frame):
        """Show one still picture: clear, then send a one-frame animation.

        Sending pictures with increasing ids and no clearing swaps them in with no loading screen,
        but on hardware 96 it made the Pixoo's software restart every few dozen pictures. Do not.
        """
        self.push([frame], 1000)

    def buzz(self, on_ms=120, off_ms=80, total_ms=600):
        """Beep the built-in buzzer."""
        return self.call("Device/PlayBuzzer", ActiveTimeInCycle=on_ms, OffTimeInCycle=off_ms,
                         PlayTotalTime=total_ms)

    def brightness(self, percent):
        return self.call("Channel/SetBrightness", Brightness=max(0, min(100, int(percent))))

    def channel(self, index):
        """0 faces, 1 cloud, 2 visualizer, 3 custom, 4 black."""
        return self.call("Channel/SetIndex", SelectIndex=index)

    def text(self, slot, string, x, y, width=64, font=2, color="#FFFFFF", align=1):
        """Draw or replace one line of text over the animation on screen (Draw/SendHttpText).

        The Pixoo draws it itself, in one of its own fonts (0-7): no picture upload and no loading
        screen, about 20-45 ms on hardware 96. `slot` is 0-19; sending to a slot again replaces
        its text. The text area is `width` wide (16-64) and 16 pixels high, starting at x, y.
        align: 1 left, 2 centre, 3 right.
        """
        return self.call("Draw/SendHttpText", TextId=slot, x=x, y=y, dir=0, font=font, TextWidth=width,
                         speed=100, TextString=string, color=color, align=align)

    def clear_items(self):
        """Remove all text drawn with text(). The watchface never needs it: a new picture wipes
        the text anyway."""
        return self.call("Draw/ClearHttpText")


def discover(timeout=8):
    """Ask Divoom's discovery service which Pixoo 64 devices share this network.

    Returns [(name, host, port)]. The request carries no data; Divoom matches on public IP.
    """
    req = urllib.request.Request("https://app.divoom-gz.com/Device/ReturnSameLANDevice", data=b"")
    with urllib.request.urlopen(req, timeout=timeout) as res:
        devices = json.loads(res.read().decode("utf-8")).get("DeviceList", [])
    found = []
    for d in devices:
        if d.get("Hardware") in (90, 92, 96):
            found.append((d.get("DeviceName", "Pixoo64"), d["DevicePrivateIP"], 9000 if d["Hardware"] == 96 else 80))
    return found
