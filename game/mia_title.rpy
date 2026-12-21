## MIA 메인 화면
## 밤의 학교 복도(픽셀 아트, gui/main_menu.png)를 화면 가득 깔고, 가운데에 큰 제목, 그 아래 가운데 정렬 메뉴.
## 고른 메뉴는 분홍색이 되고 왼쪽에 작은 종이 뜬다. 시계는 지금 시각을 가리키지만 날짜는 언제나 17일.
## 메뉴는 학교의 말: 입학 · 기록 열람 · 설정 · 크레딧 · 하교.
## 엔딩을 한 번 본 사람에게만, 17초마다 학교 이름이 아주 잠깐 다른 이름으로 바뀐다.
## 그림과 로고는 tools 없이 /scripts의 make_corridor.py 같은 절차 생성으로 만든 원본이다.

define config.main_menu_music = "audio/mia_original/room_mia.ogg"

transform mia_title_in(delay=0.0, t=1.4):
    alpha 0.0
    pause delay
    easein t alpha 1.0

## 제목이 가끔 형광등처럼 한 번 흔들린다
transform mia_logo_live:
    alpha 0.0
    easein 1.6 alpha 1.0
    block:
        pause 6.3
        alpha 0.72
        pause 0.05
        alpha 1.0
        pause 0.09
        alpha 0.8
        pause 0.04
        alpha 1.0
        repeat

init python:
    import time as _mia_t

    def mia_title_clock(st, at):
        now = _mia_t.time()
        lt = _mia_t.localtime(now)
        ampm = "오전" if lt.tm_hour < 12 else "오후"
        h12 = lt.tm_hour % 12 or 12
        return Text("17일   %s %d:%02d" % (ampm, h12, lt.tm_min), font="mia", size=16,
                    color="#c9c4d6", outlines=[(2, "#070a1e", 0, 0)], kerning=1.5), max(.03, 60 - lt.tm_sec - now % 1)

style mia_tm_button:
    xalign 0.5
    padding (6, 4, 6, 4)
    hover_sound "audio/mia_original/tick.ogg"
    hover_foreground Transform("gui/mia_bell.png", xanchor=1.0, xpos=-10, yalign=0.5)

style mia_tm_item:
    font "mia"
    size 30
    kerning 1.0
    xalign 0.5
    color "#f1ede6"
    hover_color "#ff50a5"
    outlines [(3, "#070a1e", 0, 0)]

screen mia_title_item(label, action, sound=None):
    button:
        style "mia_tm_button"
        action action
        if sound:
            activate_sound sound
        text label style "mia_tm_item"

screen mia_title():
    default glitch = False
    on "show" action Function(mia_letter_check)

    add gui.main_menu_background
    add "gui/title_shade.png"

    ## 왼쪽 위: 안내
    text "현재 MIA는 헤드폰으로 플레이하는 것에 최적화되어 있습니다.  갑작스러운 큰 소리와 화면 번쩍임이 있습니다.":
        font "mia"
        size 13
        color "#cfcbe0"
        outlines [(2, "#070a1e", 0, 0)]
        xpos 18
        ypos 14

    ## 오른쪽 위: 날짜는 17일에 멈춰 있다
    vbox:
        xalign 1.0
        xoffset -22
        ypos 40
        spacing 4
        add DynamicDisplayable(mia_title_clock) xalign 1.0
        if persistent.mia_observed:
            text "보존된 관찰 기록  [persistent.mia_observed]건" font "mia" size 14 color "#ff7fbd" outlines [(2, "#070a1e", 0, 0)] xalign 1.0
        if mia_letter_whisper:
            text mia_letter_whisper font "mia" size 14 color "#ff3b4f" outlines [(2, "#070a1e", 0, 0)] xalign 1.0 substitute False at mia_title_in(4.0)

    ## 가운데: 큰 제목
    if persistent.mia_lite:
        add "gui/mia_logo.png" xalign 0.5 ypos 22
    else:
        add "gui/mia_logo.png" xalign 0.5 ypos 22 at mia_logo_live

    vbox:
        xalign 0.5
        ypos 318
        spacing 4
        at (Transform() if persistent.mia_lite else mia_title_in(1.0))
        hbox:
            xalign 0.5
            spacing 14
            text "嘉夢" font "mia" size 24 kerning 4 color "#ffffff" outlines [(3, "#070a1e", 0, 0)] yalign 0.5
            add Solid("#ff50a5") xsize 2 ysize 18 yalign 0.5
            text "가몽" font "mia" size 24 kerning 4 color "#ffffff" outlines [(3, "#070a1e", 0, 0)] yalign 0.5
        if glitch:
            text "MORTALITY  IMITATION  ACADEMY" font "mia" size 13 kerning 3 color "#ff3b4f" outlines [(2, "#070a1e", 0, 0)] xalign 0.5
        else:
            text "MILLI  INFORMATION  ACADEMY" font "mia" size 13 kerning 3 color "#8fd8ff" outlines [(2, "#070a1e", 0, 0)] xalign 0.5

    ## 가운데 아래: 메뉴
    vbox:
        xalign 0.5
        ypos 392
        spacing 0
        at (Transform() if persistent.mia_lite else mia_title_in(1.6, 1.0))
        use mia_title_item("입학", Start(), "audio/mia_original/bell_normal.ogg")
        use mia_title_item("기록 열람", ShowMenu("load"))
        use mia_title_item("설정", ShowMenu("preferences"))
        use mia_title_item("크레딧", ShowMenu("mia_credits"))
        if renpy.variant("pc"):
            use mia_title_item("하교", Function(mia_quit_attempt))

    ## 아래
    text "학생의 가능성은 무한합니다." font "mia" size 14 color "#9a96b8" outlines [(2, "#070a1e", 0, 0)] xpos 18 yalign 1.0 yoffset -14
    text "v[config.version]" font "mia" size 18 color "#9a96b8" outlines [(2, "#070a1e", 0, 0)] xalign 1.0 yalign 1.0 xoffset -18 yoffset -12

    ## 엔딩을 본 사람에게만: 17초마다 학교 이름이 0.18초 동안 바뀐다
    if persistent.mia_observed and not persistent.mia_lite:
        timer 17.0 repeat True action SetScreenVariable("glitch", True)
        if glitch:
            timer 0.18 action SetScreenVariable("glitch", False)
