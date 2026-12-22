"""MIA 본편 배경 — 장소만 있고 사람은 없다. (제목 화면의 복도·폐막의 부엌과 같은 화풍)

320x180 픽셀로 그려 4배로 키운다. 결과: game/gui/scene/*.webp
아래쪽 1/4은 대사창에 가려지므로 중요한 것은 y=125 위에 둔다.

그리지 않은 것(대본의 단서와 부딪힌다)
  - 5년 전 부엌의 신발: 제4몽에서 "기록상 신발의 방향은 확인되지 않습니다"
  - 5년 전 부엌의 포스트잇: 그 장면 맨 끝에 미아가 붙인다
  - 제1몽·통화·교수의 시신·폐허: 어둠이 곧 내용이다

사용법: python tools/art/make_scenes.py game/gui   (Pillow, numpy 필요)
"""
import os
import sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

GUI = sys.argv[1]
OUT = os.path.join(GUI, "scene")
FONT = os.path.join(GUI, "..", "fonts", "MiaCueUI.otf")
os.makedirs(OUT, exist_ok=True)
W, H = 320, 180


def lerp(a, b, t):
    return a + (b - a) * t


def font(size):
    return ImageFont.truetype(FONT, size)


def glow(img, draw_fn, blur, k):
    """빛: 따로 그려 번지게 한 뒤 더한다."""
    g = Image.new("RGB", (W, H))
    draw_fn(ImageDraw.Draw(g))
    g = g.filter(ImageFilter.GaussianBlur(blur))
    return Image.fromarray(np.clip(np.array(img, np.float32) + np.array(g, np.float32) * k, 0, 255).astype(np.uint8))


def grade(img, mul=(1, 1, 1), sat=1.0, add=0):
    a = np.array(img, np.float32)
    grey = a.mean(axis=2, keepdims=True)
    a = (grey + (a - grey) * sat) * np.array(mul, np.float32) + add
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


def save(img, name, vignette=0.5, grain=4, seed=17):
    rng = np.random.default_rng(seed)
    a = np.array(img, np.int16) + rng.integers(-grain, grain + 1, (H, W, 1))
    big = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)).resize((W * 4, H * 4), Image.NEAREST)
    y, x = np.mgrid[0:H * 4, 0:W * 4].astype(np.float32)
    dist = np.sqrt(((x - 640) / 760) ** 2 + ((y - 340) / 520) ** 2)
    v = np.array(big, np.float32) * (1 - vignette * np.clip(dist, 0, 1.3) ** 2)[..., None]
    out = Image.fromarray(np.clip(v, 0, 255).astype(np.uint8))
    out.save(os.path.join(OUT, name + ".webp"), quality=90, method=6)


# ---------- 부엌 ----------
K = dict(wall=(86, 64, 70), wall_lo=(70, 52, 60), trim=(110, 84, 82), floor=(74, 50, 44), plank=(52, 34, 32),
         frame=(214, 192, 160), curtain=(150, 92, 96), curtain_dk=(118, 70, 78), table=(140, 96, 70), table_dk=(104, 70, 54),
         chair=(120, 82, 62), chair_dk=(90, 60, 48), plate=(236, 230, 216), egg=(250, 204, 90), egg_dk=(222, 160, 60),
         burnt=(96, 58, 34), tang=(255, 140, 40), leaf=(90, 150, 80), counter=(104, 80, 78), top=(170, 150, 130),
         cooker=(232, 228, 220), cooker_dk=(180, 176, 168), green=(90, 255, 140), fridge=(206, 204, 198), fridge_dk=(160, 158, 154),
         postit=(255, 230, 90), door=(96, 70, 62), door_dk=(70, 50, 46), cal=(236, 230, 220), red=(220, 60, 60), ink=(60, 50, 50),
         box=(196, 84, 92), rice=(250, 248, 240), mold=(150, 170, 150))


def chair(d, x, flip, c=K["chair"], dk=K["chair_dk"]):
    bx = x + (0 if flip else 18)
    d.rectangle([bx, 86, bx + 4, 132], fill=dk)
    d.rectangle([x, 110, x + 22, 114], fill=c)
    d.rectangle([x + 1, 114, x + 3, 136], fill=dk)
    d.rectangle([x + 19, 114, x + 21, 136], fill=dk)
    for y in (90, 97):
        d.line([(bx, y), (bx + 4, y)], fill=c)


