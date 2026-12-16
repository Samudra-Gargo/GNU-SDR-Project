"""Helpers that read a GNU Radio Companion (.grc) file, change it for a run
(message source, frequency, gains, device) and compile it with grcc.
The original .grc files are never modified - edited copies go to a work folder."""
import os, sys, math, copy, subprocess, shutil, re
import yaml

CREATE_NO_WINDOW = 0x08000000 if os.name == 'nt' else 0

def load(path):
    with open(path, encoding='utf-8') as f:
        return yaml.safe_load(f)

def save(g, path):
    with open(path, 'w', encoding='utf-8') as f:
        yaml.safe_dump(g, f, sort_keys=False, default_flow_style=False, allow_unicode=True, width=1000)

def blocks(g):
    return g.get('blocks', [])

def block(g, name):
    for b in blocks(g):
        if b.get('name') == name:
            return b
    return None

def state(b):
    return (b.get('states') or {}).get('state', 'enabled')

def set_state(b, st):
    b.setdefault('states', {})['state'] = st

def flowgraph_id(g):
    return g['options']['parameters'].get('id', 'top_block')

def title(g):
    return g['options']['parameters'].get('title') or flowgraph_id(g)

# ---------------------------------------------------------------- variables
def eval_vars(g):
    env = {'math': math, 'pi': math.pi, 'True': True, 'False': False}
    pend = {b['name']: str(b['parameters'].get('value', ''))
            for b in blocks(g) if b['id'].startswith('variable') and 'value' in b['parameters']}
    for _ in range(10):
        left = {}
        for k, v in pend.items():
            try:
                env[k] = eval(v, {'__builtins__': {}}, env)
            except Exception:
                left[k] = v
        if not left or len(left) == len(pend):
            break
        pend = left
    return env

def evalf(expr, env):
    try:
        return float(eval(str(expr), {'__builtins__': {}}, env))
    except Exception:
        return None

def set_var(g, name, value):
    """Set a variable / QT GUI Range default. Returns True if found."""
    b = block(g, name)
    if not b or not b['id'].startswith('variable'):
        return False
    p = b['parameters']
    p['value'] = repr(value) if not isinstance(value, str) else value
    if b['id'] == 'variable_qtgui_range':
        try:
            v = float(value)
            if 'start' in p and float(p['start']) > v: p['start'] = repr(v)
            if 'stop' in p and float(p['stop']) < v: p['stop'] = repr(v)
        except Exception:
            pass
    return True

# ---------------------------------------------------------------- graph search
def _reach(g, roots):
    nxt = {}
    for c in g.get('connections', []):
        nxt.setdefault(c[0], []).append(c[2])
    seen, todo = set(), list(roots)
    while todo:
        n = todo.pop()
        if n in seen:
            continue
        seen.add(n)
        todo.extend(nxt.get(n, []))
    return seen

def tone_sources(g):
    env = eval_vars(g)
    out = []
    for b in blocks(g):
        if b['id'] == 'analog_sig_source_x' and str(b['parameters'].get('type', '')) == 'float':
            f = evalf(b['parameters'].get('freq', ''), env)
            if f is not None and 0 < abs(f) <= 20000:
                out.append(b['name'])
    return out

def voice_sources(g):
    return [b['name'] for b in blocks(g) if b['id'] in ('audio_source', 'blocks_wavfile_source')]

def has_message_choice(g):
    return bool(tone_sources(g)) and bool(voice_sources(g))

