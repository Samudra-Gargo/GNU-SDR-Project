# GNU SDR Project (Stacked Course)

**Author:** Samudra Gargo Bhattacharya
**Advisor:** Dr. Khair Al Shamaileh, Department of Electrical and Computer Engineering
**Purdue University Northwest, Honors College** (stacked course contract, ECE 44800 Introduction to Communication Theory, Fall 2026)

This project builds, tests and compares the five classic analog modulation schemes with
GNU Radio and software-defined radios:

| Scheme | Transmitter idea | Receiver idea | Voice bandwidth |
|---|---|---|---|
| DSB-TC (AM) | A[1 + m·x(t)]cos ωct, m = 0.8 | envelope detector | 6 kHz |
| DSB-SC | A·x(t)cos ωct | Costas loop (coherent) | 6 kHz |
| SSB | Hilbert / phasing method | coherent, fine tuning | 3 kHz |
| NBFM | Δf = 5 kHz | quadrature discriminator | ≈ 16 kHz |
| WBFM | Δf = 75 kHz | quadrature discriminator | ≈ 180 kHz |

Every scheme was verified **in simulation** (TX and RX linked over ZMQ) and **over the air**
with a **HackRF One** transmitter and a **USRP B210** receiver at 915 MHz, using both a
1 kHz test tone and live human voice. The flowgraphs are also packaged into an educational
Windows application, **SDR Modulation Lab**.

<p align="center">
  <img src="images/hardware/hackrf_one.jpg" height="260"> &nbsp;
  <img src="images/hardware/usrp_b210.jpg" height="260">
</p>

## Repository contents

```
report/                 Final report (Word + PDF)
flowgraphs/             GNU Radio Companion files (.grc) and generated Python (.py)
   DSB_TC_TX / DSB_TC_RX, DSB_SC_TX / DSB_SC_RX, SSB_TX / SSB_RX,
   NBFM_TX / NBFM_RX, WBFM_TX / WBFM_RX     hardware flowgraphs
   *_sim.grc                                 simulation (ZMQ) versions
SDR_Modulation_Lab/     Educational app (Windows .exe launcher + Python source)
   SDR_Modulation_Lab.exe   double-click to start
   app/                     sdr_lab.py, grc_tools.py, audio_msg.py, snr_meter.py, run_app.bat
   flowgraphs/              copy of the flowgraphs the app runs
simulation/sim_snr.py   AWGN simulation: output SNR vs input SNR for all five schemes
images/                 hardware photos, app screenshots, over-the-air and simulation results
```

## Requirements

* Windows 10/11 with **radioconda** (GNU Radio 3.10): https://github.com/ryanvolz/radioconda
* HackRF One (transmitter, via SoapySDR) and/or USRP B200/B210 (receiver, via UHD), on USB
* For `simulation/sim_snr.py`: Python 3 with NumPy, SciPy and Matplotlib (all included in radioconda)

## Running the flowgraphs

1. Open a `.grc` file from `flowgraphs/` in GNU Radio Companion.
2. Start the transmitter (`*_TX.grc`), then the receiver (`*_RX.grc`) with F6.
3. To switch the message between the 1 kHz tone and the microphone, enable/disable the
   Signal Source or the Audio Source chain (the other blocks stay the same).
4. **Stop a HackRF flowgraph by closing its window**, not with GRC's Kill button, or the
   HackRF can hang until it is replugged.

Settings used: HackRF at 915 MHz, 8 MS/s; B210 at 914.986 MHz (corrects the ≈ 14–15 kHz
offset between the two radios, which drifts); digital IF 48 kHz (AM family and NBFM) or
120 kHz (WBFM). For SSB use the *Fine Tuning* slider until the 1 kHz tone is heard at 1 kHz.

## SDR Modulation Lab (educational app)

<p align="center"><img src="images/app/sdr_lab_live_snr.jpg" width="800"></p>

Double-click `SDR_Modulation_Lab/SDR_Modulation_Lab.exe` (it finds radioconda in
`%USERPROFILE%\radioconda`; otherwise put the radioconda path in `radioconda_path.txt` next
to the exe).

1. **Modulation**: DSB-TC, DSB-SC, SSB, NBFM or WBFM, each with a short theory panel
   (or *Add flowgraphs…* for your own `.grc` pair).
2. **Role**: Transmitter, Receiver, or Both (two radios on one PC).
3. **Message**: live microphone, 1 kHz test tone, typed text (spoken by the Windows voice
   or sent as Morse code), or a `.wav` file. Text and files loop continuously.
4. **Radio settings**: frequency, RX correction, HackRF VGA/amp, USRP gain,
   *Scan for radios*.
5. **START / STOP**: the app copies the chosen `.grc`, switches the message chain and
   settings, compiles it with `grcc` and opens the normal GNU Radio windows. STOP shuts
   the flowgraph down cleanly so the HackRF is released properly.

**Live noise measurement:** while a receiver runs, the app taps its audio and measures the
output SNR about twice a second in the same 100 Hz – 3.5 kHz band for every modulation. A
tone is measured as SINAD, and the app shows the received tone frequency. Voice is measured
as a speech-to-noise estimate. The app shows a 2-minute graph and a live row in the
comparison table, and *Record result* stores a 10-second average. Every reading is logged
to `SDR_Modulation_Lab/work/measurements.csv`.

**Two-computer demo:** Computer A (HackRF) runs Role = Transmitter with Message = Typed
text; Computer B (USRP) runs Role = Receiver with the same modulation and frequency.
Computer B's speaker plays the message.

## Simulation

```
cd simulation
python sim_snr.py
```
The script gives every scheme the same transmit power, the same AWGN and the same 3 kHz
audio filter, sweeps the input SNR from −10 to 50 dB, and saves `sim_snr_curves.png` and
`sim_waveforms.png` (see `images/simulation/`).

## Key observations

* All five schemes recovered the tone and human voice over the air.
* With a strong signal FM gave the cleanest output (WBFM ≈ 75 dB at 40 dB RX gain), but
  with a weak signal NBFM and WBFM broke down first (FM threshold), while SSB degraded
  gradually.
* On the peak-limited HackRF, FM voice worked at VGA 0 dB, while DSB-TC, DSB-SC and SSB
  needed VGA 30 dB.

## References

1. S. Haykin and M. Moher, *An Introduction to Analog and Digital Communications*, 2nd ed., Wiley, 2007.
2. S. Haykin, *Communication Systems*, 4th ed., Wiley, 2001.
3. GNU Radio documentation: https://wiki.gnuradio.org
4. HackRF One documentation: https://hackrf.readthedocs.io
5. USRP B200/B210 UHD manual: https://files.ettus.com/manual/page_usrp_b200.html
6. radioconda: https://github.com/ryanvolz/radioconda
7. Claude (Anthropic), AI assistant used for technical support: https://claude.ai

Full reference list: see the report in `report/`.