def kitchen(food, past=False, sun=1.0, sky=((255, 222, 170), (255, 186, 140)), broken=False, hands=((0, -7), (4, 3))):
    img = Image.new("RGB", (W, H), K["wall"])
    d = ImageDraw.Draw(img)
    for x in range(0, W, 10):
        d.line([(x, 0), (x, 118)], fill=K["wall_lo"])
    d.rectangle([0, 116, W, 120], fill=K["trim"])
    d.rectangle([0, 120, W, H], fill=K["floor"])
    for k, y in enumerate((126, 134, 144, 156, 170)):
        d.line([(0, y), (W, y)], fill=K["plank"])
        for x in range((k * 37) % 60, W, 60):
            d.line([(x, y), (x, y + 8)], fill=K["plank"])
    wx0, wy0, wx1, wy1 = 124, 18, 204, 82
    for y in range(wy0, wy1):
        t = (y - wy0) / (wy1 - wy0)
        d.line([(wx0, y), (wx1, y)], fill=tuple(int(lerp(a, b, t)) for a, b in zip(*sky)))
    if sun:
        d.ellipse([170, 30, 190, 50], fill=(255, 245, 220))
    d.rectangle([wx0, wy0, wx1, wy1], outline=K["frame"], width=3)
    d.line([(164, wy0), (164, wy1)], fill=K["frame"], width=2)
    d.line([(wx0, 50), (wx1, 50)], fill=K["frame"], width=2)
    d.polygon([(110, 12), (130, 12), (122, 92), (108, 92)], fill=K["curtain"])
    d.polygon([(198, 12), (218, 12), (220, 92), (206, 92)], fill=K["curtain"])
    for x in (114, 120, 208, 214):
        d.line([(x, 14), (x - 1, 90)], fill=K["curtain_dk"])
    d.rectangle([106, 9, 222, 12], fill=K["frame"])
    # 달력: 5년 전에는 날짜가 읽히지 않는다
    d.rectangle([40, 24, 66, 54], fill=K["cal"], outline=K["ink"])
    d.rectangle([40, 24, 66, 30], fill=K["red"])
    if past:
        for gy in range(35, 52, 5):
            for gx in range(44, 64, 5):
                d.point([(gx, gy), (gx + 1, gy)], fill=K["ink"])
    else:
        d.text((44, 31), "17", font=font(15), fill=K["red"])
    d.line([(53, 20), (53, 24)], fill=K["ink"])
    d.ellipse([228, 22, 248, 42], fill=(230, 226, 214), outline=K["ink"])
    for hx, hy in hands:
        d.line([(238, 32), (238 + hx, 32 + hy)], fill=K["ink"])
    d.rectangle([0, 34, 24, 120], fill=K["door"])
    d.line([(24, 34), (24, 120)], fill=K["door_dk"], width=2)
    d.rectangle([18, 76, 21, 80], fill=K["frame"])
    if not past:      # 하루카가 바깥쪽으로 돌려놓은 한 켤레
        for y in (123, 127):
            d.polygon([(28, y + 1), (35, y), (36, y + 3), (28, y + 3)], fill=(40, 30, 34))
    d.rectangle([30, 84, 104, 120], fill=K["counter"])
    d.rectangle([28, 80, 106, 85], fill=K["top"])
    d.line([(67, 88), (67, 118)], fill=K["wall_lo"])
    d.rounded_rectangle([42, 62, 70, 80], radius=5, fill=K["cooker"], outline=K["cooker_dk"])
    d.rectangle([46, 64, 66, 66], fill=K["cooker_dk"])
    d.rectangle([62, 72, 64, 74], fill=K["green"])
    d.rectangle([250, 34, 300, 120], fill=K["fridge"], outline=K["fridge_dk"])
    d.line([(250, 66), (300, 66)], fill=K["fridge_dk"])
    d.rectangle([254, 44, 256, 58], fill=K["fridge_dk"])
    d.rectangle([254, 72, 256, 92], fill=K["fridge_dk"])
    if not past:
        d.rectangle([270, 74, 284, 87], fill=K["postit"])
        d.line([(272, 78), (282, 77)], fill=K["ink"])
        d.line([(272, 82), (279, 81)], fill=K["ink"])
    chair(d, 84, True)
    if broken:        # 미아의 의자: 다리가 썩어 내려앉았다
        dk, c = (58, 44, 40), (84, 66, 58)
        d.polygon([(210, 124), (232, 132), (231, 136), (209, 128)], fill=c)
        d.polygon([(231, 134), (236, 134), (246, 98), (242, 97)], fill=dk)
        d.line([(212, 128), (206, 137)], fill=dk, width=2)
        d.line([(222, 138), (234, 139)], fill=dk, width=2)
    else:
        chair(d, 214, False)
    d.rectangle([108, 102, 212, 108], fill=K["table"])
    d.rectangle([108, 108, 212, 110], fill=K["table_dk"])
    d.rectangle([114, 110, 118, 140], fill=K["table_dk"])
    d.rectangle([202, 110, 206, 140], fill=K["table_dk"])

    def rolls(xs, y=95, burnt=False):
        for i, x in enumerate(xs):
            d.rectangle([x, y, x + 6, y + 5], fill=K["egg"])
            d.line([(x + 2, y), (x + 2, y + 5)], fill=K["egg_dk"])
            if burnt and i == len(xs) - 1:
                d.rectangle([x + 3, y, x + 6, y + 5], fill=K["burnt"])
    if food == "lunchbox":
        d.rectangle([140, 94, 172, 101], fill=K["box"], outline=(150, 56, 66))
        d.rectangle([143, 92, 169, 95], fill=K["rice"])
        rolls((156, 163), 91)
        d.ellipse([184, 95, 191, 102], fill=K["tang"])
        d.point((187, 95), fill=K["leaf"])
    elif food in ("bowls", "mold"):
        for x in (122, 184):
            d.polygon([(x, 95), (x + 14, 95), (x + 11, 102), (x + 3, 102)], fill=K["plate"])
            d.rectangle([x + 2, 92, x + 12, 95], fill=K["mold"] if food == "mold" else K["rice"])
            if food == "mold":
                for px, py in ((3, 91), (6, 90), (9, 91), (11, 92)):
                    d.point((x + px, py), fill=(210, 220, 205))
    elif food == "one":
        d.polygon([(122, 95), (136, 95), (133, 102), (125, 102)], fill=K["plate"])
        d.rectangle([124, 92, 134, 95], fill=K["rice"])
        d.ellipse([144, 97, 176, 104], fill=K["plate"])
        d.polygon([(149, 97), (156, 94), (157, 100), (150, 101)], fill=K["egg"])
        rolls((158, 165), 96, burnt=True)
        d.rectangle([194, 99, 202, 101], fill=(34, 34, 44))       # 맞은편에 놓인 오래된 휴대전화
    if sun:
        def beam(b):
            b.polygon([(124, 18), (204, 18), (270, H), (150, H)], fill=(255, 196, 130))
            b.polygon([(124, 18), (204, 82), (240, 140), (120, 150)], fill=(255, 210, 150))
        img = glow(img, beam, 5, 0.20 * sun)
    return img


