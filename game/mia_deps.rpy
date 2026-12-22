## MIA 의존성 관리자 — 게임이 기대는 것을 한 표에.
##
## 게임이 기대는 모듈·데이터 파일·글꼴·소리·프로그램을 아래 MIA_DEPS 한 곳에 적는다.
## 켤 때(init 맨 끝, game/mia_zz_install.rpy) 하나씩 점검하고
##   - 빠진 것이 있으면 「관찰 오류.txt」에 어떤 기능이 어떻게 되는지 남기고
##   - 대체가 필요한 것은 여기서 연결한다 (글꼴이 없으면 Ren'Py 기본 글꼴로 — 안 그러면 글자를 그릴 때마다 오류)
##   - 설정 › 기록 › 「파일 검사」에도 요약을 보여 준다
## 모듈의 대체물은 game/mia_fallback.rpy(mia_import)가 연결한다. 여기서는 그 결과를 읽어 보고만 한다.
##
## 새 모듈·데이터 파일·글꼴을 쓰면 여기 적는다 — tests/test_deps.py 가 빠진 것을 잡는다.
## 표 보기: python tools/mia_deps.py

init -990 python:
    ## 종류: 모듈 · 데이터 · 글꼴 · 소리 · 프로그램
    ## 이름 · 종류 · 대상 · 쓰는 기능 · 없으면(플레이어에게 어떻게 되나)
    MIA_DEPS = [
        dict(name="mia_errors", kind="모듈", target="mia_errors", feature="SQL 오류 기록", without="기존 텍스트 기록만 남음"),
        dict(name="mia_guard", kind="모듈", target="mia_guard", feature="퓨즈", without="아주 작은 대체 퓨즈로(끊기·다시 시도 없이 실패만 삼킴)"),
        dict(name="mia_cue", kind="모듈", target="mia_cue", feature="소리", without="소리 없이 진행"),
        dict(name="mia_cue.spaces", kind="모듈", target="mia_cue.spaces", feature="소리", without="소리 없이 진행"),
        dict(name="mia_cue.audio_pcm", kind="모듈", target="mia_cue.audio_pcm", feature="소리", without="미리 푼 소리 대신 원래 Ogg로 재생"),
        dict(name="mia_cue.events", kind="모듈", target="mia_cue.events", feature="사건 소리", without="사건 소리(추적·접근) 없이 진행"),
        dict(name="mia_cue.director", kind="모듈", target="mia_cue.director", feature="화면 감독", without="모든 장면을 기본 화면으로"),
        dict(name="mia_cue.director_ai", kind="모듈", target="mia_cue.director_ai", feature="화면 감독 AI 조작", without="외부 AI 조작만 빠짐(개발용)"),
        dict(name="mia_letter", kind="모듈", target="mia_letter", feature="편지", without="편지만 남기지 않고 이야기는 끝까지"),
        dict(name="mia_authz", kind="모듈", target="mia_authz", feature="편지 접근 확인", without="접근 확인 모듈 없이 편지 기능을 계속 사용"),
        dict(name="subprocess", kind="모듈", target="subprocess", feature="메모장 창", without="게임 화면이 메모장이 됨"),
        dict(name="pygame_sdl2", kind="모듈", target="pygame_sdl2", feature="메모장 창", without="메모장 창을 맨 앞으로 데려오지 못함"),
        dict(name="ctypes", kind="모듈", target="ctypes", feature="메모장 창", without="메모장 창을 맨 앞으로 데려오지 못함(Windows)"),
        dict(name="platform", kind="모듈", target="platform", feature="기록", without="기록에 컴퓨터 정보만 빠짐"),
        dict(name="shutil", kind="모듈", target="shutil", feature="자체 수리", without="깨진 편지를 예비본으로 되돌리지 못함"),
        dict(name="hashlib", kind="모듈", target="hashlib", feature="파일 검사", without="파일 검사를 하지 못함"),
        dict(name="csv", kind="모듈", target="csv", feature="소리 도구", without="소리 기록 내보내기만 빠짐(개발용)"),
        dict(name="io", kind="모듈", target="io", feature="소리 도구", without="소리 기록 내보내기만 빠짐(개발용)"),

        dict(name="cues.json", kind="데이터", target="audio/cues.json", feature="소리", without="소리 없이 진행", json=True),
        dict(name="cues_v1_defaults.json", kind="데이터", target="audio/cues_v1_defaults.json", feature="소리 설정 옮기기",
             without="예전 판의 소리 조정을 옮기지 못하고 기본 소리로", json=True),
        dict(name="events.json", kind="데이터", target="audio/events.json", feature="사건 소리", without="사건 소리 없이 진행", json=True),
        dict(name="director.json", kind="데이터", target="mia_director/director.json", feature="화면 감독", without="모든 장면을 기본 화면으로", json=True),
        dict(name="actions.json", kind="데이터", target="mia_director/actions.json", feature="화면 감독 AI 조작", without="AI 조작 예시만 빠짐(개발용)", json=True),

        dict(name="MiaCueUI.otf", kind="글꼴", target="fonts/MiaCueUI.otf", feature="글자", without="Ren'Py 기본 글꼴로(글자 모양만 바뀜)", font=True),
        dict(name="MiaHanja.otf", kind="글꼴", target="fonts/MiaHanja.otf", feature="몽 한자", without="한자를 Ren'Py 기본 글꼴로", font=True),

        dict(name="소리 파일", kind="소리", target="audio/cues.json 의 파일들", feature="소리", without="그 소리만 빠짐", audio=True),
        dict(name="mia_last", kind="소리", target="audio/voice/mia_last.ogg", feature="마지막 목소리", without="소리 없이 마지막 페이지"),

        dict(name="MIA 메모장", kind="프로그램", target="MIA 메모장.exe / MIA 메모장", feature="메모장 창", without="게임 화면이 메모장이 됨", program=True),
    ]
    MIA_DEPS_STATUS = []     # 점검 결과 (init 끝에 채운다 — 세이브되지 않는다)
    MIA_DEPS_FIXES = []      # 여기서 연결한 대체

    def _mia_dep_check(d):
        """돌려줌: (있나, 자세히)"""
        import builtins as _db
        import sys as _ds
        kind, target = d["kind"], d["target"]
        if kind == "모듈":
            failed = dict(globals().get("mia_import_failures") or [])
            if target in failed:
                return False, failed[target]
            if target in _ds.modules:
                return True, ""
            got = mia_import(target)     # 아직 안 불러온 것(ctypes 등)은 여기서 한 번
            return got is not None, ("" if got is not None else (dict(mia_import_failures).get(target) or "불러오지 못함"))
        if d.get("program"):
            name = MIA_MEMO_EXE if renpy.windows else MIA_MEMO_LINUX
            if renpy.emscripten or renpy.mobile:
                return True, "이 기기에서는 쓰지 않음"
            import os as _do
            path = _do.path.join(config.basedir or "", name)
            return _do.path.exists(path), ("" if _do.path.exists(path) else name + " 이 게임 폴더에 없음")
        if d.get("audio"):
            return _mia_dep_audio()
        if not renpy.loadable(target):
            return False, target + " 이 없음"
        if d.get("json"):
            try:
                import json as _dj
                with renpy.file(target) as f:
                    doc = _dj.loads(f.read().decode("utf-8-sig"))
                if not isinstance(doc, _db.dict):
                    return False, target + " 의 모양이 틀림"
            except Exception as exc:
                return False, "%s 을(를) 읽지 못함: %s" % (target, type(exc).__name__)
        return True, ""

    def _mia_dep_audio():
        """cues.json 이 부르는 소리 파일: 파일도 대체 파일도 없는 소리를 센다."""
        import builtins as _db
        try:
            import json as _dj
            with renpy.file("audio/cues.json") as f:
                cues = _dj.loads(f.read().decode("utf-8-sig")).get("cues", {})
        except Exception:
            return False, "audio/cues.json 을 읽지 못해 소리 파일을 확인하지 못함"
        missing = [k for k, c in sorted(cues.items())
                   if isinstance(c, _db.dict) and (c.get("files") or c.get("fallback"))
                   and not any(renpy.loadable(p) for p in list(c.get("files") or []) + list(c.get("fallback") or []))]
        if missing:
            return False, "%d개 중 %d개 없음 (예: %s)" % (len(cues), len(missing), ", ".join(missing[:3]))
        return True, "%d개 모두 있음" % len(cues)

    def _mia_dep_fix(d):
        """빠진 것에 대체를 연결한다. 돌려줌: 한 일(없으면 None)."""
        if d.get("font"):
            ## 글꼴 묶음 "mia" 에서 빠진 파일을 Ren'Py 기본 글꼴(DejaVuSans)로 바꿔 다시 만든다
            ## — 안 그러면 글자를 그릴 때마다 「글꼴을 찾을 수 없음」 오류로 화면이 그려지지 않는다
            parts = globals().get("MIA_FONT_PARTS")
            if not parts or not any(p == d["target"] for p, _, _ in parts):
                return None
            parts[:] = [("DejaVuSans.ttf" if p == d["target"] else p, a, b) for p, a, b in parts]
            config.font_name_map["mia"] = mia_font_group(parts)
            return "글꼴 묶음 mia 에서 %s 대신 Ren'Py 기본 글꼴을 쓰게 함" % d["target"]
        return None

    def mia_deps_check():
        """모두 점검한다. 돌려줌: [{name, kind, target, feature, without, ok, detail, fixed}]"""
        out = []
        for d in MIA_DEPS:
            try:
                ok, detail = _mia_dep_check(d)
            except Exception as exc:
                ok, detail = False, "점검하다 오류: %s" % type(exc).__name__
            fixed = None
            if not ok:
                try:
                    fixed = _mia_dep_fix(d)
                except Exception:
                    fixed = None
            out.append(dict(d, ok=ok, detail=detail, fixed=fixed))
        return out

    def mia_deps_features(status=None):
        """기능별: {기능: (모두 있나, [빠진 이름], 없으면)}"""
        feats = {}
        for r in (status if status is not None else MIA_DEPS_STATUS):
            ok, missing, without = feats.get(r["feature"], (True, [], r["without"]))
            if not r["ok"]:
                ok, without = False, r["without"]
                missing = missing + [r["name"]]
            feats[r["feature"]] = (ok, missing, without)
        return feats

    def mia_deps_summary(status=None):
        """한 덩어리 글 — 파일 검사 화면·기록에."""
        status = status if status is not None else MIA_DEPS_STATUS
        if not status:
            return "의존성: 아직 점검하지 않았어요."
        bad = [r for r in status if not r["ok"]]
        if not bad:
            return "의존성: %d개 모두 있음" % len(status)
        lines = ["의존성: %d개 중 %d개 있음" % (len(status), len(status) - len(bad))]
        for feat, (ok, missing, without) in sorted(mia_deps_features(status).items()):
            if not ok:
                lines.append("· %s — %s 없음 → %s" % (feat, ", ".join(missing), without))
        return "\n".join(lines)

    def mia_deps_check_and_log():
        """init 맨 끝에 한 번 (game/mia_zz_install.rpy)."""
        MIA_DEPS_STATUS[:] = mia_deps_check()
        MIA_DEPS_FIXES[:] = [r["fixed"] for r in MIA_DEPS_STATUS if r["fixed"]]
        bad = [r for r in MIA_DEPS_STATUS if not r["ok"]]
        log = globals().get("mia_log")
        if log is None:
            return
        try:
            if not bad:
                log("알림", "의존성 점검: %d개 모두 있어요." % len(MIA_DEPS_STATUS))
                return
            for feat, (ok, missing, without) in sorted(mia_deps_features().items()):
                if ok:
                    continue
                rows = [r for r in bad if r["feature"] == feat]
                log("주의", "%s 에 필요한 것이 빠졌어요." % feat,
                    ["%s (%s): %s" % (r["name"], r["kind"], r["detail"]) for r in rows]
                    + ["대체: " + r["fixed"] for r in rows if r["fixed"]],
                    did=without + ".", check="설정 › 기록 › 「파일 검사」, 또는 배포판을 다시 풀기")
        except Exception:
            pass
