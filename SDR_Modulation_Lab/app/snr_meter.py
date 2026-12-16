"""Continuous output-SNR measurement of the receiver audio.

Tone message  -> SINAD-style SNR: power in +-25 Hz around the strongest audio peak
                 divided by all other power in the 100 Hz - 3.5 kHz band.
Voice / text  -> speech-to-noise estimate: loud (90th percentile) vs quiet
                 (10th percentile) 20 ms frame energies over the last 3 s.
The 100 Hz - 3.5 kHz band is the same for every modulation, so the numbers can be
compared directly (same idea as the identical 3 kHz filter in the report)."""
import numpy as np

class SnrMeter:
    def __init__(self, fs):
        self.fs = float(fs)
        self.buf = np.zeros(0, np.float32)
        self.keep = int(self.fs * 3)

    def push(self, x):
        self.buf = np.concatenate([self.buf, x])[-self.keep:]

    def measure(self):
        fs = self.fs
        n = 1 << int(np.floor(np.log2(min(len(self.buf), fs))))
        if n < 4096:
            return None
        x = self.buf[-n:].astype(np.float64)
        x = x - x.mean()
        rms = np.sqrt(np.mean(x ** 2)) + 1e-12
        w = np.hanning(n)
        P = np.abs(np.fft.rfft(x * w)) ** 2
        f = np.fft.rfftfreq(n, 1 / fs)
        band = (f >= 100) & (f <= 3500)
        if not band.any():
            return None
        Pb = P[band]; fb = f[band]
        k = int(np.argmax(Pb)); fpk = fb[k]
        peak_over_median = 10 * np.log10(Pb[k] / (np.median(Pb) + 1e-30) + 1e-30)
        res = dict(level_dbfs=20 * np.log10(rms), freq=None, mode='voice', snr=None)
        if peak_over_median > 25:
            sig = np.abs(fb - fpk) <= max(25.0, 3 * fs / n)
            S = Pb[sig].sum(); N = Pb[~sig].sum() + 1e-30
            res.update(mode='tone', freq=float(fpk), snr=float(10 * np.log10(S / N)))
        else:
            fl = int(0.02 * fs)
            y = self.buf[-int(min(len(self.buf), 3 * fs)):].astype(np.float64)
            m = len(y) // fl
            if m < 10:
                return res
            e = np.mean(y[:m * fl].reshape(m, fl) ** 2, axis=1) + 1e-20
            res.update(snr=float(10 * np.log10(np.percentile(e, 90) / np.percentile(e, 10))))
        return res
