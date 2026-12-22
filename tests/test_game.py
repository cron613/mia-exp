"""본편(.rpy) 정적 검사 — Ren'Py 없이, 게임 파일을 읽기만 한다.

Ren'Py 오류 검사(lint)와 한 번 플레이하기 전에, 파이썬만으로 잡을 수 있는 것을 먼저 잡는다.

    python -m unittest tests.test_game -v

지키는 것
- 흐름: start → mia_story → 13몽 → mia_closing → 둘만 아는 말 → (세 번 틀리면) 쿠키 이야기
- 라벨: 겹치지 않고, jump/call 이 모두 있는 라벨로 간다
- 화면: call/show screen, Show·ShowMenu·show_screen 으로 부르는 화면이 모두 정의돼 있다
- 화자: 대본의 화자가 모두 Character 로 정의돼 있다
- 13몽: 1~13 이 순서대로 한 번씩, 한자 이름이 겹치지 않는다
- 소리: 대본이 부르는 CUE·장면·종소리·놀람(jolt)이 모두 있고, 그 파일이 있다
- 선택지: 비어 있지 않고, 같은 말이 두 번 나오지 않는다
- 파이썬: init python / python: / $ / define / default 가 모두 문법상 맞다
- 파일: MIA 가 직접 부르는 그림·소리 파일이 있다
"""
import ast
import importlib.util
import io
import json
import re
import sys
import textwrap
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GAME = ROOT / 'game'
sys.path.insert(0, str(GAME / 'python-packages'))

STORY_FILES = ['mia_story.rpy', 'mia_bap.rpy', 'mia_closing.rpy', 'script.rpy', 'mia_meta.rpy']

# 대사가 아닌데 `이름 "글"` 모양인 Ren'Py 문 / 기본 화자
NOT_SPEAKERS = {
    'text', 'label', 'textbutton', 'add', 'key', 'use', 'input', 'timer', 'style', 'style_prefix',
    'window', 'show', 'hide', 'scene', 'call', 'jump', 'play', 'queue', 'stop', 'voice', 'image',
    'font', 'color', 'action', 'screen', 'transform', 'init', 'python', 'menu', 'return', 'pause',
    'with', 'at', 'define', 'default', 'tooltip', 'imagebutton', 'hotspot', 'mousearea', 'vbar', 'bar',
    'if', 'elif', 'while', 'for', 'not', 'in', 'and', 'or', 'assert', 'raise', 'yield', 'print',
}
BUILTIN_SPEAKERS = {'extend', 'narrator', 'centered', 'vcentered', 'adv', 'nvl'}

# 없어도 되는 파일 — 코드가 다른 파일로 대신하거나 조용히 넘어간다
OPTIONAL_FILES = {
    'audio/voice/mia_last.wav',   # mia_last_voice(): .ogg 가 있으면 그것을 쓴다
    'gui/confirm_frame.png',      # Frame([...confirm_frame.png, gui/frame.png]) — frame.png 로 대신
    'audio/your_sound.ogg',       # 소리 도구에서 새 CUE 를 만들 때 넣는 빈칸 예시
}


def read(name):
    return (GAME / name).read_text(encoding='utf-8-sig')


def rpy_files():
    return sorted(GAME.glob('*.rpy'))


def strip_comment(line):
    """줄 끝 주석을 뗀다(따옴표 안의 # 는 그대로)."""
    out, quote, i = [], None, 0
    while i < len(line):
        c = line[i]
        if quote:
            out.append(c)
            if c == '\\' and i + 1 < len(line):
                out.append(line[i + 1]); i += 2; continue
            if c == quote:
                quote = None
        elif c in '"\'':
            quote = c; out.append(c)
        elif c == '#':
            break
        else:
            out.append(c)
        i += 1
    return ''.join(out)


def code_lines(path):
    """(줄 번호, 주석 뗀 줄) — 독스트링 안쪽은 빼지 않으므로 패턴은 줄 머리에 고정해서 쓴다."""
    for no, line in enumerate(path.read_text(encoding='utf-8-sig').splitlines(), 1):
        yield no, strip_comment(line)


