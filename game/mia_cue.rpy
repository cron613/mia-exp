## MIA CUE — Ren'Py bridge and developer audio desk.
## Put game/python-packages/mia_cue next to this file. No external pip packages.
init -20 python:
    import os as _cue_os
    import json as _cue_json
    _cue_csv = mia_import("csv", MiaMissingModule("csv"))   # 소리 도구의 기록 내보내기에만
    _cue_io = mia_import("io", MiaMissingModule("io"))
    import time as _cue_time
    import copy as _cue_copy
    _cue_pkg = mia_import("mia_cue")
    _cue_spaces = mia_import("mia_cue.spaces") if _cue_pkg is not None else None
    _cue_pcm = mia_import("mia_cue.audio_pcm") if _cue_pkg is not None and not renpy.emscripten else None
    _cue_pcm_paths = _cue_pcm.load_pcm_variants(renpy.file) if _cue_pcm is not None else {}
    mia_hover_sound = _cue_pcm_paths.get("audio/mia_original/tick.ogg", "audio/mia_original/tick.ogg")
    if _cue_pkg is not None and _cue_spaces is not None:
        from mia_cue import CueEngine, CueError, BUS_LAYOUT, EFFECTS
        from mia_cue.engine import normalize as _cue_normalize, start_audio_warmup as _cue_start_warmup
        from mia_cue.spaces import merge_overrides as _cue_merge
    else:   ## 소리 엔진이 없으면 소리 없이 (game/mia_fallback.rpy)
        CueEngine, CueError, BUS_LAYOUT, EFFECTS = MiaNull, MiaFallbackError, [], []
        _cue_normalize = lambda key, value: value
        _cue_start_warmup = lambda root, paths: None
        _cue_merge = lambda doc, saved, previous=None, normalize=None: doc

    class MiaRenpyAudio:
        def __init__(self):
            self._effect_names = {}
            self._effect_cutoffs = {}
            self._warmup_started = False
        def prewarm(self, definitions):
            if self._warmup_started or renpy.emscripten or renpy.mobile:
                return
            root = getattr(config, "gamedir", None)
            if not isinstance(root, (str, _cue_os.PathLike)) or not root:
                return
            self._warmup_started = True
            # The assets are compressed on disk. Let the OS cache the bytes
            # while the warning/title is visible; the native mixer decodes them.
            paths = tuple(dict.fromkeys(_cue_pcm_paths.get(path, path) for definition in definitions.values()
                                        for path in definition["files"] + definition["fallback"]))
            _cue_start_warmup(root, paths)
        def register(self, channel, mixer):
            renpy.music.register_channel(channel, mixer, loop=False, stop_on_mute=False, tight=True)
        def exists(self, path):
            return renpy.loadable(path)
        def play(self, channel, files, loop=False, fadein=0, gain=1, sync=False):
            # Partial-playback specs and loops retain the original stream.
            if not loop and _cue_pcm_paths:
                files = [_cue_pcm_paths.get(path, path) for path in files]
            renpy.music.play(files, channel=channel, loop=loop, fadeout=0,
                             fadein=fadein, relative_volume=gain, synchro_start=sync, tight=True)
        def stop(self, channel, fadeout):
            renpy.music.stop(channel=channel, fadeout=fadeout)
        def volume(self, channel, value, seconds):
            renpy.music.set_volume(value, delay=seconds, channel=channel)
        def pan(self, channel, value, seconds):
            renpy.music.set_pan(value, seconds, channel=channel)
        def pause(self, channel, value):
            renpy.music.set_pause(value, channel=channel)
        def playing(self, channel):
            return renpy.music.get_playing(channel=channel) is not None
        def position(self, channel):
            return renpy.music.get_pos(channel=channel)
        def effect(self, channel, name, cutoff=None):
            self._effect_names[channel] = name
            self._effect_cutoffs[channel] = cutoff
            if not hasattr(renpy.music, "set_audio_filter"):
                return name == "dry"
            af = renpy.audio.filter
            if persistent.mia_lite and name not in ("dry", "telephone", "muffled"):
                name = "dry"   # 가벼운 모드: 계산이 많은 울림(리버브)은 끈다
            if name == "dry":
                value = None
            elif name == "telephone":
                value = [af.Highpass(350), af.Lowpass(3200)]
            elif name == "muffled":
                value = af.Lowpass(850)
            elif name == "small_room":
                value = af.Reverb(resonance=0.24, wet=0.13, dry=0.9, delay_multiplier=0.45)
            elif name == "lab":
                value = af.Reverb(resonance=0.34, dampening=5200, wet=0.20, dry=0.87, delay_multiplier=0.85)
            elif name == "corridor":
                value = af.Reverb(resonance=0.62, dampening=2600, wet=0.30, dry=0.83, delay_multiplier=1.6)
            elif name == "chamber":
                value = af.Reverb(resonance=0.68, dampening=1600, wet=0.32, dry=0.8, delay_multiplier=2.0)
            else:
                value = af.Reverb(resonance=0.45, wet=0.25, dry=0.8)
            if cutoff is not None and cutoff < 19500:
                values = [] if value is None else (list(value) if isinstance(value, list) else [value])
                values.append(af.Lowpass(cutoff))
                value = values
            renpy.music.set_audio_filter(channel, value, replace=True)
            return True
        def lowpass(self, channel, frequency):
            return self.effect(channel, self._effect_names.get(channel, "dry"), cutoff=frequency)

        def refresh_effects(self, channels):
            # A performance-mode change also updates already playing sounds.
            for channel in channels:
                self.effect(channel, self._effect_names.get(channel, "dry"),
                            cutoff=self._effect_cutoffs.get(channel))

    cue = CueEngine(MiaRenpyAudio())
    _mia_cue_tool_open = None
    _mia_cue_was_menu = False

    def cue_warmup():
        try:
            cue.backend.prewarm(cue.cues)
        except Exception as exc:
            cue.log("error", "음원 미리 읽기 실패: %s" % exc)

    def cue_user_dir():
        return _cue_os.path.join(config.savedir, "mia_cue")

    def cue_atomic_json(path, data):
        _cue_os.makedirs(_cue_os.path.dirname(path), exist_ok=True)
        temporary = path + ".tmp"
        with open(temporary, "w", encoding="utf-8") as f:
            _cue_json.dump(data, f, ensure_ascii=False, indent=2, allow_nan=False)
            f.write("\n")
        _cue_os.replace(temporary, path)

    def cue_reload(use_overrides=True):
        try:
            with renpy.file("audio/cues.json") as f:
                doc = _cue_json.loads(f.read().decode("utf-8-sig"))
            path = _cue_os.path.join(cue_user_dir(), "overrides.json")
            mix = None
            if use_overrides and _cue_os.path.exists(path):
                with open(path, encoding="utf-8") as f:
                    saved = _cue_json.load(f)
                previous = None
                if saved.get("revision", 1) < doc.get("revision", 1):
                    old_revision = int(saved.get("revision", 1))
                    baseline = "audio/cues_v%d_defaults.json" % old_revision
                    if not renpy.loadable(baseline):
                        baseline = "audio/cues_v1_defaults.json"
                    with renpy.file(baseline) as f:
                        previous = _cue_json.loads(f.read().decode("utf-8-sig"))
                doc = _cue_merge(doc, saved, previous=previous, normalize=_cue_normalize)
                mix = saved.get("mix")
            cue.load(doc)
            if mix is not None:
                cue.restore(mix, seconds=0)
            return True
        except Exception as exc:
            cue.log("error", "등록표를 읽지 못했습니다: %s" % exc)
            mia_log("주의", "소리 설정을 읽지 못했어요.", ["%s: %s" % (type(exc).__name__, exc)],
                    did=("사용자 조정 파일을 치우고 기본 소리로 다시 읽어요." if use_overrides else "소리 없이 진행될 수 있어요."),
                    check="game/audio/cues.json 이 온전한지 (설정 › 기록 › 「파일 검사」)")
            # 자체 수리: 사용자 조정 파일이 깨져서 실패했으면 옆으로 치우고 기본값으로 다시 읽는다
            path = _cue_os.path.join(cue_user_dir(), "overrides.json")
            if use_overrides and _cue_os.path.exists(path):
                try:
                    _cue_os.replace(path, path + ".broken")
                    mia_repair_note("소리 조정 파일이 깨져 기본값으로 되돌림 (overrides.json.broken)")
                except Exception:
                    pass
                return cue_reload(use_overrides=False)
            return False

    def cue_tick():
        global _mia_cue_was_menu
        try:
            # New main menu context owns no previous scene's sounds or timers.
            is_menu = bool(getattr(store, "main_menu", False))
            if is_menu and not _mia_cue_was_menu:
                cue.reset()
                cue_studio.closed()
            _mia_cue_was_menu = is_menu
            # Standard Ren'Py voice statements also duck the CUE music buses.
            speaking = renpy.music.get_playing(channel="voice") is not None
            if speaking and "__renpy_voice__" not in cue.ducks:
                cue.duck("__renpy_voice__")
            elif not speaking and "__renpy_voice__" in cue.ducks:
                cue.unduck("__renpy_voice__")
            cue.tick()
        except Exception as exc:
            # Keep the game playable; prevent flooding a log on every frame.
            key = str(exc)
            if not cue.history or cue.history[-1]["message"] != key:
                cue.log("error", key)

    def cue_after_load():
        cue.reset()
        cue_studio.closed()
        renpy.hide_screen("mia_cue_studio")

    class MiaCueStudio:
        def __init__(self):
            self.selected = ""
            self.message = "CUE를 선택하세요. 미리듣기는 별도 채널에서 재생됩니다."
            self.gain_text = "0.7"
            self.pan_text = "0"
            self.fadein_text = "0"
            self.fadeout_text = "0.2"
            self.start_text = "0"
            self.end_text = ""
            self.loop_start_text = ""
            self.paths_text = ""
            self.title_text = ""
            self.id_text = "new_cue"
            self.seek_text = "0"
            self.delay_text = "1"
            self.bus = "sfx"
            self.effect = "dry"
            self.loop = False
            self.last_preview = None
            self.sheet = []
            self.sheet_origin = None
            self.return_mix = None

        def notice(self, message):
            self.message = str(message)
            renpy.restart_interaction()

        def opened(self):
            global _mia_cue_tool_open
            if _mia_cue_tool_open is None:
                _mia_cue_tool_open = _cue_time.time()
            self.return_mix = cue.snapshot()
            if self.selected not in cue.cues and cue.cues:
                self.select(sorted(cue.cues)[0])

        def closed(self):
            global _mia_cue_tool_open
            cue.stop("preview", fadeout=0)
            if _mia_cue_tool_open is not None:
                if getattr(store, "part_start", None) is not None:
                    store.part_start += _cue_time.time() - _mia_cue_tool_open
                _mia_cue_tool_open = None

        def close(self):
            self.closed()
            renpy.hide_screen("mia_cue_studio")
            renpy.restart_interaction()

        def select(self, cue_id):
            self.selected = cue_id
            d = cue.cues[cue_id]
            for name in ("gain", "pan", "fadein", "fadeout", "start", "end", "loop_start"):
                setattr(self, name + "_text", "" if d[name] is None else str(d[name]))
            self.paths_text = " | ".join(d["files"])
            self.title_text = d["title"]
            self.bus, self.effect, self.loop = d["bus"], d["effect"], d["loop"]

        def apply(self):
            if self.selected not in cue.cues:
                return False
            try:
                d = _cue_copy.deepcopy(cue.cues[self.selected])
                for name in ("gain", "pan", "fadein", "fadeout", "start", "end", "loop_start"):
                    value = getattr(self, name + "_text").strip()
                    d[name] = None if name in ("end", "loop_start") and not value else float(value)
                if not self.loop:
                    d["loop_start"] = None
                d.update(bus=self.bus, effect=self.effect, loop=self.loop, title=self.title_text,
                         files=[p.strip() for p in self.paths_text.split("|") if p.strip()])
                cue.register(self.selected, **d)
                self.message = "적용됨: " + self.selected + " · 재생 중인 소리는 다음 재생부터 적용됩니다."
                return True
            except Exception as exc:
                self.message = "입력 오류: " + str(exc)
                return False

        def preview(self):
            if self.apply():
                self.last_preview = cue.preview(self.selected)
                self.message = "미리듣기: " + self.selected if self.last_preview else "음원이 없습니다. 경로를 확인하세요."

        def create(self, duplicate=False):
            try:
                name = self.id_text.strip()
                if name in cue.cues:
                    raise CueError("이미 존재하는 ID입니다.")
                if duplicate and self.selected in cue.cues:
                    d = _cue_copy.deepcopy(cue.cues[self.selected])
                else:
                    d = dict(files=["audio/your_sound.ogg"], title=name)
                cue.register(name, **d)
                self.select(name)
                self.notice("추가됨: " + name + " · 경로를 바꾸고 적용하세요.")
            except Exception as exc:
                self.notice(exc)

        def seek(self):
            try:
                ok = cue.seek(self.last_preview, float(self.seek_text))
                self.notice("위치 변경됨" if ok else "먼저 미리듣기를 실행하세요.")
            except Exception as exc:
                self.notice(exc)

        def save(self):
            try:
                if self.selected in cue.cues and not self.apply():
                    return
                data = cue.document()
                data["mix"] = cue.snapshot()
                path = _cue_os.path.join(cue_user_dir(), "overrides.json")
                cue_atomic_json(path, data)
                self.notice("저장됨: " + path + " · 다음 실행에도 적용됩니다.")
            except Exception as exc:
                self.notice("저장 실패: " + str(exc))

        def reload(self, original=False):
            if cue_reload(use_overrides=not original):
                if self.selected not in cue.cues:
                    self.selected = sorted(cue.cues)[0] if cue.cues else ""
                if self.selected:
                    self.select(self.selected)
                self.notice("원본 등록표를 읽었습니다." if original else "저장된 설정을 읽었습니다.")
            else:
                self.notice("읽기 실패. 로그에서 이유를 확인하세요.")

        def scan(self):
            files = sorted(p for p in renpy.list_files() if p.startswith("audio/") and p.lower().endswith((".ogg", ".opus", ".wav", ".mp3", ".flac", ".mp2")))
            known = {p for d in cue.cues.values() for p in d["files"] + d["fallback"]}
            added = 0
            for p in files:
                if p in known:
                    continue
                name = "import." + p[6:].rsplit(".", 1)[0].replace("/", ".").replace(" ", "_")
                root, i = name, 2
                while name in cue.cues:
                    name = root + "_" + str(i)
                    i += 1
                cue.register(name, files=[p], title=_cue_os.path.basename(p), tags=["import"])
                added += 1
            self.notice("미등록 음원 %d개를 CUE로 추가했습니다. 설정 저장으로 보관하세요." % added)

        def add_sheet(self):
            try:
                at = float(self.delay_text)
                if at < 0 or not __import__("math").isfinite(at):
                    raise CueError("시각은 0 이상의 숫자입니다.")
                if self.selected not in cue.cues:
                    raise CueError("CUE를 선택하세요.")
                self.sheet.append(dict(at=at, cue=self.selected))
                self.sheet.sort(key=lambda r: r["at"])
                self.notice("큐 시트에 추가됨")
            except Exception as exc:
                self.notice(exc)

        def play_sheet(self):
            try:
                if cue.transport_pause_at is not None:
                    cue.resume_all()
                cue.sequence(self.sheet, group="studio_sheet")
                self.sheet_origin = cue.now()
                self.notice("큐 시트 실행 중 · 본편 버스에서 재생합니다.")
            except Exception as exc:
                self.notice(exc)

        def export(self):
            try:
                root = cue_user_dir()
                cue_atomic_json(_cue_os.path.join(root, "cues.json"), cue.document())
                cue_atomic_json(_cue_os.path.join(root, "mix.json"), cue.snapshot())
                cue_atomic_json(_cue_os.path.join(root, "sheet.json"), dict(schema=1, steps=self.sheet))
                with open(_cue_os.path.join(root, "cue_log.csv"), "w", encoding="utf-8-sig", newline="") as f:
                    w = _cue_csv.DictWriter(f, fieldnames=["time", "kind", "cue", "handle", "message"])
                    w.writeheader()
                    w.writerows(cue.history)
                with open(_cue_os.path.join(root, "sheet.rpy.txt"), "w", encoding="utf-8") as f:
                    f.write("# 대본에 붙여 넣으세요.\n$ cue.sequence(" + repr(self.sheet) + ", group='scene')\n")
                self.notice("내보내기 완료: " + root)
            except Exception as exc:
                self.notice("내보내기 실패: " + str(exc))

        def check(self):
            report = cue.validate()
            missing = sum(r["status"] == "MISSING" for r in report)
            fallback = sum(r["status"] == "FALLBACK" for r in report)
            self.notice("검사: %d CUE · 누락 %d · 대체/부분 누락 %d" % (len(report), missing, fallback))

        def toggle_pause(self):
            if cue.transport_pause_at is None:
                cue.pause_all()
            else:
                cue.resume_all()

    cue_studio = MiaCueStudio()
    cue_reload()
    config.start_callbacks.append(cue_warmup)
    config.periodic_callbacks.append(cue_tick)
    config.after_load_callbacks.append(cue_after_load)
    config.overlay_screens.append("mia_cue_hotkey")

