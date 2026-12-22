## MIA 설정 화면 — 템플릿 대신 직접 만든 화면 (screens.rpy의 preferences가 이 화면을 쓴다)
## 화면 · 글자 · 소리 · 넘기기 · 기록 다섯 묶음. 고른 값은 분홍색.
## 게임 전용 설정(번쩍임, 흔들림, 시계, 글자 크기, 대사창, 놀람 소리)은 persistent에 저장되어 다음 실행에도 남는다.

default persistent.mia_no_shake = False
default persistent.mia_hide_clock = False
default persistent.mia_text_scale = 1.0
default persistent.mia_box_dark = False
default persistent.mia_jolt_soft = False
default persistent.mia_lite = True

## ---------- 가벼운 모드: 오래된 노트북·내장 그래픽에서도 버겁지 않게 ----------
##   화면 30프레임 제한, 제목 화면 장식 애니메이션 끔, 울림(리버브) 효과를 끄고 마른 소리로,
##   이미지·화면 캐시를 줄여 메모리 절약. 이야기·소리·선택은 그대로.
init 1 python:
    _mia_menu_transitions = (getattr(config, "enter_transition", None),
                             getattr(config, "exit_transition", None),
                             getattr(config, "intra_transition", None))

    def mia_performance_limits(lite):
        # MIA's text-based screens rarely use more than a few image textures.
        config.image_cache_size_mb = 32 if lite else 64
        config.screen_cache_size = 1 if lite else 2
        config.predict_statements = 8 if lite else 32
        _preferences.gl_framerate = 30 if lite else None
        _preferences.gl_powersave = True
        # Filter replacement creates a new DSP chain and crossfades it.
        # Use a 1% relative deadband with the existing 35 Hz minimum in lite mode.
        evt.cutoff_relative_threshold = 0.01 if lite else 0.0
        # Game-menu transitions don't carry narrative timing.
        config.enter_transition, config.exit_transition, config.intra_transition = ((None, None, None)
            if lite else _mia_menu_transitions)

    # Persistent defaults may not have been applied during early init.
    mia_performance_limits(persistent.mia_lite is not False)

init python:
    def mia_apply_lite():
        mia_performance_limits(bool(persistent.mia_lite))
        try:
            display = getattr(renpy, "display", None)
            cache = getattr(getattr(display, "im", None), "cache", None)
            if cache is not None:
                # Recalculate the limit without evicting the current frame.
                cache.init()
                cache.cleanout()
            channels = [a["channel"] for a in list(cue.active.values()) + list(cue.retiring.values())]
            cue.backend.refresh_effects(channels)
        except Exception as exc:
            cue.log("error", "성능 모드 갱신 실패: %s" % exc)

    config.start_callbacks.append(mia_apply_lite)

init python:
    def mia_shake(kind="h"):
        """화면 흔들림. 설정에서 끄면 흔들지 않는다."""
        if persistent.mia_no_shake:
            return
        renpy.with_statement(vpunch if kind == "v" else hpunch)


## ---------- 소리 설정: 음향 엔진의 버스별 음량 ----------
default persistent.mia_bus = None
default persistent.mia_bus_mute = None
default persistent.mia_sound_preset = "헤드폰"
default persistent.mia_captions = False

