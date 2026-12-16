"""
sim_snr.py  -  Noise behaviour of DSB-TC, DSB-SC, SSB, NBFM and WBFM (AWGN simulation)
Progress on GNU SDR Project - produces the two simulation figures in the report:
    sim_snr_curves.png  : output SNR vs input SNR for all five schemes (+ theory lines)
    sim_waveforms.png   : demodulated 1 kHz tone at input SNR 12 dB and 30 dB

Model (complex baseband, same parameters as the GNU Radio flowgraphs)
  * message: 1 kHz tone, fs = 480 kHz, 0.4 s
  * DSB-TC: 1 + m*x, m = 0.8, envelope detector        (predetection filter +-3 kHz)
  * DSB-SC: x, ideal coherent detector                   (predetection filter +-3 kHz)
  * SSB   : analytic signal x + j*H{x}, coherent         (predetection filter 0..3 kHz)
  * NBFM  : peak deviation 0.8*5 kHz  = 4 kHz            (IF filter +-10 kHz)
  * WBFM  : peak deviation 0.8*75 kHz = 60 kHz           (IF filter +-100 kHz)
  * every signal is normalised to the SAME average power (1), the SAME complex AWGN
    density N0 is added, and every output goes through the SAME 3 kHz audio LPF
  * input SNR  gamma = S / (N0 * W), W = 3 kHz  (baseband reference SNR)
  * output SNR: least-squares fit of the 1 kHz tone, the residual is counted as noise
Theory above threshold:  DSB-SC = SSB = gamma,  DSB-TC = gamma * m^2/2/(1+m^2/2),
                         FM = gamma * 1.5 * D^2  with D = peak deviation / W
Requires: numpy, scipy, matplotlib       Run:  python sim_snr.py
"""
import numpy as np
import scipy.signal as ss
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

fs, T, fm, W = 480e3, 0.4, 1e3, 3e3
N = int(fs * T)
t = np.arange(N) / fs
x = np.cos(2 * np.pi * fm * t)                 # message
rng = np.random.default_rng(1)
m = 0.8                                        # AM modulation index

lp3 = ss.firwin(801, W, fs=fs)                 # identical 3 kHz audio low-pass for all

def cplx_bp(lo, hi, n=801):
    """Complex band-pass filter passing lo..hi Hz (can be asymmetric, e.g. SSB)."""
    h = ss.firwin(n, (hi - lo) / 2, fs=fs)
    return h * np.exp(2j * np.pi * (hi + lo) / 2 * np.arange(n) / fs)

def filt(h, v):
    return ss.fftconvolve(v, h, 'same')

def fm_mod(dev):
    return np.exp(1j * 2 * np.pi * dev * np.cumsum(x) / fs)

def fm_dem(r):                                  # quadrature (phase-difference) discriminator
    return np.r_[0, np.angle(r[1:] * np.conj(r[:-1]))]

#            name                 transmitted signal           predetection filter      demodulator
mods = {
    'DSB-TC (envelope)': (lambda: 1 + m * x + 0j,   cplx_bp(-W, W),           lambda r: np.abs(r)),
    'DSB-SC (coherent)': (lambda: x + 0j,           cplx_bp(-W, W),           lambda r: r.real),
    'SSB (coherent)':    (lambda: ss.hilbert(x),    cplx_bp(0, W),            lambda r: r.real),
    'NBFM (β=4)':        (lambda: fm_mod(0.8 * 5e3),  cplx_bp(-10e3, 10e3),   fm_dem),
    'WBFM (β=60)':       (lambda: fm_mod(0.8 * 75e3), cplx_bp(-100e3, 100e3), fm_dem),
}
theory_gain_db = {
    'DSB-TC (envelope)': 10 * np.log10(m * m / 2 / (1 + m * m / 2)),
    'DSB-SC (coherent)': 0.0,
    'SSB (coherent)':    0.0,
    'NBFM (β=4)':        10 * np.log10(1.5 * (4e3 / W) ** 2),
    'WBFM (β=60)':       10 * np.log10(1.5 * (60e3 / W) ** 2),
}