screen mia_cue_hotkey():
    if config.developer:
        key "K_F8" action Show("mia_cue_studio")

style cue_text is default:
    font "mia"
    size 20
    color "#eeeeee"
style cue_label is cue_text:
    size 17
    color "#bbbbbb"
style cue_button is button:
    background Solid("#303030")
    hover_background Solid("#555555")
    selected_background Solid("#666666")
    padding (12, 7)
style cue_button_text is cue_text:
    size 18
    hover_color "#ffffff"
    selected_color "#ffffff"
style cue_input is input:
    font "mia"
    size 19
    color "#ffffff"
style cue_frame is frame:
    background Solid("#1c1c1c")
    padding (16, 12)
style cue_vscrollbar is vscrollbar:
    base_bar Solid("#383838")
    thumb Solid("#bbbbbb")
    xsize 12

style cue_bar is bar:
    left_bar Solid("#cccccc")
    right_bar Solid("#454545")
    thumb Solid("#ffffff")
    thumb_offset 5
    ysize 18

screen cue_edit_field(label, attr):
    hbox:
        spacing 12
        text label style "cue_label" xsize 135
        $ field_value = FieldInputValue(cue_studio, attr, default=False)
        button:
            background Solid("#333333")
            hover_background Solid("#444444")
            xfill True
            padding (8, 4)
            action field_value.Toggle()
            input value field_value style "cue_input" length 500

