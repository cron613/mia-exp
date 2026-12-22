"""장애 주입 시험용 무대 — 진짜 .rpy 의 파이썬을 가짜 Ren'Py 위에서 돌린다.

- game/*.rpy 의 init python 블록 · define · default 를 Ren'Py 와 같은 순서(우선순위 → 파일 → 줄)로 실행한다.
- renpy 는 기록만 하는 가짜. 파일 읽기(renpy.file·loadable)만 진짜 game/ 폴더를 본다.
- walk(): 대본(.rpy)의 `$` 줄과 `call mia_jolt(...)` 를 순서대로 실행하고, 줄 사이마다
  Ren'Py 가 실제로 하듯 핫 함수(periodic·interact·화면 timer·DynamicDisplayable)를 프레임 단위로 부른다.
- 빠져나온 예외는 게임의 진짜 오류 처리 규칙(ErrorBudget)에 넣는다. 「멈춤」이 나오면 그 자리가 데스 코드.
"""
import math
import random
import re
import sys
import tempfile
import textwrap
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GAME = ROOT / 'game'
PKG = GAME / 'python-packages'
if str(PKG) not in sys.path:
    sys.path.insert(0, str(PKG))

from mia_guard import ErrorBudget  # noqa: E402

LOAD_FILES = ['mia_fallback.rpy', 'mia_font.rpy', 'mia_story.rpy', 'mia_guard.rpy', 'mia_log.rpy', 'mia_cue.rpy', 'mia_events.rpy', 'mia_settings.rpy',
              'mia_system.rpy', 'mia_screen_director.rpy', 'mia_screen_ai.rpy', 'mia_story_fx.rpy', 'mia_jolt.rpy', 'mia_place.rpy', 'mia_flow.rpy',
              'mia_meta.rpy', 'mia_closing.rpy', 'mia_bap.rpy', 'mia_repair.rpy', 'mia_integrity.rpy', 'mia_memo.rpy',
              'mia_title.rpy', 'mia_deps.rpy', 'mia_zz_install.rpy']
STORY_FILES = ['mia_story.rpy', 'mia_bap.rpy', 'mia_closing.rpy']


# ---------------------------------------------------------------- import 고장
class BrokenImports:
    """with BrokenImports({'mia_cue': ImportError, 'zlib': SyntaxError}): 그 모듈(과 하위 모듈)을 불러오면 그 예외.
    ImportError = 파일이 없음 / Ren'Py 에 없는 모듈, SyntaxError = 파일이 깨짐(반쯤 덮어쓴 .py 등).
    이미 불러와 둔 모듈도 잠시 sys.modules 에서 치웠다가 끝나면 되돌린다."""

    def __init__(self, broken):
        self.broken = dict(broken or {})
        self.saved = {}

    def hit(self, name):
        for b, exc in self.broken.items():
            if name == b or name.startswith(b + '.'):
                return exc
        return None

    # importlib 의 찾기 단계에 끼어든다
    def find_spec(self, name, path=None, target=None):
        exc = self.hit(name)
        if exc is None:
            return None
        if exc is SyntaxError:
            raise SyntaxError('일부러 깨뜨린 파일: %s' % name, (name + '.py', 1, 1, 'def (', 1, 6))
        raise exc('일부러 없앤 모듈: %s' % name)

    GAME_MODULES = ('mia_cue', 'mia_letter', 'mia_guard')

    def fresh(self, name):
        """게임 모듈은 매번 새로 불러온다 — 그래야 그 안의 import(hmac·zlib…)가 끊긴 것도 드러난다."""
        return any(name == g or name.startswith(g + '.') for g in self.GAME_MODULES)

    def __enter__(self):
        for name in list(sys.modules):
            if self.hit(name) or self.fresh(name):
                self.saved[name] = sys.modules.pop(name)
        sys.meta_path.insert(0, self)
        return self

    def __exit__(self, *exc):
        if self in sys.meta_path:
            sys.meta_path.remove(self)
        for name in list(sys.modules):
            if self.hit(name) or self.fresh(name):
                del sys.modules[name]
        sys.modules.update(self.saved)
        return False


# Ren'Py 에만 있는 모듈 — 시험에서는 빈 것으로
for _name in ('pygame_sdl2',):
    sys.modules.setdefault(_name, types.ModuleType(_name))


# ---------------------------------------------------------------- 가짜 Ren'Py
class Anything:
    """무엇을 해도 조용한 값. 가짜 Ren'Py 의 빈 곳을 채운다."""
    def __init__(self, name='?'): self._name = name
    def __getattr__(self, k):
        if k.startswith('__'):
            raise AttributeError(k)
        return Anything(self._name + '.' + k)
    def __call__(self, *a, **k): return Anything(self._name + '()')
    def __bool__(self): return False
    def __iter__(self): return iter(())
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def __repr__(self): return '<%s>' % self._name


