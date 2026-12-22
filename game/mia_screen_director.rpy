## MIA SCREEN DIRECTOR / F10 — player presentation and local authoring.
init -8 python:
    import copy as _screen_copy
    _dir_mod = mia_import("mia_cue.director")
    if _dir_mod is not None:
        from mia_cue.director import DirectorDocument, SCENES as SCREEN_SCENES, RANGES as SCREEN_RANGES, DEFAULTS as _SCREEN_DEFAULTS
    else:   ## 화면 감독 모듈이 없으면 모든 장면을 기본 화면으로 (game/mia_fallback.rpy)
        DirectorDocument, SCREEN_SCENES, SCREEN_RANGES = MiaFallbackDirectorDocument, MIA_DIRECTOR_SCENES, {}
        _SCREEN_DEFAULTS = MIA_DIRECTOR_DEFAULTS

    class MiaScreenDirector:
        def __init__(self):
            self.model = DirectorDocument()
            self.scene_name = "prologue"
            self.editor_open = False
            self.tab = "layout"
            self.asset_field = "background"
            self.guides = True
            self.preview_choice = False
            self.message = "장면을 고르고 화면을 조절하세요. F10으로 본편에 돌아갑니다."
            self.images = []
            self.sample_who = "MIA"
            self.sample_what = "좋은 아침입니다.\n본교는 모든 학생의 가능성을 존중합니다."
            self.load_initial()

        @property
        def current(self):
            ## 선택지·대사창·시계가 모두 이 값을 읽는다. 설정이 깨져 키가 빠져 있어도
            ## 화면이 안 그려져 선택지 앞에서 멈추지 않게, 언제나 기본값 위에 덮어 쓴 것을 돌려준다.
            try:
                scene = self.model.document["scenes"][self.scene_name]
                if scene.keys() >= _SCREEN_DEFAULTS.keys():
                    return scene
                return dict(_SCREEN_DEFAULTS, **scene)
            except Exception:
                return dict(_SCREEN_DEFAULTS)

        @property
        def settings(self):
            return self.model.settings

        def user_path(self):
            return _cue_os.path.join(config.savedir, "mia_screen_director", "director.json")

        def load_initial(self):
            try:
                if renpy.loadable("mia_director/director.json"):
                    with renpy.file("mia_director/director.json") as f:
                        self.model = DirectorDocument(_cue_json.loads(f.read().decode("utf-8-sig")))
                if config.developer and _cue_os.path.exists(self.user_path()):
                    with open(self.user_path(), encoding="utf-8") as f:
                        self.model = DirectorDocument(_cue_json.load(f))
            except Exception as exc:
                self.message = "화면 설정 읽기 실패. 기본 화면 사용: " + str(exc)

        def begin(self):
            self.scene_name = "prologue"
            store.quick_menu = self.current["quick_menu"]
            renpy.show_screen("mia_director_backdrop")

        def scene(self, name):
            if name in self.model.document["scenes"]:
                self.scene_name = name
                store.quick_menu = self.current["quick_menu"]
                renpy.show_screen("mia_director_backdrop")

        def open(self):
            if not config.developer or self.editor_open:
                return
            if renpy.get_screen("mia_cue_studio") or renpy.get_screen("mia_event_desk"):
                return
            self.editor_open = True
            self.model.selected = self.scene_name
            self.scan()
            cue_studio.opened()
            renpy.show_screen("mia_screen_director")
            renpy.restart_interaction()

        def close(self):
            if self.editor_open:
                self.editor_open = False
                cue_studio.closed()
            renpy.hide_screen("mia_screen_director")
            renpy.restart_interaction()

        def select(self, key):
            self.model.selected = key
            self.message = "편집 중: " + dict(SCREEN_SCENES)[key] + " · 본편 장면은 이동하지 않습니다."

        def adjust(self, key, delta):
            self.set(key, self.settings[key] + delta)

        def set(self, key, value):
            try:
                self.model.set(key, value)
                store.quick_menu = self.current["quick_menu"]
                self.message = "화면 설정 변경 · 저장 전"
            except Exception as exc:
                self.message = str(exc)

        def toggle(self, key):
            self.set(key, not self.settings[key])

        def scan(self):
            self.images = sorted(p for p in renpy.list_files()
                                 if p.lower().endswith((".png", ".jpg", ".jpeg", ".webp"))
                                 and not p.startswith(("gui/", "tl/")))
            return self.images

        def save(self):
            try:
                cue_atomic_json(self.user_path(), self.model.document)
                self.model.mark_clean()
                self.message = "이 PC의 개발 설정 저장 완료. 배포에는 JSON 내보내기를 사용하세요."
            except Exception as exc:
                self.message = "저장 실패: " + str(exc)

        def export(self):
            try:
                path = _cue_os.path.join(config.savedir, "mia_screen_director", "export", "director.json")
                cue_atomic_json(path, self.model.document)
                self.message = "내보냄: " + path + " → game/mia_director/director.json"
            except Exception as exc:
                self.message = "내보내기 실패: " + str(exc)

        def reload_source(self):
            try:
                with renpy.file("mia_director/director.json") as f:
                    self.model.load(_cue_json.loads(f.read().decode("utf-8-sig")))
                self.message = "배포 원본을 다시 읽었습니다. 실행 취소로 복구할 수 있습니다."
            except Exception as exc:
                self.message = "원본 읽기 실패: " + str(exc)

        def image_ok(self, path):
            return bool(path and renpy.loadable(path))

    screen_director = MiaScreenDirector()

    def mia_director_choice_timeout(deadline):
        if _mia_cue_tool_open is None and mia_elapsed() >= deadline:
            renpy.end_interaction(-1)

    config.overlay_screens.append("mia_director_hotkey")

    def mia_director_sync_menu():
        store.quick_menu = screen_director.current["quick_menu"]
    config.interact_callbacks.append(mia_director_sync_menu)