LABEL = re.compile(r'^\s*label\s+([A-Za-z_][\w\.]*)\s*(\(|:)')
JUMP_CALL = re.compile(r'^\s*(?:\$\s*)?(jump|call)\s+(?!screen\b|expression\b)([A-Za-z_][\w\.]*)')
SCREEN_DEF = re.compile(r'^\s*screen\s+([A-Za-z_]\w*)\s*(\(|:)')
SCREEN_USE = [
    re.compile(r'^\s*(?:\$\s*)?(?:call|show)\s+screen\s+([A-Za-z_]\w*)'),
    re.compile(r'\b(?:Show|ShowMenu|ShowTransient|ToggleScreen|Hide)\(\s*"([A-Za-z_]\w*)"'),
    re.compile(r'\brenpy\.(?:show_screen|call_screen|get_screen|hide_screen)\(\s*"([A-Za-z_]\w*)"'),
    re.compile(r'^\s*use\s+([A-Za-z_]\w*)'),
]
CHARACTER_DEF = re.compile(r'^\s*define\s+([A-Za-z_]\w*)\s*=\s*Character\(')
SAY = re.compile(r'^(\s+)([A-Za-z_]\w*)\s+"((?:[^"\\]|\\.)*)"')


def all_labels():
    found = {}
    for path in rpy_files():
        for no, line in code_lines(path):
            m = LABEL.match(line)
            if m and m.group(1) != '_':   # 화면 안의 label _("…") 는 글자 표시
                found.setdefault(m.group(1), []).append('%s:%d' % (path.name, no))
    return found


def label_bodies():
    """라벨 이름 → 그 라벨 안의 (파일, 줄 번호, 줄) 목록. 다음 최상위 문까지."""
    bodies = {}
    for path in rpy_files():
        current = None
        for no, line in code_lines(path):
            if not line.strip():
                continue
            if not line[0].isspace():
                m = LABEL.match(line)
                current = m.group(1) if m else None
                if current:
                    bodies.setdefault(current, [])
                continue
            if current:
                bodies[current].append((path.name, no, line))
    return bodies


class FlowTests(unittest.TestCase):
    """라벨과 이야기 흐름."""

    def test_labels_are_unique(self):
        dup = {k: v for k, v in all_labels().items() if len(v) > 1}
        self.assertEqual(dup, {}, '같은 이름의 라벨이 여러 곳에 있다')

    def test_every_jump_and_call_target_exists(self):
        labels = all_labels()
        missing = []
        for path in rpy_files():
            for no, line in code_lines(path):
                m = JUMP_CALL.match(line)
                if m and m.group(2) not in labels:
                    missing.append('%s:%d %s %s' % (path.name, no, m.group(1), m.group(2)))
        self.assertEqual(missing, [], '없는 라벨로 jump/call 한다')

    def test_story_reaches_closing_letter_and_cookie_story(self):
        bodies = label_bodies()
        graph = {name: {m.group(2) for _, _, l in body for m in [JUMP_CALL.match(l)] if m}
                 for name, body in bodies.items()}
        seen, todo = set(), ['start']
        while todo:
            name = todo.pop()
            if name in seen:
                continue
            seen.add(name)
            todo.extend(graph.get(name, ()))
        for must in ('mia_story', 'mia_mong', 'mia_closing', 'mia_letter_word', 'mia_bap_scold'):
            self.assertIn(must, seen, 'start 에서 %s 까지 가지 못한다' % must)

    def test_three_wrong_words_lead_to_cookie_story(self):
        body = '\n'.join(l for _, _, l in label_bodies()['mia_letter_word'])
        self.assertRegex(body, r'while\s+_mia_tries\s*<\s*3\s*:', '둘만 아는 말은 세 번까지')
        self.assertIn('$ mia_bap_due = True', body, '세 번 틀리면 쿠키 이야기 표시')
        closing = '\n'.join(l for _, _, l in label_bodies()['mia_closing'])
        reset = closing.find('$ mia_bap_due = False')
        word = closing.find('call mia_letter_word')
        scold = re.search(r'if\s+mia_bap_due\s*:\s*\n\s+call\s+mia_bap_scold', closing)
        self.assertTrue(0 <= reset < word, '편지 말을 묻기 전에 쿠키 표시를 지운다')
        self.assertIsNotNone(scold, 'mia_bap_due 일 때만 쿠키 이야기')
        self.assertGreater(scold.start(), word, '쿠키 이야기는 편지를 남긴 뒤에')