init python:
    import time as _mia_st

    MIA_BUSES = [
        # (버스, 이름, 설명, 들어보기 CUE)
        ("bell",     "종소리", "학교 종, 방화문",          "bell.normal"),
        ("ambience", "환경음", "공기, 환기구, 방의 울림",   "amb.lab"),
        ("sfx",      "효과음", "발소리, 전화, 문, 놀람",    "sfx.phone_ring"),
        ("foley",    "사물 소리", "부엌, 기계, 금속",        "space.kitchen_pan"),
        ("music",    "음악",   "기억 속 선율",              "music.memory"),
    ]
    MIA_BUS_DEFAULT = {"bell": 0.9, "ambience": 0.85, "sfx": 1.0, "foley": 0.9, "music": 0.7}
    MIA_SOUND_PRESETS = {
        "헤드폰": (dict(bell=0.9, ambience=0.85, sfx=1.0, foley=0.9, music=0.7), False),
        "스피커": (dict(bell=0.8, ambience=1.0, sfx=0.9, foley=1.0, music=0.8), False),
        "조용히": (dict(bell=0.55, ambience=0.6, sfx=0.6, foley=0.55, music=0.45), True),
    }

    def mia_bus_values():
        # is None 이 아니라 isinstance 로: 타이틀 화면의 "설정"은 mia_self_repair(start_callback)보다
        # 먼저 열릴 수 있어, 깨진 값이 dict 가 아닌 것(글자 등)으로 와도 여기서 바로 고친다.
        if not isinstance(persistent.mia_bus, dict):
            persistent.mia_bus = dict(MIA_BUS_DEFAULT)
        for k, v in MIA_BUS_DEFAULT.items():
            persistent.mia_bus.setdefault(k, v)
        return persistent.mia_bus

    def mia_bus_muted():
        if not isinstance(persistent.mia_bus_mute, dict):
            persistent.mia_bus_mute = {}
        return persistent.mia_bus_mute

    def mia_apply_bus():
        try:
            muted = mia_bus_muted()
            for bus, gain in mia_bus_values().items():
                cue.set_bus(bus, gain=max(0.0, min(1.0, float(gain))), mute=bool(muted.get(bus, False)), seconds=0.05)
        except Exception:
            pass

    def mia_toggle_mute(bus):
        m = mia_bus_muted()
        m[bus] = not m.get(bus, False)
        mia_apply_bus()
        renpy.restart_interaction()

    def mia_sound_defaults():
        """소리 설정을 처음 상태로."""
        mia_sound_preset("헤드폰")
        persistent.mia_bus_mute = {}
        persistent.mia_captions = False
        _preferences.audio_when_unfocused = True
        try:
            preferences.set_mute("main", False)
            preferences.set_mixer("main", 1.0)
        except Exception:
            pass
        mia_apply_bus()
        renpy.restart_interaction()

    def mia_bus_changed():
        persistent.mia_sound_preset = "직접 조절"
        mia_apply_bus()

    def mia_sound_preset(name):
        gains, soft = MIA_SOUND_PRESETS[name]
        persistent.mia_bus = dict(gains)
        persistent.mia_jolt_soft = soft
        persistent.mia_sound_preset = name
        mia_apply_bus()
        renpy.restart_interaction()

    ## 들어보기: 한 번에 하나만, 정해진 시간이 지나면 저절로 멈춘다
    _mia_prev = {"h": None, "until": 0.0}

    def mia_sound_preview(cue_id, pan=None, secs=2.6):
        try:
            if _mia_prev["h"] is not None:
                cue.stop(_mia_prev["h"], fadeout=0.15)
            mia_apply_bus()
            kw = {} if pan is None else {"pan": pan}
            _mia_prev["h"] = cue.play(cue_id, **kw)
            _mia_prev["until"] = _mia_st.time() + secs
        except Exception:
            _mia_prev["h"] = None

    def mia_sound_preview_tick():
        if _mia_prev["h"] is not None and _mia_st.time() > _mia_prev["until"]:
            try:
                cue.stop(_mia_prev["h"], fadeout=0.5)
            except Exception:
                pass
            _mia_prev["h"] = None

    def mia_main_volume_pct():
        try:
            return int(round(preferences.get_mixer("main") * 100))
        except Exception:
            return 100

    config.start_callbacks.append(mia_apply_bus)
    config.after_load_callbacks.append(mia_apply_bus)

default mia_pref_tab = "일반"

screen mia_preferences():
    tag menu
    use game_menu(_("설정")):

        ## 탭 (머리글 오른쪽)
        hbox:
            xalign 1.0
            ypos -70
            spacing 6
            textbutton "일반" action SetVariable("mia_pref_tab", "일반") selected (mia_pref_tab == "일반") style "mui_pill_button" text_style "mui_pill_button_text" xminimum 92
            textbutton "소리" action SetVariable("mia_pref_tab", "소리") selected (mia_pref_tab == "소리") style "mui_pill_button" text_style "mui_pill_button_text" xminimum 92

        if mia_pref_tab == "일반":
            use mia_pref_general
        else:
            use mia_pref_sound

    timer 0.2 repeat True action Function(mia_sound_preview_tick)

