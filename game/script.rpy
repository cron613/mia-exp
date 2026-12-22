## 시작 지점. 런처가 만든 script.rpy를 이 파일로 바꿔 넣는다.
label start:
    $ config.window_title = "MIA"
    $ renpy.music.stop(fadeout=2.0)
    ## 진짜 경고 (쿠키 이야기의 뒤늦은 경고문과 별개)
    scene black
    show screen mia_start_warning
    with Dissolve(0.6)
    $ renpy.pause(8.0)
    hide screen mia_start_warning
    with Dissolve(0.6)
    jump mia_story

## MIA 의 말투지만 내용은 진짜 경고다: 무엇이 나오는지와 그만둘 수 있다는 사실은 돌려 말하지 않는다.
## 마지막 줄은 제13몽의 "귀하께서는 언제든 해당 장면의 관람을 종료할 수 있습니다."로 돌아온다.
screen mia_start_warning():
    vbox:
        xalign 0.5
        yalign 0.47
        spacing 16
        text "입학 전 안내" font "mia" size 28 color "#ece8e1" xalign 0.5
        null height 8
        text "본 작품에는 공포, 상실, 강박, 학대, 신체 훼손 묘사가 포함되어 있습니다." font "mia" size 22 color "#c9c4bb" xalign 0.5
        text "트라우마를 자극할 수 있습니다." font "mia" size 22 color "#c9c4bb" xalign 0.5
        null height 8
        text "귀하께서는 언제든 관람을 종료할 수 있습니다." font "mia" size 22 color "#7fd4e0" xalign 0.5
        text "— MIA" font "mia" size 18 color "#8f8f8f" xalign 0.5
