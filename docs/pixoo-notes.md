# Pixoo 64 device notes (hardware 96)

What the local API of one Pixoo 64 does and does not do. Other hardware versions may differ.

Checked on the device on 2026-12-26, by watching the screen and the service log:

- Clear, then send frames: always displayed. Loading screen until the last frame has arrived.
- One picture with a new id and no clearing: swaps in with no loading screen, but the Pixoo's
  software restarted after a few dozen of these (connection refused, then a black screen). Not used.
- `Device/PlayTFGif` (play a GIF from a URL): the Pixoo downloads the file, then shows a built-in
  heart animation instead, even for Divoom's own sample GIF. Not used.
- `Draw/SendHttpItemList` with four text lines in fonts 0, 2, 4 and 8: the Pixoo's software
  restarted, but that test also used the no-clearing sends above, so the cause is not known.
  Not used.
- `Draw/SendHttpText` (one line of text drawn by the Pixoo, fonts 0-7): displayed, including
  `$` and `:`, in about 20-45 ms with no loading screen. A new picture wipes the text.
- After text has been drawn over an animation, swapping to a single still picture restarted the
  Pixoo's software 5 times out of 6 (clearing the text first, or sending text right after, did
  not help). Swapping to another animation of two frames worked 3 times out of 3.
- A success reply from the Pixoo does not mean anything is on screen.