init 90 python:
    for _screen_character in (mia, unk, stu, haruka, admin, meea, meea_v, prof, eve, d, sy):
        _screen_character.screen = "mia_director_say"
        _screen_character.who_args.pop("color", None)
        _screen_character.what_args.pop("color", None)

screen mia_director_hotkey():
    zorder 600
    if config.developer and not screen_director.editor_open:
        key "K_F10" action Function(screen_director.open)

screen mia_director_background_content(s, width=None, height=None):
    $ width = width or config.screen_width
    $ height = height or config.screen_height
    add Solid("#000000")
    if screen_director.image_ok(s["background"]):
        add s["background"] xysize (width, height) fit s["fit"] xalign .5 yalign .5
    if s["dim"] > 0:
        add Solid("#000000") alpha s["dim"]
    if screen_director.image_ok(s["overlay"]):
        add s["overlay"] xysize (width, height) fit s["fit"] alpha s["overlay_opacity"]

screen mia_director_backdrop():
    zorder -100
    if part_start is not None:
        use mia_director_background_content(screen_director.current)

screen mia_director_say(who, what):
    $ s = screen_director.current
    zorder 1
    fixed:
        xpos int(s["dialogue_x"] * config.screen_width)
        ypos int(s["dialogue_y"] * config.screen_height)
        xysize (int(s["dialogue_w"] * config.screen_width), int(s["dialogue_h"] * config.screen_height))
        add Solid(s["box_color"]) alpha (max(s["box_opacity"], 0.9) if persistent.mia_box_dark else s["box_opacity"])
        use mia_flow_line(s)
        if who is not None and s["show_name"]:
            text who id "who" font "mia" size s["name_size"] color s["name_color"] xpos s["padding"] ypos 8
        text what id "what" font "mia" size int(s["text_size"] * (persistent.mia_text_scale or 1.0)) color s["text_color"] xpos s["padding"] ypos (s["name_size"] + 19 if who is not None and s["show_name"] else 16) xsize max(80, int(s["dialogue_w"] * config.screen_width) - 2*s["padding"]) line_spacing s["line_spacing"]

screen mia_director_preview(s, width, height):
    $ scale = float(width) / config.screen_width
    use mia_director_background_content(s, width, height)
    if s["show_clock"]:
        text "00:17" font "mia" size max(8, int(s["clock_size"]*scale)) color s["clock_color"] xalign s["clock_x"] yalign s["clock_y"]
    fixed:
        xpos int(s["dialogue_x"] * width)
        ypos int(s["dialogue_y"] * height)
        xysize (int(s["dialogue_w"] * width), int(s["dialogue_h"] * height))
        add Solid(s["box_color"]) alpha s["box_opacity"]
        if screen_director.guides:
            add Solid("#dddddd") ysize 1
            add Solid("#dddddd") xsize 1
        if s["show_name"]:
            text screen_director.sample_who font "mia" size max(8, int(s["name_size"]*scale)) color s["name_color"] xpos int(s["padding"]*scale) ypos int(8*scale)
        text screen_director.sample_what font "mia" size max(8, int(s["text_size"]*scale)) color s["text_color"] xpos int(s["padding"]*scale) ypos int((s["name_size"] + 19 if s["show_name"] else 16)*scale) xsize max(80, int(s["dialogue_w"] * width) - int(2*s["padding"]*scale)) line_spacing int(s["line_spacing"]*scale)
    if screen_director.preview_choice:
        vbox:
            xalign s["choice_x"]
            yalign s["choice_y"]
            spacing int(s["choice_spacing"]*scale)
            text "손을 뻗는다" font "mia" size max(8, int(s["choice_size"]*scale)) color "#eeeeee" xalign .5
            text "가만히 있는다" font "mia" size max(8, int(s["choice_size"]*scale)) color "#eeeeee" xalign .5

