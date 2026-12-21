## MIA — 시계 · 종 · 선택 시간
## 실제 시간으로 흐르는 시계, 종이 울릴 때마다 어긋나는 시각, 선택지 앞에서 망설인 시간.

define config.rollback_enabled = False      # 되감기 금지: 시간은 되돌아가지 않는다
define config.rollback_length = 32          # 저장/불러오기에 필요한 최근 기록만 유지
define config.has_autosave = False
define config.default_text_cps = 40         # 기본 글자 속도 (플레이테스트로 보정)
define config.afm_characters = 250
define config.afm_bonus = 25

default part_start = None
default clock_offset = 0
default hes = 0
default firedoor = False         # 제6몽 방화문 장면: 종이 울릴 때마다 문이 내려오는 소리와 압박이 커진다
default firedoor_bells = 0

## 관찰자 기록: 폐막에서 MIA가 플레이어에게 내미는 숫자들
default mia_choices = 0          # 고른 선택지 수
default mia_hes_total = 0.0      # 선택지 앞에서 망설인 시간 합계(초)
default mia_skipped = 0          # 건너뛴 대사 수

init python:
    import time, random

    def mia_elapsed():
        if store.part_start is None:
            return 0.0
        now = _mia_cue_tool_open if _mia_cue_tool_open is not None else time.time()
        return now - store.part_start

    def start_story():
        ## 이야기의 상태부터 — 아래 어느 단계가 고장 나도 시계와 기록은 맞게 시작한다
        store.part_start = time.time()
        store.clock_offset = 0
        store.firedoor = False
        store.firedoor_bells = 0
        store.mia_choices = 0
        store.mia_hes_total = 0.0
        store.mia_skipped = 0
        ## 나머지는 한 단계씩 따로: 하나가 실패해도 다음 단계는 한다
        steps = [("cue.reset", lambda: cue.reset()),
                 ("mia_apply_bus", lambda: mia_apply_bus()),
                 ("screen_director.begin", lambda: screen_director.begin()),
                 ("자동 넘김 끄기", lambda: setattr(preferences, "afm_enable", False)),
                 ("시계 화면", lambda: renpy.show_screen("mia_clock")),
                 ("건너뛰기 감시 화면", lambda: renpy.show_screen("mia_watch"))]
        for name, step in steps:
            mia_guard.call("start_story:" + name, step)

    def bell(times=1, kind="normal", spacing=None):
        cue_id = "bell." + kind
        if spacing is None:
            cue.play(cue_id, repeat=max(1, int(times)))
        else:
            cue.sequence([dict(at=i*spacing, cue=cue_id) for i in range(max(1, int(times)))], group="__scene__", replace=False)
        if store.firedoor and kind == "normal":
            store.firedoor_bells += 1
            cue.set_tension(min(0.94, 0.62 + 0.016 * store.firedoor_bells), seconds=1.2)
            cue.schedule(0.22, "space.shutter", group="__scene__", gain=0.42)
        store.clock_offset += random.choice([-7, -4, -3, 3, 5, 9])

    def sfx(name):
        cue_id = "sfx." + name
        if cue_id not in cue.cues:
            cue.register(cue_id, files=["audio/%s.ogg" % name, "audio/%s.wav" % name, "audio/%s.mp3" % name])
        return cue.play(cue_id)

    def clock_fn(st, at):
        if store.part_start is None:
            return Text(""), None
        elapsed = max(0.0, mia_elapsed() + store.clock_offset)
        s = int(elapsed)
        style = screen_director.current
        # The displayed second stays identical until the next boundary.
        delay = None if _mia_cue_tool_open is not None else max(.03, 1.0 - (elapsed - s))
        return Text("%02d:%02d" % (s // 60, s % 60), font="mia", size=style["clock_size"], color=style["clock_color"]), delay

    def mia_check():
        if store.part_start is None or _mia_cue_tool_open is not None:
            return
        if config.skipping and not renpy.get_screen("mia_toast"):
            renpy.show_screen("mia_toast", msg="건너뛴 대사가 기록되었습니다.")

    def mia_choice_done(shown_at):
        store.mia_choices += 1
        store.mia_hes_total += max(0.0, mia_elapsed() - shown_at)

    def choice_start():
        store._choice_t0 = mia_elapsed()

    def choice_end():
        store.hes = int(round(mia_elapsed() - store._choice_t0))

## 시계 (오른쪽 위)
screen mia_clock():
    zorder 100
    if screen_director.current["show_clock"] and not persistent.mia_hide_clock:
        add DynamicDisplayable(clock_fn) xalign screen_director.current["clock_x"] yalign screen_director.current["clock_y"]

## 건너뛰기 감시: 건너뛴 대사는 기록된다는 문구를 띄운다
screen mia_watch():
    zorder 101
    timer 0.2 repeat True action Function(mia_check, _update_screens=False)

screen mia_toast(msg):
    zorder 102
    text msg size 18 color "#777777" xalign 0.02 yalign 0.98
    timer 2.0 action Hide("mia_toast")

## 선택지. timeout이 있으면 그 시간이 지나면 0번이 골라진 것으로 친다.
screen mia_choice(items, timeout=None, disabled=()):
    modal True
    zorder 90
    default deadline = mia_elapsed() + timeout if timeout else None
    default shown_at = mia_elapsed()
    $ presentation = screen_director.current
    vbox:
        xalign presentation["choice_x"]
        yalign presentation["choice_y"]
        spacing presentation["choice_spacing"]
        for i, label in enumerate(items):
            if i in disabled:
                textbutton label action [Function(mia_choice_done, shown_at), Return(i)] style "mui_choice_button" text_style "mui_choice_button_text" text_idle_color "#5f5b69" text_size presentation["choice_size"]
            else:
                textbutton label action [Function(mia_choice_done, shown_at), Return(i)] style "mui_choice_button" text_style "mui_choice_button_text" text_size presentation["choice_size"]
    if deadline is not None:
        timer .05 repeat True action Function(mia_director_choice_timeout, deadline, _update_screens=False)

## 1부 여백: 눌러도 아무 일도 일어나지 않는 통화 버튼
screen mia_phone():
    zorder 95
    frame:
        xalign 0.5 yalign 0.3
        padding (40, 30)
        vbox:
            spacing 12
            text "미아" size 34 xalign 0.5
            text "수신 중……" size 18 color "#888888" xalign 0.5
            textbutton "통화" action NullAction() xalign 0.5


## 세이브/불러오기 보정
## 시계는 실제 시각 기준이라, 불러온 뒤에는 저장 당시의 경과 시간에서 다시 흐르게 한다.
## 소리도 불러오기 때 초기화되므로 마지막 장면의 환경음을 다시 깐다.
default mia_elapsed_mark = 0.0
default mia_cue_scene = None

init 10 python:
    def _mia_mark(event, **kwargs):
        if event == "begin" and store.part_start is not None and _mia_cue_tool_open is None:
            store.mia_elapsed_mark = mia_elapsed()
            if config.skipping:
                store.mia_skipped += 1
    config.all_character_callbacks.append(_mia_mark)

    _mia_scene_original = cue.scene
    def _mia_scene_tracked(name, seconds=1.0):
        store.mia_cue_scene = name
        return _mia_scene_original(name, seconds)
    cue.scene = _mia_scene_tracked

    def _mia_after_load():
        if store.part_start is not None:
            store.part_start = time.time() - (store.mia_elapsed_mark or 0.0)
        if store.mia_cue_scene:
            cue.scene(store.mia_cue_scene, seconds=1.0)
    config.after_load_callbacks.append(_mia_after_load)
