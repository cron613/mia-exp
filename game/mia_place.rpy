## 배경 그림 — 장소만 보여 준다. 사람은 그리지 않는다. 움직이는 곳은 둘뿐이다.
##   방화문: 종이 울릴 때마다 문 그림의 높이만 바꾼다. 남은 틈의 일정 비율씩 줄어서 끝내 다 닫히지는 않는다.
##   코어: 어두운 그림 위에서 밝은 그림의 투명도만 바꾼다(맥박).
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
        fixed at mia_place_fade:
            add "gui/scene/%s.webp" % name
            if name == "firedoor" and mia_place_has("firedoor_door", "firedoor_lamp"):
                add "gui/scene/firedoor_door.webp" at mia_door_move(mia_door_y())
                add "gui/scene/firedoor_lamp.webp"
            elif name == "core" and mia_place_has("core_beat"):
                add "gui/scene/core_beat.webp" at mia_core_beat

## 문: 지금 높이에서 다음 높이까지 무겁게. 끝에서 살짝 멎는다.
transform mia_door_move(y):
    easeout 0.55 yoffset y

## 맥박: 쿵-쿵 하고 쉰다. 소리(space.pulse)와 같은 2.4초 박자, 두 박 사이 0.3초. 단계로 끊어 바꿔서 느린 컴퓨터에서도 가볍다.
transform mia_core_beat:
    alpha 0.0
    block:
        alpha 0.55
        pause 0.08
        alpha 1.0
        pause 0.12
        alpha 0.6
        pause 0.10
        alpha 0.3
        pause 0.08
        alpha 0.75
        pause 0.12
        alpha 0.45
        pause 0.12
        alpha 0.25
        pause 0.14
        alpha 0.1
        pause 0.16
        alpha 0.0
        pause 1.48
        repeat

init python:
    MIA_DOOR_OPEN = 448       # 처음 열려 있는 높이(화면 픽셀)
    MIA_DOOR_KEEP = 0.864     # 종 한 번에 남는 틈의 비율: 스무 번이면 손바닥 하나만큼 남는다

    def mia_door_y():
        return -int(round(MIA_DOOR_OPEN * MIA_DOOR_KEEP ** max(0, store.firedoor_bells)))

    def mia_place_has(*names):
        return all(renpy.loadable("gui/scene/%s.webp" % n) for n in names)

    def mia_place(name=None):
        """두 자리를 번갈아 써서 앞 그림이 사라지는 동안 다음 그림이 떠오른다."""
        if name == store.mia_place_now:
            return
        renpy.hide_screen("mia_place_%d" % store.mia_place_slot)
        store.mia_place_now = name
        if name and renpy.loadable("gui/scene/%s.webp" % name):
            store.mia_place_slot = 1 - store.mia_place_slot
            renpy.show_screen("mia_place_layer", name, _tag="mia_place_%d" % store.mia_place_slot)