class FakeStore:
    """`store.x = 1` 이 init 블록의 전역 이름공간(ns)에 쓰이게."""
    def __init__(self, ns): object.__setattr__(self, '_ns', ns)
    def __getattr__(self, k):
        try:
            return object.__getattribute__(self, '_ns')[k]
        except KeyError:
            raise AttributeError(k)
    def __setattr__(self, k, v): object.__getattribute__(self, '_ns')[k] = v


class Persistent:
    def __getattr__(self, k):
        if k.startswith('__'):
            raise AttributeError(k)
        return None


class FakeMusic:
    def __init__(self, stage): self.stage = stage
    def register_channel(self, *a, **k): pass
    def play(self, files, channel=None, **k): self.stage.playing[channel] = files
    def stop(self, channel=None, fadeout=None, **k): self.stage.playing.pop(channel, None)
    def get_playing(self, channel=None): return self.stage.playing.get(channel)
    def set_volume(self, *a, **k): pass
    def set_pan(self, *a, **k): pass
    def set_pause(self, *a, **k): pass
    def get_pos(self, channel=None): return 0.0
    def set_audio_filter(self, *a, **k): pass


class FakeRenpy(types.SimpleNamespace):
    def __init__(self, stage):
        super().__init__()
        self.stage = stage
        self.music = FakeMusic(stage)
        self.audio = Anything('renpy.audio')
        self.display = types.SimpleNamespace(interface=types.SimpleNamespace(text_editing=None))
        self.emscripten = False
        self.mobile = False
        self.windows = False
        self.linux = True
        self.macintosh = False
        self.android = False
        self.ios = False
        self.version_string = "Ren'Py 8.5.3 (가짜)"

    # 파일은 진짜 game/ 폴더에서
    def loadable(self, path): return path not in self.stage.missing and (GAME / path).is_file()
    def file(self, path):
        if path in self.stage.missing:
            raise IOError('일부러 없앤 파일: ' + path)
        if path in self.stage.corrupt:
            import io
            return io.BytesIO(self.stage.corrupt[path])
        return open(GAME / path, 'rb')
    def fsdecode(self, s): return s
    # 화면·진행 — 기록만
    def show_screen(self, name, *a, **k): self.stage.screens.add(name)
    def hide_screen(self, name, *a, **k): self.stage.screens.discard(name)
    def get_screen(self, name, *a, **k): return name if name in self.stage.screens else None
    def pause(self, delay=None, hard=False, **k):
        self.stage.pauses.append((delay, hard))
        if hard and (delay is None or not isinstance(delay, (int, float)) or math.isnan(delay) or math.isinf(delay)):
            raise Hang('못 건너뛰는 pause 에 %r — 플레이어가 영원히 갇힌다' % (delay,))
        if isinstance(delay, (int, float)) and not math.isnan(delay) and not math.isinf(delay):
            self.stage.advance(max(0.0, delay))
    def notify(self, *a, **k): pass
    def restart_interaction(self, *a, **k): pass
    def end_interaction(self, *a, **k): pass
    def save_persistent(self): pass
    def get_filename_line(self): return self.stage.where
    def get_renderer_info(self): return {'renderer': 'fake'}
    def call_in_new_context(self, *a, **k): pass
    def invoke_in_new_context(self, *a, **k): pass
    def get_game_runtime(self): return self.stage.now
    def exists(self, *a): return False
    def variant(self, *a): return False
    def get_mouse_pos(self): return (0, 0)
    def set_mouse_pos(self, *a, **k): pass
    def quit(self, *a, **k): pass
    def get_physical_size(self): return (1280, 720)
    def __getattr__(self, k):
        if k.startswith('__'):
            raise AttributeError(k)
        return Anything('renpy.' + k)


class Hang(Exception):
    """진행이 영원히 멈추는 상황(못 건너뛰는 pause 에 깨진 값 등). 오류 처리기도 건너뛸 수 없다."""


class Config(types.SimpleNamespace):
    LISTS = ('callbacks', 'screens', 'functions', '_list', 'layers', 'transitions', 'filters')

    def __getattr__(self, k):
        if k.startswith('__'):
            raise AttributeError(k)
        if k.endswith(self.LISTS):          # 처음 읽을 때 빈 목록을 만들어 둔다(config.quit_callbacks 등)
            setattr(self, k, [])
            return getattr(self, k)
        return None


