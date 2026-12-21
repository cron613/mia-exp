"""Author the following-footsteps encounter and reusable binaural Foley.

Development: numpy, scipy, ffmpeg. Runtime plays the shipped stereo OGG files.
Field recordings: game/audio/mia_spaces/sources.json (CC0).
HRIR: Gardner & Martin, MIT Media Lab, 1994 (audio/hrir/LICENSE.txt).
Distance is modeled separately; KEMAR was measured at a fixed 1.4 m.
"""
from pathlib import Path
import argparse
import hashlib
import json
import subprocess
import tempfile
import wave
import numpy as np
from scipy.signal import butter, fftconvolve, resample_poly, sosfilt

ROOT = Path(__file__).resolve().parents[1]
RATE = 32000
DEST = ROOT / 'game/audio/mia_suspense'
RNG = np.random.default_rng(17071130)


def read(path):
    raw = subprocess.check_output(['ffmpeg', '-v', 'error', '-i', str(path),
                                   '-f', 'f32le', '-ar', str(RATE), '-ac', '2', '-'])
    return np.frombuffer(raw, '<f4').reshape(-1, 2).astype(float)


def lowpass(x, hz):
    return sosfilt(butter(2, hz, fs=RATE, output='sos'), x, axis=0)


def fade(x, attack=.008, release=.035):
    y = x.copy()
    for seconds, end in ((attack, False), (release, True)):
        n = min(round(seconds * RATE), len(y) // 2)
        if n:
            ramp = np.linspace(0, 1, n)
            if y.ndim == 2:
                ramp = ramp[:, None]
            if end:
                y[-n:] *= ramp[::-1]
            else:
                y[:n] *= ramp
    return y


def peak_level(x, peak):
    return x * (peak / max(np.max(np.abs(x)), 1e-9))


def hrir(elevation, azimuth):
    path = ROOT / ('game/audio/hrir/H%de%03da.wav' % (elevation, abs(azimuth)))
    with wave.open(str(path)) as f:
        x = np.frombuffer(f.readframes(f.getnframes()), '<i2').reshape(-1, 2) / 32768.
        y = resample_poly(x, RATE, f.getframerate(), axis=0)
    # A common scalar preserves interaural level/time differences and spectral notches.
    y /= max(np.sqrt(np.sum(y * y) / 2), 1e-9)
    return y[:, ::-1] if azimuth < 0 else y


def spatial(x, distance=2, elevation=-20, azimuth=165, room=True):
    x = x.mean(axis=1) if x.ndim == 2 else x
    # A bounded distance law suits narrative levels; this is not a propagation solver.
    direct = lowpass(x, max(1800, 14500 / (1 + distance * .16)))
    h = hrir(elevation, azimuth)
    ears = np.stack([fftconvolve(direct, h[:, i]) for i in range(2)], axis=1)
    attenuation = 1 / (1 + .12 * distance ** 1.2)
    if not room:
        return fade(ears * attenuation)
    n = round(1.15 * RATE)
    out = np.pad(ears, ((0, n - 1), (0, 0))) * attenuation
    # Reflections grow relative to the direct source as the source recedes.
    wet = attenuation * (.10 + .025 * min(distance, 14))
    for side in range(2):
        rng = np.random.default_rng(910 + side)
        t = np.arange(n) / RATE
        ir = lowpass(rng.normal(size=n) * np.exp(-6.9 * t / 1.15), 3700)
        ir[:round(.042 * RATE)] = 0
        ir /= max(np.sqrt(np.sum(ir * ir)), 1e-9)
        ir *= .15
        for at, level in ((.038, .52), (.073, .30), (.119, .18)):
            ir[round((at + side * .0013) * RATE)] += level
        reflection = fftconvolve(lowpass(x, 4400), ir)
        out[:len(reflection), side] += reflection * wet
    return fade(out, .004, .06)


def write(name, x):
    DEST.mkdir(parents=True, exist_ok=True)
    if not np.isfinite(x).all():
        raise ValueError('Non-finite asset: ' + name)
    if np.max(np.abs(x)) > .68:
        raise ValueError('Asset headroom exceeded: ' + name)
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / 'source.wav'
        with wave.open(str(p), 'wb') as f:
            f.setnchannels(2); f.setsampwidth(2); f.setframerate(RATE)
            f.writeframes(np.round(np.clip(x, -1, 1) * 32767).astype('<i2').tobytes())
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', str(p), '-c:a', 'libvorbis',
                        '-q:a', '7', str(DEST / (name + '.ogg'))], check=True)
    return dict(duration=round(len(x) / RATE, 5), peak=round(float(np.max(abs(x))), 5),
                rms=round(float(np.sqrt(np.mean(x*x))), 6),
                sha256=hashlib.sha256((DEST/(name+'.ogg')).read_bytes()).hexdigest())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--sources', type=Path, default=ROOT.parent / 'field_sources')
    args = parser.parse_args()
    cues_path = ROOT / 'game/audio/cues.json'
    doc = json.loads(cues_path.read_text())
    if doc.get('revision') == 3 and not (ROOT/'game/audio/cues_v3_defaults.json').exists():
        (ROOT/'game/audio/cues_v3_defaults.json').write_text(json.dumps(doc, ensure_ascii=False, indent=2)+'\n')
    recordings = {r['key']:r for r in json.loads((ROOT/'game/audio/mia_spaces/sources.json').read_text())}
    for key in ('tile_steps', 'metal_door'):
        p = args.sources/(key+'.mp3')
        if hashlib.sha256(p.read_bytes()).hexdigest() != recordings[key]['sha256']:
            raise ValueError('Source checksum differs: '+key)
    steps = read(args.sources/'tile_steps.mp3').mean(axis=1)
    # Separate shoe attacks: previous assets contained long overlapping walks.
    own = [peak_level(np.tanh(fade(steps[round((at-.10)*RATE):round((at+.36)*RATE)], .007, .06)*9), .36)
           for at in (2.56, 3.33)]
    other = [peak_level(np.tanh(fade(resample_poly(steps[round((at-.10)*RATE):round((at+.32)*RATE)], 6, 5), .007, .08)*9), .40)
             for at in (12.91, 16.73)]
    assets = {}
    def asset(name, x, title):
        if name.startswith(('own_', 'other_', 'door_step_')):
            # Preserve shoe body while rounding the very short tile transients.
            x = .46*np.tanh(x/.40)
        assets[name] = write(name, x)
        doc['cues']['suspense.'+name] = dict(title=title, files=['audio/mia_suspense/'+name+'.ogg'],
            bus='sfx', gain=.65, pan=0, effect='dry', cooldown=0,
            priority=85, max_instances=3, tags=['suspense', 'binaural', name])
    for i, x in enumerate(own):
        asset('own_'+str(i), spatial(x, 1.2, -20, 15 if i else -15), '내 발걸음 '+str(i+1))
    for position, distance in (('far', 12), ('mid', 6), ('near', 2.5), ('close', 1.0)):
        for i, x in enumerate(other):
            asset('other_'+position+'_'+str(i), spatial(x, distance, -20, 165 if i else -165),
                  '뒤따르는 발걸음 · '+position+' '+str(i+1))
    for i, x in enumerate(other):
        y = spatial(lowpass(x, 950), 3, -20, 165 if i else -165)
        asset('door_step_'+str(i), y*.58, '닫힌 문 너머 발걸음 '+str(i+1))
    # A single short latch, not the complete multi-second door recording.
    door = read(args.sources/'metal_door.mp3').mean(axis=1)
    power = np.convolve(door*door, np.ones(640)/640, mode='same')
    at = np.argmax(power)
    latch = peak_level(fade(door[max(0, at-round(.1*RATE)):at+round(.32*RATE)]), .40)
    asset('latch', spatial(latch, 7, 0, 150), '먼 뒤쪽 금속 걸쇠')
    # Nonverbal breath/cloth: synthetic texture, no actor or speech recording.
    t = np.arange(round(2.1*RATE))/RATE
    noise = RNG.normal(size=len(t))
    breath = lowpass(noise, 3300)-lowpass(noise, 520)
    breath *= np.sin(np.pi*t/2.1)**2 * (.7+.3*np.sin(2*np.pi*3.2*t))
    breath = peak_level(fade(breath, .3, .5), .105)
    asset('close_air', spatial(breath, .8, 0, 150, room=False), '가까운 뒤쪽 공기와 옷깃')
    # Quiet room source owned by the event, so snapshots can clear other layers.
    air = read(ROOT/'game/audio/mia_spaces/hall_air.ogg')
    air = lowpass(air, 3600)
    air *= .0048 / np.sqrt(np.mean(air*air))
    asset('air', fade(air, .15, .15), '비어 있는 복도 바탕')
    t = np.arange(8*RATE)/RATE
    strain = (np.sin(2*np.pi*(113*t+.22*t*t)) + .38*np.sin(2*np.pi*157*t))
    strain *= np.sin(np.pi*t/8)**2 * .008
    asset('strain', spatial(strain, 6, 0, 180), '문틀의 낮은 공진')
    bell = read(ROOT/'game/audio/mia_original/bell_normal.ogg').mean(axis=1)
    bell = peak_level(bell, .32)
    asset('bell', spatial(bell, 5, 0, 0), '앞쪽 문 너머의 학교 종')
    shutter = read(ROOT/'game/audio/mia_spaces/shutter_move.ogg')[:round(3.8*RATE)]
    asset('shutter', spatial(peak_level(shutter, .32), 2.5, 0, 0), '앞쪽 방화문 닫힘')
    t = np.arange(round(1.15*RATE))/RATE
    pulse = sum(np.exp(-((t-at)/.10)**6) for at in (.20, .58, .96))
    buzz = (np.sin(2*np.pi*142*t)+.22*np.sin(2*np.pi*284*t))*pulse
    asset('phone', spatial(peak_level(fade(buzz), .11), .6, -20, -15, room=False), '손 안의 전화 진동')
    doc['revision'] = 4
    # The encounter owns footsteps. A random SFX emitter would spoil its pauses.
    doc['scenes']['corridor']['emitters'] = []
    cues_path.write_text(json.dumps(doc, ensure_ascii=False, indent=2)+'\n')
    bank_path = ROOT/'game/audio/events.json'
    bank = json.loads(bank_path.read_text())
    clips = []
    def clip(id, name, at, gain=.6, duration=None, **kw):
        length = min(assets[name]['duration'], 52-at) if duration is None else duration
        c = dict(id=id, cue='suspense.'+name, at=round(at, 4), duration=round(length, 4),
                 gain=round(min(1.0, gain * 1.3), 3), pan=0, attack=.005, release=.06)
        c.update(kw); clips.append(c)
    def bed(id, at, duration, points):
        clip(id, 'air', at, .65, duration=duration, loop=True, attack=.45, release=.35,
             automation={'gain':{'parameter':'Timeline', 'points':points}})
    bed('room_before', 0, 15.8, [[0,.85],[8.5,.65],[10.4,.1],[15.8,.1]])
    # An own-shoe cadence establishes a pattern. The other gait has its own timing.
    for i in range(12):
        clip('own_%02d'%i, 'own_'+str(i%2), 1.0+i*.68, .47)
    for i, at in enumerate((4.65, 5.53, 6.41, 7.29, 8.17, 9.05, 10.0)):
        clip('follower_%02d'%i, 'other_mid_'+str(i%2), at, .54 if i<5 else .72)
    # Only low room tone remains from the last footstep decay to the latch.
    clip('distant_latch', 'latch', 14.4, .70)
    bed('room_return', 15.7, 36.3, [[0,.3],[15.7,.3],[25,.32],[28.6,.08],[29.1,.07],[34,.12],[44,.1],[52,.1]])
    approaches = [(16.1,'far'), (17.8,'far'), (19.3,'far'),
                  (20.8,'mid'), (22.1,'mid'), (23.3,'mid'),
                  (24.45,'near'), (25.5,'near'), (26.5,'near'),
                  (27.4,'close'), (28.35,'close')]
    for i, (at, pos) in enumerate(approaches):
        clip('approach_%02d'%i, 'other_'+pos+'_'+str(i%2), at, .63 if i<6 else .67)
    clip('door_strain', 'strain', 21, .48, duration=8, attack=.3, release=.2)
    clip('close_presence', 'close_air', 31.0, .68, attack=.12, release=.35)
    clip('known_bell', 'bell', 34.2, .64)
    clip('door_closes', 'shutter', 36.6, .70, duration=3.8, attack=.06, release=.25)
    clip('other_side_0', 'door_step_0', 41.0, .77)
    clip('other_side_1', 'door_step_1', 42.5, .77)
    clip('phone_first', 'phone', 46.0, .72, attack=.008)
    clip('phone_unanswered', 'phone', 48.3, .72, attack=.008)
    clips.sort(key=lambda c:c['at'])
    encounter = dict(title='멈춘 뒤의 두 걸음 · 추적 장면 52초', duration=52, loop=False,
                     release=.5, max_instances=1, snapshots=['encounter_focus'], clips=clips,
                     markers=[dict(at=1,name='내 걸음'),dict(at=4.65,name='뒤따름'),
                              dict(at=8.48,name='나는 정지'),dict(at=10,name='남은 두 걸음'),
                              dict(at=12.4,name='정적'),dict(at=16.1,name='뒤에서 접근'),
                              dict(at=28.35,name='바로 뒤'),dict(at=31,name='기척'),
                              dict(at=36.6,name='방화문'),dict(at=41,name='문 너머'),
                              dict(at=46,name='받지 않는 전화')])
    bank['events'] = {'perception.encounter':encounter,
                      **{k:v for k,v in bank['events'].items() if k!='perception.encounter'}}
    bank['default_demo'] = 'perception.encounter'
    bank['version'] = '1.2'
    bank['snapshots']['encounter_focus'] = dict(attack=.3, release=.8,
                                                buses={'music':0,'ambience':.04,'foley':0})
    bank_path.write_text(json.dumps(bank, ensure_ascii=False, indent=2)+'\n')
    (DEST/'manifest.json').write_text(json.dumps(dict(rate=RATE, assets=assets,
          hrir='MIT KEMAR compact; Gardner & Martin (1994)', distance='modeled',
          source_steps='Freesound 50725 / RutgerMuller / CC0',
          source_latch='Freesound 679461 / Krokulator / CC0'),ensure_ascii=False,indent=2)+'\n')
    (ROOT/'studio/seed.js').write_text('window.MIA_SEED = '+json.dumps(
        dict(bank=bank,cues=doc['cues']),ensure_ascii=False,separators=(',',':'))+';\n')
    print(json.dumps(dict(assets=len(assets), clips=len(clips), duration=52,
                         peak=max(a['peak'] for a in assets.values())),ensure_ascii=False))


if __name__=='__main__':
    main()
