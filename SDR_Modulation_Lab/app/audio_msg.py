"""Turns a typed text message or an audio file into a 48 kHz mono WAV that the
transmitter flowgraph plays in a loop (it replaces the microphone)."""
import os, wave, struct, subprocess, math
import numpy as np

FS = 48000
CREATE_NO_WINDOW = 0x08000000 if os.name == 'nt' else 0

def _write(path, x, fs=FS, peak=0.5, gap=0.8):
    x = np.asarray(x, dtype=np.float64)
    if x.size == 0:
        raise ValueError('empty audio')
    x = x - np.mean(x)
    m = np.max(np.abs(x)) or 1.0
    x = np.concatenate([x / m * peak, np.zeros(int(gap * fs))])
    with wave.open(path, 'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(fs)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype('<i2').tobytes())
    return path, len(x) / fs

def read_wav(path):
    with wave.open(path, 'rb') as w:
        n, ch, sw, fs = w.getnframes(), w.getnchannels(), w.getsampwidth(), w.getframerate()
        raw = w.readframes(n)
    if sw == 1:
        x = (np.frombuffer(raw, np.uint8).astype(float) - 128) / 128
    elif sw == 2:
        x = np.frombuffer(raw, '<i2').astype(float) / 32768
    elif sw == 3:
        b = np.frombuffer(raw, np.uint8).reshape(-1, 3)
        x = (b[:, 0].astype(np.int32) | (b[:, 1].astype(np.int32) << 8) | (b[:, 2].astype(np.int32) << 16))
        x = np.where(x >= 1 << 23, x - (1 << 24), x) / float(1 << 23)
    else:
        x = np.frombuffer(raw, '<i4').astype(float) / 2 ** 31
    x = x.reshape(-1, ch).mean(axis=1)
    return x, fs

def resample(x, fs, to=FS):
    if fs == to:
        return x
    try:
        from scipy.signal import resample_poly
        g = math.gcd(int(fs), int(to))
        return resample_poly(x, to // g, int(fs) // g)
    except Exception:
        t_old = np.arange(len(x)) / fs
        t_new = np.arange(int(len(x) * to / fs)) / to
        return np.interp(t_new, t_old, x)

def from_file(src, dst):
    x, fs = read_wav(src)
    return _write(dst, resample(x, fs))

MORSE = {'A': '.-', 'B': '-...', 'C': '-.-.', 'D': '-..', 'E': '.', 'F': '..-.', 'G': '--.', 'H': '....', 'I': '..',
         'J': '.---', 'K': '-.-', 'L': '.-..', 'M': '--', 'N': '-.', 'O': '---', 'P': '.--.', 'Q': '--.-', 'R': '.-.',
         'S': '...', 'T': '-', 'U': '..-', 'V': '...-', 'W': '.--', 'X': '-..-', 'Y': '-.--', 'Z': '--..',
         '0': '-----', '1': '.----', '2': '..---', '3': '...--', '4': '....-', '5': '.....', '6': '-....',
         '7': '--...', '8': '---..', '9': '----.', '.': '.-.-.-', ',': '--..--', '?': '..--..', '/': '-..-.'}

def morse(text, dst, wpm=15, f0=700):
    u = 1.2 / wpm
    seg = []
    def tone(d):
        t = np.arange(int(d * FS)) / FS
        env = np.minimum(1, np.minimum(t, d - t) / 0.004)
        seg.append(np.sin(2 * np.pi * f0 * t) * env)
    def gap(d): seg.append(np.zeros(int(d * FS)))
    for word in text.upper().split():
        for ch in word:
            for s in MORSE.get(ch, ''):
                tone(u if s == '.' else 3 * u); gap(u)
            gap(2 * u)
        gap(4 * u)
    return _write(dst, np.concatenate(seg) if seg else np.zeros(FS))

def speech(text, dst):
    """Text-to-speech with the Windows built-in voice (System.Speech)."""
    tmp_txt = dst + '.txt'
    raw = dst + '.raw.wav'
    with open(tmp_txt, 'w', encoding='utf-8') as f:
        f.write(text)
    q = lambda p: p.replace("'", "''")
    ps = ("Add-Type -AssemblyName System.Speech;"
          "$s=New-Object System.Speech.Synthesis.SpeechSynthesizer;"
          "$f=New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(48000,"
          "[System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen,[System.Speech.AudioFormat.AudioChannel]::Mono);"
          f"$s.SetOutputToWaveFile('{q(raw)}',$f);$s.Rate=-1;"
          f"$s.Speak([IO.File]::ReadAllText('{q(tmp_txt)}'));$s.Dispose()")
    subprocess.run(['powershell', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-Command', ps],
                   capture_output=True, creationflags=CREATE_NO_WINDOW, timeout=90)
    if not os.path.exists(raw) or os.path.getsize(raw) < 1000:
        raise RuntimeError('Windows text-to-speech is not available')
    x, fs = read_wav(raw)
    return _write(dst, resample(x, fs))

def rescale(path, peak):
    x, fs = read_wav(path)
    return _write(path, x, fs, peak=peak, gap=0)