# ---------------------------------------------------------------- .rpy 읽기
BLOCK = re.compile(r'^init(?:\s+(-?\d+))?\s+python(?:\s+early)?(?:\s+hide)?(?:\s+in\s+\w+)?\s*:\s*$')
TOP_DEF = re.compile(r'^(define|default)\s+(?:(-?\d+)\s+)?([\w\.]+)\s*=\s*(.+)$')


def collect(files):
    """(우선순위, 파일, 줄, 종류, 내용) — Ren'Py 의 init 순서대로."""
    items = []
    for name in files:
        lines = (GAME / name).read_text(encoding='utf-8-sig').splitlines()
        i = 0
        while i < len(lines):
            line = lines[i]
            m = BLOCK.match(line)
            if m:
                prio, start, body = int(m.group(1) or 0), i + 1, []
                i += 1
                while i < len(lines) and (not lines[i].strip() or lines[i][:1] in ' \t'):
                    body.append(lines[i]); i += 1
                items.append((prio, name, start, 'python', textwrap.dedent('\n'.join(body))))
                continue
            m = TOP_DEF.match(line)
            if m and not m.group(4).rstrip().endswith(('(', '[', '{', ',', '"""')):
                kind, prio, target, expr = m.group(1), int(m.group(2) or 0), m.group(3), m.group(4)
                # define 는 init 0(우선순위 그대로), default 는 게임 시작 때 — 여기서는 init 끝에 한꺼번에
                items.append((prio if kind == 'define' else 10 ** 6, name, i + 1, kind, (target, expr)))
            i += 1
    return sorted(items, key=lambda t: (t[0], t[1], t[2]))


def jolt_pause_line():
    """label mia_jolt 안의 `$ renpy.pause(..., hard=True)` 줄 — 고치기 전/후 어느 쪽이든 지금 파일의 것."""
    src = (GAME / 'mia_jolt.rpy').read_text(encoding='utf-8-sig')
    label = src[src.index('label mia_jolt('):]
    m = re.search(r'^\s*\$\s*(renpy\.pause\(.*hard=True\))\s*$', label, re.M)
    return m.group(1)


def say_function(*a, **k):
    return None


class FontGroup:
    """Ren'Py FontGroup 흉내: 어떤 파일을 어느 글자 범위에 쓰는지 적어 둔다."""
    def __init__(self): self.parts = []
    def add(self, path, start, end):
        self.parts.append((path, start, end))
        return self


class Character:
    def __init__(self, *a, **k):
        self.args, self.who_args, self.what_args = a, {}, {}
    def __call__(self, what, *a, **k): return None