style director_text is default:
    font "mia"
    size 17
    color "#eeeeee"
style director_small is director_text:
    size 14
    color "#aaaaaa"
style director_title is director_text:
    size 24
style director_button is button:
    xminimum 0
    yminimum 0
    xmargin 0
    ymargin 0
    background Solid("#282c2e")
    hover_background Solid("#41474a")
    selected_background Solid("#646c70")
    padding (10, 7)
style director_button_text is director_text:
    size 16
    hover_color "#ffffff"
style director_frame is frame:
    xminimum 0
    yminimum 0
    xmargin 0
    ymargin 0
    background Solid("#171a1c")
    padding (12, 12)

screen mia_director_number(title, field, step, percent=False):
    hbox:
        xfill True
        spacing 5
        text title style "director_small" xsize 116 yalign .5
        textbutton "−" style "director_button" action Function(screen_director.adjust, field, -step)
        text ("%d%%" % round(screen_director.settings[field]*100) if percent else str(screen_director.settings[field])) style "director_text" xsize 52 xalign .5 yalign .5
        textbutton "+" style "director_button" action Function(screen_director.adjust, field, step)

screen mia_director_switch(title, field):
    textbutton (title + ("  켜짐" if screen_director.settings[field] else "  꺼짐")) style "director_button" selected screen_director.settings[field] action Function(screen_director.toggle, field) xfill True

