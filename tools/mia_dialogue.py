#!/usr/bin/env python3
"""
mia_dialogue.py — 대사 관리 도구. Ren'Py 없이 .rpy 를 읽기만 한다(게임 파일은 고치지 않는다).

    python tools/mia_dialogue.py script   [출력.md]   대본으로 뽑기 (기본: docs/대본.md, 뽑아 쓰는 생성물이라 소스에 넣어 두지 않음) — 읽기·교정·공동 작가와 나누기용
    python tools/mia_dialogue.py check                 대사 점검 (너무 긴 줄, 공백, 말줄임표, 괄호, 같은 줄 반복)
    python tools/mia_dialogue.py stats                 몽별 대사 수 · 지문 비율 · 예상 읽기 시간 · 화자
    python tools/mia_dialogue.py find  "말"            그 말이 들어간 대사를 파일:줄과 함께 찾기

읽는 파일: game/mia_story.rpy(본편), game/mia_bap.rpy(쿠키 이야기)
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAME = os.path.join(ROOT, "game")
FILES = ["mia_story.rpy", "mia_bap.rpy"]

LONG_LINE = 110          # 이보다 길면 대사창이 꽉 찬다
CHARS_PER_SEC = 8.0      # 예상 읽기 속도(글자/초) — 대략값
CLICK_SEC = 0.6          # 줄마다 넘기는 시간

SAY = re.compile(r'^(\s*)([A-Za-z_]\w*)\s+"((?:[^"\\]|\\.)*)"(.*)$')
MONG = re.compile(r'call\s+mia_mong\(\s*(\d+)\s*,\s*"([^"]*)"\s*,\s*"([^"]*)"')
CHOICE = re.compile(r'call\s+screen\s+mia_choice\(\s*\[(.*?)\]')
CUE = re.compile(r'(?:cue\.(?:play|place)|sfx|bell)\(\s*"?([\w\.]+)"?')
SCENE = re.compile(r'cue\.scene\(\s*"([\w\.]+)"')
NOT_SPEAKERS = {"text", "label", "textbutton", "add", "key", "use", "input", "timer", "style", "define", "default",
                "window", "show", "hide", "scene", "call", "jump", "play", "voice", "image", "font", "color",
                "action", "screen", "transform", "init", "python", "menu", "return", "pause", "with", "at"}


def speakers():
    """define 이름 = Character("보이는 이름", …) → {이름: 보이는 이름}"""
    names = {}
    for f in os.listdir(GAME):
        if not f.endswith(".rpy"):
            continue
        for line in open(os.path.join(GAME, f), encoding="utf-8"):
            m = re.match(r'define\s+(\w+)\s*=\s*Character\(\s*(None|"([^"]*)")', line)
            if m:
                names[m.group(1)] = m.group(3) if m.group(3) is not None else ""
    return names


def parse():
    """(파일, 줄 번호, 종류, 몽 번호, 화자 이름, 글) 목록.
    종류: mong(몽 표지) · say(대사) · narr(지문 d) · sys(화면 글자 sy) · choice(선택지) · sound(소리) · cookie(쿠키 이야기 시작)"""
    names = speakers()
    items = []
    for fname in FILES:
        path = os.path.join(GAME, fname)
        if not os.path.exists(path):
            continue
        mong = 0 if fname == "mia_story.rpy" else "???"
        if fname == "mia_bap.rpy":
            items.append((fname, 0, "cookie", mong, "", "제???몽 · 家夢 (쿠키 이야기)"))
        for no, line in enumerate(open(path, encoding="utf-8"), 1):
            st = line.strip()
            if not st or st.startswith("#"):
                continue
            m = MONG.search(st)
            if m:
                mong = int(m.group(1))
                items.append((fname, no, "mong", mong, "", "제%s몽 %s · %s" % (m.group(1), m.group(2), m.group(3))))
                continue
            m = CHOICE.search(st)
            if m:
                opts = re.findall(r'"([^"]*)"', m.group(1))
                items.append((fname, no, "choice", mong, "", " / ".join(opts)))
                continue
            m = SCENE.search(st)
            if m:
                items.append((fname, no, "sound", mong, "", "장소: " + m.group(1)))
                continue
            if st.startswith("$") or st.startswith("call"):
                b = re.search(r'\bbell\(\s*(\d+)', st)
                if b:
                    items.append((fname, no, "sound", mong, "", "종 %s번" % b.group(1)))
                    continue
                m = CUE.search(st)
                if m and not st.startswith("$ cue.stop"):
                    items.append((fname, no, "sound", mong, "", m.group(1)))
                continue
            m = SAY.match(line)
            if not m or m.group(2) in NOT_SPEAKERS or m.group(2) not in names:
                continue
            who, text = m.group(2), m.group(3).replace('\\"', '"')
            kind = "narr" if who in ("d", "dn") else ("sys" if who == "sy" else "say")
            items.append((fname, no, kind, mong, names.get(who, who), text))
    return items


# ---------- 대본 ----------
def cmd_script(out=None):
    out = out or os.path.join(ROOT, "docs", "대본.md")
    items = parse()
    lines = ["# MIA 대본", "",
             "> tools/mia_dialogue.py 로 게임 파일에서 뽑은 대본입니다. 고칠 때는 게임 파일(.rpy)을 고치고 다시 뽑으세요.",
             "> 각 줄 끝의 `(파일:줄)` 이 게임 파일의 위치입니다.", "",
             "표기: **화자** 대사 · *지문* · 〔화면 글자〕 · ▷ 선택지 · ♪ 소리", ""]
    for fname, no, kind, mong, who, text in items:
        where = " `(%s:%d)`" % (fname.replace(".rpy", ""), no)
        if kind in ("mong", "cookie"):
            lines += ["", "## " + text, ""]
        elif kind == "say":
            lines.append("**%s** %s%s  " % (who, text, where))
        elif kind == "narr":
            lines.append("*%s*%s  " % (text, where))
        elif kind == "sys":
            lines.append("〔%s〕%s  " % (text, where))
        elif kind == "choice":
            lines.append("▷ %s%s  " % (text, where))
        elif kind == "sound":
            lines.append("♪ %s  " % text)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("대본을 뽑았습니다:", os.path.relpath(out, ROOT))


# ---------- 점검 ----------
def cmd_check():
    allitems = parse()
    items = [i for i in allitems if i[2] in ("say", "narr", "sys")]
    issues = []
    prev = None
    for fname, no, kind, mong, who, text in allitems:
        if kind not in ("say", "narr", "sys"):
            prev = None   # 사이에 소리·선택지가 있으면 같은 말 반복은 연출로 본다
            continue
        at = "%s:%d" % (fname, no)
        if len(text) > LONG_LINE:
            issues.append((at, "너무 긺(%d자) — 대사창이 꽉 참, 둘로 나누기" % len(text)))
        if "  " in text:
            issues.append((at, "공백 두 칸"))
        if text != text.strip():
            issues.append((at, "앞뒤 공백"))
        if "..." in text:
            issues.append((at, "말줄임표 「...」 → 「……」 로 통일"))
        if re.search(r"(?<!…)…(?!…)", text):
            issues.append((at, "말줄임표 「…」 한 개 → 「……」 로 통일"))
        for a, b in ("「」", "『』", "()", "[]"):
            if text.count(a) != text.count(b):
                issues.append((at, "괄호 %s%s 짝이 안 맞음" % (a, b)))
        if prev and prev[0] == (who, text):
            issues.append((at, "바로 앞 줄(%s)과 똑같음" % prev[1]))
        prev = ((who, text), at)
    for at, msg in issues:
        print("  %-22s %s" % (at, msg))
    print("점검한 대사 %d줄 · 걸린 것 %d개" % (len(items), len(issues)))
    return 1 if issues else 0


# ---------- 통계 ----------
def cmd_stats():
    rows = {}
    order = []
    for fname, no, kind, mong, who, text in parse():
        if mong not in rows:
            rows[mong] = dict(title="", say=0, narr=0, sys=0, chars=0, choice=0, who={})
            order.append(mong)
        r = rows[mong]
        if kind in ("mong", "cookie"):
            r["title"] = text
        elif kind in ("say", "narr", "sys"):
            r[kind] += 1
            r["chars"] += len(text)
            if kind == "say":
                r["who"][who] = r["who"].get(who, 0) + 1
        elif kind == "choice":
            r["choice"] += 1
    total_sec = 0
    print("%-28s %5s %5s %5s %6s %7s  %s" % ("몽", "대사", "지문", "지문%", "선택지", "읽기", "많이 말한 사람"))
    for k in order:
        r = rows[k]
        n = r["say"] + r["narr"] + r["sys"]
        if not n:
            continue
        sec = r["chars"] / CHARS_PER_SEC + n * CLICK_SEC
        total_sec += sec
        top = ", ".join("%s %d" % kv for kv in sorted(r["who"].items(), key=lambda kv: -kv[1])[:3])
        print("%-28s %5d %5d %4d%% %6d %4d:%02d  %s" % ((r["title"] or "시작 전")[:28], r["say"] + r["sys"], r["narr"],
                                                     100 * r["narr"] // n, r["choice"], sec // 60, sec % 60, top))
    print("예상 전체 읽기 시간 약 %d분 (글자 %.0f자/초 + 줄마다 %.1f초로 어림)" % (total_sec // 60, CHARS_PER_SEC, CLICK_SEC))


def cmd_find(word):
    hits = [i for i in parse() if i[2] in ("say", "narr", "sys", "choice") and word in i[5]]
    for fname, no, kind, mong, who, text in hits:
        print("  %s:%d  [제%s몽] %s%s" % (fname, no, mong, (who + ": ") if who else "", text))
    print("%d곳" % len(hits))


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a or a[0] in ("-h", "--help"):
        print(__doc__)
        sys.exit(0)
    if a[0] == "script":
        cmd_script(a[1] if len(a) > 1 else None)
    elif a[0] == "check":
        sys.exit(cmd_check())
    elif a[0] == "stats":
        cmd_stats()
    elif a[0] == "find" and len(a) > 1:
        cmd_find(a[1])
    else:
        print(__doc__)
        sys.exit(2)
