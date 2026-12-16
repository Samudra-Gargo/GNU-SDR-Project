"""SDR Modulation Lab - an educational front end for the course GNU Radio flowgraphs.

Pick a modulation, a message (voice, test tone, typed text or an audio file),
the role of this computer (transmitter, receiver or both) and press Start.
The app copies the matching .grc file, switches its message source / frequency /
gains, compiles it with grcc and runs the flowgraph windows inside this program.

Typical two-computer demo
  Computer A (HackRF One plugged in):     Role = Transmitter, Message = Text or Voice
  Computer B (USRP B200/B210 plugged in): Role = Receiver, same modulation and frequency
"""
import os, sys, json, time, traceback, importlib.util, subprocess, shutil, html

APP_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(APP_DIR)
FG_DIR = os.path.join(ROOT, 'flowgraphs')
WORK = os.path.join(ROOT, 'work')
os.makedirs(WORK, exist_ok=True)
LOGFILE = os.path.join(WORK, 'sdr_lab.log')
if sys.stdout is None or sys.stderr is None:          # pythonw has no console
    _lf = open(LOGFILE, 'a', buffering=1, encoding='utf-8')
    sys.stdout = sys.stdout or _lf
    sys.stderr = sys.stderr or _lf
sys.path.insert(0, APP_DIR)

from PyQt5 import Qt, QtCore, QtGui, QtWidgets
import grc_tools as G
import audio_msg
import snr_meter
import numpy as np
try:
    import zmq
except Exception:
    zmq = None
try:
    import pyqtgraph as pg
except Exception:
    pg = None
import socket, csv

CFG_FILE = os.path.join(WORK, 'config.json')
CREATE_NO_WINDOW = 0x08000000 if os.name == 'nt' else 0

SCHEMES = [
    dict(name='DSB-TC  (conventional AM)', tx='DSB_TC_TX.grc', rx='DSB_TC_RX.grc', vga=30, rxg=30, info="""
<b>Signal:</b> s(t) = A<sub>c</sub>[1 + m&middot;x(t)] cos(2&pi;f<sub>c</sub>t), m = 0.8<br>
<b>Bandwidth:</b> 2W (about 6 kHz for voice) &nbsp; <b>Power in sidebands:</b> about 24 % (the rest is carrier)<br>
<b>TX chain:</b> message &rarr; &times;m &rarr; +1 &rarr; &times; 48 kHz IF carrier &rarr; resample 125/12 &rarr; HackRF<br>
<b>RX chain:</b> USRP &rarr; Xlating FIR (48 kHz, &divide;16) &rarr; |&middot;| envelope &rarr; DC blocker &rarr; 2 kHz LPF &rarr; speaker<br>
<b>Look for:</b> the strong carrier spike in the middle of the RF spectrum with the sidebands either side;
the envelope of the TX waveform follows the message. No carrier recovery is needed.<br>
<b>Tip:</b> AM wastes power on the carrier, so it needs about 30 dB of HackRF gain for clear voice."""),
    dict(name='DSB-SC  (suppressed carrier)', tx='DSB_SC_TX.grc', rx='DSB_SC_RX.grc', vga=30, rxg=30, info="""
<b>Signal:</b> s(t) = A<sub>c</sub>&middot;x(t) cos(2&pi;f<sub>c</sub>t) &nbsp; (no carrier)<br>
<b>Bandwidth:</b> 2W &nbsp; <b>Power in sidebands:</b> 100 %<br>
<b>TX chain:</b> message &rarr; gain &rarr; &times; 48 kHz IF carrier &rarr; resample &rarr; HackRF<br>
<b>RX chain:</b> USRP &rarr; Xlating FIR &rarr; Feed-forward AGC &rarr; <b>Costas loop</b> (rebuilds the carrier phase) &rarr; Re{} &rarr; DC blocker &rarr; 3 kHz LPF<br>
<b>Look for:</b> phase reversals in the TX waveform at every zero crossing of the message. Without the Costas loop the output
beats and "four waves" appear, which is why coherent detection is required.<br>
<b>Tip:</b> use the RX Audio Gain slider; the AGC keeps the level steady."""),
    dict(name='SSB  (single sideband)', tx='SSB_TX.grc', rx='SSB_RX.grc', vga=30, rxg=30, info="""
<b>Signal:</b> s(t) = x(t)cos&omega;<sub>c</sub>t &mp; x&#770;(t)sin&omega;<sub>c</sub>t &nbsp; (Hilbert / phasing method)<br>
<b>Bandwidth:</b> W (about 3 kHz) &nbsp; <b>Power in sidebands:</b> 100 % in one sideband<br>
<b>TX chain:</b> message &rarr; band-pass &rarr; Hilbert (analytic signal) &rarr; &times; 48 kHz IF &rarr; HackRF<br>
<b>RX chain:</b> USRP &rarr; mix by &minus;rx_if &rarr; 3 kHz complex LPF &rarr; AGC &rarr; Re{} &rarr; audio LPF<br>
<b>Look for:</b> energy on only one side of the IF in the TX spectrum.<br>
<b>Tip:</b> SSB has no carrier, so a frequency error between the radios shifts the pitch. Move the
<b>Fine Tuning</b> slider until a 1 kHz test tone comes out at exactly 1 kHz (about 45 kHz on our radios)."""),
    dict(name='NBFM  (narrowband FM, 5 kHz deviation)', tx='NBFM_TX.grc', rx='NBFM_RX.grc', vga=10, rxg=30, info="""
<b>Signal:</b> s(t) = A<sub>c</sub> cos(2&pi;f<sub>c</sub>t + 2&pi;k<sub>f</sub>&int;x d&tau;), &Delta;f = 5 kHz, 75 &micro;s pre-emphasis<br>
<b>Bandwidth (Carson):</b> 2(&Delta;f + W) &asymp; 10-16 kHz &nbsp; <b>Envelope:</b> constant<br>
<b>TX chain:</b> message &rarr; NBFM Transmit (192 kHz) &rarr; &times; 48 kHz offset &rarr; resample 125/3 &rarr; HackRF<br>
<b>RX chain:</b> USRP &rarr; Xlating FIR &plusmn;10 kHz &rarr; NBFM Receive (quadrature discriminator) &rarr; DC blocker &rarr; speaker<br>
<b>Look for:</b> a constant-amplitude TX waveform; the spectrum widens when you talk louder.<br>
<b>Noise:</b> above threshold FM beats AM by 10&middot;log(1.5&middot;D&sup2;) dB; below about 16 dB input SNR it breaks into clicks."""),
    dict(name='WBFM  (wideband FM, 75 kHz deviation)', tx='WBFM_TX.grc', rx='WBFM_RX.grc', vga=10, rxg=30, info="""
<b>Signal:</b> FM with &Delta;f = 75 kHz (like FM broadcast), 75 &micro;s pre-emphasis<br>
<b>Bandwidth (Carson):</b> about 150-180 kHz &nbsp; <b>Envelope:</b> constant<br>
<b>TX chain:</b> message &rarr; WBFM Transmit (480 kHz) &rarr; &times; 120 kHz offset &rarr; resample 50/3 &rarr; HackRF<br>
<b>RX chain:</b> USRP &rarr; Xlating FIR (100 kHz LPF) &rarr; WBFM Receive &rarr; DC blocker &rarr; speaker<br>
<b>Look for:</b> a very wide RF spectrum and the cleanest audio of all five schemes.<br>
<b>Noise:</b> about 26-28 dB better than DSB-SC/SSB above threshold, paid for with roughly 30&times; the bandwidth
and a higher threshold (about 28 dB)."""),
]