screen mia_cue_studio():
    style_prefix "cue"
    modal True
    zorder 500
    default tab = "library"
    default search = ""
    default bus_filter = "all"
    on "show" action Function(cue_studio.opened)
    on "hide" action Function(cue_studio.closed)
    key "K_F8" action Function(cue_studio.close)
    key "K_ESCAPE" action Function(cue_studio.close)
    timer 0.2 repeat True action Function(renpy.restart_interaction)
    add Solid("#101010")
    vbox:
        xfill True
        yfill True
        spacing 10
        frame:
            style "cue_frame"
            xfill True
            hbox:
                spacing 12
                text "MIA / CUE AUDIO DESK" style "cue_text" yalign 0.5
                textbutton "라이브러리" style "cue_button" selected tab == "library" action SetScreenVariable("tab", "library")
                textbutton "믹서" style "cue_button" selected tab == "mixer" action SetScreenVariable("tab", "mixer")
                textbutton "공간" style "cue_button" selected tab == "space" action SetScreenVariable("tab", "space")
                textbutton "큐 시트" style "cue_button" selected tab == "sheet" action SetScreenVariable("tab", "sheet")
                textbutton "상태 / 로그" style "cue_button" selected tab == "log" action SetScreenVariable("tab", "log")
                textbutton "닫기 · F8" style "cue_button" action Function(cue_studio.close)
        hbox:
            spacing 8
            xalign 0.02
            textbutton "모두 정지" style "cue_button" action Function(cue.stop_all)
            textbutton ("계속 재생" if cue.transport_pause_at is not None else "모두 일시정지") style "cue_button" action Function(cue_studio.toggle_pause)
            textbutton "설정 저장" style "cue_button" action Function(cue_studio.save)
            textbutton "설정 재로드" style "cue_button" action Function(cue_studio.reload)
            textbutton "파일 검사" style "cue_button" action Function(cue_studio.check)
            textbutton "내보내기" style "cue_button" action Function(cue_studio.export)
            textbutton "이벤트 · F9" style "cue_button" action [Function(cue_studio.close), Show("mia_event_desk")]
        frame:
            style "cue_frame"
            xfill True
            ysize (config.screen_height - 230)
            if tab == "library":
                hbox:
                    spacing 20
                    vbox:
                        xsize int(config.screen_width * 0.31)
                        spacing 10
                        text "검색 · ID / 제목 / 태그" style "cue_label"
                        frame:
                            background Solid("#333333")
                            xfill True
                            padding (8, 6)
                            input value ScreenVariableInputValue("search") style "cue_input" length 100
                        for group in (("all", "music", "ambience", "foley"), ("sfx", "bell", "voice", "ui")):
                            hbox:
                                spacing 6
                                for b in group:
                                    textbutton b style "cue_button" text_size 14 selected bus_filter == b action SetScreenVariable("bus_filter", b)
                        viewport:
                            mousewheel True
                            draggable True
                            scrollbars "vertical"
                            ysize (config.screen_height - 455)
                            vbox:
                                spacing 4
                                for cid, definition in sorted(cue.cues.items()):
                                    if (bus_filter == "all" or definition["bus"] == bus_filter) and (not search or search.lower() in (cid + " " + definition["title"] + " " + " ".join(definition["tags"])).lower()):
                                        $ flag = "OK" if cue.available(cid) else "없음"
                                        textbutton ("[" + flag + "] " + cid) substitute False style "cue_button" selected cue_studio.selected == cid action Function(cue_studio.select, cid) xfill True
                        textbutton "폴더에서 음원 등록" style "cue_button" action Function(cue_studio.scan)
                    viewport:
                        mousewheel True
                        scrollbars "vertical"
                        ysize (config.screen_height - 254)
                        xfill True
                        vbox:
                            spacing 8
                            text cue_studio.selected substitute False style "cue_text"
                            hbox:
                                spacing 8
                                textbutton "적용" style "cue_button" action Function(cue_studio.apply)
                                textbutton "미리듣기" style "cue_button" action Function(cue_studio.preview)
                                textbutton "미리듣기 정지" style "cue_button" action Function(cue.stop, "preview", fadeout=0)
                                textbutton "원본 읽기" style "cue_button" action Function(cue_studio.reload, original=True)
                            use cue_edit_field("표시 이름", "title_text")
                            use cue_edit_field("경로 · 여러 개는 |", "paths_text")
                            hbox:
                                spacing 5
                                text "버스" style "cue_label" yalign 0.5
                                for b in ("music", "ambience", "foley", "sfx", "bell", "voice", "ui"):
                                    textbutton b style "cue_button" selected cue_studio.bus == b action SetField(cue_studio, "bus", b)
                            use cue_edit_field("음량 · 0~1", "gain_text")
                            use cue_edit_field("좌우 · -1~1", "pan_text")
                            use cue_edit_field("페이드인 · 초", "fadein_text")
                            use cue_edit_field("페이드아웃 · 초", "fadeout_text")
                            use cue_edit_field("시작 · 초", "start_text")
                            use cue_edit_field("끝 · 빈칸=전체", "end_text")
                            use cue_edit_field("반복 시작 · 초", "loop_start_text")
                            hbox:
                                spacing 7
                                textbutton ("반복: 켜짐" if cue_studio.loop else "반복: 꺼짐") style "cue_button" action ToggleField(cue_studio, "loop")
                            for effects in (EFFECTS[:4], EFFECTS[4:]):
                                hbox:
                                    spacing 7
                                    for effect in effects:
                                        textbutton effect style "cue_button" selected cue_studio.effect == effect action SetField(cue_studio, "effect", effect)
                            use cue_edit_field("미리듣기 위치 · 초", "seek_text")
                            textbutton "미리듣기 위치 이동" style "cue_button" action Function(cue_studio.seek)
                            text ("대본: $ cue.play(" + repr(cue_studio.selected) + ")") substitute False style "cue_label"
                            use cue_edit_field("새 CUE ID", "id_text")
                            hbox:
                                spacing 8
                                textbutton "새로 등록" style "cue_button" action Function(cue_studio.create)
                                textbutton "선택 항목 복제" style "cue_button" action Function(cue_studio.create, duplicate=True)
            elif tab == "mixer":
                viewport:
                    mousewheel True
                    scrollbars "vertical"
                    ysize (config.screen_height - 254)
                    vbox:
                        spacing 20
                        text "마스터 및 버스 · 실제 출력에는 게임 환경설정 음량도 곱해집니다." style "cue_label"
                        hbox:
                            spacing 20
                            text ("MASTER %d%%" % round(cue.master * 100)) style "cue_text" xsize 220
                            bar value FieldValue(cue, "master", range=1.0, action=Function(cue._mix, 0.05)) style "cue_bar" xsize 420
                        hbox:
                            spacing 20
                            text ("공간 / 긴장  %d%%" % round(cue.tension * 100)) style "cue_text" xsize 220
                            bar value FieldValue(cue, "tension", range=1.0, action=Function(cue.set_tension, seconds=0.15)) style "cue_bar" xsize 420
                        for bus in BUS_LAYOUT:
                            $ mix = cue.buses[bus]
                            vbox:
                                spacing 8
                                hbox:
                                    spacing 14
                                    text ("%s  %d%%" % (bus, round(mix["gain"] * 100))) style "cue_text" xsize 180
                                    bar value DictValue(mix, "gain", range=1.0, action=Function(cue._mix, 0.05)) style "cue_bar" xsize 360
                                    textbutton ("MUTE: ON" if mix["mute"] else "MUTE: OFF") style "cue_button" action Function(cue.set_bus, bus, mute=not mix["mute"])
                                    textbutton ("SOLO: ON" if mix["solo"] else "SOLO: OFF") style "cue_button" action Function(cue.set_bus, bus, solo=not mix["solo"])
                                hbox:
                                    spacing 8
                                    text "음색" style "cue_label" xsize 180
                                    for fx in EFFECTS:
                                        textbutton fx style "cue_button" text_size 15 selected mix["effect"] == fx action Function(cue.set_bus, bus, effect=fx)
                        text "장면 팔레트 · 본편 버스에 즉시 적용" style "cue_label"
                        hbox:
                            spacing 8
                            for name in cue.scenes:
                                textbutton name style "cue_button" selected cue.scene_name == name action Function(cue.scene, name)
                        hbox:
                            spacing 12
                            textbutton "진입 시 믹스로 복원" style "cue_button" action Function(cue.restore, cue_studio.return_mix)
                            textbutton "음악 줄이기 · 3초" style "cue_button" action Function(cue.duck, "studio", duration=3.0)
                            textbutton "수동 덕킹 해제" style "cue_button" action Function(cue.unduck, "studio")
                        text "preview는 SOLO에서 제외됩니다. 상태 수치는 PCM 레벨 미터가 아닌 설정 게인입니다." style "cue_label"
            elif tab == "space":
                viewport:
                    scrollbars "vertical"
                    mousewheel True
                    ysize (config.screen_height - 254)
                    vbox:
                        spacing 18
                        text "장소를 고르고, 음악을 끈 채 물체와 방의 울림을 들어보세요." style "cue_text"
                        hbox:
                            spacing 12
                            for title, name in (("부엌", "memory"), ("연구실", "lab"), ("긴 복도", "corridor"), ("에덴 지하", "eden"), ("닫힌 방화문", "tail")):
                                textbutton title style "cue_button" selected cue.scene_name == name action Function(cue.scene, name)
                            textbutton "음악 끄기" style "cue_button" action Function(mia_event_mute_music)
                        hbox:
                            spacing 18
                            text ("공간의 긴장  %d%%" % round(cue.tension * 100)) style "cue_text" xsize 220
                            bar value FieldValue(cue, "tension", range=1.0, action=Function(cue.set_tension, seconds=0.15)) style "cue_bar" xsize 420
                        text "거리 · 같은 타일 발걸음을 가까이 / 문 너머에서 비교" style "cue_label"
                        hbox:
                            spacing 12
                            textbutton "가까운 발걸음" style "cue_button" action Function(cue.place, "space.step", distance=1, pan=-0.12, gain=0.6)
                            textbutton "먼 발걸음" style "cue_button" action Function(cue.place, "space.step", distance=8, pan=0.18, gain=0.6, room="muffled")
                        text "같은 종, 다른 방 · 미리듣기 채널에서 비교" style "cue_label"
                        hbox:
                            spacing 12
                            for title, name in (("작은 방", "small_room"), ("연구실", "lab"), ("긴 복도", "corridor"), ("넓은 지하", "chamber")):
                                textbutton title style "cue_button" action Function(cue.preview, "space.bell_" + name)
                        text "현재 공간 레이어" style "cue_label"
                        for handle, row in cue.layers.items():
                            text (row["cue"] + " · " + cue.cues[row["cue"]]["title"]) substitute False style "cue_label"
                        if hasattr(store, "evt"):
                            for event_row in evt.status():
                                text ("이벤트: %s · %d voices" % (event_row["event"], event_row["voices"])) substitute False style "cue_label"
                        text "긴장은 배경의 기계 맥동과 금속음을 섞는 비율입니다. 부엌의 조리음과 냉장고는 일정하게 유지됩니다." style "cue_label"
            elif tab == "sheet":
                hbox:
                    spacing 30
                    vbox:
                        xsize int(config.screen_width * 0.38)
                        spacing 12
                        text ("현재 선택: " + cue_studio.selected) substitute False style "cue_text"
                        text "라이브러리에서 CUE를 고른 뒤 시작 기준 시각을 넣으세요." style "cue_label"
                        use cue_edit_field("시작 기준 · 초", "delay_text")
                        textbutton "큐 시트에 추가" style "cue_button" action Function(cue_studio.add_sheet)
                        textbutton "처음부터 실행" style "cue_button" action Function(cue_studio.play_sheet)
                        textbutton "예약 취소" style "cue_button" action Function(cue.cancel, "studio_sheet")
                        textbutton "시트 비우기" style "cue_button" action SetField(cue_studio, "sheet", [])
                        text "예약 취소는 이미 울리는 소리를 끊지 않습니다. 전체 중단은 ‘모두 정지’." style "cue_label"
                        if cue_studio.sheet_origin is not None:
                            text ("큐 시트 경과 %.1f초" % (cue.now() - cue_studio.sheet_origin)) style "cue_text"
                    viewport:
                        scrollbars "vertical"
                        mousewheel True
                        ysize (config.screen_height - 254)
                        vbox:
                            spacing 10
                            for i, row in enumerate(cue_studio.sheet):
                                hbox:
                                    spacing 15
                                    text ("%7.2fs  %s" % (row["at"], row["cue"])) substitute False style "cue_text" xsize 420
                                    textbutton "삭제" style "cue_button" action Function(cue_studio.sheet.pop, i)
            else:
                viewport:
                    scrollbars "vertical"
                    mousewheel True
                    ysize (config.screen_height - 254)
                    vbox:
                        spacing 10
                        text ("장면 %s · 재생 %d · 예약 %d · 오류/누락 누계 %d" % (cue.scene_name or "없음", len(cue.active), len(cue.events), cue.issue_count)) style "cue_text"
                        for row in cue.status():
                            hbox:
                                spacing 12
                                text ("#%s  %s / %s  |  %s초  |  게인 %.3f%s" % (row["handle"], row["bus"], row["id"], "?" if row["position"] is None else "%.2f" % row["position"], row["gain"], " · PAUSED" if row["paused"] else "")) substitute False style "cue_label" xsize int(config.screen_width * 0.78)
                                textbutton "정지" style "cue_button" action Function(cue.stop, row["handle"])
                        text "최근 기록 · 최대 250건" style "cue_text"
                        for row in reversed(list(cue.history)[-60:]):
                            text ("%.2f [%s] %s  %s" % (row["time"], row["kind"], row["cue"], row["message"])) substitute False style "cue_label"
        frame:
            style "cue_frame"
            xfill True
            vbox:
                spacing 3
                text cue_studio.message substitute False style "cue_label"
                text "개발실이 열려 있는 동안 본편 절단 타이머는 멈춥니다. 음향과 큐 시트는 계속 작동합니다." style "cue_label" size 15
