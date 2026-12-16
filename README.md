# GNU SDR Project (Stacked Course)

GNU Radio transmitters and receivers for five analog modulation schemes (DSB-TC, DSB-SC, SSB, NBFM and WBFM), tested over the air between a HackRF One and a USRP B210 at 915 MHz. All five carry a 1 kHz test tone and live voice. At the same transmitter setting, FM voice came through at HackRF VGA 0 dB, while the AM-family schemes needed VGA 30 dB. The repository also contains SDR Modulation Lab, a Windows app that runs these flowgraphs from one window and measures the receiver's output SNR while it runs.

This was an Honors College stacked-course project for ECE 44800 Introduction to Communication Theory at Purdue University Northwest, Fall 2026.

<p align="center">
  <img src="images/hardware/hackrf_one.jpg" height="240" alt="HackRF One transmitter">
  &nbsp;
  <img src="images/hardware/usrp_b210.jpg" height="240" alt="USRP B210 receiver">
</p>
<p align="center"><sub>HackRF One (transmitter) and USRP B210 (receiver)</sub></p>

## Table of contents

- [Introduction](#introduction)
  - [Words used in this document](#words-used-in-this-document)
  - [Project status](#project-status)
- [Getting started](#getting-started)
  - [Prerequisites](#prerequisites)
  - [Installation](#installation)
- [Documentation](#documentation)
  - [How the system works](#how-the-system-works)
  - [Hardware](#hardware)
  - [Flowgraphs](#flowgraphs)
  - [Running a flowgraph by hand](#running-a-flowgraph-by-hand)
  - [SDR Modulation Lab](#sdr-modulation-lab)
  - [Simulation](#simulation)
  - [Results](#results)
  - [Known problems](#known-problems)
  - [Repository layout](#repository-layout)
  - [More documents](#more-documents)
- [Contribution](#contribution)
- [Acknowledgement](#acknowledgement)
- [License](#license)
- [Citation](#citation)
- [Contact](#contact)

## Introduction

This repository contains:

- GNU Radio Companion transmitter and receiver flowgraphs (`.grc` and generated `.py`) for all five schemes, in hardware and simulation versions
- SDR Modulation Lab, a Windows app (`.exe` launcher plus Python source) that edits, compiles and runs those flowgraphs for you
- `sim_snr.py`, an AWGN simulation that plots output SNR against input SNR for every scheme
- Screenshots of every flowgraph and its output, in simulation and over the air
- The final report, as Word and PDF

### Words used in this document

| Word | Meaning |
|---|---|
| SDR | Software-defined radio. The radio hardware only converts between RF and samples; filtering, modulation and demodulation run as software on the PC. |
| GRC | GNU Radio Companion, the block-diagram editor for GNU Radio. A `.grc` file compiles to a Python script. |
| DSB-TC | Double sideband, transmitted carrier. Ordinary AM: the carrier is sent along with both sidebands. |
| DSB-SC | Double sideband, suppressed carrier. Same sidebands, no carrier, so the receiver has to regenerate it. |
| SSB | Single sideband. One sideband only, half the bandwidth of DSB. |
| NBFM / WBFM | Narrowband FM (5 kHz deviation) and wideband FM (75 kHz deviation, as in FM broadcast). |
| IF | Intermediate frequency. Here, a small digital offset (48 or 120 kHz) that keeps the signal away from the radio's DC spike. |
| Costas loop | A phase-locked loop that recovers the suppressed carrier of a DSB-SC signal. |
| AGC | Automatic gain control. Keeps the demodulator input at a steady level. |
| VGA | Variable gain amplifier. The HackRF's transmit gain setting, 0 to 47 dB. |
| SINAD | Signal to noise and distortion. The app uses it for SNR when the message is a tone. |
| ZMQ | ZeroMQ. In the simulation flowgraphs, ZMQ PUB/SUB blocks stand in for the radios. |

### Project status

| Part | Status |
|---|---|
| DSB-TC, DSB-SC, SSB, NBFM, WBFM in simulation (tone and voice) | Working |
| All five schemes over the air, HackRF One to USRP B210 (tone and voice) | Working |
| Noise comparison at equal TX/RX settings | Done (RX gain 40, 20 and 0 dB) |
| SDR Modulation Lab: TX, RX and Both roles | Working |
| SDR Modulation Lab: live output SNR meter, Record, CSV log | Working |
| Messages: microphone, tone, typed text (speech or Morse), `.wav` | Working |
| Two-computer demo | Tested on one PC with both radios; not yet tried across a room |
| Automatic frequency-offset correction | Planned |
| Automatic RX gain sweep that records an SNR curve | Planned |
| Digital schemes (BPSK, QPSK) | Not made yet |

## Getting started

### Prerequisites

1. Windows 10 or 11.
2. [radioconda](https://github.com/ryanvolz/radioconda), which installs GNU Radio 3.10 together with UHD, SoapySDR, the HackRF tools, NumPy, SciPy, Matplotlib and PyQt5.
3. A HackRF One for transmitting, a USRP B200 or B210 for receiving, or both. Each needs an antenna that covers 915 MHz.
4. Git, or download the repository as a ZIP from GitHub.

### Installation

1. Install radioconda with the default options. It goes into `%USERPROFILE%\radioconda`, which is where the app looks for it.

2. Clone the repository:

   ```bat
   git clone https://github.com/Samudra-Gargo/GNU-SDR-Project.git
   cd GNU-SDR-Project
   ```

3. Open the radioconda prompt (Start menu, "radioconda Prompt") and download the USRP FPGA images. You only need to do this once per PC:

   ```bat
   uhd_images_downloader
   ```

4. Plug in both radios and check that each one is found:

   ```bat
   hackrf_info
   uhd_find_devices
   ```

   `hackrf_info` should print a serial number. `uhd_find_devices` should list a `B210` (or `B200`) entry.

5. Start the app by double-clicking `SDR_Modulation_Lab\SDR_Modulation_Lab.exe`. If radioconda is installed somewhere else, put its folder path in a file called `radioconda_path.txt` next to the exe.

6. Or open any file in `flowgraphs\` with GNU Radio Companion. See [Running a flowgraph by hand](#running-a-flowgraph-by-hand).

## Documentation

### How the system works

```mermaid
flowchart LR
    subgraph TX["Transmitter PC"]
        direction TB
        A["Message<br/>tone, mic, text, .wav"] --> B["Modulator<br/>DSB-TC / DSB-SC / SSB / NBFM / WBFM"]
        B --> C["Shift to digital IF<br/>48 or 120 kHz"]
        C --> D["Resample to 8 MS/s"]
        D --> E["HackRF One<br/>915 MHz"]
    end
    subgraph RX["Receiver PC"]
        direction TB
        F["USRP B210<br/>914.986 MHz"] --> G["Frequency Xlating FIR<br/>select IF, decimate"]
        G --> H["Demodulator<br/>envelope / Costas / SSB / FM"]
        H --> I["DC block, LPF, audio gain"]
        I --> J["Speaker, 48 kHz"]
        I --> K["SNR meter in the app"]
    end
    TX -. "over the air, 915 MHz" .-> RX
```

1. The message is a 1 kHz sine, the microphone at 48 kHz, text turned into speech or Morse, or a `.wav` file.
2. The modulator builds the baseband signal at 768 kS/s (AM family), 192 kS/s (NBFM) or 480 kS/s (WBFM).
3. The signal is multiplied by a complex offset to put it on a digital IF, which keeps it clear of the DC spike that both radios produce at the tuned frequency.
4. A rational resampler brings it up to the HackRF rate of 8 MS/s, and the HackRF transmits at 915 MHz.
5. The B210 is tuned 14 kHz lower, at 914.986 MHz. That cancels most of the frequency error between the two radios' oscillators.
6. The receiver moves the IF back to 0 Hz, decimates, demodulates, removes DC, low-pass filters and plays the audio at 48 kHz. In the app, a copy of the audio also goes to the SNR meter.

### Hardware

| Radio | Role | Frequency range | ADC/DAC | GNU Radio block | Settings used |
|---|---|---|---|---|---|
| HackRF One (Great Scott Gadgets) | Transmitter | 1 MHz to 6 GHz | 8-bit, half duplex | Soapy HackRF Sink | 915 MHz, 8 MS/s, VGA 0 or 30 dB, amp off |
| USRP B210 (Ettus Research) | Receiver | 70 MHz to 6 GHz | 12-bit, 2x2 full duplex | UHD: USRP Source | 914.986 MHz, 8 MS/s, RF A TX/RX port, gain 0 to 40 dB |

Both radios sat on one bench, a short distance apart, using their supplied antennas. Both were connected over USB to the same Windows PC.

> [!WARNING]
> Stop a HackRF flowgraph by closing its window, or with STOP in the app. GRC's Kill button ends the process without releasing the HackRF, and the radio then stays busy until you unplug it and plug it back in.

### Flowgraphs

Each scheme has a `*_TX.grc` and a `*_RX.grc` for hardware. Each file holds two message chains, a 1 kHz Signal Source and a microphone Audio Source, and only one of them is enabled at a time. Disabled blocks were left in place on purpose for later simulation work.

| Scheme | TX baseband rate | IF | TX resampler | RX channel filter | Demodulator | Audio filter |
|---|---|---|---|---|---|---|
| DSB-TC | 768 kS/s | 48 kHz | 125/12 | Freq Xlating FIR, decim 16 | Complex to Mag, DC Blocker | 2 kHz LPF |
| DSB-SC | 768 kS/s | 48 kHz | 125/12 | Freq Xlating FIR, decim 16 | Feed Forward AGC, Costas Loop, Re{} | 3 kHz LPF |
| SSB | 768 kS/s | 48 kHz | 125/12 | 3 kHz complex LPF, decim 16 | Feed Forward AGC, Re{} | 3 kHz LPF |
| NBFM | 192 kS/s | 48 kHz | 125/3 | Freq Xlating FIR (±10 kHz), decim 4 | NBFM Receive | DC block |
| WBFM | 480 kS/s | 120 kHz | 50/3 | Freq Xlating FIR (100 kHz), decim 2 | WBFM Receive, decim 8 | DC block |

Modulation settings:

| Scheme | Setting |
|---|---|
| DSB-TC | Modulation index m = 0.8 (Multiply Const 0.8, then Add Const 1). About 24% of the power is in the sidebands. |
| DSB-SC | Message scaled to 0.8. The Costas loop removes the phase reversals that otherwise show up as a "four wave" pattern. |
| SSB | Hilbert transformer (phasing method). Fine Tuning slider 44 to 52 kHz; our pair needed about 45.04 kHz. |
| NBFM | 5 kHz max deviation, 75 µs pre-emphasis. A 0.8 tone gives 4 kHz deviation (β = 4). |
| WBFM | 75 kHz max deviation, 75 µs pre-emphasis. IF tuning slider 100 to 140 kHz. |

Simulation versions (`*_sim.grc`, `*_voice_sim.grc`) replace the radios with ZMQ PUB/SUB blocks, so you can run TX and RX on one PC without hardware.

### Running a flowgraph by hand

1. Open the transmitter, for example `flowgraphs/NBFM_TX.grc`, in GNU Radio Companion and press F6.
2. Open the matching receiver, `flowgraphs/NBFM_RX.grc`, and press F6.
3. To change the message from tone to voice, disable the Signal Source chain and enable the Audio Source chain in the same file (select the block, then press D or E).
4. Raise the RX gain slider until the tone shows up in the receiver's audio spectrum.
5. For SSB, move the Fine Tuning slider until the tone sits at 1 kHz.
6. Close the windows to stop.

### SDR Modulation Lab

<p align="center"><img src="images/app/sdr_lab_live_snr.jpg" width="820" alt="SDR Modulation Lab main window running DSB-SC with the live SNR graph"></p>

The app copies the selected `.grc`, switches the message chain, writes in the frequency, gains and device arguments, compiles the file with `grcc`, and runs it. The usual GNU Radio scope and spectrum windows open as they do in GRC. You never edit the original flowgraphs.

| Control | Options |
|---|---|
| Modulation | DSB-TC, DSB-SC, SSB, NBFM, WBFM, each with a short theory panel. "Add flowgraphs..." loads your own TX/RX pair. |
| Role | Transmitter, Receiver, or Both (two radios on one PC) |
| Message | Live microphone, 1 kHz test tone, typed text (Windows text-to-speech or Morse code), `.wav` file. Text and files loop so a receiver can join at any time. |
| Frequency | Default 915 MHz |
| RX correction | Default -15 kHz, the offset between our two radios (it drifts by about 1 kHz between sessions) |
| HackRF | VGA gain 0 to 47 dB, +14 dB amp on/off |
| USRP | RX gain |
| Scan for radios | Lists the HackRF and USRP serial numbers it finds |
| START / STOP | STOP shuts the flowgraph down so the HackRF is released cleanly |

How the SNR meter works: while a receiver runs, the app takes its audio through a ZMQ tap and computes the SNR about twice a second, always in the 100 Hz to 3.5 kHz band so the five schemes can be compared directly.

| Message | What is measured |
|---|---|
| Tone | SINAD: power of the 1 kHz tone against everything else in the band. The app also shows the received tone frequency; if it isn't 1000 Hz, adjust RX correction or the SSB Fine Tuning slider. |
| Voice or text | Speech-to-noise estimate from loud and quiet 20 ms frames |

The meter shows a large number, a 2-minute graph and a live row in the comparison table. "Record result" saves a 10-second average with its spread (for example, DSB-SC tone: 49.5 ± 2.6 dB). Every reading goes to `work/measurements.csv` with the time, modulation, SNR, tone frequency, RX gain and TX gain.

Two-computer demo:

| Computer | Radio | Role | Message |
|---|---|---|---|
| A | HackRF One | Transmitter | Typed text |
| B | USRP B200/B210 | Receiver | (same modulation and frequency as A) |

Computer B's speaker plays the text as speech. If B hears nothing, change RX correction.

<p align="center"><img src="images/app/nbfm_receiver_text_message.jpg" width="820" alt="NBFM receiver window receiving a typed text message as speech"></p>

### Simulation

`simulation/sim_snr.py` puts every scheme through the same channel: equal transmit power, the same AWGN, and the same 3 kHz audio filter at the output. It sweeps input SNR from -10 to 50 dB.

```bat
cd simulation
python sim_snr.py
```

The script writes `sim_snr_curves.png` and `sim_waveforms.png`. Copies are in `images/simulation/`.

<p align="center"><img src="images/simulation/sim_snr_curves.png" width="620" alt="Output SNR against input SNR for all five schemes"></p>

### Results

The transmitter settings were identical for every scheme (915 MHz, 8 MS/s, VGA 0 dB, amp off), with the same antennas in the same places. The SNR values below were read from the receiver audio spectra (tone peak minus in-band noise floor), so treat them as ±3 dB.

| Scheme | Tone, RX gain 20 dB | Tone, RX gain 0 dB | Voice at VGA 0 dB | Voice needed |
|---|---|---|---|---|
| DSB-TC | ≈ 23 dB, noisy | lost in noise | barely above noise | VGA 30 dB |
| DSB-SC | ≈ 28 dB | lost (Costas loop can't lock) | not recoverable | VGA 30 dB |
| SSB | ≈ 26 dB | ≈ 10 to 13 dB, still audible | not tested | VGA 30 dB |
| NBFM | ≈ 30 dB, clean | noise only | clear | VGA 0 dB |
| WBFM | ≈ 25 dB (≈ 75 dB at RX gain 40 dB) | noise only | clear | VGA 0 dB |

What this shows:

- With a strong signal, FM gives the cleanest audio. WBFM reached about 75 dB at RX gain 40 dB.
- With a weak signal, NBFM and WBFM fail suddenly (the FM threshold), and SSB is the only scheme still recovering the tone at RX gain 0 dB.
- The HackRF clips at full scale. A constant-envelope FM signal can use the whole range, so FM voice was clear at VGA 0 dB, while DSB-TC, DSB-SC and SSB needed 30 dB more gain.
- FM pays for this in bandwidth: about 16 kHz (NBFM) and 150 to 180 kHz (WBFM) for voice, against 3 kHz (SSB) and 6 kHz (DSB).

<p align="center"><img src="images/over_the_air/wbfm_g40_rx_out.jpg" width="620" alt="WBFM receiver output at RX gain 40 dB"></p>

The other ten receiver screenshots (each scheme at RX gain 20 and 0 dB) are in `images/over_the_air/`.

### Known problems

| Problem | Cause | Fix |
|---|---|---|
| HackRF stays busy after stopping | GRC Kill does not release the device | Close the window or use STOP; replug if it already happened |
| DSB-SC audio at 2 kHz instead of 1 kHz, or no lock | Frequency offset between the radios drifted | Set RX correction (about -14 to -15 kHz for our pair) |
| SSB tone at the wrong pitch | SSB has no carrier, so an offset becomes a pitch error | Fine Tuning slider until the meter reads 1000 Hz |
| Spike in the middle of the spectrum | LO leakage (DC spike) | Already avoided by the digital IF |
| Clipped, distorted AM voice | HackRF 8-bit DAC clips | Keep the modulator peak at 0.8; the app scales the message for you |

### Repository layout

```
GNU-SDR-Project/
├── README.md
├── LICENSE
├── report/
│   ├── GNU_SDR_Project_Stacked_Course.docx
│   └── GNU_SDR_Project_Stacked_Course.pdf
├── flowgraphs/                    GRC files and their generated Python
│   ├── DSB_TC_TX.grc  DSB_TC_RX.grc
│   ├── DSB_SC_TX.grc  DSB_SC_RX.grc
│   ├── SSB_TX.grc     SSB_RX.grc
│   ├── NBFM_TX.grc    NBFM_RX.grc
│   ├── WBFM_TX.grc    WBFM_RX.grc
│   ├── *_sim.grc, *_voice_sim.grc simulation versions (ZMQ link)
│   └── DSB_TC.grc, DSB_TX.grc ... early single-file drafts
├── SDR_Modulation_Lab/
│   ├── SDR_Modulation_Lab.exe     launcher
│   ├── README.txt                 quick guide for the app
│   ├── app/
│   │   ├── sdr_lab.py             main window (PyQt5)
│   │   ├── grc_tools.py           edits .grc files: message chain, gains, audio tap
│   │   ├── audio_msg.py           text to speech, Morse, .wav loading
│   │   ├── snr_meter.py           SINAD and speech-to-noise estimates
│   │   ├── run_app.bat
│   │   └── sdr_lab.ico
│   └── flowgraphs/                copy the app runs from
├── simulation/
│   └── sim_snr.py                 AWGN output-SNR simulation
└── images/
    ├── hardware/                  radio photos
    ├── app/                       app screenshots
    ├── over_the_air/              receiver output, every scheme and gain
    └── simulation/                SNR curves and waveforms
```

### More documents

| File | Contents |
|---|---|
| [`report/GNU_SDR_Project_Stacked_Course.pdf`](report/GNU_SDR_Project_Stacked_Course.pdf) | Full report: objectives, hardware, every flowgraph with screenshots, results, comparison table, references |
| [`report/GNU_SDR_Project_Stacked_Course.docx`](report/GNU_SDR_Project_Stacked_Course.docx) | Same report in Word |
| [`SDR_Modulation_Lab/README.txt`](SDR_Modulation_Lab/README.txt) | One-page guide to the app |

## Contribution

1. Fork the repository and create a branch.
2. Change flowgraphs in GNU Radio Companion and commit the `.grc` file. Regenerate the `.py` with GRC or `grcc` so the two match.
3. Leave disabled blocks in place unless you are sure they are unused. Several are kept for simulation.
4. Test on hardware if you can, and note the TX VGA and RX gain you used.
5. Open a pull request that says what changed and what you tested.

## Acknowledgement

- Dr. Khair Al Shamaileh, Department of Electrical and Computer Engineering, Purdue University Northwest, project advisor.
- Purdue University Northwest Honors College, stacked course contract.
- [GNU Radio](https://www.gnuradio.org) (GPL-3.0), [UHD](https://github.com/EttusResearch/uhd), [SoapySDR](https://github.com/pothosware/SoapySDR) and [radioconda](https://github.com/ryanvolz/radioconda).
- Claude (Anthropic) for technical support: flowgraph debugging, hardware testing, the app and the report.

## License

The code and documentation in this repository are released under the MIT License. See [`LICENSE`](LICENSE). The generated flowgraph Python files carry GNU Radio's SPDX header (GPL-3.0) from the code generator.

## Citation

```bibtex
@misc{bhattacharya2026gnusdr,
  author       = {Bhattacharya, Samudra Gargo},
  title        = {{GNU SDR Project (Stacked Course)}: Analog Modulation with GNU Radio, HackRF One and USRP B210},
  year         = {2026},
  howpublished = {GitHub repository},
  url          = {https://github.com/Samudra-Gargo/GNU-SDR-Project},
  note         = {Purdue University Northwest, ECE 44800 Honors stacked course}
}
```

## Contact

Samudra Gargo Bhattacharya, [@Samudra-Gargo](https://github.com/Samudra-Gargo)
