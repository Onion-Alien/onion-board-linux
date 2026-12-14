- Linux: the app uses less CPU while it sits there. The mic comes in 10 ms at a time
  (it was ~2.7 ms, about 375 wake-ups a second), and the app no longer starts
  sound-server processes every couple of seconds to check the default speakers and
  its own mic: it asks only when the sound server says something changed.