# ---------- 원근 복도 ----------
VX, VY = 160, 74
NEAR = (-40, -30, W + 40, H + 40)
FAR = (VX - 26, VY - 20, VX + 26, VY + 22)


def rect_at(t):
    return tuple(lerp(a, b, t) for a, b in zip(NEAR, FAR))


def depth(i):
    return 1 - 1 / (1 + i * 0.55) if i else 0.0


def shell(c):
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    (l0, t0, r0, b0), (l1, t1, r1, b1) = NEAR, FAR
    d.polygon([(l0, t0), (r0, t0), (r1, t1), (l1, t1)], fill=c["ceil"])
    d.polygon([(l0, b0), (r0, b0), (r1, b1), (l1, b1)], fill=c["floor"])
    d.polygon([(l0, t0), (l1, t1), (l1, b1), (l0, b0)], fill=c["left"])
    d.polygon([(r0, t0), (r1, t1), (r1, b1), (r0, b0)], fill=c["right"])
    d.rectangle([l1, t1, r1, b1], fill=c["end"])
    for k in range(-7, 8):
        d.line([(VX + k * 34, H + 40), (VX + k * 3.7, b1)], fill=c["line"])
    for i in range(1, 14):
        l, _, r, b = rect_at(depth(i))
        d.line([(l, b), (r, b)], fill=c["line"])
    return img, d


def wall_quad(side, i0, i1, a, b):
    """side -1 왼쪽 / 1 오른쪽 벽 위의 사각형. a·b 는 벽 높이의 비율(0 천장, 1 바닥)."""
    pts = []
    for i, order in ((i0, (a, b)), (i1, (b, a))):
        l, t, r, bt = rect_at(depth(i))
        x = l if side < 0 else r
        pts += [(x, lerp(t, bt, order[0])), (x, lerp(t, bt, order[1]))]
    return pts


def lamps(img, on, off, dead, k):
    for i in range(1, 11):
        l, t, r, b = rect_at(depth(i))
        w, h, y = (r - l) * 0.10, max(1, (b - t) * 0.025), lerp(t, b, 0.04)
        lit = i not in dead
        if lit:
            img = glow(img, lambda g: g.ellipse([VX - w * 2.2, y - h * 6, VX + w * 2.2, y + h * 9], fill=on), 3 + 6 * (1 - depth(i)), k)
        ImageDraw.Draw(img).rectangle([VX - w, y, VX + w, y + h], fill=on if lit else off)
    return img