def set_message(g, mode, wav_path=None):
    """mode: 'tone' | 'mic' | 'file'.  Enables the chain that belongs to the chosen
    source and disables the chain that only belongs to the other one, exactly like
    toggling the blocks by hand in GRC. Returns a short description."""
    T, V = tone_sources(g), voice_sources(g)
    if not T or not V:
        return 'flowgraph has a single message source - used as saved'
    rt, rv = _reach(g, T), _reach(g, V)
    tone_only, voice_only = rt - rv, rv - rt
    on, off = (tone_only, voice_only) if mode == 'tone' else (voice_only, tone_only)
    for n in on:
        b = block(g, n)
        if b: set_state(b, 'enabled')
    for n in off:
        b = block(g, n)
        if b: set_state(b, 'disabled')
    if mode == 'tone':
        # the tone and the microphone share some gain blocks (e.g. Multiply Const 10 for a
        # quiet mic); set the tone amplitude so the modulator always sees a 0.8 peak
        for n in T:
            b = block(g, n)
            amp = evalf(b['parameters'].get('amp', '1'), eval_vars(g)) or 1.0
            k = voice_path_gain(g, n)
            if abs(amp * k - 0.8) > 0.01:
                b['parameters']['amp'] = repr(round(0.8 / k, 6))
    if mode == 'file' and wav_path:
        for n in V:
            b = block(g, n)
            b['id'] = 'blocks_wavfile_source'
            b['parameters'] = {'affinity': '', 'alias': '', 'comment': '', 'file': repr(wav_path.replace('\\', '/')),
                               'maxoutbuf': '0', 'minoutbuf': '0', 'nchan': '1', 'repeat': 'True'}
    return {'tone': 'test tone enabled, microphone chain disabled',
            'mic': 'microphone enabled, test-tone chain disabled',
            'file': 'message file enabled (looping), test-tone chain disabled'}[mode]

STOP_IDS = ('blocks_multiply_xx', 'analog_nbfm_tx', 'analog_wfm_tx', 'soapy_hackrf_sink', 'uhd_usrp_sink',
            'zeromq_pub_sink', 'blocks_add_const_vxx', 'blocks_add_const_ff')

def voice_path_gain(g, src=None):
    """Product of the constant gains between a message source (default: the voice
    source) and the modulator, so the message can be scaled to a fixed drive level."""
    V = [src] if src else voice_sources(g)
    if not V: return 1.0
    env = eval_vars(g)
    nxt = {}
    for c in g.get('connections', []):
        nxt.setdefault(c[0], []).append(c[2])
    k, n, seen = 1.0, V[0], set()
    while n not in seen:
        seen.add(n)
        cand = [m for m in nxt.get(n, []) if block(g, m) and not block(g, m)['id'].startswith('qtgui')]
        if not cand: break
        n = cand[0]; b = block(g, n)
        if b['id'] in STOP_IDS: break
        if b['id'].startswith('blocks_multiply_const'):
            v = evalf(b['parameters'].get('const', '1'), env)
            if v: k *= abs(v)
    return k

# ---------------------------------------------------------------- hardware
TX_IDS = ('soapy_hackrf_sink', 'soapy_custom_sink', 'osmosdr_sink', 'uhd_usrp_sink')
RX_IDS = ('uhd_usrp_source', 'soapy_hackrf_source', 'soapy_custom_source', 'osmosdr_source', 'soapy_rtlsdr_source')

def hw_blocks(g, ids):
    return [b for b in blocks(g) if b['id'] in ids and state(b) == 'enabled']

def describe_hw(g):
    names = {'soapy_hackrf_sink': 'HackRF One (TX)', 'uhd_usrp_source': 'USRP B200/B210 (RX)',
             'soapy_hackrf_source': 'HackRF One (RX)', 'uhd_usrp_sink': 'USRP (TX)',
             'zeromq_pub_sink': 'ZMQ (simulation)', 'zeromq_sub_source': 'ZMQ (simulation)'}
    return ', '.join(sorted({names.get(b['id'], b['id']) for b in blocks(g)
                             if state(b) == 'enabled' and b['id'] in names})) or 'no radio block'

def set_freq(g, hz):
    if set_var(g, 'rf_center', float(hz)):
        return True
    for b in hw_blocks(g, TX_IDS + RX_IDS):
        for k in ('center_freq', 'center_freq0', 'freq'):
            if k in b['parameters']:
                b['parameters'][k] = repr(float(hz))
                return True
    return False

