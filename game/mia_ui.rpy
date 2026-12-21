## MIA UI — 메뉴 틀 · 내비게이션 · 저장/불러오기 · 확인 창 · 선택지 · 빠른 메뉴 · 알림 · 스크롤바
## 그림 재료는 gui/ui/ (make_ui_assets.py로 생성). 강조색은 분홍 #ff50a5, 바탕은 남색 #0a0c20.
## 템플릿 스타일보다 나중에 적용되도록 init offset을 높여 둔다.

init offset = 50

define MUI_PINK = "#ff50a5"
define MUI_TEXT = "#f1ede6"
define MUI_DIM = "#a9a4b8"

init python:
    MIA_MENU_SUB = {
        "설정": "SETTINGS", "저장": "SAVE", "불러오기": "LOAD", "대화 기록": "HISTORY",
        "크레딧": "CREDITS", "정보": "ABOUT", "도움말": "HELP",
        "Save": "SAVE", "Load": "LOAD", "History": "HISTORY", "About": "ABOUT", "Help": "HELP",
    }

## ---------- 공용 스타일 ----------
style mui_pill_button:
    background Frame("gui/ui/pill_idle.png", 16, 16)
    hover_background Frame("gui/ui/pill_hover.png", 18, 18)
    selected_background Frame("gui/ui/pill_selected.png", 18, 18)
    selected_hover_background Frame("gui/ui/pill_selected.png", 18, 18)
    insensitive_background Frame("gui/ui/pill_insensitive.png", 18, 18)
    padding (15, 5, 15, 6)
    xminimum 60
    hover_sound mia_hover_sound

style mui_pill_button_text:
    font "mia"
    size 16
    xalign 0.5
    idle_color "#c4bfd2"
    hover_color "#ffffff"
    selected_color "#1a0614"
    selected_hover_color "#1a0614"
    insensitive_color "#55525e"

style mui_slider:
    xsize 200
    ysize 20
    yalign 0.5
    left_bar Frame("gui/ui/slider_full.png", 8, 0)
    right_bar Frame("gui/ui/slider_empty.png", 8, 0)
    thumb "gui/ui/slider_knob.png"
    hover_thumb "gui/ui/slider_knob_hover.png"
    thumb_offset 16
    left_gutter 0
    right_gutter 0

style mui_card:
    background Frame("gui/ui/panel_soft.png", 14, 14)
    padding (22, 12, 22, 12)

style mui_card_title:
    font "mia"
    size 14
    kerning 5
    color MUI_PINK

style mui_label:
    font "mia"
    size 17
    color "#d6d1c8"
    yalign 0.5

style mui_note:
    font "mia"
    size 13
    color "#77727f"

style mui_nav_button:
    padding (0, 6, 0, 6)
    hover_sound mia_hover_sound
    hover_foreground Transform("gui/mia_bell.png", zoom=0.55, xanchor=1.0, xpos=-12, yalign=0.5)
    selected_foreground Transform("gui/mia_bell.png", zoom=0.55, xanchor=1.0, xpos=-12, yalign=0.5)

style mui_nav_button_text:
    font "mia"
    size 21
    kerning 1
    idle_color MUI_DIM
    hover_color "#ffffff"
    selected_color MUI_PINK
    selected_hover_color "#ff8ac4"
    insensitive_color "#55525e"

style mui_slot_button:
    background Frame("gui/ui/panel_soft.png", 14, 14)
    hover_background Frame("gui/ui/panel.png", 14, 14)
    padding (12, 12, 12, 12)
    xysize (276, 226)
    hover_sound mia_hover_sound

style mui_choice_button:
    background Frame("gui/ui/choice_idle.png", 12, 12)
    hover_background Frame("gui/ui/choice_hover.png", 12, 12)
    insensitive_background Frame("gui/ui/choice_insensitive.png", 12, 12)
    padding (38, 14, 28, 15)
    xsize 640
    hover_sound mia_hover_sound

style mui_choice_button_text:
    font "mia"
    idle_color "#e9e4da"
    hover_color "#ffffff"
    insensitive_color "#5a5764"

## 스크롤바 · 빠른 메뉴 · 알림
style vscrollbar:
    xsize 12
    base_bar Frame("gui/ui/vscroll_bar.png", 0, 6)
    thumb Frame("gui/ui/vscroll_thumb.png", 0, 6)
    hover_thumb Frame("gui/ui/vscroll_thumb_hover.png", 0, 6)
    unscrollable "hide"

style quick_button:
    padding (6, 2, 6, 2)

style quick_button_text:
    font "mia"
    size 14
    kerning 1
    idle_color "#7f7b8f"
    hover_color MUI_PINK
    selected_color MUI_PINK

style notify_frame:
    background Frame("gui/ui/panel_soft.png", 14, 14)
    padding (20, 9, 22, 10)
    xpos 24
    ypos 24

style notify_text:
    font "mia"
    size 15
    color MUI_TEXT

## ---------- 카드와 줄 ----------
screen mui_card(title):
    frame:
        style "mui_card"
        xfill True
        vbox:
            spacing 4
            text title style "mui_card_title"
            null height 2
            transclude

screen mui_opts(name, options):
    hbox:
        ysize 34
        fixed:
            xsize 116
            ysize 34
            text name style "mui_label"
        hbox:
            spacing 6
            yalign 0.5
            for label, action in options:
                textbutton label action action style "mui_pill_button" text_style "mui_pill_button_text"

screen mui_bar(name, value, extra=None):
    hbox:
        ysize 34
        fixed:
            xsize 116
            ysize 34
            text name style "mui_label"
        bar value value style "mui_slider"
        if extra:
            null width 14
            textbutton extra[0] action extra[1] style "mui_pill_button" text_style "mui_pill_button_text" yalign 0.5

## ---------- 메뉴 틀 ----------
screen mui_game_menu_frame(title):
    add gui.game_menu_background
    add Solid("#05060f") alpha 0.28

    ## 왼쪽 레일
    add Solid("#05060f") alpha 0.55 xsize 300
    add Solid(MUI_PINK) alpha 0.22 xsize 1 xpos 300
    add "gui/mia_logo.png" zoom 0.24 xpos 40 ypos 34
    hbox:
        xpos 58
        ypos 130
        spacing 10
        text "嘉夢" font "mia" size 15 kerning 3 color "#e9e4da" yalign 0.5
        add Solid(MUI_PINK) xsize 2 ysize 12 yalign 0.5
        text "가몽" font "mia" size 15 kerning 3 color "#e9e4da" yalign 0.5

    use navigation

    textbutton "←  돌아가기" action Return() style "mui_nav_button" text_style "mui_nav_button_text" xpos 58 yalign 1.0 yoffset -34

    ## 머리글
    vbox:
        xpos 352
        ypos 40
        spacing 4
        text MIA_MENU_SUB.get(title, "") font "mia" size 13 kerning 6 color MUI_PINK
        text title font "mia" size 40 kerning 2 color MUI_TEXT
        add Solid(MUI_PINK) xsize 44 ysize 3

    text "17일" font "mia" size 14 color "#6f6a7d" xalign 1.0 xoffset -40 ypos 48
