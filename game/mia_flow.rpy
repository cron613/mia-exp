## 읽기 흐름 — 문장은 그대로 두고, 넘기는 횟수와 기다림만 줄인다.
##   1. 지문을 대사와 한 화면에: 대본에서 `d` 대신 `dn` 으로 쓴 짧은 지문은 기다리지 않고, 바로 다음 대사 위에 작고 흐리게 붙는다.
##   2. 지문(d)은 한 번에 뜨고, 사람의 말만 한 글자씩 나온다.
##   3. 짧은 대답: 대사 끝에 {w=1.2}{nw} 를 붙인 "……응." 은 잠시 뒤 저절로 이어진다. 클릭하면 바로 넘어간다.
##   4. 앞 대사 남기기(기본 꺼짐): 바로 앞의 말 한 줄을 흐리게 남긴다. 여럿이 볼 때.
## 설정 › 일반 › 글자에서 끄면 1·3 은 예전처럼 한 줄씩 넘긴다.
##
## dn 을 쓰는 규칙
##   - 바로 다음 줄이 사람의 대사일 때만 (사이에 pause·소리·화면이 있으면 d)
##   - 침묵 자체가 대사인 곳은 d: "한참 동안", "대답하지 못한다", 방화문, 온몽 끝의 울음, 못 먹는 밥, 혼자 먹는 아침

default persistent.mia_flow_off = False
default persistent.mia_keep_line = False
default mia_carry = ""          # 다음 대사 위에 붙을 지문
default mia_prev_line = ""      # 바로 앞의 말 (앞 대사 남기기)

init 91 python:
    MIA_QUICK = "{w=1.2}{nw}"

    class MiaJoinedNarration(object):
        """`dn "지문"` — 화면에 붙여 두기만 하고 바로 다음 대사로 간다. 꺼져 있거나 고장 나면 보통 지문(d)과 같다."""
        def __call__(self, what, *args, **kwargs):
            if persistent.mia_flow_off:
                return d(what, *args, **kwargs)
            store.mia_carry = what
            if config.skipping:
                store.mia_skipped += 1      # 건너뛴 대사 수는 예전과 같게 센다
            try:
                d.add_history("adv", None, what)
            except Exception:
                pass                        # 기록 화면에만 빠지고 이야기는 간다

        def predict(self, what):
            return []

        def will_interact(self):
            return False

    dn = MiaJoinedNarration()

    def mia_flow_text(what):
        """끄면 짧은 대답도 클릭을 기다린다."""
        if persistent.mia_flow_off and what.endswith(MIA_QUICK):
            return what[:-len(MIA_QUICK)]
        return what
    config.say_menu_text_filters.append(mia_flow_text)

    def mia_flow_mark(event, interact=True, **kwargs):
        if event == "begin":
            store._mia_flow_shown = time.time()
            store.mia_prev_line = ""
            if persistent.mia_keep_line:
                past = [h for h in _history_list[-2:] if h.kind != "current"]     # 지금 뜨는 말은 뺀다
                last = past[-1] if past else None
                if last and last.who:
                    store.mia_prev_line = "%s  %s" % (last.who, last.what)
        elif event == "end" and interact:
            store.mia_carry = ""
    config.all_character_callbacks.append(mia_flow_mark)

    def mia_flow_ready():
        """자동 진행: 붙은 지문을 읽을 만큼 더 기다린다."""
        if not mia_carry:
            return True
        what = _last_say_what or ""
        need = float(config.afm_bonus + len(what) + len(mia_carry)) / config.afm_characters * preferences.afm_time
        return time.time() - _mia_flow_shown >= need
    config.afm_callback = lambda: mia_flow_ready()      # 퓨즈(mia_guard.rpy)로 감싼 것을 부른다

default _mia_flow_shown = 0.0

## 대사창 바로 위의 흐린 한 줄: 붙은 지문이 먼저, 없으면 앞 대사
screen mia_flow_line(s):
    $ line = mia_carry or (mia_prev_line if persistent.mia_keep_line else "")
    if line:
        frame:
            xfill True
            yanchor 1.0
            ypos 0
            padding (s["padding"], 8, s["padding"], 6)
            background Solid(s["box_color"] + "%02x" % int(255 * (0.9 if persistent.mia_box_dark else s["box_opacity"] * 0.75)))
            text line font "mia" size int(max(18, s["text_size"] - 6) * (persistent.mia_text_scale or 1.0)) color "#b4b4b4" line_spacing 4