STYLE = """
QWidget { font-size: 10pt; }
QGroupBox { font-weight: bold; border: 1px solid #b8c4d6; border-radius: 6px; margin-top: 10px; padding-top: 6px; }
QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 4px; color: #1f3b63; }
QPushButton#start { background: #2e7d32; color: white; font-size: 13pt; font-weight: bold; padding: 10px; border-radius: 6px; }
QPushButton#start:disabled { background: #9e9e9e; }
QPushButton#stop { background: #c62828; color: white; font-size: 13pt; font-weight: bold; padding: 10px; border-radius: 6px; }
QLabel#title { font-size: 16pt; font-weight: bold; color: #1f3b63; }
QTextBrowser { background: #f7f9fc; }
"""


class Runner(QtCore.QObject):
    """Keeps track of running flowgraph windows."""
    changed = QtCore.pyqtSignal()

    def __init__(self):
        super().__init__()
        self.items = []          # dicts: role, tb, name
        self.t = QtCore.QTimer(self); self.t.timeout.connect(self._poll); self.t.start(800)

    def add(self, role, tb, name):
        self.items.append(dict(role=role, tb=tb, name=name)); self.changed.emit()

    def _poll(self):
        before = len(self.items)
        self.items = [i for i in self.items if i['tb'].isVisible()]
        if len(self.items) != before:
            self.changed.emit()

    def stop_all(self):
        for i in list(self.items):
            try:
                i['tb'].close()          # generated closeEvent -> stop() + wait(): releases the radio cleanly
            except Exception:
                traceback.print_exc()
        self.items = []; self.changed.emit()

    def running(self):
        return [i['role'] for i in self.items]


class AddDialog(QtWidgets.QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle('Add your own flowgraphs')
        f = QtWidgets.QFormLayout(self)
        self.name = QtWidgets.QLineEdit()
        self.tx = QtWidgets.QLineEdit(); self.rx = QtWidgets.QLineEdit()
        def row(edit):
            w = QtWidgets.QWidget(); h = QtWidgets.QHBoxLayout(w); h.setContentsMargins(0, 0, 0, 0)
            b = QtWidgets.QPushButton('Browse...'); h.addWidget(edit); h.addWidget(b)
            b.clicked.connect(lambda: self._pick(edit)); return w
        f.addRow('Name', self.name)
        f.addRow('Transmitter .grc', row(self.tx))
        f.addRow('Receiver .grc', row(self.rx))
        f.addRow(QtWidgets.QLabel('Either file may be left empty (TX-only or RX-only flowgraph).'))
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept); bb.rejected.connect(self.reject); f.addRow(bb)

    def _pick(self, edit):
        p, _ = QtWidgets.QFileDialog.getOpenFileName(self, 'Choose flowgraph', FG_DIR, 'GNU Radio flowgraph (*.grc)')
        if p:
            edit.setText(p)
            if not self.name.text():
                self.name.setText(os.path.splitext(os.path.basename(p))[0])