def school_corridor():
    """하루카가 지나온 쪽부터 형광등이 꺼진 밤의 교수실 복도."""
    img, d = shell(dict(ceil=(14, 18, 48), floor=(16, 20, 54), left=(22, 30, 78), right=(26, 32, 84), end=(10, 12, 34), line=(30, 38, 92)))
    for side, i0, colname in ((-1, 0.8, (80, 220, 255)), (-1, 3.0, (80, 220, 255)), (1, 1.0, (255, 190, 90)), (1, 3.4, (80, 220, 255)), (-1, 6, (80, 220, 255)), (1, 7, (80, 220, 255))):
        q = wall_quad(side, i0, i0 + 1.2, 0.20, 1.0)
        d.polygon(q, fill=(34, 30, 86), outline=(70, 60, 140))
        is_prof = colname == (255, 190, 90)
        d.polygon(wall_quad(side, i0 + 0.35, i0 + 0.85, 0.28, 0.46), fill=(24, 34, 74) if not is_prof else (120, 96, 60))
        if is_prof:      # 반쯤 열린 교수실: 문틈의 빛
            d.polygon(wall_quad(side, i0 + 1.02, i0 + 1.2, 0.20, 1.0), fill=(255, 206, 120))
        l, t, r, b = rect_at(depth(i0 + 0.6))
        x, y = (l if side < 0 else r), lerp(t, b, 0.15)
        w = max(5, (b - t) * 0.055)
        d.rectangle([x - w, y - w * 0.35, x + w, y + w * 0.35], fill=(14, 18, 52), outline=colname)
    img = lamps(img, (220, 245, 255), (40, 48, 86), (1, 2, 3, 4, 7), 0.20)
    img = glow(img, lambda g: g.polygon([(238, 122), (262, 140), (196, 150), (200, 128)], fill=(255, 190, 100)), 6, 0.30)
    return img


def eden(shutter=False):
    """하얀 복도. 긁힌 선과 17, H-01 대기실. shutter: 돌아본 쪽의 문틀(문은 door() 가 따로)."""
    img, d = shell(dict(ceil=(150, 160, 170), floor=(128, 138, 150), left=(178, 188, 196), right=(188, 196, 202), end=(120, 130, 142), line=(142, 152, 164)))
    rng = np.random.default_rng(1717)
    # 벽을 따라 끝까지 이어지는 얕은 긁힌 선
    for f in (0.60, 0.615, 0.64):
        pts = []
        for s in range(0, 40):
            l, t, r, b = rect_at(s / 39 * 0.97)
            pts.append((l, lerp(t, b, f + rng.uniform(-0.006, 0.006))))
        d.line(pts, fill=(120, 112, 120))
    for i, size in ((0.62, 15), (1.35, 11), (2.3, 8), (3.6, 6)):
        l, t, r, b = rect_at(depth(i))
        d.text((l + 3, lerp(t, b, 0.44)), "17", font=font(size), fill=(150, 84, 92))
    # H-01 대기실: 한 뼘 열린 문틈으로 하얀 침대 끝
    if not shutter:
        d.polygon(wall_quad(1, 0.95, 2.1, 0.20, 1.0), fill=(150, 162, 172), outline=(110, 122, 134))
        d.polygon(wall_quad(1, 1.75, 2.1, 0.20, 1.0), fill=(24, 28, 40))
        d.polygon(wall_quad(1, 1.80, 2.1, 0.70, 0.78), fill=(244, 246, 248))
        d.polygon(wall_quad(1, 1.92, 1.98, 0.68, 0.84), fill=(110, 66, 50))      # 가죽 끈
        l, t, r, b = rect_at(depth(1.4))
        y = lerp(t, b, 0.13)
        d.rectangle([r - 15, y - 6, r + 15, y + 5], fill=(70, 82, 98))
        d.text((r - 12, y - 7), "H-01", font=font(10), fill=(236, 244, 250))
        d.polygon(wall_quad(1, 4.0, 5.2, 0.20, 1.0), fill=(160, 170, 180), outline=(120, 130, 142))
        d.polygon(wall_quad(-1, 5.0, 6.4, 0.20, 1.0), fill=(154, 164, 174), outline=(120, 130, 142))
        img = lamps(img, (250, 253, 255), (120, 128, 138), (6,), 0.10)
        return grade(img, (0.62, 0.68, 0.74))
    img = lamps(img, (250, 253, 255), (90, 96, 108), (1, 2, 3, 5), 0.06)
    d = ImageDraw.Draw(img)
    d.rectangle([0, DOOR_FLOOR, W, H], fill=(112, 120, 134))                         # 문 이쪽 바닥
    for x in range(-60, W + 60, 34):
        d.line([(x, H), (160 + (x - 160) * 0.62, DOOR_FLOOR)], fill=(126, 134, 148))
    d.rectangle([36, 0, 44, DOOR_FLOOR + 3], fill=(60, 64, 80))
    d.rectangle([276, 0, 284, DOOR_FLOOR + 3], fill=(60, 64, 80))
    return glow(grade(img, (0.50, 0.46, 0.54)), lambda g: g.rectangle([44, 0, 276, 30], fill=(255, 40, 50)), 16, 0.12)