class ScreenTests(unittest.TestCase):

    def test_every_used_screen_is_defined(self):
        defined = set()
        for path in rpy_files():
            for _, line in code_lines(path):
                m = SCREEN_DEF.match(line)
                if m:
                    defined.add(m.group(1))
        missing = []
        for path in rpy_files():
            for no, line in code_lines(path):
                for pattern in SCREEN_USE:
                    for name in pattern.findall(line):
                        if name not in defined:
                            missing.append('%s:%d %s' % (path.name, no, name))
        self.assertEqual(missing, [], '정의되지 않은 화면을 부른다')


class DialogueTests(unittest.TestCase):

    def test_every_speaker_is_defined(self):
        defined = set(BUILTIN_SPEAKERS)
        for path in rpy_files():
            for _, line in code_lines(path):
                m = CHARACTER_DEF.match(line)
                if m:
                    defined.add(m.group(1))
        unknown = []
        for name in STORY_FILES:
            path = GAME / name
            for no, line in code_lines(path):
                m = SAY.match(line)
                if m and m.group(2) not in NOT_SPEAKERS and m.group(2) not in defined:
                    unknown.append('%s:%d %s' % (name, no, m.group(2)))
        self.assertEqual(unknown, [], '정의되지 않은 화자')

    def test_thirteen_mong_in_order(self):
        mongs = re.findall(r'^\s*call\s+mia_mong\(\s*(\d+)\s*,\s*"([^"]+)"\s*,\s*"([^"]+)"',
                           read('mia_story.rpy'), re.M)
        self.assertEqual([int(n) for n, _, _ in mongs], list(range(1, 14)), '제1몽~제13몽이 순서대로 한 번씩')
        hanja = [h for _, h, _ in mongs]
        self.assertEqual(len(set(hanja)), 13, '몽의 한자 이름이 겹친다: %s' % hanja)
        for _, h, _ in mongs:
            self.assertTrue(h.endswith('夢'), h)

    def test_choices_are_sane(self):
        problems = []
        for name in STORY_FILES:
            for no, line in code_lines(GAME / name):
                m = re.search(r'call\s+screen\s+mia_choice\(\s*(\[.*?\])', line)
                if not m:
                    continue
                items = ast.literal_eval(m.group(1))
                # 모두 같은 말인 선택지(["같이 먹는다", "같이 먹는다"])는 의도된 강제 선택 — 일부만 겹칠 때가 실수
                forced = len(set(items)) == 1
                if not items or (not forced and len(set(items)) != len(items)) or any(not str(i).strip() for i in items):
                    problems.append('%s:%d %r' % (name, no, items))
        self.assertEqual(problems, [], '선택지가 비었거나 같은 말이 겹친다')

    def test_joined_narration_is_followed_by_a_line_that_shows_it(self):
        """dn 지문은 기다리지 않으므로, 바로 다음 줄이 지문을 함께 띄우는 사람의 대사여야 한다."""
        shows = {'mia', 'unk', 'stu', 'haruka', 'admin', 'meea', 'meea_v', 'prof', 'eve'}
        lines = list(code_lines(GAME / 'mia_story.rpy'))
        joined = [i for i, (_, line) in enumerate(lines) if re.match(r'\s+dn "', line)]
        self.assertTrue(joined)
        lost = []
        for i in joined:
            m = SAY.match(lines[i + 1][1])
            if not m or m.group(2) not in shows:
                lost.append('mia_story.rpy:%d' % lines[i][0])
        self.assertEqual(lost, [], '붙을 대사가 없는 dn 지문')

    def test_dialogue_check_is_clean(self):
        spec = importlib.util.spec_from_file_location('mia_dialogue', ROOT / 'tools' / 'mia_dialogue.py')
        tool = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(tool)
        out = io.StringIO()
        with redirect_stdout(out):
            code = tool.cmd_check()
        self.assertEqual(code, 0, 'tools/mia_dialogue.py check 에 걸린 대사:\n' + out.getvalue()[-2000:])