screen mia_screen_director():
    modal True
    zorder 530
    $ s = screen_director.settings
    $ center_w = config.screen_width - 518
    $ preview_w = center_w - 24
    $ preview_h = int(preview_w * config.screen_height / config.screen_width)
    key "K_F10" action Function(screen_director.close)
    key "K_ESCAPE" action Function(screen_director.close)
    key "K_F8" action NullAction()
    key "K_F9" action NullAction()
    add Solid("#0d0f10")
    hbox:
        pos (16, 12)
        spacing 8
        text "MIA / SCREEN DIRECTOR" style "director_title" xsize (config.screen_width - 680) yalign .5
        textbutton "실행 취소" style "director_button" action Function(screen_director.model.undo)
        textbutton "복원" style "director_button" action Function(screen_director.model.redo)
        textbutton "PC 저장" style "director_button" action Function(screen_director.save)
        textbutton "JSON 내보내기" style "director_button" action Function(screen_director.export)
        textbutton "닫기 · F10" style "director_button" action Function(screen_director.close)
    frame:
        style "director_frame"
        pos (12, 64)
        anchor (0., 0.)
        xysize (178, config.screen_height - 120)
        viewport:
            xysize (154, config.screen_height - 144)
            mousewheel True
            draggable True
            vbox:
                spacing 8
                text "SCENE BOOK" style "director_small"
                for key, title in SCREEN_SCENES:
                    textbutton title style "director_button" xsize 154 selected screen_director.model.selected == key action Function(screen_director.select, key)
                null height 8
                text "장면 프리셋" style "director_small"
                for key, title in (("quiet", "정적"), ("readable", "가독성"), ("system", "시스템 문구"), ("default", "기본 화면")):
                    textbutton title style "director_button" xsize 154 action Function(screen_director.model.preset, key)
    frame:
        style "director_frame"
        pos (202, 64)
        anchor (0., 0.)
        xysize (center_w, config.screen_height - 120)
        vbox:
            spacing 10
            text (dict(SCREEN_SCENES)[screen_director.model.selected] + " / 16:9 STAGE") style "director_small"
            fixed:
                id "director_stage"
                xysize (preview_w, preview_h)
                use mia_director_preview(s, preview_w, preview_h)
            hbox:
                spacing 8
                textbutton "경계선" style "director_button" selected screen_director.guides action ToggleField(screen_director, "guides")
                textbutton "선택지 미리보기" style "director_button" selected screen_director.preview_choice action ToggleField(screen_director, "preview_choice")
            text "장면 선택은 편집 대상만 변경합니다." style "director_small"
            text ("변경 사항 있음 · 저장 전" if screen_director.model.dirty else "저장된 설정") style "director_small"
    frame:
        style "director_frame"
        id "director_inspector"
        pos (214 + center_w, 64)
        anchor (0., 0.)
        xysize (292, config.screen_height - 120)
        vbox:
            spacing 10
            hbox:
                spacing 5
                for key, title in (("layout", "배치"), ("text", "문자"), ("scene", "배경"), ("ai", "AI")):
                    textbutton title style "director_button" selected screen_director.tab == key action SetField(screen_director, "tab", key)
            viewport:
                xsize 264
                mousewheel True
                draggable True
                scrollbars "vertical"
                ysize (config.screen_height - 216)
                vbox:
                    spacing 10
                    if screen_director.tab == "layout":
                        text "DIALOGUE BOX" style "director_small"
                        use mia_director_number("왼쪽 위치", "dialogue_x", .01, True)
                        use mia_director_number("위쪽 위치", "dialogue_y", .01, True)
                        use mia_director_number("너비", "dialogue_w", .01, True)
                        use mia_director_number("높이", "dialogue_h", .01, True)
                        use mia_director_number("내부 여백", "padding", 2)
                        use mia_director_number("배경 불투명도", "box_opacity", .05, True)
                        text "CLOCK / CHOICE" style "director_small"
                        use mia_director_switch("시계 표시", "show_clock")
                        use mia_director_number("시계 가로", "clock_x", .01, True)
                        use mia_director_number("시계 세로", "clock_y", .01, True)
                        use mia_director_number("선택지 가로", "choice_x", .01, True)
                        use mia_director_number("선택지 세로", "choice_y", .01, True)
                        use mia_director_number("선택지 간격", "choice_spacing", 2)
                    elif screen_director.tab == "text":
                        use mia_director_number("본문 크기", "text_size", 2)
                        use mia_director_number("이름 크기", "name_size", 2)
                        use mia_director_number("줄 간격", "line_spacing", 2)
                        use mia_director_number("시계 크기", "clock_size", 2)
                        use mia_director_number("선택지 크기", "choice_size", 2)
                        use mia_director_switch("이름 표시", "show_name")
                        use mia_director_switch("빠른 메뉴", "quick_menu")
                        for field, title in (("text_color", "본문 색"), ("name_color", "이름 색"), ("clock_color", "시계 색"), ("box_color", "대사창 색")):
                            text title style "director_small"
                            hbox:
                                spacing 4
                                for color in ("#FFFFFF", "#DDDDDD", "#999999", "#101010"):
                                    button:
                                        xysize (48, 27)
                                        background Solid(color)
                                        action Function(screen_director.set, field, color)
                    elif screen_director.tab == "scene":
                        hbox:
                            spacing 5
                            textbutton "배경" style "director_button" selected screen_director.asset_field == "background" action SetField(screen_director, "asset_field", "background")
                            textbutton "겹침 이미지" style "director_button" selected screen_director.asset_field == "overlay" action SetField(screen_director, "asset_field", "overlay")
                        text s[screen_director.asset_field] or "이미지 없음 / 검은 배경" style "director_small" xmaximum 245
                        textbutton "이미지 해제" style "director_button" action Function(screen_director.set, screen_director.asset_field, "")
                        use mia_director_number("배경 어둡게", "dim", .05, True)
                        use mia_director_number("겹침 불투명도", "overlay_opacity", .05, True)
                        textbutton ("맞춤: " + s["fit"]) style "director_button" action Function(screen_director.set, "fit", "contain" if s["fit"] == "cover" else "cover")
                        text "game/images 에 이미지를 넣고\n목록 새로고침을 누르세요." style "director_small"
                        textbutton "목록 새로고침" style "director_button" action Function(screen_director.scan)
                        textbutton "배치를 모든 장면에" style "director_button" action Function(screen_director.model.copy_all)
                        textbutton "원본 읽기" style "director_button" action Function(screen_director.reload_source)
                        for path in screen_director.images:
                            textbutton path style "director_button" text_size 13 xmaximum 245 selected s[screen_director.asset_field] == path action Function(screen_director.set, screen_director.asset_field, path)
                    else:
                        text "EXTERNAL AI CONTROL" style "director_small"
                        text "명령 파일: game/mia_director/actions.json\n외부 AI가 작성한 JSON을 읽습니다." style "director_small" xmaximum 245
                        textbutton "명령 파일 검증" style "director_button" action Function(mia_screen_ai_file, True)
                        textbutton "명령 파일 적용" style "director_button" action Function(mia_screen_ai_file, False)
                        textbutton "현재 상태·규격 내보내기" style "director_button" action Function(mia_screen_ai_export_state)
                        text "검증은 화면을 바꾸지 않습니다.\n적용은 한 번에 실행 취소할 수 있습니다.\n적용 후 PC 저장 또는 JSON 내보내기를 사용하세요." style "director_small" xmaximum 245
    text screen_director.message style "director_small" pos (16, config.screen_height - 33) xmaximum (config.screen_width - 32)
