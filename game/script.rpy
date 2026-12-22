## 시작 지점. 런처가 만든 script.rpy를 이 파일로 바꿔 넣는다.
label start:
    $ config.window_title = "MIA"
    $ renpy.music.stop(fadeout=2.0)
    ## 진짜 경고 (쿠키 이야기의 뒤늦은 경고문과 별개)
    scene black
    show screen mia_start_warning
    with Dissolve(0.6)
    $ renpy.pause(4.0)
    hide screen mia_start_warning
    with Dissolve(0.6)
    jump mia_story

screen mia_start_warning():
    text "이 작품에는 공포·상실·강박, 학대와 신체 훼손 묘사 등 트라우마를 자극할 수 있는 장면이 있습니다." font "mia" size 22 color "#c9c4bb" xalign 0.5 yalign 0.5
