## 배경 그림 — 장소만 보여 준다. 사람은 그리지 않는다.
## 그림은 game/gui/scene/이름.webp, 만드는 코드는 tools/art/make_scenes.py.
## 대본에서:  $ mia_place("core")   바꾸기      $ mia_place(None)   어둠으로
## 어둠이 곧 내용인 곳(제1몽 · 거절한 전화 · 교수의 방 안 · 미아의 시점 · 마지막 독백)에는 넣지 않는다.
## 설정 › 일반 › 화면 「배경 그림」에서 끌 수 있다. 그림 파일이 없으면 예전처럼 검은 화면으로 간다.

default persistent.mia_no_place = False
default mia_place_now = None
default mia_place_slot = 0

transform mia_place_fade:
    on show:
        alpha 0.0
        linear 1.2 alpha 1.0
    on hide:
        linear 1.2 alpha 0.0

## 몽 표지(120)·대사창(1)보다 뒤, 배경 색(-90)보다 앞
screen mia_place_layer(name):
    zorder -80
    if not persistent.mia_no_place:
        add "gui/scene/%s.webp" % name at mia_place_fade

init python:
    def mia_place(name=None):
        """두 자리를 번갈아 써서 앞 그림이 사라지는 동안 다음 그림이 떠오른다."""
        if name == store.mia_place_now:
            return
        renpy.hide_screen("mia_place_%d" % store.mia_place_slot)
        store.mia_place_now = name
        if name and renpy.loadable("gui/scene/%s.webp" % name):
            store.mia_place_slot = 1 - store.mia_place_slot
            renpy.show_screen("mia_place_layer", name, _tag="mia_place_%d" % store.mia_place_slot)