class Lab(QtWidgets.QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('SDR Modulation Lab')
        self.setStyleSheet(STYLE)
        self.cfg = self._load_cfg()
        self.runner = Runner(); self.runner.changed.connect(self._update_status)
        self.custom = self.cfg.get('custom', [])
        self._build()
        self._restore()
        self.resize(1180, 820)

    # ------------------------------------------------------------ UI
    def _build(self):
        top = QtWidgets.QVBoxLayout(self)
        hdr = QtWidgets.QHBoxLayout()
        t = QtWidgets.QLabel('SDR Modulation Lab'); t.setObjectName('title')
        sub = QtWidgets.QLabel('HackRF One / USRP B200-B210 / GNU Radio  -  modulate, transmit, receive and compare')
        sub.setStyleSheet('color:#555')
        hdr.addWidget(t); hdr.addSpacing(12); hdr.addWidget(sub); hdr.addStretch(1)
        top.addLayout(hdr)

        split = QtWidgets.QHBoxLayout(); top.addLayout(split, 1)
        left = QtWidgets.QVBoxLayout(); split.addLayout(left, 0)
        right = QtWidgets.QVBoxLayout(); split.addLayout(right, 1)

        # 1 modulation
        g1 = QtWidgets.QGroupBox('1  Modulation'); l1 = QtWidgets.QVBoxLayout(g1)
        self.scheme = QtWidgets.QComboBox(); self.scheme.currentIndexChanged.connect(self._scheme_changed)
        l1.addWidget(self.scheme)
        h = QtWidgets.QHBoxLayout()
        b_add = QtWidgets.QPushButton('Add flowgraphs...'); b_add.clicked.connect(self._add_custom)
        b_rm = QtWidgets.QPushButton('Remove'); b_rm.clicked.connect(self._remove_custom)
        b_grc = QtWidgets.QPushButton('Open in GNU Radio Companion'); b_grc.clicked.connect(self._open_grc)
        h.addWidget(b_add); h.addWidget(b_rm); h.addWidget(b_grc); l1.addLayout(h)
        self.files_lbl = QtWidgets.QLabel(); self.files_lbl.setStyleSheet('color:#555'); self.files_lbl.setWordWrap(True)
        l1.addWidget(self.files_lbl)
        left.addWidget(g1)

        # 2 role
        g2 = QtWidgets.QGroupBox('2  What does this computer do?'); l2 = QtWidgets.QHBoxLayout(g2)
        self.r_tx = QtWidgets.QRadioButton('Transmitter'); self.r_rx = QtWidgets.QRadioButton('Receiver')
        self.r_both = QtWidgets.QRadioButton('Both (two radios here)')
        for r in (self.r_tx, self.r_rx, self.r_both): l2.addWidget(r)
        self.r_both.setChecked(True)
        left.addWidget(g2)

        # 3 message
        g3 = QtWidgets.QGroupBox('3  Message to send (transmitter)'); l3 = QtWidgets.QGridLayout(g3)
        self.m_mic = QtWidgets.QRadioButton('Live voice (microphone)')
        self.m_tone = QtWidgets.QRadioButton('1 kHz test tone')
        self.m_text = QtWidgets.QRadioButton('Typed text')
        self.m_file = QtWidgets.QRadioButton('Audio file (.wav)')
        self.m_mic.setChecked(True)
        self.text = QtWidgets.QLineEdit('Hello from the SDR lab. This message was modulated, transmitted and received by software defined radio.')
        self.text_kind = QtWidgets.QComboBox(); self.text_kind.addItems(['spoken (text-to-speech)', 'Morse code'])
        self.wav = QtWidgets.QLineEdit(); b_wav = QtWidgets.QPushButton('Browse...'); b_wav.clicked.connect(self._pick_wav)
        l3.addWidget(self.m_mic, 0, 0); l3.addWidget(self.m_tone, 0, 1)
        l3.addWidget(self.m_text, 1, 0); l3.addWidget(self.text_kind, 1, 1)
        l3.addWidget(self.text, 2, 0, 1, 2)
        l3.addWidget(self.m_file, 3, 0); hw = QtWidgets.QHBoxLayout(); hw.addWidget(self.wav); hw.addWidget(b_wav)
        l3.addLayout(hw, 3, 1)
        note = QtWidgets.QLabel('Text and files are converted to audio and repeated in a loop, so the receiver can join at any time.')
        note.setWordWrap(True); note.setStyleSheet('color:#555'); l3.addWidget(note, 4, 0, 1, 2)
        left.addWidget(g3)

        # 4 radio
        g4 = QtWidgets.QGroupBox('4  Radio settings'); l4 = QtWidgets.QFormLayout(g4)
        self.freq = QtWidgets.QDoubleSpinBox(); self.freq.setDecimals(3); self.freq.setRange(1, 6000); self.freq.setSuffix(' MHz')
        self.freq.setValue(915.0)
        self.corr = QtWidgets.QDoubleSpinBox(); self.corr.setDecimals(1); self.corr.setRange(-200, 200); self.corr.setSuffix(' kHz')
        self.corr.setValue(-15.0)
        self.corr.setToolTip('Receiver tuning correction for the frequency error between the two radios.\n'
                             'Our HackRF + B210 pair needed -14 kHz (RX tuned to 914.986 MHz).')
        self.vga = QtWidgets.QSpinBox(); self.vga.setRange(0, 47); self.vga.setSuffix(' dB')
        self.amp = QtWidgets.QCheckBox('HackRF +14 dB amplifier')
        self.rxg = QtWidgets.QSpinBox(); self.rxg.setRange(0, 76); self.rxg.setSuffix(' dB')
        self.txdev = QtWidgets.QComboBox(); self.txdev.setEditable(True); self.txdev.addItem('(first HackRF found)')
        self.rxdev = QtWidgets.QComboBox(); self.rxdev.setEditable(True); self.rxdev.addItem('type=b200')
        b_scan = QtWidgets.QPushButton('Scan for radios'); b_scan.clicked.connect(self._scan)
        l4.addRow('Frequency', self.freq)
        l4.addRow('RX correction', self.corr)
        l4.addRow('TX gain (HackRF VGA)', self.vga); l4.addRow('', self.amp)
        l4.addRow('RX gain (USRP)', self.rxg)
        l4.addRow('TX device', self.txdev); l4.addRow('RX device', self.rxdev)
        l4.addRow('', b_scan)
        left.addWidget(g4)

        # start / stop
        h = QtWidgets.QHBoxLayout()
        self.b_start = QtWidgets.QPushButton('START'); self.b_start.setObjectName('start'); self.b_start.clicked.connect(self._start)
        self.b_stop = QtWidgets.QPushButton('STOP'); self.b_stop.setObjectName('stop'); self.b_stop.clicked.connect(self._stop)
        h.addWidget(self.b_start, 2); h.addWidget(self.b_stop, 1); left.addLayout(h)
        self.status = QtWidgets.QLabel('Idle'); self.status.setStyleSheet('font-weight:bold;color:#1f3b63')
        left.addWidget(self.status)
        left.addStretch(1)

        # right side: theory + log
        gi = QtWidgets.QGroupBox('How this modulation works'); li = QtWidgets.QVBoxLayout(gi)
        self.info = QtWidgets.QTextBrowser(); li.addWidget(self.info); right.addWidget(gi, 2)
        gc = QtWidgets.QGroupBox('Live noise measurement (receiver output, 100 Hz - 3.5 kHz)'); lc = QtWidgets.QVBoxLayout(gc)
        hm = QtWidgets.QHBoxLayout()
        self.snr_big = QtWidgets.QLabel('-- dB'); self.snr_big.setStyleSheet('font-size:26pt;font-weight:bold;color:#2e7d32;min-width:170px')
        self.snr_info = QtWidgets.QLabel('Start a receiver to measure its output SNR continuously.'); self.snr_info.setWordWrap(True)
        hm.addWidget(self.snr_big); hm.addWidget(self.snr_info, 1)
        b_rec = QtWidgets.QPushButton('Record result'); b_rec.setToolTip('Store the average of the last 10 s in the table below')
        b_rec.clicked.connect(self._record); hm.addWidget(b_rec)
        lc.addLayout(hm)
        if pg is not None:
            self.plot = pg.PlotWidget(background='w'); self.plot.setMinimumHeight(120)
            self.plot.showGrid(x=True, y=True, alpha=0.3); self.plot.setLabel('left', 'SNR', units='dB'); self.plot.setLabel('bottom', 'time', units='s')
            self.curve = self.plot.plot(pen=pg.mkPen('#2e7d32', width=2)); lc.addWidget(self.plot, 2)
        else:
            self.plot = None
        self.table = QtWidgets.QTableWidget(len(TABLE_ROWS), 5)
        self.table.setHorizontalHeaderLabels(['DSB-TC', 'DSB-SC', 'SSB', 'NBFM', 'WBFM'])
        self.table.setVerticalHeaderLabels([r[0] for r in TABLE_ROWS])
        for i, r in enumerate(TABLE_ROWS):
            for j, v in enumerate(r[1]):
                self.table.setItem(i, j, QtWidgets.QTableWidgetItem(v))
        self.table.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.Stretch)
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        lc.addWidget(self.table, 3)
        right.addWidget(gc, 4)
        self.hist_t, self.hist_v = [], []
        self.zsock = None; self.meter = None; self.t0 = time.time(); self.last_meas = 0
        self.mt = QtCore.QTimer(self); self.mt.timeout.connect(self._meter_tick); self.mt.start(200)
        gl = QtWidgets.QGroupBox('Log'); ll = QtWidgets.QVBoxLayout(gl)
        self.log = QtWidgets.QPlainTextEdit(); self.log.setReadOnly(True); ll.addWidget(self.log); right.addWidget(gl, 1)

        self._fill_schemes()

    def _fill_schemes(self, select=None):
        self.scheme.blockSignals(True); self.scheme.clear()
        for s in SCHEMES: self.scheme.addItem(s['name'])
        for c in self.custom: self.scheme.addItem('[custom] ' + c['name'])
        self.scheme.blockSignals(False)
        self.scheme.setCurrentIndex(select if select is not None else 0)
        self._scheme_changed()

    def _cur(self):
        i = self.scheme.currentIndex()
        if i < len(SCHEMES):
            s = dict(SCHEMES[i]); s['tx_path'] = os.path.join(FG_DIR, s['tx']); s['rx_path'] = os.path.join(FG_DIR, s['rx'])
            return s
        c = self.custom[i - len(SCHEMES)]
        return dict(name=c['name'], tx_path=c.get('tx') or '', rx_path=c.get('rx') or '', vga=20, rxg=30,
                    info='<b>Custom flowgraphs</b><br>TX: %s<br>RX: %s<br>The app changes only the message source, '
                         '<i>rf_center</i>, the HackRF/USRP gains and device arguments; everything else runs as saved.'
                         % (html.escape(c.get('tx') or '-'), html.escape(c.get('rx') or '-')))

    def _scheme_changed(self):
        s = self._cur()
        self.info.setHtml('<h3 style="color:#1f3b63">%s</h3>%s' % (html.escape(s['name']), s['info']))
        self.vga.setValue(s['vga']); self.rxg.setValue(s['rxg'])
        def d(p):
            if not p: return '-'
            if not os.path.exists(p): return '<span style="color:#c62828">missing: %s</span>' % html.escape(p)
            try:
                g = G.load(p); return '%s &nbsp;<span style="color:#888">(%s)</span>' % (html.escape(os.path.basename(p)), html.escape(G.describe_hw(g)))
            except Exception as e:
                return html.escape(str(e))
        self.files_lbl.setText('TX: %s<br>RX: %s' % (d(s['tx_path']), d(s['rx_path'])))

    # ------------------------------------------------------------ helpers
    def say(self, msg):
        line = time.strftime('%H:%M:%S  ') + msg
        self.log.appendPlainText(line); print(line)
        self.log.verticalScrollBar().setValue(self.log.verticalScrollBar().maximum())
        QtWidgets.QApplication.processEvents()

    def _pick_wav(self):
        p, _ = QtWidgets.QFileDialog.getOpenFileName(self, 'Audio message', os.path.expanduser('~'), 'WAV audio (*.wav)')
        if p: self.wav.setText(p); self.m_file.setChecked(True)

    def _add_custom(self):
        d = AddDialog(self)
        if d.exec_() and (d.tx.text() or d.rx.text()):
            self.custom.append(dict(name=d.name.text() or 'custom', tx=d.tx.text(), rx=d.rx.text()))
            self._save_cfg(); self._fill_schemes(len(SCHEMES) + len(self.custom) - 1)

    def _remove_custom(self):
        i = self.scheme.currentIndex()
        if i < len(SCHEMES):
            QtWidgets.QMessageBox.information(self, 'Remove', 'Built-in modulations cannot be removed.'); return
        del self.custom[i - len(SCHEMES)]; self._save_cfg(); self._fill_schemes()

    def _open_grc(self):
        s = self._cur()
        exe = shutil.which('gnuradio-companion') or shutil.which('gnuradio-companion.exe')
        files = [p for p in (s['tx_path'], s['rx_path']) if p and os.path.exists(p)]
        if not exe:
            self.say('gnuradio-companion not found on PATH'); return
        subprocess.Popen('"%s" %s' % (exe, ' '.join('"%s"' % f for f in files)), shell=True, creationflags=CREATE_NO_WINDOW)
        self.say('Opened in GNU Radio Companion: ' + ', '.join(os.path.basename(f) for f in files))

    def _scan(self):
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        found = []
        try:
            try:
                import SoapySDR
                for r in SoapySDR.Device.enumerate():
                    d = dict(r)
                    if d.get('driver') in ('hackrf',):
                        args = 'serial=%s' % d['serial'] if d.get('serial') else 'driver=hackrf'
                        if self.txdev.findText(args) < 0: self.txdev.addItem(args)
                        found.append('HackRF  %s  %s' % (d.get('label', ''), args))
            except Exception as e:
                self.say('Soapy scan failed: %s' % e)
            try:
                exe = shutil.which('uhd_find_devices') or shutil.which('uhd_find_devices.exe')
                if not exe: raise RuntimeError('uhd_find_devices not found on PATH')
                r = subprocess.run([exe], capture_output=True, text=True, timeout=30, creationflags=CREATE_NO_WINDOW)
                cur = {}
                for line in (r.stdout or '').splitlines() + ['--']:
                    line = line.strip()
                    if ':' in line and not line.startswith('-'):
                        k, v = [x.strip() for x in line.split(':', 1)]; cur[k] = v
                    elif line.startswith('--') and cur.get('serial'):
                        args = 'serial=%s' % cur['serial']
                        if self.rxdev.findText(args) < 0: self.rxdev.addItem(args)
                        found.append('USRP  %s %s  %s' % (cur.get('type', ''), cur.get('product', ''), args)); cur = {}
            except Exception as e:
                self.say('UHD scan failed: %s' % e)
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        if found:
            self.say('Radios found:\n   ' + '\n   '.join(found))
        else:
            self.say('No radios found - check the USB cables (and that no other program is using them).')
        busy = self.runner.running()
        if busy: self.say('(radios already in use by this app are not listed: %s)' % ', '.join(busy))

    # ------------------------------------------------------------ run
    def _message(self, outdir):
        if self.m_tone.isChecked(): return 'tone', None, '1 kHz test tone'
        if self.m_mic.isChecked(): return 'mic', None, 'live microphone'
        wav = os.path.join(outdir, 'message.wav')
        if self.m_text.isChecked():
            txt = self.text.text().strip() or 'test'
            if self.text_kind.currentIndex() == 0:
                try:
                    p, d = audio_msg.speech(txt, wav); return 'file', p, 'spoken text (%.1f s loop): "%s"' % (d, txt)
                except Exception as e:
                    self.say('Text-to-speech unavailable (%s) - sending Morse code instead' % e)
            p, d = audio_msg.morse(txt, wav); return 'file', p, 'Morse code (%.1f s loop): "%s"' % (d, txt)
        src = self.wav.text().strip()
        if not src or not os.path.exists(src):
            raise RuntimeError('Choose a .wav file for the audio-file message')
        p, d = audio_msg.from_file(src, wav); return 'file', p, 'audio file %s (%.1f s loop)' % (os.path.basename(src), d)

    def _prepare(self, role, path, outdir, msg):
        g = G.load(path)
        f_hz = self.freq.value() * 1e6
        if role == 'TX':
            if msg and G.has_message_choice(g):
                self.say('  TX message: ' + G.set_message(g, msg[0], msg[1]))
                if msg[0] == 'file':
                    k = G.voice_path_gain(g); peak = min(0.95, 0.8 / k)
                    audio_msg.rescale(msg[1], peak)
                    self.say('  audio level set to peak %.3f (chain gain x%g) -> same drive as the 0.8 test tone' % (peak, k))
            elif msg:
                self.say('  TX message: this flowgraph has one source - running it as saved')
            G.set_freq(g, f_hz)
            dev = self.txdev.currentText().strip()
            dev = '' if dev.startswith('(') else dev
            hw = G.set_tx(g, self.vga.value(), self.amp.isChecked(), dev)
            self.say('  TX %.3f MHz, %s, VGA %d dB%s' % (f_hz / 1e6, G.describe_hw(g), self.vga.value(),
                                                         ' + amp' if self.amp.isChecked() else '') if hw else '  TX: no radio sink enabled (simulation flowgraph)')
        else:
            f_rx = f_hz + self.corr.value() * 1e3
            G.set_freq(g, f_rx)
            dev = self.rxdev.currentText().strip()
            hw = G.set_rx(g, self.rxg.value(), dev or None)
            self.tap = None
            if zmq is not None:
                port = _free_port()
                fs = G.add_audio_tap(g, port)
                if fs:
                    self.tap = (port, fs); self.say('  live SNR meter attached to the receiver audio (%g Hz)' % fs)
            self.say('  RX %.3f MHz, %s, gain %d dB' % (f_rx / 1e6, G.describe_hw(g), self.rxg.value()) if hw else
                     '  RX: no radio source enabled (simulation flowgraph)')
        work_grc = os.path.join(outdir, role + '_' + os.path.basename(path))
        G.save(g, work_grc)
        self.say('  compiling %s with grcc ...' % os.path.basename(path))
        py, cls, _ = G.compile_grc(work_grc, outdir)
        return py, cls

    def _launch(self, role, py, cls, label):
        spec = importlib.util.spec_from_file_location('fg_%s_%d' % (cls, int(time.time() * 1000)), py)
        mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
        tb = getattr(mod, cls)()
        tb.setWindowTitle('%s  -  %s' % (label, os.path.basename(py)))
        tb.start()
        if hasattr(tb, 'flowgraph_started'): tb.flowgraph_started.set()
        tb.show()
        self.runner.add(role, tb, label)

    def _start(self):
        s = self._cur()
        roles = ['TX'] if self.r_tx.isChecked() else ['RX'] if self.r_rx.isChecked() else ['TX', 'RX']
        if any(r in self.runner.running() for r in roles):
            self.say('Already running - press STOP first.'); return
        self.b_start.setEnabled(False)
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        try:
            outdir = os.path.join(WORK, 'build', time.strftime('%Y%m%d_%H%M%S'))
            os.makedirs(outdir, exist_ok=True)
            self.say('=== %s  |  %s' % (s['name'], ' + '.join(roles)))
            jobs = []
            for role in roles:
                path = s['tx_path'] if role == 'TX' else s['rx_path']
                if not path:
                    self.say('  no %s flowgraph for this entry - skipped' % role); continue
                if not os.path.exists(path):
                    raise RuntimeError('File not found: ' + path)
                msg = None
                if role == 'TX':
                    m = self._message(outdir); msg = (m[0], m[1]); self.say('  message: ' + m[2])
                jobs.append((role,) + self._prepare(role, path, outdir, msg))
            for role, py, cls in jobs:
                self.say('  starting %s ...' % role)
                self._launch(role, py, cls, '%s %s' % (s['name'].split()[0], 'Transmitter' if role == 'TX' else 'Receiver'))
                if role == 'RX' and getattr(self, 'tap', None):
                    self._meter_open(*self.tap)
                if role == 'TX' and len(jobs) > 1:
                    t0 = time.time()
                    while time.time() - t0 < 2.0: QtWidgets.QApplication.processEvents(); time.sleep(0.05)
            self.say('Running. Close a flowgraph window or press STOP to end it (this releases the radio cleanly).')
            self._save_cfg()
        except Exception as e:
            self.say('ERROR: %s' % e); print(traceback.format_exc())
            QtWidgets.QMessageBox.warning(self, 'Could not start', '%s\n\nSee the log for details.' % e)
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
            self.b_start.setEnabled(True); self._update_status()

    def _stop(self):
        if self.runner.items:
            self.say('Stopping %s ...' % ', '.join(self.runner.running()))
            QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
            self._meter_close()
            try: self.runner.stop_all()
            finally: QtWidgets.QApplication.restoreOverrideCursor()
            self.say('Stopped - radios released.')

    def _update_status(self):
        r = self.runner.running()
        self.status.setText('Running: ' + ', '.join('Transmitter' if x == 'TX' else 'Receiver' for x in r) if r else 'Idle')

    # ------------------------------------------------------------ live SNR meter
    def _meter_open(self, port, fs):
        self._meter_close()
        ctx = zmq.Context.instance()
        self.zsock = ctx.socket(zmq.SUB); self.zsock.setsockopt(zmq.SUBSCRIBE, b'')
        self.zsock.setsockopt(zmq.RCVHWM, 100000); self.zsock.connect('tcp://127.0.0.1:%d' % port)
        self.meter = snr_meter.SnrMeter(fs); self.meter_scheme = self.scheme.currentIndex()
        self.hist_t, self.hist_v = [], []; self.t0 = time.time()
        self.rx_count = 0; self.rx_msgs = 0; self.rx_maxlen = 0; self.rate_t = time.time(); self.rate_txt = ''

    def _meter_close(self):
        if self.zsock is not None:
            try: self.zsock.close(0)
            except Exception: pass
        self.zsock = None; self.meter = None

    def _rx_gain_now(self):
        for i in self.runner.items:
            if i['role'] == 'RX' and hasattr(i['tb'], 'get_rf_gain'):
                try: return float(i['tb'].get_rf_gain())
                except Exception: pass
        return float(self.rxg.value())

    def _meter_tick(self):
        if self.zsock is None or self.meter is None:
            return
        if 'RX' not in self.runner.running():
            self._meter_close(); self.snr_info.setText('Receiver stopped.'); return
        try:
            while True:
                m = self.zsock.recv(zmq.NOBLOCK)
                a = np.frombuffer(m, dtype=np.float32)
                self.rx_count += len(a); self.rx_msgs += 1; self.rx_maxlen = max(self.rx_maxlen, len(a))
                self.meter.push(a)
        except zmq.Again:
            pass
        now = time.time()
        if now - self.last_meas < 0.5:
            return
        self.last_meas = now
        if now - self.rate_t >= 2.0:
            pct = 100.0 * self.rx_count / ((now - self.rate_t) * self.meter.fs)
            self.rate_txt = 'audio stream %.0f %% (%d msgs, max %d samples)' % (pct, self.rx_msgs, self.rx_maxlen)
            print(time.strftime('%H:%M:%S'), self.rate_txt)
            self.rx_count = 0; self.rx_msgs = 0; self.rx_maxlen = 0; self.rate_t = now
        r = self.meter.measure()
        if not r or r['snr'] is None:
            self.snr_info.setText('Waiting for audio ...'); return
        g = self._rx_gain_now()
        self.snr_big.setText('%.1f dB' % r['snr'])
        col = '#2e7d32' if r['snr'] > 25 else '#f9a825' if r['snr'] > 12 else '#c62828'
        self.snr_big.setStyleSheet('font-size:26pt;font-weight:bold;color:%s;min-width:170px' % col)
        if r['mode'] == 'tone':
            txt = 'Tone SNR (SINAD) &nbsp; tone at <b>%.0f Hz</b>' % r['freq']
            if abs(r['freq'] - 1000) > 30: txt += ' &nbsp;<span style="color:#c62828">(not 1 kHz - retune; for SSB use Fine Tuning)</span>'
        else:
            txt = 'Speech-to-noise estimate (loud vs quiet frames)'
        self.snr_info.setText('%s<br>audio level %.1f dBFS &nbsp; | &nbsp; RX gain %.0f dB &nbsp; | &nbsp; TX VGA %d dB &nbsp; | &nbsp; %s' %
                              (txt, r['level_dbfs'], g, self.vga.value(), self.rate_txt))
        t = now - self.t0
        self.hist_t.append(t); self.hist_v.append(r['snr'])
        self.hist_t, self.hist_v = self.hist_t[-240:], self.hist_v[-240:]
        if self.plot is not None: self.curve.setData(self.hist_t, self.hist_v)
        c = self._scheme_col()
        if c is not None:
            self.table.setItem(LIVE_ROW, c, self._cell('%.1f dB' % r['snr'], '%s, RX gain %.0f dB, TX VGA %d dB' % (r['mode'], g, self.vga.value())))
        try:
            new = not os.path.exists(MEAS_CSV)
            with open(MEAS_CSV, 'a', newline='') as f:
                w = csv.writer(f)
                if new: w.writerow(['time', 'modulation', 'mode', 'snr_db', 'tone_hz', 'audio_dbfs', 'rx_gain_db', 'tx_vga_db'])
                w.writerow([time.strftime('%Y-%m-%d %H:%M:%S'), self._cur()['name'].split()[0], r['mode'], '%.2f' % r['snr'],
                            '%.1f' % r['freq'] if r['freq'] else '', '%.1f' % r['level_dbfs'], '%.0f' % g, self.vga.value()])
        except Exception:
            pass

    def _cell(self, text, tip):
        it = QtWidgets.QTableWidgetItem(text); it.setToolTip(tip); return it

    def _scheme_col(self):
        i = getattr(self, 'meter_scheme', self.scheme.currentIndex())
        return i if 0 <= i < 5 else None

    def _record(self):
        if not self.hist_v:
            self.say('Nothing to record yet - start a receiver first.'); return
        tt = np.array(self.hist_t); vv = np.array(self.hist_v)
        v = vv[tt >= tt[-1] - 10]
        g = self._rx_gain_now(); c = self._scheme_col()
        txt = '%.1f \u00b1 %.1f dB' % (v.mean(), v.std())
        detail = 'RX gain %.0f dB, TX VGA %d dB, %s' % (g, self.vga.value(), time.strftime('%H:%M:%S'))
        if c is not None: self.table.setItem(REC_ROW, c, self._cell(txt, detail))
        txt += ' (' + detail + ')'
        self.say('Recorded %s: %s' % (self._cur()['name'].split()[0], txt))

    # ------------------------------------------------------------ config
    def _load_cfg(self):
        try:
            with open(CFG_FILE, encoding='utf-8') as f: return json.load(f)
        except Exception:
            return {}

    def _save_cfg(self):
        c = dict(custom=self.custom, scheme=self.scheme.currentIndex(), freq=self.freq.value(), corr=self.corr.value(),
                 role='tx' if self.r_tx.isChecked() else 'rx' if self.r_rx.isChecked() else 'both',
                 text=self.text.text(), rxdev=self.rxdev.currentText(), txdev=self.txdev.currentText(), wav=self.wav.text())
        try:
            with open(CFG_FILE, 'w', encoding='utf-8') as f: json.dump(c, f, indent=1)
        except Exception:
            pass

    def _restore(self):
        c = self.cfg
        if not c: return
        try:
            if 0 <= c.get('scheme', 0) < self.scheme.count(): self.scheme.setCurrentIndex(c['scheme'])
            self.freq.setValue(c.get('freq', 915.0)); self.corr.setValue(c.get('corr', -14.0))
            {'tx': self.r_tx, 'rx': self.r_rx}.get(c.get('role'), self.r_both).setChecked(True)
            if c.get('text'): self.text.setText(c['text'])
            if c.get('wav'): self.wav.setText(c['wav'])
            for box, key in ((self.rxdev, 'rxdev'), (self.txdev, 'txdev')):
                v = c.get(key)
                if v:
                    if box.findText(v) < 0: box.addItem(v)
                    box.setCurrentText(v)
        except Exception:
            pass

    def closeEvent(self, e):
        self._stop(); self._save_cfg(); e.accept()