screen mia_pref_general():
    hbox:
        spacing 24

        vbox:
            xsize 434
            spacing 14

            use mui_card("화 면"):
                if renpy.variant("pc") or renpy.variant("web"):
                    use mui_opts("화면 모드", [("창 화면", Preference("display", "window")), ("전체 화면", Preference("display", "fullscreen"))])
                use mui_opts("화면 번쩍임", [("켜기", SetField(persistent, "mia_no_flash", False)), ("끄기", SetField(persistent, "mia_no_flash", True))])
                use mui_opts("화면 흔들림", [("켜기", SetField(persistent, "mia_no_shake", False)), ("끄기", SetField(persistent, "mia_no_shake", True))])
                use mui_opts("배경 그림", [("켜기", SetField(persistent, "mia_no_place", False)), ("끄기", SetField(persistent, "mia_no_place", True))])
                use mui_opts("시계 표시", [("켜기", SetField(persistent, "mia_hide_clock", False)), ("끄기", SetField(persistent, "mia_hide_clock", True))])
                use mui_opts("성능", [("보통", [SelectedIf(not persistent.mia_lite), SetField(persistent, "mia_lite", False), Function(mia_apply_lite)]), ("가볍게", [SelectedIf(persistent.mia_lite), SetField(persistent, "mia_lite", True), Function(mia_apply_lite)])])
                if persistent.mia_lite:
                    text "가볍게: 30프레임, 장식 애니메이션·울림 효과 끔." style "mui_note"

            use mui_card("기 록"):
                use mui_opts("관찰 기록", [("초기화", Confirm("모든 관찰 기록과 저장, 남겨진 편지를 지웁니다.\n되돌릴 수 없습니다.", Function(mia_reset_all)))])
                use mui_opts("게임 파일", [("파일 검사", Function(mia_integrity_show))])
                text "건너뛴 대사는 기록됩니다." style "mui_note"

        vbox:
            xsize 434
            spacing 14

            use mui_card("글 자"):
                use mui_bar("글자 속도", Preference("text speed"))
                use mui_bar("자동 진행", Preference("auto-forward time"))
                use mui_opts("글자 크기", [("보통", SetField(persistent, "mia_text_scale", 1.0)), ("크게", SetField(persistent, "mia_text_scale", 1.15)), ("아주 크게", SetField(persistent, "mia_text_scale", 1.3))])
                use mui_opts("대사창", [("기본", SetField(persistent, "mia_box_dark", False)), ("진하게", SetField(persistent, "mia_box_dark", True))])
                use mui_opts("짧은 지문", [("이어 보기", SetField(persistent, "mia_flow_off", False)), ("한 줄씩", SetField(persistent, "mia_flow_off", True))])
                use mui_opts("앞 대사", [("지우기", SetField(persistent, "mia_keep_line", False)), ("남기기", SetField(persistent, "mia_keep_line", True))])

            use mui_card("넘 기 기"):
                use mui_opts("읽지 않은 대사", [("멈춤", Preference("skip", "seen")), ("넘김", Preference("skip", "all"))])
                use mui_opts("선택지 뒤", [("멈춤", Preference("after choices", "stop")), ("계속", Preference("after choices", "skip"))])
                use mui_opts("전환 효과", [("켜기", Preference("transitions", "all")), ("끄기", Preference("transitions", "none"))])

## 소리 탭: 음향 엔진의 소리 종류별 음량 · 들어보기 · 헤드폰 좌우 확인 · 추천 설정
screen mia_switch(on, action):
    button:
        xysize (34, 18)
        yalign 0.5
        action action
        background Solid("#e0559a" if on else "#2b2836")
        hover_background Solid("#ff6fae" if on else "#3a3646")
        add Solid("#ffffff" if on else "#8a8596") xysize (12, 12) xpos (19 if on else 3) yalign 0.5

screen mia_sound_row(bus, name, desc, cue_id):
    $ vals = mia_bus_values()
    $ off = mia_bus_muted().get(bus, False)
    hbox:
        ysize 46
        use mia_switch(not off, Function(mia_toggle_mute, bus))
        null width 12
        vbox:
            xsize 122
            yalign 0.5
            spacing 0
            text name style "mui_label" color ("#6c6876" if off else "#ece8f2")
            text ("꺼짐" if off else desc) font "mia" size 12 color ("#e0559a" if off else "#77727f")
        bar value DictValue(vals, bus, 1.0, action=Function(mia_bus_changed)) style "mui_slider" xsize 176
        null width 10
        fixed:
            xysize (48, 46)
            text ("%d%%" % int(round(vals[bus] * 100))) font "mia" size 14 color ("#5e5a68" if off else "#b9b4c9") xalign 1.0 yalign 0.5
        null width 12
        textbutton "듣기" action Function(mia_sound_preview, cue_id) style "mui_pill_button" text_style "mui_pill_button_text" yalign 0.5

