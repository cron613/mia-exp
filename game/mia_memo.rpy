## 미아의 메모장 — 게임과 따로 실행되는 작은 메모장 프로그램
## 게임을 끄면 이 프로그램이 새 창으로 떠서 저장 폴더의 "언니에게.mia"를 연다.
## 게임이 꺼져 있어도 여기서 답장을 쓰고 저장(Ctrl+S)할 수 있다. 저장하는 곳은 저장 폴더의 그 파일 하나뿐이다.
## 같은 게임 실행 파일을 MIA_MEMO=1 환경 변수와 함께 다시 띄우는 방식이라, 따로 설치할 것이 없다.

init -999 python:
    import os as _memo_os
    MIA_MEMO_MODE = _memo_os.environ.get("MIA_MEMO") == "1"

init 999 python:
    import sys as _memo_sys
    ## 메모장 띄우기에만 쓴다 — 없으면 게임 화면 메모장으로 (게임은 그대로 켜진다)
    _memo_sp = mia_import("subprocess", MiaMissingModule("subprocess"))
    pygame_sdl2 = mia_import("pygame_sdl2", MiaMissingModule("pygame_sdl2"))

    def mia_memo_command():
        """지금 실행 중인 게임과 같은 실행 파일로 메모장 모드를 띄울 명령."""
        exe = renpy.fsdecode(_memo_sys.executable)
        folder = _memo_os.path.dirname(exe)
        for name in (("pythonw.exe", "python.exe") if renpy.windows else ("pythonw", "python")):
            cand = _memo_os.path.join(folder, name)
            if _memo_os.path.exists(cand):
                exe = cand
                break
        return [exe, _memo_sys.argv[0], config.basedir]

    MIA_MEMO_EXE = "MIA 메모장.exe"   # tools/mia_memo_go 로 만든 Windows 프로그램 (Go 표준 패키지만)
    MIA_MEMO_LINUX = "MIA 메모장"     # 같은 소스로 만든 Linux 프로그램

    ## ---------- 메모장을 화면 맨 앞으로 ----------
    ## 게임이 꺼지는 순간 메모장이 뜨므로 Windows 는 새 창을 게임·다른 창 뒤에 두기 쉽다(포커스 도둑질 방지).
    ## 1) 게임이 메모장을 띄우기 직전에 "누구든 앞으로 나와도 된다"(AllowSetForegroundWindow)를 허락하고
    ## 2) 메모장 쪽에서 입력 스레드 잠깐 붙기 + 잠깐 항상 위 → 맨 앞으로 올린다. (가짜 키 입력은 쓰지 않는다)
    def mia_allow_front():
        if not renpy.windows:
            return
        try:
            import ctypes
            ctypes.windll.user32.AllowSetForegroundWindow(-1)   # ASFW_ANY
        except Exception:
            pass

    def _mia_own_windows():
        """이 프로세스의 보이는 최상위 창들 (Windows)."""
        import ctypes
        from ctypes import wintypes
        u32 = ctypes.windll.user32
        pid = _memo_os.getpid()
        found = []
        proto = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def cb(h, _):
            p = wintypes.DWORD()
            u32.GetWindowThreadProcessId(h, ctypes.byref(p))
            if p.value == pid and u32.IsWindowVisible(h):
                found.append(h)
            return True
        u32.EnumWindows(proto(cb), 0)
        return found

    def mia_bring_to_front():
        """이 창(Ren'Py 메모장 모드)을 맨 앞으로. 실패해도 조용히 넘어간다."""
        try:
            if renpy.windows:
                import ctypes
                from ctypes import wintypes
                u32, k32 = ctypes.windll.user32, ctypes.windll.kernel32
                H = wintypes.HWND
                u32.SetWindowPos.argtypes = [H, H, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]
                u32.GetWindowThreadProcessId.argtypes = [H, ctypes.c_void_p]
                u32.GetForegroundWindow.restype = H
                for f in (u32.ShowWindow, u32.IsIconic, u32.BringWindowToTop, u32.SetForegroundWindow):
                    f.argtypes = [H] + ([ctypes.c_int] if f is u32.ShowWindow else [])
                for h in _mia_own_windows():
                    if u32.GetForegroundWindow() == h:
                        return True
                    u32.ShowWindow(h, 9 if u32.IsIconic(h) else 5)          # SW_RESTORE / SW_SHOW
                    fg = u32.GetForegroundWindow()
                    me = k32.GetCurrentThreadId()
                    other = u32.GetWindowThreadProcessId(fg, None) if fg else 0
                    attached = bool(other and other != me and u32.AttachThreadInput(me, other, True))
                    u32.SetWindowPos(h, H(-1), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0040)   # 잠깐 항상 위
                    u32.SetWindowPos(h, H(-2), 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0040)   # 다시 보통
                    u32.BringWindowToTop(h)
                    u32.SetForegroundWindow(h)
                    if attached:
                        u32.AttachThreadInput(me, other, False)
                    return u32.GetForegroundWindow() == h
            else:
                w = pygame_sdl2.display.get_window()
                for name in ("raise_window", "raise_"):
                    f = getattr(w, name, None)
                    if f is not None:
                        f()
                        return True
        except Exception:
            pass
        return False

    _mia_front_left = [0]

    def mia_front_arm(n=6):
        """처음 몇 번(0.4초 간격) 다시 확인해서, 게임 창이 사라지며 포커스를 가져가도 메모장이 앞에 오게."""
        _mia_front_left[0] = n
        mia_bring_to_front()

    def mia_front_tick():
        if _mia_front_left[0] > 0:
            _mia_front_left[0] -= 1
            mia_bring_to_front()

    def _memo_started(proc, wait=3.98):
        """띄운 메모장이 바로 죽지 않았는지 본다. 백신이 막았거나, 이 컴퓨터에서 안 도는 실행 파일이면
        곧바로 오류로 끝난다 → False 를 돌려 다른 방법(게임 자체의 메모장 모드)으로 넘어간다."""
        import time as _mt
        end = _mt.time() + wait
        while _mt.time() < end:
            rc = proc.poll()
            if rc is not None:
                if rc != 0:
                    mia_log("주의", "띄운 메모장이 바로 꺼졌어요.", ["종료 코드 %s" % rc],
                            did="다음 방법으로 넘어가요.",
                            check="백신이 막았는지 (Windows 보안 › 보호 기록), 임시 폴더의 「MIA 메모장 오류.txt」")
                return rc == 0
            _mt.sleep(0.1)
        return True   # 아직 떠 있다 = 잘 열렸다

    def mia_open_memo(path):
        """편지를 MIA 메모장으로 연다. 열렸으면 True.
        Windows: 게임 폴더의 "MIA 메모장.exe". 안 되면 이 게임을 메모장 모드로 다시 띄운다.
        그것도 안 되면 False → 게임 화면이 메모장으로 바뀐다(mia_memo_inline)."""
        if renpy.emscripten or renpy.mobile:
            return False
        mia_allow_front()   # 새로 뜨는 메모장 창이 앞으로 나올 수 있게 허락
        exe = _memo_os.path.join(config.basedir, MIA_MEMO_EXE)
        if renpy.linux:
            ## Linux: 게임 폴더의 "MIA 메모장"(Go 프로그램)이 브라우저 창에 메모장을 띄운다
            lin = _memo_os.path.join(config.basedir, MIA_MEMO_LINUX)
            import shutil as _memo_sh
            if _memo_os.path.exists(lin) and _memo_sh.which("xdg-open"):
                try:
                    if not _memo_os.access(lin, _memo_os.X_OK):
                        _memo_os.chmod(lin, 0o755)
                    pr = _memo_sp.Popen([lin, path], cwd=config.basedir, start_new_session=True,
                                        stdin=_memo_sp.DEVNULL, stdout=_memo_sp.DEVNULL, stderr=_memo_sp.DEVNULL)
                    if _memo_started(pr):
                        mia_log("알림", "편지를 MIA 메모장(브라우저 판)으로 열었어요.")
                        return True
                except Exception as e:
                    mia_log("주의", "MIA 메모장(Linux)을 띄우지 못했어요.", ["%s: %s" % (type(e).__name__, e)],
                            did="다음 방법으로 넘어가요.")
        if renpy.windows and _memo_os.path.exists(exe):
            try:
                pr = _memo_sp.Popen([exe, path], cwd=config.basedir, creationflags=0x00000008 | 0x00000200,
                                    stdin=_memo_sp.DEVNULL, stdout=_memo_sp.DEVNULL, stderr=_memo_sp.DEVNULL)
                if _memo_started(pr):
                    mia_log("알림", "편지를 「MIA 메모장.exe」로 열었어요.")
                    return True
            except Exception as e:
                mia_log("주의", "「MIA 메모장.exe」를 실행하지 못했어요.", ["%s: %s" % (type(e).__name__, e)],
                        did="다음 방법(게임 자체 메모장)으로 넘어가요.",
                        check="파일이 있는지, 백신이 막았는지")
        elif renpy.windows:
            mia_log("주의", "게임 폴더에 「MIA 메모장.exe」가 없어요.", did="게임 자체 메모장으로 열어요.",
                    check="설정 › 기록 › 「파일 검사」")
        try:
            env = {k: v for k, v in _memo_os.environ.items() if not k.startswith("PYTHON")}
            env["MIA_MEMO"] = "1"
            env["RENPY_SKIP_SPLASHSCREEN"] = "1"
            kw = {}
            if renpy.windows:
                kw["creationflags"] = 0x00000008 | 0x00000200   # DETACHED_PROCESS | NEW_PROCESS_GROUP
            else:
                kw["start_new_session"] = True
            pr = _memo_sp.Popen(mia_memo_command(), env=env, cwd=config.basedir,
                                stdin=_memo_sp.DEVNULL, stdout=_memo_sp.DEVNULL, stderr=_memo_sp.DEVNULL, **kw)
            if _memo_started(pr, wait=2.5):
                mia_log("알림", "편지를 게임 자체 메모장(새 창)으로 열었어요.")
                return True
        except Exception as e:
            mia_log("주의", "게임 자체 메모장(새 창)을 띄우지 못했어요.", ["%s: %s" % (type(e).__name__, e)],
                    did="마지막 방법(게임 화면을 메모장으로)으로 넘어가요.")
        ## 다 안 되면 False — 부르는 쪽이 게임 화면 자체를 메모장으로 바꾼다(mia_memo_inline).
        ## 다른 프로그램(기본 연결 프로그램)으로 열지 않는다: 연출이 깨지니까.
        return False

    if MIA_MEMO_MODE:
        config.screen_width = 760
        config.screen_height = 540
        config.window_title = "언니에게.mia - 메모장"
        config.window_icon = "gui/memo_icon.png"
        config.label_overrides["main_menu"] = "mia_memo_main"
        config.label_overrides["splashscreen"] = "mia_memo_main"
        config.main_menu_music = None
        config.overlay_screens = []
        config.rollback_enabled = False
        config.quit_action = Function(lambda: mia_memo_close())
        config.keymap["input_next_line"] = list(config.keymap["input_next_line"]) + ["K_RETURN", "K_KP_ENTER"]
        config.keymap["input_enter"] = []
        config.keymap["game_menu"] = []
        config.keymap["hide_windows"] = []
        config.keymap["screenshot"] = []
        _memo_saved_prefs = dict(fullscreen=_preferences.fullscreen, physical_size=_preferences.physical_size)
        _preferences.fullscreen = False
        _preferences.physical_size = None


    ## ---------- 파일 읽기 / 쓰기 ----------
    class MiaMemoDoc(object):
        def __init__(self, word=None):
            self.word = word
            self.sealed = None
            self.body = ""
            self.reply = ""
            self.saved_reply = ""
            self.rev = 0
            self.status = ""
            self.zoom = 100
            self.ask_close = False
            self.load()

        def load(self):
            letter_ok = True
            if _mia_authz is not None:
                letter_ok, _reason = _mia_authz.check_letter_request(mia_letter_path(), config.savedir)
            if not letter_ok:
                text = None   # 기존 "파일을 찾을 수 없음" 줄로 그대로 흘러간다 — 새 문구를 만들지 않는다
            elif self.word:
                try:
                    text, info = _mia_letter_codec.read_sealed(mia_letter_path(), self.word)
                    self.sealed = info["sealed"]
                    self.word = info.get("word") or self.word   # 실제로 맞은 말(마지막 글자가 빠진 채 잠긴 옛 편지 대비)
                except _mia_letter_codec.MiaWordError:
                    text = False
                except Exception:
                    text = ""
            else:
                text = mia_letter_load()
            if text is False:
                text = ""
                self.status = _mia_letter_codec.WRONG_WORD_TEXT
            elif text is None:
                text = ""
                self.status = "파일" + _mia_letter_codec.NOT_FOUND_TEXT
            elif text == "":
                self.status = _mia_letter_codec.BROKEN_TEXT
            text = text.replace("\r\n", "\n").replace("\r", "\n")
            if MIA_REPLY_MARK in text:
                head, tail = text.split(MIA_REPLY_MARK, 1)
                self.body = head + MIA_REPLY_MARK
                self.reply = tail.lstrip("\n").rstrip("\n")
            else:
                self.body = text.rstrip("\n") + "\n\n────────────────────────\n" + MIA_REPLY_MARK
                self.reply = ""
            self.saved_reply = self.reply

        @property
        def dirty(self):
            return self.reply != self.saved_reply

        def save(self):
            try:
                text = self.body + "\n" + self.reply + ("\n" if self.reply else "\n\n")
                mia_letter_save(text.replace("\n", "\r\n"), word=self.word, remember=False)
                self.saved_reply = self.reply
                self.status = "저장됨 · 언니의 서명을 찍었습니다" if (self.word and self.reply.strip()) else "저장됨"
                mia_memo_title(self)
            except Exception as e:
                self.status = "저장하지 못했습니다."
                mia_log("주의", "메모장에서 답장을 저장하지 못했어요.", ["%s: %s" % (type(e).__name__, e)],
                        did="메모장 상태 줄에 「저장하지 못했습니다.」를 보여 줬어요. 쓴 답장은 화면에 그대로 있어요.",
                        check="저장 폴더에 쓸 수 있는지, 편지 파일이 다른 프로그램에 열려 있는지")
            renpy.restart_interaction()

        def caret_line_col(self):
            lines = self.reply.split("\n")
            return self.body.count("\n") + 1 + len(lines), len(lines[-1]) + 1

    class MiaMemoInput(InputValue):
        default = True
        def __init__(self, doc, adj, rev=0):
            self.doc = doc
            self.adj = adj
            self.rev = rev
        def __eq__(self, other):
            return isinstance(other, MiaMemoInput) and other.doc is self.doc and other.rev == self.rev
        def __ne__(self, other):
            return not self.__eq__(other)
        def __hash__(self):
            return hash((id(self.doc), self.rev))
        def get_text(self):
            return self.doc.reply
        def set_text(self, s):
            # Ctrl+S 같은 단축키를 누를 때 글자가 같이 들어가는 것을 막는다
            if (pygame_sdl2.key.get_mods() & pygame_sdl2.KMOD_CTRL) and len(s) == len(self.doc.reply) + 1:
                renpy.restart_interaction()
                return
            self.doc.reply = s
            self.doc.status = ""
            mia_memo_title(self.doc)
            self.adj.change(self.adj.range)
            renpy.restart_interaction()
        def enter(self):
            raise renpy.IgnoreEvent()

    def mia_memo_set_reply(text):
        doc = store.mia_memo_doc
        doc.reply = text
        doc.rev += 1
        mia_memo_title(doc)
        renpy.restart_interaction()

    def mia_memo_title(doc):
        config.window_title = ("*" if doc.dirty else "") + "언니에게.mia - 메모장"

    _mia_memo_inline = [False]

    def mia_memo_quit_now():
        if _mia_memo_inline[0]:
            renpy.end_interaction(True)   # 게임 화면 메모장: 창을 닫는 대신 메모장 화면만 끝낸다
            return
        if MIA_MEMO_MODE:
            _preferences.fullscreen = _memo_saved_prefs["fullscreen"]
            _preferences.physical_size = _memo_saved_prefs["physical_size"]
        renpy.quit(save=False)

    def mia_memo_close():
        doc = store.mia_memo_doc
        if doc is not None and doc.dirty:
            doc.ask_close = True
            renpy.restart_interaction()
        else:
            mia_memo_quit_now()

    def mia_memo_zoom(step):
        doc = store.mia_memo_doc
        doc.zoom = max(70, min(200, doc.zoom + step))
        renpy.restart_interaction()

