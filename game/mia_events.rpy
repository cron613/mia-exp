## MIA event layer. F9 is the in-game desk; studio/index.html is the waveform editor.
init -10 python:
    _evt_mod = mia_import("mia_cue.events")
    EventRack = _evt_mod.EventRack if _evt_mod is not None else MiaNull
    PerceptionDirector = _evt_mod.PerceptionDirector if _evt_mod is not None else MiaNull
    evt = EventRack(cue)
    ## events.json 이 깨져 있어도 게임은 켜진다(사건 소리만 빠짐)
    try:
        with renpy.file("audio/events.json") as _event_file:
            evt.load(_cue_json.loads(_event_file.read().decode("utf-8-sig")))
    except Exception as _event_exc:
        mia_log("주의", "사건 소리 설정(events.json)을 읽지 못했어요.", ["%s: %s" % (type(_event_exc).__name__, _event_exc)],
                did="사건 소리 없이 진행해요.", check="game/audio/events.json 이 온전한지 (설정 › 기록 › 「파일 검사」)")
    perception = PerceptionDirector(evt)

    def mia_event_tick():
        try:
            evt.tick()
        except Exception as exc:
            msg = "이벤트 갱신: " + str(exc)
            if not cue.history or cue.history[-1]["message"] != msg:
                cue.log("error", msg)

    class MiaEventDesk:
        def __init__(self):
            self.selected = evt.bank.get("default_demo", "perception.pressure")
            if self.selected not in evt.bank["events"]:
                self.selected = next(iter(evt.bank["events"]), "")
            self.instance = None
            self.message = "이벤트를 고르고 재생하세요. F9는 본편 절단 타이머를 멈춥니다."
        def start(self):
            cue.stop_all(fadeout=0)
            self.instance = evt.start(self.selected, seed=1707)
            self.message = "재생: " + self.selected
        def room(self):
            cue.stop_all(fadeout=0)
            cue.scene("eden", seconds=.8)
            self.instance = perception.overlay
            self.message = "에덴 공간 + 인식 연출 이벤트"
        def close(self):
            cue_studio.closed()
            renpy.hide_screen("mia_event_desk")
            renpy.restart_interaction()
        def save(self):
            try:
                path = _cue_os.path.join(cue_user_dir(), "events.json")
                cue_atomic_json(path, evt.document())
                self.message = "내보냄: " + path + " · 배포 시 game/audio/events.json에 복사하세요."
            except Exception as exc:
                self.message = "내보내기 실패: " + str(exc)
        def reload(self):
            try:
                with renpy.file("audio/events.json") as f:
                    count = evt.load(_cue_json.loads(f.read().decode("utf-8-sig")))
                if self.selected not in evt.bank["events"]:
                    self.selected = next(iter(evt.bank["events"]), "")
                self.message = "%d개 이벤트를 다시 읽었습니다." % count
            except Exception as exc:
                self.message = "이벤트 읽기 실패: " + str(exc)

    def mia_event_mute_music():
        cue.stop("music", fadeout=.3)
        for key in list(evt.instances):
            evt.mute_bus(key, "music")

    event_desk = MiaEventDesk()
    config.periodic_callbacks.append(mia_event_tick)
    config.overlay_screens.append("mia_event_hotkey")

screen mia_event_hotkey():
    if config.developer:
        key "K_F9" action Show("mia_event_desk")

screen mia_event_desk():
    style_prefix "cue"
    modal True
    zorder 510
    on "show" action Function(cue_studio.opened)
    on "hide" action Function(cue_studio.closed)
    key "K_F9" action Function(event_desk.close)
    key "K_ESCAPE" action Function(event_desk.close)
    timer .15 repeat True action Function(renpy.restart_interaction)
    add Solid("#101010")
    vbox:
        spacing 12
        xfill True
        frame:
            style "cue_frame"
            xfill True
            hbox:
                spacing 12
                text "MIA / PERCEPTION EVENTS" style "cue_text" yalign .5
                textbutton "재생" style "cue_button" sensitive event_desk.selected in evt.bank["events"] action Function(event_desk.start)
                textbutton "에덴 공간과 함께" style "cue_button" action Function(event_desk.room)
                textbutton "해제 / 꼬리 남기기" style "cue_button" action Function(evt.stop, event_desk.instance)
                textbutton "전체 정지" style "cue_button" action Function(cue.stop_all)
                textbutton "닫기 · F9" style "cue_button" action Function(event_desk.close)
        frame:
            style "cue_frame"
            xfill True
            ysize (config.screen_height - 190)
            hbox:
                spacing 24
                viewport:
                    scrollbars "vertical"
                    mousewheel True
                    xsize 370
                    ysize (config.screen_height - 214)
                    vbox:
                        spacing 8
                        text "이벤트 뱅크" style "cue_text"
                        for name, definition in evt.bank["events"].items():
                            textbutton definition.get("title", name) style "cue_button" text_size 17 selected event_desk.selected == name action SetField(event_desk, "selected", name) xfill True
                viewport:
                    scrollbars "vertical"
                    mousewheel True
                    xfill True
                    ysize (config.screen_height - 214)
                    vbox:
                        spacing 14
                        text "감정의 결과를 지정하는 수치가 아닌, 소리의 연출 수치입니다." style "cue_label"
                        for name, spec in evt.bank["parameters"].items():
                            if spec.get("scope", "global") == "global":
                                hbox:
                                    spacing 14
                                    text ("%s  %.2f" % (spec.get("label", name), evt.targets[name])) style "cue_text" xsize 240
                                    bar value DictValue(evt.targets, name, range=spec.get("max", 1)-spec.get("min", 0), offset=spec.get("min", 0)) style "cue_bar" xsize 380
                        hbox:
                            spacing 8
                            for label, name in (("안정", "calm"), ("의심", "doubt"), ("접근", "approach"), ("정지", "suspended"), ("해소", "release")):
                                textbutton label style "cue_button" selected perception.state_name == name action Function(perception.state, name)
                        text "현재 실행" style "cue_label"
                        for row in evt.status():
                            text ("#%d  %s  %.2fs  %s  · %d voices" % (row["id"], row["event"], row["position"], row["state"], row["voices"])) substitute False style "cue_label"
                        text "클립 일정" style "cue_label"
                        for clip in evt.bank["events"].get(event_desk.selected, {}).get("clips", []):
                            text ("%5.2fs ~ %5.2fs   %s" % (clip.get("at",0), clip.get("at",0)+clip["duration"], clip.get("cue", " / ".join(clip.get("choices",[]))))) substitute False style "cue_label"
        hbox:
            spacing 12
            textbutton "이벤트 JSON 내보내기" style "cue_button" action Function(event_desk.save)
            textbutton "원본 다시 읽기" style "cue_button" action Function(event_desk.reload)
            text "파형·자동화 편집과 WAV 렌더: studio/index.html" style "cue_label" yalign .5
        text event_desk.message substitute False style "cue_label" xalign .02