screen mia_pref_sound():
    hbox:
        spacing 24

        vbox:
            xsize 540
            spacing 14

            use mui_card("음 량"):
                hbox:
                    ysize 46
                    use mia_switch(not preferences.get_mute("main"), Preference("all mute", "toggle"))
                    null width 12
                    vbox:
                        xsize 122
                        yalign 0.5
                        text "전체 음량" style "mui_label"
                        text ("모두 꺼짐" if preferences.get_mute("main") else "게임 전체") font "mia" size 12 color ("#e0559a" if preferences.get_mute("main") else "#77727f")
                    bar value Preference("main volume") style "mui_slider" xsize 176
                    null width 10
                    fixed:
                        xysize (48, 46)
                        text ("%d%%" % mia_main_volume_pct()) font "mia" size 14 color "#b9b4c9" xalign 1.0 yalign 0.5
                    null width 12
                    textbutton "듣기" action Function(mia_sound_preview, "bell.normal") style "mui_pill_button" text_style "mui_pill_button_text" yalign 0.5
                add Solid("#ffffff") alpha 0.06 xsize 496 ysize 1
                for bus, name, desc, cue_id in MIA_BUSES:
                    use mia_sound_row(bus, name, desc, cue_id)

            use mui_card("듣 는  방 식"):
                use mui_opts("소리 자막", [("끄기", SetField(persistent, "mia_captions", False)), ("켜기", SetField(persistent, "mia_captions", True))])
                use mui_opts("창을 떠나면", [("계속 재생", Preference("audio when unfocused", "enable")), ("멈춤", Preference("audio when unfocused", "disable"))])
                text "소리 자막을 켜면 종소리, 전화벨, 문소리가 화면 위에 글로 뜹니다." style "mui_note"

        vbox:
            xsize 328
            spacing 14

            use mui_card("헤 드 폰  확 인"):
                text "이 게임은 헤드폰을 권장합니다.\n발소리가 어느 쪽에서 들리나요?" font "mia" size 14 color "#b9b4c9" line_spacing 4
                null height 6
                hbox:
                    spacing 6
                    textbutton "왼쪽" action Function(mia_sound_preview, "space.step", -1.0, 1.2) style "mui_pill_button" text_style "mui_pill_button_text"
                    textbutton "가운데" action Function(mia_sound_preview, "space.step", 0.0, 1.2) style "mui_pill_button" text_style "mui_pill_button_text"
                    textbutton "오른쪽" action Function(mia_sound_preview, "space.step", 1.0, 1.2) style "mui_pill_button" text_style "mui_pill_button_text"

            use mui_card("추 천  설 정"):
                hbox:
                    spacing 6
                    for name in ("헤드폰", "스피커", "조용히"):
                        textbutton name action Function(mia_sound_preset, name) selected (persistent.mia_sound_preset == name) style "mui_pill_button" text_style "mui_pill_button_text"
                null height 6
                hbox:
                    xfill True
                    text "지금: [persistent.mia_sound_preset]" style "mui_note" yalign 0.5
                    textbutton "처음대로" action Confirm("소리 설정을 처음 상태로 되돌릴까요?", Function(mia_sound_defaults)) style "mui_pill_button" text_style "mui_pill_button_text" xalign 1.0

            use mui_card("놀 람  소 리"):
                use mui_opts("크기", [("보통", SetField(persistent, "mia_jolt_soft", False)), ("작게", SetField(persistent, "mia_jolt_soft", True))])
                null height 2
                textbutton "미리 들어보기" action Function(mia_sound_preview, "sfx.phone_ring", None, 1.6) style "mui_pill_button" text_style "mui_pill_button_text"


