SDR MODULATION LAB  -  educational front end for the course GNU Radio flowgraphs
==============================================================================

START:  double-click  SDR_Modulation_Lab.exe
        (needs radioconda / GNU Radio 3.10 installed; the exe finds it in
         %USERPROFILE%\radioconda automatically. If it is somewhere else, put the
         folder path in a text file called radioconda_path.txt next to the exe.)

WHAT IT DOES
  1  Pick a modulation: DSB-TC, DSB-SC, SSB, NBFM or WBFM (or add your own .grc pair).
  2  Pick the role of this computer: Transmitter, Receiver, or Both (two radios on one PC).
  3  Pick the message: live microphone, 1 kHz test tone, typed text (spoken by the
     Windows voice, or Morse code), or a .wav file. Text/files repeat in a loop.
  4  Set frequency and gains, press START. The normal GNU Radio windows (scopes,
     spectra, sliders) open. Press STOP or close a window to end it - this stops
     the flowgraph properly, so the HackRF is released cleanly (no Task Manager needed).

LIVE NOISE MEASUREMENT (receiver)
  While a receiver runs, the app taps its audio and measures the output SNR
  continuously in the same 100 Hz - 3.5 kHz band for every modulation:
    tone message  -> SINAD: 1 kHz tone power vs everything else in the band
                     (also shows the received tone frequency - if it is not
                      1 kHz, fix "RX correction" or the SSB Fine Tuning slider)
    voice / text  -> speech-to-noise estimate (loud vs quiet 20 ms frames)
  The graph shows the last 2 minutes; "Record result" stores the 10-second
  average in the comparison table, and every reading is logged to
  work\measurements.csv (time, modulation, SNR, tone Hz, RX gain, TX gain).
  Lower the RF gain slider in the receiver window and watch the SNR fall:
  FM drops suddenly at its threshold, SSB/DSB degrade gradually.

TWO-COMPUTER DEMO
  Computer A (HackRF One):        Role = Transmitter, Message = Typed text, START
  Computer B (USRP B200/B210):    Role = Receiver, same modulation + frequency, START
  Computer B's speaker plays the message. If the receiver hears nothing, adjust
  "RX correction" (frequency error between the two radios, our pair = -14 to -15 kHz, it drifts with temperature) or,
  for SSB, the Fine Tuning slider in the receiver window.

FOLDERS
  flowgraphs\   copy of the course .grc / .py files (the app reads the .grc files here;
                your original folder is never touched)
  app\          the Python program (sdr_lab.py, grc_tools.py, audio_msg.py, run_app.bat)
  %LOCALAPPDATA%\SDR_Modulation_Lab\   edited copies, compiled flowgraphs, logs

HOW IT WORKS
  For every run the app copies the chosen .grc, switches the message chain (exactly
  like enabling/disabling blocks by hand in GRC), writes rf_center, the HackRF VGA /
  amp, the USRP gain and the device arguments, compiles it with grcc and runs the
  generated top block inside the app.
