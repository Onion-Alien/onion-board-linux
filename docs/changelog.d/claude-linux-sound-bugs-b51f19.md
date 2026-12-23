- Linux: sounds no longer crackle or skip bits when the PC is busy (a game running). The
  playback asked PipeWire for a 10 ms buffer, which ran the whole sound system in tiny
  steps; it now asks for 40 ms, as the app's other PipeWire streams do.