DOOR_FLOOR = 124        # 문이 닿을 바닥(그림 좌표). game/mia_place.rpy 의 MIA_DOOR_OPEN 과 함께 쓴다


def door():
    """내려오는 문만. 맨 아래가 바닥에 닿은 자리로 그리고, 게임이 위로 올려 놓고 시작한다."""
    img = Image.new("RGBA", (W, H))
    d = ImageDraw.Draw(img)
    b = DOOR_FLOOR
    d.rectangle([45, 0, 275, b], fill=(48, 47, 64, 255))
    for y in range(b - 9, 0, -7):
        d.line([(45, y), (275, y)], fill=(35, 34, 50, 255))
        d.line([(45, y + 1), (275, y + 1)], fill=(61, 59, 78, 255))
    d.rectangle([45, b - 5, 275, b], fill=(116, 92, 34, 255))
    for x in range(45, 270, 14):
        d.polygon([(x, b), (x + 7, b), (x + 12, b - 5), (x + 5, b - 5)], fill=(20, 18, 24, 255))
    return img


def door_lamp():
    g = Image.new("L", (W, H))
    ImageDraw.Draw(g).ellipse([140, -14, 180, 22], fill=230)
    img = Image.new("RGBA", (W, H), (255, 40, 50, 0))
    img.putalpha(g.filter(ImageFilter.GaussianBlur(12)))
    ImageDraw.Draw(img).rectangle([155, 3, 165, 8], fill=(255, 96, 90, 255))
    return img


def save_layer(img, name):
    """다른 그림 위에 겹칠 투명한 그림."""
    img.resize((W * 4, H * 4), Image.NEAREST).save(os.path.join(OUT, name + ".webp"), quality=90, method=6)


def gate():
    """복도 끝의 거대한 문. 위의 홈 열세 개 중 열둘에는 날짜가 새겨져 있고 마지막은 비어 있다.
    날짜는 읽히지 않게 긁힌 자국으로만. 문지기는 그리지 않는다."""
    img = Image.new("RGB", (W, H), (96, 106, 118))
    d = ImageDraw.Draw(img)
    fl, fr, ft, fb = 62, 258, -4, 126
    d.polygon([(0, 0), (W, 0), (fr, ft), (fl, ft)], fill=(84, 92, 104))
    d.polygon([(0, H), (W, H), (fr, fb), (fl, fb)], fill=(72, 80, 92))
    d.polygon([(0, 0), (fl, ft), (fl, fb), (0, H)], fill=(104, 114, 126))
    d.polygon([(W, 0), (fr, ft), (fr, fb), (W, H)], fill=(108, 118, 130))
    for k in range(-7, 8):
        d.line([(160 + k * 21, H), (160 + k * 13, fb)], fill=(82, 90, 102))
    for y in (132, 141, 154, 172):
        k = (y - fb) / (H - fb)
        d.line([(lerp(fl, 0, k), y), (lerp(fr, W, k), y)], fill=(82, 90, 102))
    for f in (0.62, 0.64, 0.67):                                     # 복도를 따라온 긁힌 선이 여기서 끊긴다
        d.line([(0, H * f), (fl - 6, lerp(ft, fb, f))], fill=(70, 62, 72))
    d.rectangle([fl, 0, fr, fb], fill=(40, 46, 60))                    # 문틀
    d.rectangle([fl, 0, fl + 3, fb], fill=(58, 66, 84))
    d.rectangle([fr - 3, 0, fr, fb], fill=(28, 32, 44))
    x0, x1, y0 = 78, 242, 34
    d.rectangle([x0, y0, x1, fb], fill=(66, 74, 92))
    for a, b in ((x0, 159), (161, x1)):                               # 두 짝의 강철 문
        d.rectangle([a, y0, b, fb], fill=(68, 76, 94), outline=(94, 104, 126))
        for y in (y0 + 8, y0 + 36, y0 + 64):
            d.rectangle([a + 7, y, b - 7, y + 22], fill=(58, 65, 82), outline=(48, 54, 70))
            d.line([(a + 8, y + 22), (b - 7, y + 22)], fill=(92, 102, 124))
        for y in range(y0 + 4, fb, 14):
            for x in (a + 3, b - 3):
                d.point((x, y), fill=(130, 140, 160))
    d.rectangle([159, y0, 161, fb], fill=(12, 14, 22))
    d.rectangle([150, 74, 170, 90], fill=(34, 38, 52), outline=(104, 114, 136))
    d.rectangle([157, 80, 163, 83], fill=(150, 40, 46))                 # 잠겨 있다
    d.rectangle([70, 10, 250, 28], fill=(52, 58, 74), outline=(86, 96, 116))      # 홈 열세 개
    rng = np.random.default_rng(13)
    for k in range(13):
        x = 74 + k * 13.4
        last = k == 12
        d.rectangle([x, 13, x + 10, 25], fill=(20, 23, 34), outline=(34, 38, 52))
        if not last:
            for row in (16, 19, 22):
                n = x + 2
                while n < x + 9:
                    w = int(rng.integers(1, 3))
                    d.line([(n, row), (min(n + w, x + 8), row)], fill=(168, 176, 190))
                    n += w + 2
    img = glow(img, lambda g: g.ellipse([224, 6, 256, 32], fill=(210, 230, 255)), 7, 0.55)      # 비어 있는 마지막 자리
    img = glow(img, lambda g: g.ellipse([146, 72, 174, 92], fill=(255, 40, 46)), 8, 0.30)
    return grade(img, (0.80, 0.84, 0.92))