## ---------- 소리 자막 ----------
## 켜면 종소리·전화벨·문소리 같은 소리가 화면 위쪽에 짧게 글로 뜬다. 왼쪽/오른쪽에서 나는 소리는 화살표로 방향을 알려 준다.
init 5 python:
    import time as _mia_ct

    MIA_CAPTIONS = {
        "bell.normal": "학교 종", "bell.low": "낮게 울리는 종", "bell.far": "멀리서 종",
        "bell.cut": "종이 끊긴다", "space.bell_": "종소리", "bell.loop": "종소리",
        "sfx.phone_ring": "전화벨", "sfx.jolt_phone": "전화벨",
        "sfx.vibrate": "휴대전화 진동", "sfx.jolt_buzz": "휴대전화 진동", "suspense.phone": "휴대전화 진동",
        "sfx.reject": "거절음", "sfx.jolt_reject": "거절음", "sfx.jolt_alert": "경고음",
        "sfx.ringback": "통화 연결음",
        "space.door_far": "멀리서 철문", "space.door": "철문", "space.shutter": "방화문이 내려온다",
        "suspense.shutter": "방화문이 닫힌다", "suspense.latch": "금속 걸쇠",
        "space.glass": "유리", "space.steps_far": "멀리서 발걸음", "space.steps_near": "가까운 발걸음",
        "space.step": "발걸음", "detail.step": "발걸음", "suspense.other_": "누군가의 발걸음",
        "suspense.own_": "내 발걸음", "suspense.door_step": "문 너머 발걸음",
        "detail.lock": "잠기는 소리", "detail.relay": "딸깍", "detail.breath": "숨소리",
        "detail.tick": "초침", "detail.drop": "무언가 떨어진다",
        "music.memory": "다섯 개의 음",
    }
    _mia_caps = []

    def mia_caption_for(cue_id):
        if cue_id in MIA_CAPTIONS:
            return MIA_CAPTIONS[cue_id]
        for key, label in MIA_CAPTIONS.items():
            if key.endswith("_") and cue_id.startswith(key):
                return label
            if key == "bell.loop" and cue_id.startswith(key):
                return label
        return None

    def mia_caption_push(cue_id, pan=0.0):
        if not persistent.mia_captions:
            return
        label = mia_caption_for(cue_id)
        if not label:
            return
        now = _mia_ct.time()
        if pan <= -0.35:
            label = "← " + label
        elif pan >= 0.35:
            label = label + " →"
        for row in _mia_caps:
            if row[0] == label and now - row[1] < 1.5:
                row[1] = now
                row[2] += 1
                return
        _mia_caps.append([label, now, 1])
        del _mia_caps[:-3]

    _mia_cue_play_raw = cue.play

    def _mia_cue_play_captioned(cue_id, *args, **kwargs):
        handle = _mia_cue_play_raw(cue_id, *args, **kwargs)
        try:
            if handle is not None and not kwargs.get("preview"):
                a = cue.active.get(handle)
                if a and a["bus"] != "preview":
                    rep = kwargs.get("repeat", 1) or 1
                    mia_caption_push(cue_id, a["definition"].get("pan", 0.0))
                    if rep > 1 and _mia_caps:
                        _mia_caps[-1][2] = max(_mia_caps[-1][2], int(rep))
        except Exception:
            pass
        return handle

    cue.play = _mia_cue_play_captioned

    def mia_caption_view(st, at):
        if not persistent.mia_captions or not _mia_caps:
            return Null(), 0.1
        now = _mia_ct.time()
        _mia_caps[:] = [r for r in _mia_caps if now - r[1] < 2.6]
        rows = []
        for label, t, n in _mia_caps:
            age = now - t
            alpha = 1.0 if age < 2.0 else max(0.0, (2.6 - age) / 0.6)
            words = "[ %s%s ]" % (label, (" ×%d" % n) if n > 1 else "")
            box = Window(Text(words, font="mia", size=17, color="#ece8f2", outlines=[], substitute=False),
                         style="default", background=Solid("#07060dd0"), xpadding=16, ypadding=6, xfit=True, yfit=True)
            rows.append(Transform(box, alpha=alpha, xalign=0.5))
        return VBox(*rows, spacing=6, xalign=0.5), 0.1

    config.overlay_screens.append("mia_captions")

screen mia_captions():
    zorder 220
    if persistent.mia_captions and not main_menu:
        add DynamicDisplayable(mia_caption_view) xalign 0.5 ypos 26