default mia_memo_doc = None

style memo_menu_button:
    padding (12, 5)
    background None
    hover_background Solid("#e6e6e6")
style memo_menu_button_text:
    font "mia"
    size 14
    color "#1b1b1b"
style memo_item_button is memo_menu_button:
    xfill True
    padding (16, 7)
style memo_item_button_text is memo_menu_button_text
style memo_dlg_button:
    padding (18, 7)
    xminimum 96
    background Frame(Solid("#fbfbfb"), 0, 0)
    hover_background Solid("#e9eef6")
style memo_dlg_button_text:
    font "mia"
    size 14
    color "#1b1b1b"
    xalign 0.5
style memo_vscroll is vscrollbar:
    xsize 10
    base_bar Solid("#f3f3f3")
    thumb Solid("#c2c2c2")
    hover_thumb Solid("#9e9e9e")

label mia_memo_main:
    $ mia_front_arm()
    $ _memo_word = None
    if mia_letter_needs_word():
        $ _memo_msg = "둘만 아는 말을 적어 주세요."
        $ _memo_ok = False
        while not _memo_ok:
            call screen mia_memo_word(_memo_msg)
            if _return is None:
                $ mia_memo_quit_now()
            $ _memo_word = (mia_word_finish(_return) or "").strip()
            $ _memo_ok = mia_letter_word_ok(_memo_word)
            $ _memo_msg = _mia_letter_codec.WRONG_WORD_RETRY
    $ mia_memo_doc = MiaMemoDoc(_memo_word)
    call screen mia_memo
    $ mia_memo_quit_now()
    return