# ---------- 연구실 ----------
def lab():
    img = Image.new("RGB", (W, H), (14, 18, 36))
    d = ImageDraw.Draw(img)
    for x in range(0, W, 32):
        d.line([(x, 0), (x, 112)], fill=(19, 24, 46))
    d.rectangle([0, 112, W, H], fill=(20, 24, 42))
    d.rectangle([14, 16, 74, 70], fill=(10, 16, 44), outline=(44, 54, 88), width=2)               # 밤의 창
    for x, y, c in ((22, 58, (255, 200, 110)), (30, 52, (120, 190, 255)), (41, 60, (255, 200, 110)), (54, 55, (120, 190, 255)), (63, 61, (255, 200, 110))):
        d.rectangle([x, y, x + 1, y + 1], fill=c)
    d.line([(44, 16), (44, 70)], fill=(44, 54, 88))
    d.ellipse([88, 20, 106, 38], fill=(190, 198, 214), outline=(50, 56, 80))                       # 새벽 한 시
    d.line([(97, 29), (97, 22)], fill=(30, 34, 54))
    d.line([(97, 29), (100, 25)], fill=(30, 34, 54))
    for sy in (30, 54, 78):                                                                     # 시약 선반
        d.rectangle([246, sy + 14, 312, sy + 16], fill=(52, 60, 92))
        for k, x in enumerate(range(250, 308, 9)):
            h = 8 + (k * 5 + sy) % 5
            c = [(70, 150, 190), (150, 80, 130), (90, 110, 150), (190, 150, 80)][(k + sy // 24) % 4]
            d.rectangle([x, sy + 14 - h, x + 5, sy + 13], fill=tuple(int(v * 0.55) for v in c), outline=(60, 70, 104))
    d.rectangle([20, 108, 300, 116], fill=(58, 64, 92))                                           # 책상
    d.rectangle([20, 116, 300, 119], fill=(36, 40, 64))
    d.rectangle([112, 40, 208, 100], fill=(30, 34, 52), outline=(66, 74, 104), width=2)            # 모니터
    d.rectangle([116, 44, 204, 96], fill=(6, 22, 34))
    d.rectangle([152, 100, 168, 106], fill=(40, 46, 70))
    d.rectangle([140, 105, 180, 108], fill=(50, 56, 82))
    rng = np.random.default_rng(100)
    seq = [(80, 220, 255), (255, 80, 165), (120, 255, 190), (255, 200, 100)]
    for x in range(121, 200, 3):                                                                # 두 줄의 염기서열이 완전히 같다
        c = seq[int(rng.integers(4))]
        h = int(rng.integers(6, 15))
        d.rectangle([x, 64 - h, x + 1, 64], fill=c)
        d.rectangle([x, 74, x + 1, 74 + h], fill=c)
    d.line([(120, 69), (200, 69)], fill=(40, 90, 110))
    d.rectangle([222, 104, 234, 107], fill=(20, 22, 34))                                           # 휴대전화
    d.line([(223, 104), (233, 104)], fill=(80, 90, 120))
    d.rectangle([84, 98, 92, 107], fill=(180, 176, 168))                                          # 식은 차
    d.rectangle([92, 100, 94, 104], outline=(180, 176, 168))
    for x in (60, 66, 72):
        d.rectangle([x, 96, x + 2, 107], fill=(80, 130, 160))
    img = glow(img, lambda g: g.rectangle([104, 34, 216, 116], fill=(60, 190, 230)), 14, 0.30)
    return glow(img, lambda g: g.polygon([(100, 118), (220, 118), (260, 170), (60, 170)], fill=(50, 150, 190)), 10, 0.22)


# ---------- 코어 ----------
def core(state, beat=1.0):
    """state: s07(열두 가닥이 이어져 있다) / empty(가닥이 없다, 아직 켜져 있다) / off(꺼지고 비상등만)
    미아의 형상은 그리지 않는다: 가닥이 모이는 자리만 비어 있다. beat: 빛의 세기(맥박)."""
    on = state != "off"
    img = Image.new("RGB", (W, H), (8, 10, 24))
    d = ImageDraw.Draw(img)
    d.polygon([(0, 180), (0, 150), (110, 108), (210, 108), (320, 150), (320, 180)], fill=(14, 18, 36))
    rng = np.random.default_rng(12)
    for side in (-1, 1):                                                                         # 서버 랙
        for i in range(6):
            a, b = depth(i * 1.1), depth(i * 1.1 + 0.9)
            x0, x1 = 160 + side * lerp(176, 52, a), 160 + side * lerp(176, 52, b)
            t0, t1, b0, b1 = lerp(-14, 40, a), lerp(-14, 40, b), lerp(160, 108, a), lerp(160, 108, b)
            d.polygon([(x0, t0), (x1, t1), (x1, b1), (x0, b0)], fill=(20, 24, 46), outline=(34, 40, 70))
            for k in range(1, 12):
                f = k / 12
                y0, y1 = lerp(t0, b0, f), lerp(t1, b1, f)
                d.line([(x0, y0), (x1, y1)], fill=(28, 33, 60))
                if on and rng.random() < 0.75:
                    s = rng.uniform(0.15, 0.85)
                    d.point((lerp(x0, x1, s), lerp(y0, y1, s) - 2), fill=[(80, 220, 255), (255, 80, 165), (120, 255, 190)][int(rng.integers(3))])
    for k in range(15):                                                                          # 바닥의 케이블
        x = lerp(-30, 350, k / 14)
        bend = 14 * np.sin(k * 2.1)
        pts = [(lerp(x, 160 + (k - 7) * 2.6, s) + bend * np.sin(s * np.pi), lerp(184, 120, s)) for s in np.linspace(0, 1, 14)]
        d.line(pts, fill=(30, 40, 78) if k % 3 else (58, 34, 66), width=2)
    d.ellipse([112, 112, 208, 130], fill=(26, 32, 58), outline=(56, 66, 106))
    d.rectangle([122, 4, 198, 12], fill=(30, 36, 62), outline=(56, 66, 106))
    if on:
        img = glow(img, lambda g: g.rectangle([124, 12, 196, 120], fill=(40, 130, 230)), 20, 0.75 * beat)
        d = ImageDraw.Draw(img)
    d.rectangle([126, 12, 194, 118], fill=(16, 52, 104) if on else (14, 18, 32), outline=(110, 200, 255) if on else (52, 60, 88))
    d.line([(132, 14), (132, 116)], fill=(60, 130, 200) if on else (30, 36, 56))
    if state == "s07":
        for k in range(12):                                                                      # 머리에 꽂힌 열두 가닥
            d.line([(131 + k * 5.2, 13), (131 + k * 5.2 + (k - 5.5) * -0.6, 26), (154 + k * 1.1, 44)], fill=(120, 170, 214))
        img = glow(img, lambda g: g.ellipse([146, 34, 174, 62], fill=(120, 200, 255)), 9, 0.55 * beat)      # 가닥이 모이는 빈 자리
        if beat > 1:                                                                            # 케이블을 타고 번지는 빛
            img = glow(img, lambda g: g.polygon([(118, 122), (202, 122), (280, 176), (40, 176)], fill=(30, 90, 190)), 10, 0.40)
    if on:                                                                                      # 열세 번째 단자
        img = glow(img, lambda g: g.ellipse([172, 38, 184, 50], fill=(255, 255, 255)), 3, 0.9)
        ImageDraw.Draw(img).rectangle([176, 42, 180, 46], fill=(255, 255, 255))
    else:
        for x in (34, 286):
            img = glow(img, lambda g: g.ellipse([x - 16, 2, x + 16, 34], fill=(255, 40, 40)), 14, 0.8)
            ImageDraw.Draw(img).rectangle([x - 4, 14, x + 4, 18], fill=(255, 80, 70))
    return img


# ---------- 하얀 공간의 식탁 ----------
def table(chairs, dark=False, food=True, desk=True):
    """chairs: 'h' 하루카(왼쪽) · 'm' 미아(오른쪽) · 'o' 관찰자(화면을 본다)"""
    top, bot = ((8, 8, 12), (22, 21, 26)) if dark else ((206, 204, 200), (184, 180, 174))
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    for y in range(H):
        d.line([(0, y), (W, y)], fill=tuple(int(lerp(a, b, y / H)) for a, b in zip(top, bot)))
    if dark:
        img = glow(img, lambda g: g.ellipse([70, 96, 250, 150], fill=(150, 140, 120)), 16, 0.45)
    else:
        img = grade(img)
        shade = Image.new("L", (W, H))
        ImageDraw.Draw(shade).ellipse([78, 122, 244, 142], fill=90)
        m = np.array(shade.filter(ImageFilter.GaussianBlur(6)), np.float32)[..., None] / 255
        img = Image.fromarray((np.array(img, np.float32) * (1 - m * 0.55)).astype(np.uint8))
    d = ImageDraw.Draw(img)
    c, dk = ((104, 78, 64), (72, 54, 46)) if dark else (K["chair"], K["chair_dk"])
    if "o" in chairs:       # 등받이가 뒤, 앉는 자리가 이쪽: 화면을 향한 의자
        d.rectangle([147, 62, 150, 112], fill=dk)
        d.rectangle([170, 62, 173, 112], fill=dk)
        for y in (64, 72, 80):
            d.rectangle([150, y, 170, y + 3], fill=c)
        d.polygon([(147, 98), (173, 98), (177, 106), (143, 106)], fill=c)
        if not desk:
            for x in (143, 174):
                d.rectangle([x, 106, x + 3, 132], fill=dk)
    if "h" in chairs:
        chair(d, 84, True, c, dk)
    if "m" in chairs:
        chair(d, 214, False, c, dk)
    if desk:
        t, tdk = ((120, 86, 66), (82, 60, 48)) if dark else (K["table"], K["table_dk"])
        d.rectangle([108, 102, 212, 108], fill=t)
        d.rectangle([108, 108, 212, 110], fill=tdk)
        d.rectangle([114, 110, 118, 140], fill=tdk)
        d.rectangle([202, 110, 206, 140], fill=tdk)
        if food:
            d.ellipse([144, 97, 176, 104], fill=(250, 248, 242) if not dark else (190, 186, 176))
            for x in (150, 157, 164):
                d.rectangle([x, 95, x + 6, 100], fill=K["egg"])
                d.line([(x + 2, 95), (x + 2, 100)], fill=K["egg_dk"])
            for x in (182, 191):
                d.ellipse([x, 95, x + 7, 102], fill=K["tang"])
                d.point((x + 3, 95), fill=K["leaf"])
        if "o" in chairs:   # 세 사람의 식기
            for x in (118, 135, 201):
                d.polygon([(x, 97), (x + 8, 97), (x + 6, 102), (x + 2, 102)], fill=(236, 232, 222) if not dark else (180, 176, 166))
    return img


HANDS_MORNING = ((-4, 3), (-7, 1))
DAWN = ((150, 170, 196), (196, 190, 190))
save(lab(), "lab", 0.5)
save(kitchen("lunchbox", past=True, hands=HANDS_MORNING), "kitchen_past", 0.45)
save(school_corridor(), "corridor", 0.5)
save(eden(), "eden", 0.5)
save(eden(shutter=True), "firedoor", 0.55)
save_layer(door(), "firedoor_door")
save(gate(), "gate", 0.5)
save_layer(door_lamp(), "firedoor_lamp")
save(core("s07", 0.7), "core", 0.45)
save(core("s07", 1.35), "core_beat", 0.45)
save(core("empty"), "core_empty", 0.5)
save(core("off"), "core_off", 0.4)
COLD = dict(past=True, sun=0, sky=((60, 100, 150), (40, 70, 120)), hands=HANDS_MORNING)
save(grade(kitchen("bowls", **COLD), (0.55, 0.70, 0.95), 0.45), "kitchen_cold", 0.6)
save(grade(kitchen("mold", broken=True, **COLD), (0.44, 0.58, 0.74), 0.30), "kitchen_rot", 0.7)
save(table("hm"), "table", 0.22, 2)
save(table("hmo"), "table_three", 0.30, 2)
save(table("hmo", dark=True, food=False), "chairs_3", 0.5)
save(table("ho", dark=True, food=False), "chairs_2", 0.5)
save(table("o", dark=True, food=False, desk=False), "chairs_1", 0.6)
NOW = dict(sky=DAWN, hands=HANDS_MORNING)
save(grade(kitchen("", sun=0, **NOW), (0.74, 0.80, 0.92), 0.70), "kitchen_now", 0.5)
save(grade(kitchen("one", sun=0, **NOW), (0.74, 0.80, 0.92), 0.70), "kitchen_meal", 0.5)
save(kitchen("one", hands=HANDS_MORNING), "kitchen_sun", 0.45)
print("ok", len(os.listdir(OUT)))