MEAS_CSV = os.path.join(WORK, 'measurements.csv')
TABLE_ROWS = [
    ('Bandwidth (voice)', ['6 kHz', '6 kHz', '3 kHz', '~16 kHz', '~180 kHz']),
    ('Power in message', ['24 %', '100 %', '100 %', '100 %', '100 %']),
    ('Theory: SNR vs DSB-SC', ['-6.2 dB', '0 dB', '0 dB', '+4.3 dB', '+27.8 dB']),
    ('Simulated at input 30 dB', ['24.8 dB', '30.7 dB', '30.8 dB', '35.2 dB', '56.2 dB']),
    ('Threshold (sim.)', ['gradual', 'none', 'none', '~16 dB', '~28 dB']),
    ('LIVE now', ['', '', '', '', '']),
    ('Recorded (10 s avg)', ['', '', '', '', '']),
]
LIVE_ROW, REC_ROW = 5, 6


def _free_port():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p


COMPARE_HTML = """
<table border="1" cellspacing="0" cellpadding="3" style="border-collapse:collapse;font-size:9pt">
<tr style="background:#d9e2f3"><th></th><th>DSB-TC</th><th>DSB-SC</th><th>SSB</th><th>NBFM</th><th>WBFM</th></tr>
<tr><td><b>Bandwidth (voice)</b></td><td>6 kHz</td><td>6 kHz</td><td>3 kHz</td><td>&asymp;16 kHz</td><td>&asymp;180 kHz</td></tr>
<tr><td><b>Power in message</b></td><td>24 %</td><td>100 %</td><td>100 %</td><td>100 %</td><td>100 %</td></tr>
<tr><td><b>Output SNR vs DSB-SC</b></td><td>&minus;6.2 dB</td><td>0 dB</td><td>0 dB</td><td>+4.3 dB</td><td>+27.8 dB</td></tr>
<tr><td><b>Simulated SNR<sub>o</sub> at &gamma; = 30 dB</b></td><td>24.8</td><td>30.7</td><td>30.8</td><td>35.2</td><td>56.2</td></tr>
<tr><td><b>Threshold</b></td><td>gradual</td><td>none</td><td>none</td><td>&asymp;16 dB</td><td>&asymp;28 dB</td></tr>
<tr><td><b>Receiver needs</b></td><td>envelope only</td><td>Costas loop</td><td>exact tuning</td><td>discriminator</td><td>discriminator</td></tr>
<tr><td><b>Voice on our HackRF</b></td><td>VGA 30 dB</td><td>VGA 30 dB</td><td>VGA 30 dB</td><td>VGA 0 dB</td><td>VGA 0 dB</td></tr>
</table>
<p style="font-size:9pt">FM is more resistant to noise <i>above its threshold</i>. It pays for this with bandwidth, and below
threshold it fails before SSB does. Try it: start a receiver, then lower the RX gain slider in its window and compare
the five schemes.</p>"""


def main():
    QtCore.QCoreApplication.setAttribute(QtCore.Qt.AA_EnableHighDpiScaling, True)
    app = Qt.QApplication(sys.argv)
    app.setApplicationName('SDR Modulation Lab')
    ico = os.path.join(APP_DIR, 'sdr_lab.ico')
    if os.path.exists(ico): app.setWindowIcon(QtGui.QIcon(ico))
    w = Lab(); w.show()
    w.say('Flowgraph folder: ' + FG_DIR)
    w.say('Work folder (edited copies + compiled flowgraphs): ' + WORK)
    timer = Qt.QTimer(); timer.start(500); timer.timeout.connect(lambda: None)
    sys.exit(app.exec_())


if __name__ == '__main__':
    try:
        main()
    except Exception:
        traceback.print_exc()
        raise