screen mia_memo():
    modal True
    default adj = ui.adjustment()
    default open_menu = None
    $ doc = mia_memo_doc
    $ fs = int(16 * doc.zoom / 100)
    $ ln, col = doc.caret_line_col()


    add Solid("#ffffff")

    ## 탭 줄
    frame:
        background Solid("#f0f0f0")
        xfill True
        ysize 40
        padding (0, 0)
        hbox:
            yalign 1.0
            xpos 8
            frame:
                background Solid("#ffffff")
                padding (14, 8)
                xminimum 210
                hbox:
                    spacing 10
                    add Transform("gui/memo_icon.png", size=(16, 16)) yalign 0.5
                    text ("*" if doc.dirty else "") + "언니에게.mia" font "mia" size 13 color "#1b1b1b" yalign 0.5 substitute False

    ## 메뉴 줄
    hbox:
        ypos 40
        xpos 6
        textbutton "파일" action SetScreenVariable("open_menu", None if open_menu == "file" else "file") style "memo_menu_button"
        textbutton "편집" action SetScreenVariable("open_menu", None if open_menu == "edit" else "edit") style "memo_menu_button"
        textbutton "보기" action SetScreenVariable("open_menu", None if open_menu == "view" else "view") style "memo_menu_button"
    add Solid("#e5e5e5") ypos 72 xsize 760 ysize 1

    ## 본문
    hbox:
        ypos 73
        xfill True
        viewport:
            yadjustment adj
            mousewheel True
            draggable False
            xsize 740
            ysize 437
            hbox:
              null width 16
              vbox:
                xsize 704
                null height 8
                text doc.body font "mia" size fs color "#1b1b1b" line_spacing 3 substitute False
                input value MiaMemoInput(doc, adj, doc.rev) multiline True copypaste True font "mia" size fs color "#1b1b1b" line_spacing 3 caret Solid("#1b1b1b", xsize=1, ysize=fs + 2) pixel_width 700
                null height 160
        vbar adjustment adj style "memo_vscroll" ysize 437

    ## 상태 줄
    frame:
        background Solid("#f3f3f3")
        yalign 1.0
        xfill True
        ysize 30
        padding (14, 0)
        hbox:
            yalign 0.5
            spacing 0
            text "줄 %d, 열 %d" % (ln, col) font "mia" size 12 color "#4a4a4a" min_width 140
            text doc.status font "mia" size 12 color ("#c42b1c" if "못" in doc.status else "#4a4a4a") min_width 170
        hbox:
            xalign 1.0
            yalign 0.5
            spacing 26
            text "%d%%" % doc.zoom font "mia" size 12 color "#4a4a4a"
            text "MIA 서신 형식" font "mia" size 12 color "#4a4a4a"
            text "S-07" font "mia" size 12 color "#4a4a4a"

    ## 펼친 메뉴
    if open_menu:
        button:
            xfill True
            yfill True
            background None
            action SetScreenVariable("open_menu", None)
        frame:
            xpos {"file": 6, "edit": 60, "view": 114}[open_menu]
            ypos 70
            background Solid("#f9f9f9")
            padding (4, 4)
            xminimum 220
            vbox:
                if open_menu == "file":
                    textbutton "저장                Ctrl+S" action [Function(doc.save), SetScreenVariable("open_menu", None)] style "memo_item_button"
                    textbutton "끝내기              Ctrl+W" action [SetScreenVariable("open_menu", None), Function(mia_memo_close)] style "memo_item_button"
                elif open_menu == "edit":
                    textbutton "답장 지우기" action [Function(mia_memo_set_reply, ""), SetScreenVariable("open_menu", None)] style "memo_item_button"
                    textbutton "되돌리기 (마지막 저장)" action [Function(mia_memo_set_reply, doc.saved_reply), SetScreenVariable("open_menu", None)] style "memo_item_button"
                else:
                    textbutton "확대                Ctrl++" action [Function(mia_memo_zoom, 10), SetScreenVariable("open_menu", None)] style "memo_item_button"
                    textbutton "축소                Ctrl+-" action [Function(mia_memo_zoom, -10), SetScreenVariable("open_menu", None)] style "memo_item_button"
                    textbutton "기본 크기          Ctrl+0" action [SetField(doc, "zoom", 100), SetScreenVariable("open_menu", None)] style "memo_item_button"

    ## 닫을 때 저장 안 했으면 묻는다
    if doc.ask_close:
        add Solid("#00000033")
        frame:
            xalign 0.5
            yalign 0.45
            background Solid("#ffffff")
            padding (28, 22)
            xsize 440
            vbox:
                spacing 22
                text "메모장" font "mia" size 13 color "#4a4a4a"
                text "언니에게.mia의 변경 내용을 저장하시겠습니까?" font "mia" size 17 color "#1b1b1b"
                hbox:
                    xalign 1.0
                    spacing 8
                    textbutton "저장" action [Function(doc.save), Function(mia_memo_quit_now)] style "memo_dlg_button" background Solid("#005fb8") text_color "#ffffff"
                    textbutton "저장 안 함" action Function(mia_memo_quit_now) style "memo_dlg_button"
                    textbutton "취소" action SetField(doc, "ask_close", False) style "memo_dlg_button"

    ## 처음 몇 초 동안 창이 맨 앞에 있는지 확인한다
    timer 0.4 repeat True action Function(mia_front_tick)

    ## 단축키는 맨 마지막에 둔다(입력 칸보다 먼저 키를 받도록)
    key "ctrl_K_s" action Function(doc.save)
    key "ctrl_K_EQUALS" action Function(mia_memo_zoom, 10)
    key "ctrl_K_PLUS" action Function(mia_memo_zoom, 10)
    key "ctrl_K_KP_PLUS" action Function(mia_memo_zoom, 10)
    key "ctrl_K_MINUS" action Function(mia_memo_zoom, -10)
    key "ctrl_K_KP_MINUS" action Function(mia_memo_zoom, -10)
    key "ctrl_K_0" action SetField(doc, "zoom", 100)
    key "ctrl_K_w" action Function(mia_memo_close)


