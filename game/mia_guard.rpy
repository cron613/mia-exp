## MIA 퓨즈 — 함수 하나가 고장 나도 이야기는 끝까지 간다.
##
## Ren'Py 는 초당 수십 번 부르는 함수(소리 틱·시계·건너뛰기 감시·선택지 시간…)가 예외를 내면
## 그때마다 오류 처리기로 간다. 처리기는 같은 줄이 계속 터지면 오류 화면을 띄우므로,
## 이런 "핫" 함수 하나가 고장 나면 몇 초 만에 게임이 멈춘다(핫 코드가 데스 코드가 된다).
##
## 여기서는 그런 함수들을 퓨즈(game/python-packages/mia_guard.py)로 감싼다.
## - 연달아 3번 실패하면 끊는다 → 그 기능(소리·시계·연출)만 빠지고 대사와 선택지는 계속된다.
## - 30초마다 한 번 다시 시도 → 잠깐 끊겼던 소리 장치 같은 것은 저절로 돌아온다.
## - 처음 실패할 때 · 끊을 때 · 돌아올 때 「관찰 오류.txt」에 남긴다.
## 시험: tests/test_chaos.py (일부러 고장 낸 뒤 13몽을 끝까지 걷는다)

init -900 python:
    _mg = mia_import("mia_guard")
    if _mg is not None:
        _MiaGuard, mia_wait_seconds, mia_as_dict = _mg.Guard, _mg.wait_seconds, _mg.as_dict
        _MiaSafeProxy, _MiaErrorBudget = _mg.SafeProxy, _mg.ErrorBudget
    else:   ## 퓨즈 모듈이 없으면 아주 작은 대체 퓨즈로 (game/mia_fallback.rpy)
        _MiaGuard, mia_wait_seconds, mia_as_dict = MiaFallbackGuard, mia_fallback_wait_seconds, mia_fallback_as_dict
        _MiaSafeProxy, _MiaErrorBudget = type("NoSafeProxy", (object,), {}), MiaFallbackErrorBudget

    _MIA_GUARD_WORDS = {"fail": ("주의", "처음으로 실패했어요."),
                        "trip": ("오류", "계속 실패해서 잠시 꺼 두었어요."),
                        "recover": ("수리", "다시 시도해 보니 돌아왔어요.")}

    def _mia_guard_error(name, exc):
        record = globals().get("mia_record_error")
        if record is not None:
            record(name, exc, source="guard")

    def _mia_guard_log(kind, name, exc, fuse):
        level, what = _MIA_GUARD_WORDS.get(kind, ("알림", kind))
        log = globals().get("mia_log")
        if log is None:
            return
        did = {"fail": "그 기능만 건너뛰고 이야기를 이어 갔어요.",
               "trip": "%d초 뒤에 한 번 다시 시도해요. 그동안 대사와 선택지는 그대로 진행돼요." % int(fuse.cooldown),
               "recover": "다시 켰어요."}.get(kind)
        log(level, "%s — %s" % (name, what), ["무엇이: %r" % (exc,)] if exc is not None else (), did=did,
            check="tests/test_chaos.py 로 같은 고장을 재현해 보기" if kind == "trip" else None)

    # Ren'Py uses EndInteraction to return from an active screen, including
    # when the choice timer expires. Let the engine handle its signal.
    _mia_end_interaction = getattr(getattr(renpy.display, "core", None), "EndInteraction", None)
    _mia_control_signals = (_mia_end_interaction,) if isinstance(_mia_end_interaction, type) else ()
    mia_guard = _MiaGuard(log=_mia_guard_log, limit=3, cooldown=30.0,
                         on_error=_mia_guard_error, passthrough=_mia_control_signals)


init 999 python:
    ## 감쌀 것 — (이름, 대체값). 대체값이 함수면 같은 인자로 불러 그 값을 쓴다.
    ## 대본이 직접 부르는 연출 함수: 실패하면 그 연출만 빠진다.
    _MIA_GUARD_STORY = [
        ("bell", None), ("sfx", None), ("mia_clash", None), ("mia_tint", None), ("mia_place", None), ("mia_ringback", None),
        ("mia_whisper_show", None), ("mia_logo", None), ("mia_shake", None), ("mia_set_window_title", None),
        ("choice_start", None), ("choice_end", None), ("mia_choice_done", None),
        ("mia_jolt_fire", None), ("mia_jolt_hush", 0.8), ("mia_jolt_wait", 1.0),
        ("mia_last_voice", False),
        ## 둘만 아는 말: 조합 중인 글자를 못 붙이면 받은 말 그대로, 맞는지 못 보면 틀린 것으로
        ("mia_word_finish", lambda ret: ret), ("mia_word_now", lambda word: word or ""),
        ("mia_letter_word_ok", False), ("mia_leave_letter", None),
        ## 메모장의 「말을 적거나 취소」 반복에서 유일한 탈출구 — 고장 나면 Ren'Py 기본 끄기로
        ("mia_memo_quit_now", lambda: renpy.quit()),
    ]
    ## 화면이 초당 여러 번 부르는 것: 실패하면 그 자리를 비운다.
    _MIA_GUARD_SCREEN = [
        ("clock_fn", lambda st, at: (Null(), 1.0)),
        ("mia_caption_view", lambda st, at: (Null(), 1.0)),
        ("mia_title_clock", lambda st, at: (Null(), 1.0)),
        ("mia_check", None), ("mia_front_tick", None), ("mia_sound_preview_tick", None),
        ## 시간 제한 선택지의 시계가 고장 나면 → 시간 제한 없는 선택지가 된다(멈추지는 않는다)
        ("mia_director_choice_timeout", None),
        ## 자동 진행: 붙은 지문의 시간을 못 재면 예전처럼 바로 넘어간다
        ("mia_flow_ready", True), ("mia_door_y", 0), ("mia_place_has", False),
    ]
    _MIA_GUARD_CALLBACK_LISTS = ["periodic_callbacks", "interact_callbacks", "start_interact_callbacks",
                                 "all_character_callbacks", "after_load_callbacks"]

    def mia_guard_install():
        """초기화가 다 끝난 뒤(게임 시작 때) 한 번. 여러 번 불러도 같다(이미 감싼 것은 그대로)."""
        g = globals()
        for name, fallback in _MIA_GUARD_STORY + _MIA_GUARD_SCREEN:
            fn = g.get(name)
            if callable(fn):
                g[name] = mia_guard.wrap(name, fn, fallback=fallback)
        for attr in _MIA_GUARD_CALLBACK_LISTS:
            lst = getattr(config, attr, None)
            if isinstance(lst, list):
                lst[:] = [mia_guard.wrap("%s:%s" % (attr, getattr(f, "__name__", "?")), f) for f in lst]
        ## 소리 엔진·화면 감독: 메서드 부르기만 감싼다(값 읽기·쓰기는 그대로)
        _SP = _MiaSafeProxy
        if "cue" in g and not isinstance(g["cue"], _SP):
            g["cue"] = mia_guard.proxy(g["cue"], "cue", fallbacks={"validate": [], "play": None})
        if "screen_director" in g and not isinstance(g["screen_director"], _SP):
            g["screen_director"] = mia_guard.proxy(g["screen_director"], "screen_director")

    ## 설치는 init 맨 끝(game/mia_zz_install.rpy)에서 한다 — 게임 시작 뒤에 store 이름을 바꿔 끼우면
    ## Ren'Py 가 그 이름들을 「바뀐 변수」로 보고 세이브에 넣으려다(함수·퓨즈는 저장할 수 없음) 세이브가 실패한다.
