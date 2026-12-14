- Linux: the app uses less CPU while it sits there. The mic comes in 10 ms at a time
  (it was ~2.7 ms, about 375 wake-ups a second), and the app no longer starts a new
  sound-server process every 1.5 s to check which speakers are the default.