## 둘만 아는 말을 묻는 작은 창 (메모장 모양)
screen mia_memo_word(msg):
    modal True
    default word = ""
    add Solid("#f3f3f3")
    frame:
        xalign 0.5
        yalign 0.42
        xsize 520
        padding (28, 24)
        background Solid("#ffffff")
        vbox:
            spacing 16
            text "언니에게.mia" font "mia" size 13 color "#4a4a4a"
            text _mia_letter_codec.WORD_TEXT font "mia" size 17 color "#1b1b1b"
            text msg font "mia" size 14 color ("#c42b1c" if "맞지" in msg else "#4a4a4a") substitute False
            frame:
                xfill True
                padding (12, 8)
                background Solid("#f6f6f6")
                input value ScreenVariableInputValue("word", returnable=True) length 32 font "mia" size 18 color "#1b1b1b"
            hbox:
                xalign 1.0
                spacing 8
                textbutton "열기" action Function(mia_word_submit, word) style "memo_dlg_button" background Solid("#005fb8") text_color "#ffffff"
                textbutton "닫기" action Return(None) style "memo_dlg_button"
    timer 0.4 repeat True action Function(mia_front_tick)
    key "ctrl_K_w" action Return(None)
    key "K_RETURN" action Function(mia_word_submit, word)      # 메모장 모드에서는 Enter 가 줄바꿈이라 여기서 따로 받는다
    key "K_KP_ENTER" action Function(mia_word_submit, word)
    key "K_ESCAPE" action Return(None)