def set_tx(g, vga_db, amp=False, dev_args=''):
    done = []
    for b in hw_blocks(g, TX_IDS):
        p = b['parameters']
        if b['id'] == 'soapy_hackrf_sink':
            p['vga'] = repr(float(vga_db)); p['amp'] = 'True' if amp else 'False'
            if dev_args is not None: p['dev_args'] = dev_args
        elif b['id'] == 'uhd_usrp_sink':
            p['gain0'] = repr(float(vga_db))
        done.append(b['name'])
    return done

def set_rx(g, gain_db, dev_args=None):
    done = []
    for b in hw_blocks(g, RX_IDS):
        p = b['parameters']
        if b['id'] == 'uhd_usrp_source':
            gexpr = str(p.get('gain0', ''))
            gv = int(gain_db) if float(gain_db).is_integer() else float(gain_db)
            if re.fullmatch(r'[A-Za-z_]\w*', gexpr) and set_var(g, gexpr, gv):
                pass
            else:
                p['gain0'] = repr(float(gain_db))
            if dev_args: p['dev_addr'] = repr(dev_args)
        elif b['id'] == 'soapy_hackrf_source':
            p['vga'] = repr(float(min(gain_db, 62))); p['gain'] = '0'
            if dev_args is not None: p['dev_args'] = dev_args
        done.append(b['name'])
    return done

# ---------------------------------------------------------------- compile
def console_python():
    exe = sys.executable
    d, n = os.path.split(exe)
    if n.lower() == 'pythonw.exe' and os.path.exists(os.path.join(d, 'python.exe')):
        return os.path.join(d, 'python.exe')
    return exe

def compile_grc(grc_path, outdir):
    os.makedirs(outdir, exist_ok=True)
    code = ('import sys\nfrom gnuradio.grc.compiler import main\n'
            'sys.exit(main(["-o", sys.argv[1], sys.argv[2]]))')
    cmd = [console_python(), '-c', code, outdir, grc_path]
    r = subprocess.run(cmd, capture_output=True, text=True, creationflags=CREATE_NO_WINDOW, timeout=180)
    log = (r.stdout or '') + (r.stderr or '')
    g = load(grc_path)
    py = os.path.join(outdir, flowgraph_id(g) + '.py')
    if r.returncode != 0 or not os.path.exists(py):
        grcc = shutil.which('grcc')
        if grcc:
            r = subprocess.run([grcc, '-o', outdir, grc_path], capture_output=True, text=True,
                               creationflags=CREATE_NO_WINDOW, timeout=180)
            log += (r.stdout or '') + (r.stderr or '')
    if not os.path.exists(py):
        raise RuntimeError('grcc could not compile %s\n%s' % (os.path.basename(grc_path), log[-3000:]))
    return py, flowgraph_id(g), log

# ---------------------------------------------------------------- live measurement tap
def add_audio_tap(g, port):
    """Adds a ZMQ PUB sink that copies the receiver's audio (the signal going into
    the Audio Sink) to tcp://127.0.0.1:<port> so the app can measure SNR live.
    Returns the audio sample rate, or None if the flowgraph has no audio sink."""
    sinks = [b for b in blocks(g) if b['id'] == 'audio_sink' and state(b) == 'enabled']
    if not sinks:
        return None
    sk = sinks[0]
    src = [c for c in g.get('connections', []) if c[2] == sk['name'] and str(c[3]) == '0']
    if not src:
        return None
    s = src[0]
    g['blocks'].append({'name': 'sdrlab_audio_tap', 'id': 'zeromq_pub_sink',
        'parameters': {'address': 'tcp://127.0.0.1:%d' % port, 'affinity': '', 'alias': '', 'bind': 'True',
                       'comment': 'added by SDR Modulation Lab for the live SNR meter', 'drop_on_hwm': 'True',
                       'hwm': '-1', 'key': '', 'pass_tags': 'False', 'timeout': '100', 'type': 'float', 'vlen': '1'},
        'states': {'bus_sink': False, 'bus_source': False, 'bus_structure': None,
                   'coordinate': [8, 8], 'rotation': 0, 'state': 'enabled'}})
    g['connections'].append([s[0], s[1], 'sdrlab_audio_tap', '0'])
    fs = evalf(sk['parameters'].get('samp_rate', '48000'), eval_vars(g))
    return fs or 48000.0