class SoundTests(unittest.TestCase):
    """대본이 부르는 소리가 모두 있는지."""

    @classmethod
    def setUpClass(cls):
        doc = json.loads((GAME / 'audio' / 'cues.json').read_text(encoding='utf-8-sig'))
        cls.cues, cls.scenes = doc['cues'], doc['scenes']
        cls.text = '\n'.join(strip_comment(l) for n in STORY_FILES for l in read(n).splitlines())

    def test_played_cues_exist(self):
        ids = set(re.findall(r'\bcue\.(?:play|place|crossfade|preview|schedule)\(\s*(?:[\d\.]+\s*,\s*)?"([\w\.]+)"', self.text))
        ids |= {'bell.' + k for k in re.findall(r'\bbell\(\s*[^,)]*,\s*"(\w+)"', self.text)}
        if re.search(r'\bbell\(\s*\d*\s*\)', self.text):
            ids.add('bell.normal')
        self.assertTrue(ids)
        # 코드에서 그 자리에서 등록하는 CUE(예: voice.mia_last)는 cues.json 에 없어도 된다
        registered = set()
        for path in rpy_files():
            registered |= set(re.findall(r'\bcue\.register\(\s*"([\w\.]+)"', path.read_text(encoding='utf-8-sig')))
        self.assertEqual(sorted(ids - set(self.cues) - registered), [], 'cues.json 에 없는 CUE')

    def test_sound_scenes_exist_and_are_complete(self):
        used = set(re.findall(r'\bcue\.scene\(\s*"([\w\.]+)"', self.text))
        self.assertEqual(sorted(used - set(self.scenes)), [], 'cues.json scenes 에 없는 장면')
        missing = []
        for name, scene in self.scenes.items():
            refs = [b['cue'] for b in scene.get('beds', [])] + [b['cue'] for b in scene.get('layers', [])]
            refs += [b['cue'] for b in scene.get('spots', []) if isinstance(b, dict) and 'cue' in b]
            for em in scene.get('emitters', []):
                refs += em.get('cues', [])
            missing += ['%s → %s' % (name, r) for r in refs if r not in self.cues]
        self.assertEqual(missing, [], '장면이 없는 CUE 를 깐다')

    def test_screen_director_scenes_exist(self):
        from mia_cue.director import SCENES
        used = set(re.findall(r'\bscreen_director\.scene\(\s*"([\w\.]+)"', self.text))
        self.assertEqual(sorted(used - {k for k, _ in SCENES}), [], '화면 감독에 없는 장면')

    def test_jolt_kinds_exist_with_files(self):
        jolt_src = read('mia_jolt.rpy')
        table = re.search(r'MIA_JOLT\s*=\s*\{(.*?)\n\s*\}', jolt_src, re.S).group(1)
        kinds = dict(re.findall(r'"(\w+)"\s*:\s*dict\(\s*file="([^"]+)"', table))
        self.assertTrue(kinds)
        used = set(re.findall(r'\bcall\s+mia_jolt\(\s*"(\w+)"', self.text))
        used |= set(re.findall(r'\bmia_jolt_line\(\s*"(\w+)"', self.text))
        self.assertEqual(sorted(used - set(kinds)), [], 'MIA_JOLT 에 없는 놀람 종류')
        absent = [f for f in kinds.values() if not (GAME / f).exists()]
        self.assertEqual(absent, [], '놀람 소리 파일이 없다')

    def test_sfx_files_exist(self):
        missing = []
        for name in sorted(set(re.findall(r'\bsfx\(\s*"(\w+)"', self.text))):
            if 'sfx.' + name in self.cues:
                continue
            if not any((GAME / 'audio' / ('%s.%s' % (name, ext))).exists() for ext in ('ogg', 'wav', 'mp3')):
                missing.append(name)
        self.assertEqual(missing, [], 'sfx() 가 부르는 소리 파일이 없다')

    def test_cue_files_exist(self):
        missing = []
        for cid, cue in self.cues.items():
            files = list(cue.get('files', [])) + list(cue.get('fallback', []))
            if files and not any((GAME / f).exists() for f in files):
                missing.append(cid)
        self.assertEqual(missing, [], '파일도 대체 파일도 없는 CUE')