## ---------- 게임 화면이 메모장이 된다 ----------
## 메모장 프로그램이 어떤 이유로도 뜨지 않을 때. 플레이어에게는 "게임이 메모장으로 변했다"는 연출로 보인다.
## 창 제목까지 「언니에게.mia - 메모장」으로 바뀐다. 닫으면(Ctrl+W, 끝내기) 그대로 게임이 끝난다.
screen mia_memo_inline_frame():
    modal True
    add Solid("#000000")
    fixed:
        xysize (760, 540)
        align (0.5, 0.5)
        use mia_memo

label mia_memo_inline:
    $ _mia_memo_inline[0] = True
    $ mia_log("알림", "게임 화면을 메모장으로 바꿨어요.")
    $ config.window_title = "언니에게.mia - 메모장"
    window hide
    scene black
    with Dissolve(0.6)
    $ _memo_word = None
    if mia_letter_needs_word():
        $ _memo_msg = _mia_letter_codec.WORD_TEXT
        $ _memo_ok = False
        while not _memo_ok:
            call screen mia_memo_word(_memo_msg)
            if _return is None:
                jump mia_memo_inline_end
            $ _memo_word = (mia_word_finish(_return) or "").strip()
            $ _memo_ok = mia_letter_word_ok(_memo_word)
            $ _memo_msg = _mia_letter_codec.WRONG_WORD_RETRY
    $ mia_memo_doc = MiaMemoDoc(_memo_word)
    ## 메모장처럼 Enter 가 줄바꿈이 되게 (끝나면 되돌림)
    $ _mia_km = (list(config.keymap["input_next_line"]), list(config.keymap["input_enter"]))
    $ config.keymap["input_next_line"] = _mia_km[0] + ["K_RETURN", "K_KP_ENTER"]
    $ config.keymap["input_enter"] = []
    $ renpy.clear_keymap_cache()
    call screen mia_memo_inline_frame
    $ config.keymap["input_next_line"], config.keymap["input_enter"] = _mia_km
    $ renpy.clear_keymap_cache()
label mia_memo_inline_end:
    $ _mia_memo_inline[0] = False
    $ mia_memo_doc = None
    return