# ---------------------------------------------------------------- 무대
class Stage:
    FRAME = 0.05   # Ren'Py 가 핫 함수를 부르는 간격(초)

    def __init__(self, seed=17, policy='new', corrupt=None, install_guard=True, missing=()):
        self.missing = set(missing)          # {'fonts/MiaCueUI.otf'} — renpy.loadable·renpy.file 에서 없는 파일
        self.install_guard = install_guard   # False: 퓨즈를 설치하지 않음(고치기 전 동작)
        self.corrupt = dict(corrupt or {})   # {'audio/events.json': b'{깨진'} — renpy.file 이 이 내용을 준다
        self.now = 1000.0
        self.where = ('?', 0)
        self.screens = set()
        self.playing = {}
        self.pauses = []
        self.escaped = []       # (어디서, 예외) — 오류 처리기까지 간 것
        self.stopped = None     # 오류 처리기가 「멈춤」을 고른 자리
        self.hung = None
        # new: 지금 게임의 규칙(같은 줄 5번째 또는 전체 41번째에 멈춤) · old: 고치기 전(어디서든 10초에 5번째면 멈춤)
        limits = dict(same_limit=4, total_limit=40) if policy == 'new' else dict(same_limit=4, total_limit=4)
        self.budget = ErrorBudget(window=10.0, clock=lambda: self.now, **limits)
        self.tmp = tempfile.TemporaryDirectory()
        random.seed(seed)
        self.ns = {}
        self._build()

    # ---- 시간
    def advance(self, seconds):
        """seconds 동안 Ren'Py 가 하듯 프레임마다 핫 함수를 부른다."""
        steps = max(1, int(round(seconds / self.FRAME)))
        for _ in range(steps):
            self.now += self.FRAME
            self.frame()
            if self.stopped or self.hung:
                return

    def clock(self):
        return self.now

    # ---- 오류 처리기 흉내: 게임의 진짜 규칙(ErrorBudget)
    def fail(self, where, exc):
        self.escaped.append((where, exc))
        if isinstance(exc, Hang):
            self.hung = (where, exc)
            return
        if not self.budget.allow(where) and self.stopped is None:
            self.stopped = (where, exc)

    def run(self, where, fn, *a, **k):
        try:
            return fn(*a, **k)
        except Exception as exc:     # Ren'Py 라면 오류 처리기로 간다
            self.fail(where, exc)
            return None

    # ---- 한 프레임: 지금 보이는 화면의 timer·DynamicDisplayable + 매 프레임 콜백
    def frame(self):
        ns, cfg = self.ns, self.ns['config']
        line = '%s:%d' % self.where
        for cb in list(cfg.periodic_callbacks or []):
            self.run(line, cb)
        if 'mia_clock' in self.screens and 'clock_fn' in ns:
            self.run(line, ns['clock_fn'], 0.0, 0.0)
        if 'mia_watch' in self.screens and int(self.now / self.FRAME) % 4 == 0 and 'mia_check' in ns:
            self.run(line, ns['mia_check'])
        # 화면은 그릴 때마다 화면 감독의 값을 읽는다(선택지·대사창·시계)
        self.run(line, lambda: [ns['screen_director'].current[k] for k in ('choice_x', 'clock_x', 'quick_menu')])

    def interact(self):
        """대사 한 줄·선택지 하나: 상호작용 시작 콜백들."""
        cfg, line = self.ns['config'], '%s:%d' % self.where
        for attr in ('start_interact_callbacks', 'interact_callbacks'):
            for cb in list(getattr(cfg, attr) or []):
                self.run(line, cb)
        for cb in list(cfg.all_character_callbacks or []):
            self.run(line, cb, 'begin', interact=True)

    # ---- 만들기
    def _build(self):
        ns = self.ns
        cfg = Config(font_name_map={}, periodic_callbacks=[], interact_callbacks=[], start_interact_callbacks=[],
                     all_character_callbacks=[], after_load_callbacks=[], start_callbacks=[],
                     overlay_screens=[], developer=False, savedir=self.tmp.name, basedir=str(ROOT),
                     gamedir=str(GAME), window_title='MIA', name='MIA', version='test', skipping=None,
                     quit_action=None, exception_handler=None, label_overrides={}, keymap={})
        renpy = FakeRenpy(self)
        prefs = types.SimpleNamespace(afm_enable=False, text_cps=40, volumes={})
        ns.update(
            __name__='store', renpy=renpy, config=cfg, persistent=Persistent(), preferences=prefs, _preferences=prefs,
            Character=Character, Text=lambda *a, **k: ('Text', a), Null=lambda *a, **k: ('Null',),
            Solid=lambda *a, **k: ('Solid', a), Frame=lambda *a, **k: ('Frame', a), Fixed=Anything('Fixed'),
            Transform=Anything('Transform'), Dissolve=lambda *a, **k: None, Function=lambda *a, **k: (a, k),
            NullAction=lambda *a, **k: None, Return=lambda *a, **k: None, Hide=lambda *a, **k: None,
            Show=lambda *a, **k: None, ShowMenu=lambda *a, **k: None, SetScreenVariable=lambda *a, **k: None,
            Jump=lambda *a, **k: None, Play=lambda *a, **k: None, Borders=lambda *a, **k: None,
            DynamicDisplayable=lambda *a, **k: None, Image=lambda *a, **k: None, im=Anything('im'),
            gui=Anything('gui'), build=Anything('build'), ui=Anything('ui'), achievement=Anything('achievement'),
            _=lambda s: s, _p=lambda s: s, main_menu=False, quick_menu=True, _return=None,
            hpunch=None, vpunch=None, with_statement=None, FontGroup=FontGroup, InputValue=type('InputValue', (object,), {}),
            Action=type('Action', (object,), {}), BarValue=type('BarValue', (object,), {}),
        )
        ns['store'] = FakeStore(ns)
        self.load_errors = []
        for prio, fname, line, kind, body in collect(LOAD_FILES):
            self.where = (fname, line)
            if not self.install_guard and fname == 'mia_zz_install.rpy':
                body = body.replace('mia_guard_install()', 'pass')
            try:
                if kind == 'python':
                    exec(compile(body, '%s:%d' % (fname, line), 'exec'), ns)
                else:
                    target, expr = body
                    value = eval(compile(expr, '%s:%d' % (fname, line), 'eval'), ns)
                    if target.startswith('persistent.'):
                        if getattr(ns['persistent'], target.split('.', 1)[1]) is None:
                            setattr(ns['persistent'], target.split('.', 1)[1], value)
                    elif target.startswith('config.'):
                        setattr(cfg, target.split('.', 1)[1], value)
                    elif '.' not in target:
                        ns[target] = value
            except Exception as exc:
                self.load_errors.append('%s:%d %s: %s' % (fname, line, type(exc).__name__, exc))
        if 'mia_guard' in ns:
            ns['mia_guard'].clock = self.clock      # 퓨즈도 무대 시계로(30초 쉬기를 시험 안에서 감는다)

    def start(self):
        """Ren'Py 가 게임을 켤 때처럼 start_callbacks 를 부른다. (퓨즈는 init 끝에 이미 설치됨 — install_guard)"""
        self.init_ids = {k: id(v) for k, v in self.ns.items()}   # init 이 끝난 때의 store — 세이브 시험용
        for cb in list(self.ns['config'].start_callbacks):
            self.run('start', cb)
        return self

    # ---- 대본 걷기
    def walk(self, files=STORY_FILES, read_seconds=1.0, answer='계란말이'):
        """대본의 `$` 줄과 call mia_jolt 를 순서대로 실행한다. 대사 줄마다 read_seconds 만큼 시간이 흐른다.
        돌려줌: 실행한 `$` 줄 수."""
        ns, done = self.ns, 0
        say = re.compile(r'^\s+[A-Za-z_]\w*\s+"')
        jolt = re.compile(r'^\s*call\s+mia_jolt\((.*)\)\s*$')
        choice = re.compile(r'^\s*call\s+screen\s+mia_(?:choice|word_input|bap_reply|memo_word)\b')
        for fname in files:
            top = ''
            for no, raw in enumerate((GAME / fname).read_text(encoding='utf-8-sig').splitlines(), 1):
                if self.stopped or self.hung:
                    return done
                self.where = (fname, no)
                line = raw.split('##')[0].rstrip()
                st = line.strip()
                if line and not line[0].isspace():
                    top = st.split()[0] if st else ''
                if top != 'label':
                    continue   # 대본은 label 안에만 — 화면(screen)·init 블록의 $ 는 걷지 않는다
                if st.startswith('$ '):
                    code = st[2:]          # 못 건너뛰는 pause 에 깨진 값이 들어가면 FakeRenpy.pause 가 Hang
                    done += 1
                    self.run('%s:%d' % self.where, exec, compile(code, '%s:%d' % self.where, 'exec'), ns)
                    self.advance(0.05)
                elif jolt.match(st):
                    args = jolt.match(st).group(1)
                    self._jolt(args)
                elif choice.match(st):
                    self.interact()
                    ns['_return'] = answer if 'word' in st or 'memo' in st else 0
                    self.advance(1.5)
                elif say.match(raw):
                    self.interact()
                    self.advance(read_seconds)
        return done

    def _jolt(self, args):
        """label mia_jolt 와 같은 일을 같은 순서로 (game/mia_jolt.rpy)."""
        ns, where = self.ns, '%s:%d' % self.where
        spec = eval('dict(%s)' % re.sub(r'^\s*"(\w+)"\s*,?', r'kind="\1",', args), ns)
        kind, key = spec.get('kind', 'phone'), spec.get('key') or spec.get('kind', 'phone')
        lo, hi = spec.get('lo', 1.0), spec.get('hi', 3.2)
        if spec.get('silence', True):
            # 진짜 label mia_jolt 의 그 줄을 그대로 실행한다(줄 어디서 터지든 줄 전체가 건너뛰어진다)
            ns.update(_jolt_key=key, lo=lo, hi=hi)
            self.run(where, exec, compile(jolt_pause_line(), 'mia_jolt.rpy', 'exec'), ns)
        self.run(where, ns['mia_jolt_fire'], kind, key, spec.get('title', ''), spec.get('body', ''))
        self.run(where, lambda: ns['mia_shake'](ns['MIA_JOLT'][kind]['shake']))
        self.advance(0.3)

    # ---- 결과
    def real(self, name):
        """퓨즈로 감싼 객체(SafeProxy)의 속 — 고장은 속에 넣어야 실제 상황과 같다."""
        obj = self.ns[name]
        try:
            return object.__getattribute__(obj, '_target')
        except AttributeError:
            return obj

    @property
    def alive(self):
        return self.stopped is None and self.hung is None

    def verdict(self):
        if self.hung:
            return '진행 불가(갇힘) %s — %r' % self.hung
        if self.stopped:
            return '진행 불가(오류 화면) %s — %r' % self.stopped
        return '끝까지 감 · 처리기로 간 예외 %d개' % len(self.escaped)

    def log_text(self):
        p = Path(self.tmp.name) / '관찰 오류.txt'
        return p.read_text(encoding='utf-8') if p.exists() else ''