def out_snr(y):
    """Output SNR after the 3 kHz LPF: fit the 1 kHz tone, residual = noise."""
    y = filt(lp3, y)[2000:-2000]
    tt = t[2000:2000 + len(y)]
    y = y - y.mean()
    A = np.c_[np.cos(2 * np.pi * fm * tt), np.sin(2 * np.pi * fm * tt)]
    c, *_ = np.linalg.lstsq(A, y, rcond=None)
    s = A @ c
    return 10 * np.log10(np.mean(s ** 2) / np.mean((y - s) ** 2)), y, tt

gam = np.arange(-10, 52, 2)                    # input SNR sweep [dB]
EXS = (12, 30)                                 # SNRs used for the waveform figure
res, ex = {}, {}
for name, (tx, h, dem) in mods.items():
    s = tx()
    s = s / np.sqrt(np.mean(np.abs(s) ** 2))   # equal average transmit power
    out = []
    for g in gam:
        N0 = 1 / (10 ** (g / 10) * W)          # gamma = S / (N0 W)
        n = np.sqrt(N0 * fs / 2) * (rng.standard_normal(N) + 1j * rng.standard_normal(N))
        snr, y, tt = out_snr(dem(filt(h, s + n)))
        out.append(snr)
        if g in EXS:
            ex[(name, g)] = (tt, y)
    res[name] = np.array(out)
    print(f'{name:18s}', ' '.join(f'{g:>3d}:{v:5.1f}' for g, v in zip(gam[::5], res[name][::5])))

cols = ['#d62728', '#ff7f0e', '#2ca02c', '#1f77b4', '#9467bd']

# ---- figure 1: output SNR vs input SNR
plt.figure(figsize=(8, 5.2))
for (name, v), c in zip(res.items(), cols):
    plt.plot(gam, v, 'o-', ms=3, color=c, label=name)
    plt.plot(gam, gam + theory_gain_db[name], '--', lw=0.8, color=c)
plt.plot([], [], 'k--', lw=0.8, label='theory (above threshold)')
plt.ylim(-15, 85); plt.xlim(-10, 50); plt.grid(alpha=.3)
plt.xlabel('Input (baseband) SNR  γ = S / (N₀·3 kHz)  [dB]')
plt.ylabel('Output SNR after 3 kHz audio LPF [dB]')
plt.title('Simulated output SNR vs input SNR (equal TX power, same AWGN, same 3 kHz filter)')
plt.legend(fontsize=8, loc='upper left'); plt.tight_layout()
plt.savefig('sim_snr_curves.png', dpi=150)

# ---- figure 2: demodulated waveforms at two input SNRs
fig, ax = plt.subplots(5, 2, figsize=(10, 7.5), sharex=True)
for j, g in enumerate(EXS):
    for i, (name, c) in enumerate(zip(mods, cols)):
        tt, y = ex[(name, g)]
        sl = slice(0, int(5e-3 * fs))
        a = ax[i, j]
        a.plot((tt[sl] - tt[0]) * 1e3, y[sl] / np.max(np.abs(y)), color=c, lw=1)
        if j == 0:
            a.set_ylabel(name.split(' ')[0], fontsize=8)
        a.set_yticks([]); a.grid(alpha=.3)
        a.text(0.99, 0.78, f'SNRo {res[name][list(gam).index(g)]:.1f} dB', transform=a.transAxes,
               ha='right', fontsize=8, bbox=dict(fc='w', ec='none', alpha=.8))
    ax[0, j].set_title(f'input SNR γ = {g} dB', fontsize=10)
    ax[-1, j].set_xlabel('time [ms]')
fig.suptitle('Demodulated 1 kHz tone, same AWGN and same 3 kHz filter', fontsize=11)
plt.tight_layout()
plt.savefig('sim_waveforms.png', dpi=130)
print('saved sim_snr_curves.png and sim_waveforms.png')