class PythonSyntaxTests(unittest.TestCase):
    """Ren'Py 안의 파이썬이 문법상 맞는지 — 오타 하나로 축제 컴퓨터에서 멈추지 않게."""

    BLOCK = re.compile(r'^(\s*)(?:init(?:\s+[-\d]+)?\s+)?python(?:\s+early)?(?:\s+hide)?(?:\s+in\s+\w+)?\s*:\s*$')
    ONE_LINE = re.compile(r'^\s*\$\s*(.+)$')
    DEFINE = re.compile(r'^\s*(?:define|default)\s+(?:[-\d]+\s+)?[\w\.]+\s*(?:\+=|\|=|=)\s*(.+)$')

    def compile_or_report(self, source, where, mode, errors):
        try:
            compile(source, where, mode)
        except SyntaxError as e:
            errors.append('%s: %s' % (where, e.msg))

    def test_python_blocks_compile(self):
        errors, blocks = [], 0
        for path in rpy_files():
            lines = path.read_text(encoding='utf-8-sig').splitlines()
            i = 0
            while i < len(lines):
                m = self.BLOCK.match(lines[i])
                if not m:
                    i += 1; continue
                base, start, body = len(m.group(1)), i + 1, []
                i += 1
                while i < len(lines) and (not lines[i].strip() or len(lines[i]) - len(lines[i].lstrip()) > base):
                    body.append(lines[i]); i += 1
                blocks += 1
                self.compile_or_report(textwrap.dedent('\n'.join(body)) + '\n', '%s:%d' % (path.name, start), 'exec', errors)
        self.assertGreater(blocks, 10)
        self.assertEqual(errors, [], '파이썬 블록 문법 오류')

    def test_one_line_python_and_defines_compile(self):
        errors, count = [], 0
        for path in rpy_files():
            for no, line in enumerate(path.read_text(encoding='utf-8-sig').splitlines(), 1):
                m = self.ONE_LINE.match(line)
                if m:
                    count += 1
                    self.compile_or_report(m.group(1), '%s:%d' % (path.name, no), 'exec', errors)
                    continue
                m = self.DEFINE.match(line)
                expr = m.group(1).rstrip() if m else ''
                if m and not expr.endswith(('(', '[', '{', ',')) and expr.count('"""') % 2 == 0 and expr.count("'''") % 2 == 0:
                    count += 1
                    self.compile_or_report(m.group(1), '%s:%d' % (path.name, no), 'eval', errors)
        self.assertGreater(count, 100)
        self.assertEqual(errors, [], '$ / define / default 문법 오류')


class FileTests(unittest.TestCase):

    def test_files_referenced_by_mia_exist(self):
        missing = []
        for path in rpy_files():
            if not (path.name.startswith('mia_') or path.name in ('script.rpy', 'options.rpy')):
                continue   # screens.rpy·gui.rpy 는 Ren'Py 기본 틀(휴대폰용 그림 등은 PC 판에 안 씀)
            for no, line in code_lines(path):
                for ref in re.findall(r'"((?:audio|gui|images|fonts)/[^"%\[\]]+\.(?:ogg|wav|mp3|opus|png|jpg|webp|otf|ttf))"', line):
                    if ref not in OPTIONAL_FILES and not (GAME / ref).exists():
                        missing.append('%s:%d %s' % (path.name, no, ref))
        self.assertEqual(missing, [], 'MIA 가 부르는 파일이 없다')

    def test_batch_files_are_ascii(self):
        """.bat 안에 한글을 쓰면 한국어가 아닌 Windows(코드 페이지)에서 경로가 깨져 실행이 안 된다."""
        bad = []
        for path in sorted(list(ROOT.glob('*.bat')) + list((ROOT / 'tools').glob('*.bat'))):
            try:
                path.read_bytes().decode('ascii')
            except UnicodeDecodeError:
                bad.append(path.name)
        self.assertEqual(bad, [], 'ASCII 가 아닌 .bat')

    def test_last_voice_line_file_exists(self):
        self.assertTrue((GAME / 'audio' / 'voice' / 'mia_last.ogg').exists() or
                        (GAME / 'audio' / 'voice' / 'mia_last.wav').exists(),
                        '마지막 목소리 「언니, 밥 먹어. 계란말이랑.」 파일이 없다 (없으면 소리 없이 끝난다)')


if __name__ == '__main__':
    unittest.main()
