"""Audio cues, pooled channels, bus mixing and a non-blocking cue sheet.

No Ren'Py imports: the adapter is the only platform boundary. Times are seconds,
gains are linear amplitudes, pan is -1..1. Runtime handles are intentionally
session-local; reset on new game/load/main menu rather than serializing clocks.
"""
import copy
import heapq
import math
import os
import random
import threading
import time
from collections import deque

BUS_LAYOUT = {
    "music": ("music", 2), "ambience": ("sfx", 2),
    "sfx": ("sfx", 8), "bell": ("sfx", 2), "foley": ("sfx", 6),
    "voice": ("voice", 2), "ui": ("sfx", 2), "preview": ("sfx", 1),
}
EFFECTS = ("dry", "telephone", "muffled", "hall", "small_room", "lab", "corridor", "chamber")
FIELDS = {"title", "files", "fallback", "bus", "gain", "pan", "fadein",
          "fadeout", "loop", "start", "end", "loop_start", "priority",
          "cooldown", "max_instances", "effect", "tags", "notes"}

AUDIO_WARMUP_BYTES = 8 * 1024 * 1024
AUDIO_WARMUP_BLOCK = 64 * 1024
LOOP_CHANNEL_POLL_SECONDS = 0.25


def warm_audio_files(root, paths, budget=AUDIO_WARMUP_BYTES):
    """Warm the OS file cache for loose audio assets using one small buffer."""
    if not root or budget <= 0:
        return 0
    buffer = memoryview(bytearray(min(budget, AUDIO_WARMUP_BLOCK)))
    total = 0
    for path in dict.fromkeys(paths):
        if total >= budget:
            break
        try:
            with open(os.path.join(root, path), "rb") as source:
                while total < budget:
                    count = source.readinto(buffer[:min(len(buffer), budget - total)])
                    if not count:
                        break
                    total += count
        except OSError:
            # Archived, missing or inaccessible assets retain normal playback.
            continue
    return total


def start_audio_warmup(root, paths):
    worker = threading.Thread(target=warm_audio_files, args=(root, paths),
                              name="MIA audio warmup", daemon=True)
    worker.start()
    return worker


class CueError(ValueError):
    pass


def number(value, name, lo=0.0, hi=None):
    if isinstance(value, bool):
        raise CueError("%s: 숫자가 필요합니다." % name)
    try:
        result = float(value)
    except (ValueError, TypeError, OverflowError):
        raise CueError("%s: 숫자가 필요합니다." % name)
    if not math.isfinite(result) or result < lo or (hi is not None and result > hi):
        raise CueError("%s: 범위 %s .. %s" % (name, lo, hi if hi is not None else "무한"))
    return result


def normalize(cue_id, raw):
    if not isinstance(cue_id, str) or not cue_id or any(c.isspace() for c in cue_id):
        raise CueError("CUE ID에는 공백을 쓸 수 없습니다.")
    if not isinstance(raw, dict):
        raise CueError("%s: 객체가 필요합니다." % cue_id)
    unknown = set(raw) - FIELDS
    if unknown:
        raise CueError("%s: 알 수 없는 항목 %s" % (cue_id, ", ".join(sorted(unknown))))
    d = dict(title=cue_id, files=[], fallback=[], bus="sfx", gain=0.7, pan=0.0,
             fadein=0.0, fadeout=0.2, loop=False, start=0.0, end=None,
             loop_start=None, priority=0, cooldown=0.0, max_instances=4,
             effect="dry", tags=[], notes="")
    d.update(copy.deepcopy(raw))
    if d["bus"] not in BUS_LAYOUT or d["bus"] == "preview":
        raise CueError("%s: 알 수 없는 버스" % cue_id)
    for key in ("files", "fallback"):
        if isinstance(d[key], str):
            d[key] = [d[key]]
        if not isinstance(d[key], list) or not all(isinstance(f, str) and f for f in d[key]):
            raise CueError("%s.%s: 파일 경로 배열이 필요합니다." % (cue_id, key))
        for path in d[key]:
            if path.startswith(("/", "\\", "<")) or ":" in path or ".." in path.replace("\\", "/").split("/"):
                raise CueError("%s: game 내부 상대 경로만 사용하세요." % cue_id)
    if not d["files"]:
        raise CueError("%s: files가 비어 있습니다." % cue_id)
    for key in ("gain", "fadein", "fadeout", "start", "cooldown"):
        d[key] = number(d[key], key, hi=1.0 if key == "gain" else None)
    d["pan"] = number(d["pan"], "pan", -1.0, 1.0)
    for key in ("end", "loop_start"):
        if d[key] is not None:
            d[key] = number(d[key], key)
    if d["end"] is not None and d["end"] <= d["start"]:
        raise CueError("%s: end는 start보다 커야 합니다." % cue_id)
    if d["loop_start"] is not None and (not d["loop"] or d["loop_start"] < d["start"] or
            (d["end"] is not None and d["loop_start"] >= d["end"])):
        raise CueError("%s: 반복 시작은 loop=True, start 이상 end 미만이어야 합니다." % cue_id)
    if not isinstance(d["loop"], bool):
        raise CueError("%s.loop: true 또는 false가 필요합니다." % cue_id)
    for key in ("max_instances", "priority"):
        value = number(d[key], key, lo=1 if key == "max_instances" else -100, hi=64 if key == "max_instances" else 100)
        if int(value) != value:
            raise CueError("%s: 정수가 필요합니다." % key)
        d[key] = int(value)
    if d["effect"] not in EFFECTS:
        raise CueError("%s: 알 수 없는 효과" % cue_id)
    if not isinstance(d["tags"], list) or not all(isinstance(t, str) for t in d["tags"]):
        raise CueError("%s: tags는 문자열 배열이어야 합니다." % cue_id)
    for key in ("title", "notes"):
        if not isinstance(d[key], str):
            raise CueError("%s: 문자열이 필요합니다." % key)
    return d


def audio_spec(path, d, start=None):
    """Ren'Py partial playback, with an optional intro followed by a loop."""
    parts = []
    offset = d["start"] if start is None else start
    if offset:
        parts.append("from %.6f" % offset)
    if d["end"] is not None:
        parts.append("to %.6f" % d["end"])
    if d["loop"] and d["loop_start"] is not None:
        parts.append("loop %.6f" % d["loop_start"])
    return ("<%s>" % " ".join(parts) if parts else "") + path


class CueEngine:
    def __init__(self, backend, clock=None, rng=None):
        self.backend = backend
        self.clock = clock or time.monotonic
        self._origin = self.clock()
        self.rng = rng or random.Random()
        self.cues = {}
        self.scenes = {}
        self.scene_name = None
        self.revision = 1
        self.tension = 0.0
        self.layers = {}
        self.emitters = []
        self.channels = {}
        self.buses = {b: dict(gain=1.0, mute=False, solo=False, effect="dry") for b in BUS_LAYOUT}
        self.master = 0.8
        self.bus_mods = {}
        self.callbacks = {k: [] for k in ("scene", "tension", "silence", "stop_all")}
        self.active = {}
        self.retiring = {}  # channels fading after their handle has been stopped
        self.history = deque(maxlen=250)
        self.issue_count = 0
        self._serial = 0
        self._last_file = {}
        self._last_play = {}
        self.events = []
        self.queues = {b: deque() for b in BUS_LAYOUT}
        self.ducks = {}
        self.paused_buses = set()
        self.paused_at = None
        self.transport_pause_at = None
        self._paused_total = 0.0
        self._in_tick = False
        for bus, (mixer, count) in BUS_LAYOUT.items():
            names = ["mia_cue_%s_%d" % (bus, i) for i in range(count)]
            self.channels[bus] = names
            for ch in names:
                backend.register(ch, mixer)

    def now(self):
        wall = self.paused_at if self.paused_at is not None else self.clock()
        return wall - self._paused_total - self._origin

    def log(self, kind, message, cue_id="", handle=None):
        self.history.append(dict(time=round(self.now(), 3), kind=kind,
                                 cue=cue_id, handle=handle, message=str(message)))
        if kind in ("error", "missing", "invalid"):
            self.issue_count += 1

    def document(self):
        return dict(schema=1, revision=self.revision, cues=copy.deepcopy(self.cues), scenes=copy.deepcopy(self.scenes))

    def load(self, doc):
        if not isinstance(doc, dict) or doc.get("schema") != 1 or not isinstance(doc.get("cues"), dict):
            raise CueError("CUE 문서에는 schema: 1과 cues 객체가 필요합니다.")
        fresh = {k: normalize(k, v) for k, v in doc["cues"].items()}
        scenes = copy.deepcopy(doc.get("scenes", {}))
        if not isinstance(scenes, dict):
            raise CueError("scenes는 객체여야 합니다.")
        for name, profile in scenes.items():
            if not isinstance(profile, dict):
                raise CueError("장면 프로필은 객체여야 합니다.")
            beds = profile.get("beds", [])
            spots = profile.get("spots", [])
            if not isinstance(beds, list) or not isinstance(spots, list):
                raise CueError("beds와 spots는 배열이어야 합니다.")
            if "tension" in profile:
                profile["tension"] = number(profile["tension"], "tension", 0, 1)
            if profile.get("bell_effect", "dry") not in EFFECTS:
                raise CueError("알 수 없는 공간 음색")
            layers = profile.get("layers", [])
            emitters = profile.get("emitters", [])
            if not isinstance(layers, list) or not isinstance(emitters, list):
                raise CueError("layers와 emitters는 배열이어야 합니다.")
            if len(layers) > BUS_LAYOUT["foley"][1]:
                raise CueError("동시 공간 레이어는 6개 이하입니다.")
            for row in layers:
                if not isinstance(row, dict) or row.get("cue") not in fresh or fresh[row["cue"]]["bus"] != "foley":
                    raise CueError("공간 레이어는 등록된 foley CUE여야 합니다.")
                for key, lo, hi in (("gain", 0, 1), ("floor", 0, 1), ("pan", -1, 1)):
                    if key in row:
                        row[key] = number(row[key], key, lo, hi)
            for row in emitters:
                ids = row.get("cues", []) if isinstance(row, dict) else []
                if not isinstance(ids, list) or not ids or any(k not in fresh for k in ids):
                    raise CueError("공간 소리 발생기의 CUE 목록을 확인하세요.")
                for key, default in (("interval", [10, 20]), ("first", [1, 2])):
                    span = row.get(key, default)
                    if not isinstance(span, list) or len(span) != 2:
                        raise CueError("발생 시각은 [최소, 최대]입니다.")
                    lo = number(span[0], key, 0.1 if key == "interval" else 0)
                    hi = number(span[1], key, lo)
                    if key in row:
                        row[key] = [lo, hi]
                for key, lo, hi in (("gain", 0, 1), ("pan", -1, 1), ("distance", 0, 100)):
                    if key in row:
                        row[key] = number(row[key], key, lo, hi)
                if row.get("room", "dry") not in EFFECTS:
                    raise CueError("알 수 없는 발생기 공간 음색")
            used = set()
            for row in beds:
                if not isinstance(row, dict) or row.get("cue") not in fresh:
                    raise CueError("장면 %s: 알 수 없는 CUE" % name)
                bus = fresh[row["cue"]]["bus"]
                if bus not in ("music", "ambience") or bus in used:
                    raise CueError("장면 bed는 music / ambience 버스당 하나입니다.")
                used.add(bus)
                if "gain" in row:
                    row["gain"] = number(row["gain"], "gain", 0, 1)
            for row in spots:
                if not isinstance(row, dict) or row.get("cue") not in fresh:
                    raise CueError("장면 %s: 알 수 없는 CUE" % name)
                if "at" in row:
                    row["at"] = number(row["at"], "at")
        self.revision = doc.get("revision", 1)
        self.scenes = scenes
        self.cues = fresh  # invalid document never partially replaces live registry
        self.log("load", "%d CUE" % len(fresh))

    def register(self, cue_id, **definition):
        self.cues[cue_id] = normalize(cue_id, definition)
        return cue_id

    def available(self, cue_id):
        d = self.cues.get(cue_id)
        if not d:
            return []
        primary = [p for p in d["files"] if self.backend.exists(p)]
        return primary or [p for p in d["fallback"] if self.backend.exists(p)][:1]

    def validate(self):
        rows = []
        for k, d in sorted(self.cues.items()):
            good = self.available(k)
            absent = [p for p in d["files"] if not self.backend.exists(p)]
            rows.append(dict(id=k, status="OK" if not absent else ("FALLBACK" if good else "MISSING"),
                             missing=absent, playable=bool(good)))
        return rows

    def _pick(self, cue_id, d):
        files = self.available(cue_id)
        if not files:
            self.log("missing", "음원 없음: " + ", ".join(d["files"]), cue_id)
            return None
        choices = [p for p in files if p != self._last_file.get(cue_id)] or files
        return self.rng.choice(choices)

    def _bus_gain(self, bus, solos=None):
        b = self.buses[bus]
        if b["mute"]:
            return 0.0
        if bus != "preview" and not b["solo"]:
            if solos is None:
                solos = any(v["solo"] for k, v in self.buses.items() if k != "preview")
            if solos:
                return 0.0
        duck_gain = 1.0
        for duck in self.ducks.values():
            if bus in duck["buses"]:
                duck_gain = min(duck_gain, duck["amount"])
        mod = 1.0
        for values in self.bus_mods.values():
            mod *= values.get(bus, 1.0)
        return self.master * b["gain"] * duck_gain * mod

    def _apply_volume(self, a, gain, delay):
        deadline = self.clock() + delay
        # Repeating the same target needlessly restarts the native volume ramp.
        # A shorter ramp still matters when the previous ramp is in progress.
        if a.get("mixed_gain") == gain and a["mix_until"] <= deadline:
            return
        self.backend.volume(a["channel"], gain, delay)
        a["mixed_gain"] = gain
        a["mix_until"] = deadline

    def _apply_pan(self, a, pan, delay):
        deadline = self.clock() + delay
        if a.get("mixed_pan") == pan and a["pan_until"] <= deadline:
            return
        self.backend.pan(a["channel"], pan, delay)
        a["mixed_pan"] = pan
        a["pan_until"] = deadline

    def _mix(self, delay=0.0, buses=None):
        # O(channels), at most 25 pooled channels; calculate each bus once.
        gains = {}
        solos = None
        for a in list(self.active.values()) + list(self.retiring.values()):
            bus = a["bus"]
            if buses is not None and bus not in buses:
                continue
            if bus not in gains:
                if solos is None:
                    solos = any(v["solo"] for k, v in self.buses.items() if k != "preview")
                gains[bus] = self._bus_gain(bus, solos)
            self._apply_volume(a, gains[bus] * a["definition"]["gain"], delay)

    def _effect(self, channel, effect):
        if not self.backend.effect(channel, effect):
            self.log("error", "이 Ren'Py 버전에서 효과를 적용할 수 없습니다: " + effect)

    def play(self, cue_id, bus=None, gain=None, pan=None, fadein=None, fadeout=None,
             loop=None, repeat=1, effect=None, if_changed=False, crossfade=None,
             preview=False, sync=False, start=None):
        """Return an integer handle, or None on missing/blocked/invalid playback.

        Crossfade uses two real channels. Priority prevents a low-priority effect
        stealing a critical channel. Repeat means total plays, not extra plays.
        """
        if cue_id not in self.cues:
            self.log("missing", "등록되지 않은 CUE", cue_id)
            return None
        try:
            # normalize owns the deep copy; overrides only replace top-level fields.
            d = self.cues[cue_id].copy()
            for key, val in dict(bus=bus, gain=gain, pan=pan, fadein=fadein,
                                 fadeout=fadeout, loop=loop, effect=effect, start=start).items():
                if val is not None:
                    d[key] = val
            if loop is False:
                d["loop_start"] = None
            d = normalize(cue_id, d)
            rep = number(repeat, "repeat", 1, 256)
            if int(rep) != rep:
                raise CueError("repeat: 정수가 필요합니다.")
            repeat = int(rep)
            if crossfade is not None:
                crossfade = number(crossfade, "crossfade")
        except CueError as exc:
            self.log("invalid", exc, cue_id)
            return None
        target = "preview" if preview else d["bus"]
        if self.transport_pause_at is not None and not preview:
            self.log("blocked", "전송 정지 중: resume_all 후 재생", cue_id)
            return None
        same = [a for a in self.active.values() if a["id"] == cue_id and a["bus"] == target]
        if if_changed and same:
            return same[-1]["handle"]
        now = self.now()
        if not preview and now - self._last_play.get(cue_id, -1e12) < d["cooldown"]:
            self.log("blocked", "쿨다운", cue_id)
            return None
        path = self._pick(cue_id, d)
        if path is None:
            return None  # missing replacement leaves current music intact
        if len(same) >= d["max_instances"]:
            self.stop(min(same, key=lambda a: a["began"])["handle"], fadeout=0)
        pool = self.channels[target]
        is_bed = target in ("music", "ambience")
        old = [a for a in self.active.values() if a["bus"] == target]
        # Pools are disjoint: only voices on this bus can occupy its channels.
        busy = {a["channel"] for a in old}
        ch = next((ch for ch in pool if ch not in busy and ch not in self.retiring), None)
        if ch is None:
            candidates = old + [a for ch, a in self.retiring.items() if ch in pool]
            eligible = [a for a in candidates if a["priority"] <= d["priority"]]
            if not eligible:
                self.log("blocked", "우선순위가 높은 소리가 채널을 사용 중", cue_id)
                return None
            victim = min(eligible, key=lambda a: (a["priority"], a["began"]))
            ch = victim["channel"]
            if ch in self.retiring:
                self.backend.stop(ch, 0)
                del self.retiring[ch]
            else:
                self.stop(victim["handle"], fadeout=0)
        if is_bed:
            duration = d["fadeout"] if crossfade is None else crossfade
            if crossfade is not None:
                d["fadein"] = crossfade
        self._serial += 1
        handle = self._serial
        a = dict(handle=handle, id=cue_id, bus=target, channel=ch, file=path,
                 definition=d, began=self.clock() if preview else now, priority=d["priority"], seen=False,
                 paused=target in self.paused_buses, repeat=repeat, next_poll=0.0)
        try:
            self._effect(ch, self.buses[target]["effect"] if self.buses[target]["effect"] != "dry" else d["effect"])
            self._apply_volume(a, self._bus_gain(target) * d["gain"], 0)
            self._apply_pan(a, d["pan"], 0)
            self.backend.play(ch, [audio_spec(path, d)] * repeat, loop=d["loop"],
                              fadein=d["fadein"], gain=1.0, sync=sync)
            if a["paused"]:
                self.backend.pause(ch, True)
        except Exception as exc:
            self.log("error", "재생 실패: %s" % exc, cue_id)
            # A backend can start a sound before a later operation fails.
            try:
                self.backend.stop(ch, 0)
            except Exception as cleanup_exc:
                self.log("error", "재생 실패 후 채널 정리 실패: %s" % cleanup_exc, cue_id)
            return None
        self.active[handle] = a
        if is_bed:
            # Keep the current bed alive until its replacement has started.
            for previous in old:
                if previous["handle"] in self.active:
                    self.stop(previous["handle"], fadeout=duration)
        self._last_file[cue_id] = path
        if not preview:
            self._last_play[cue_id] = now
        self.log("play", "%s / %s" % (target, path), cue_id, handle)
        self._refresh_voice_duck()
        return handle

    def preview(self, cue_id, **kwargs):
        self.stop("preview", fadeout=0)
        return self.play(cue_id, preview=True, **kwargs)

    def crossfade(self, cue_id, seconds=1.0, **kwargs):
        return self.play(cue_id, crossfade=seconds, **kwargs)

    def _matches(self, target):
        if isinstance(target, int):
            a = self.active.get(target)
            return [a] if a is not None else []
        return [a for h, a in self.active.items()
                if target is None or target == h or target == a["id"] or target == a["bus"]]

    def stop(self, target=None, fadeout=None):
        if fadeout is not None:
            fadeout = number(fadeout, "fadeout")
        for a in self._matches(target):
            delay = a["definition"]["fadeout"] if fadeout is None else fadeout
            if a["paused"]:
                delay = 0.0  # Ren'Py stops paused channels immediately.
            self.backend.stop(a["channel"], delay)
            del self.active[a["handle"]]
            if delay > 0:
                now = self.clock() if a["bus"] == "preview" else self.now()
                self.retiring[a["channel"]] = dict(a, until=now + delay)
            else:
                self.retiring.pop(a["channel"], None)
            self.log("stop", a["bus"], a["id"], a["handle"])
        if fadeout == 0:
            for ch, a in list(self.retiring.items()):
                if target is None or target in (a["handle"], a["id"], a["bus"]):
                    self.backend.stop(ch, 0)
                    del self.retiring[ch]
        self._refresh_voice_duck()

    def stop_all(self, fadeout=0.0, cancel_pending=True):
        fadeout = number(fadeout, "fadeout")
        for fn in self.callbacks["stop_all"]: fn()
        self.layers.clear()
        self.emitters.clear()
        if cancel_pending:
            self.events.clear()
            for q in self.queues.values():
                q.clear()
        previous_tails = list(self.retiring)
        self.stop(None, fadeout=fadeout)
        # Already-fading tails must also stop, including PANIC while paused.
        for ch in previous_tails:
            if ch not in self.retiring:
                continue
            a = self.retiring[ch]
            delay = 0 if a["paused"] else fadeout
            self.backend.stop(ch, delay)
            if delay == 0:
                del self.retiring[ch]
            else:
                now = self.clock() if a["bus"] == "preview" else self.now()
                a["until"] = now + delay
        self.ducks.clear()
        self._mix()

    def pause(self, bus, value=True):
        if bus not in self.buses:
            raise CueError("알 수 없는 버스: " + str(bus))
        if value:
            self.paused_buses.add(bus)
        else:
            self.paused_buses.discard(bus)
        for a in list(self.active.values()) + list(self.retiring.values()):
            if a["bus"] == bus:
                a["paused"] = value
                if not value:
                    a["next_poll"] = 0.0
                self.backend.pause(a["channel"], value)

    def pause_all(self):
        if self.transport_pause_at is not None:
            return
        self.transport_pause_at = self.clock()
        self._before_pause = set(self.paused_buses)
        self.freeze_time(True)
        for bus in self.buses:
            if bus != "preview":
                self.pause(bus, True)

    def resume_all(self):
        if self.transport_pause_at is None:
            return
        self.transport_pause_at = None
        self.freeze_time(False)
        for bus in self.buses:
            self.pause(bus, bus in self._before_pause)

    def freeze_time(self, value):
        if value and self.paused_at is None:
            self.paused_at = self.clock()
        elif not value and self.paused_at is not None:
            self._paused_total += self.clock() - self.paused_at
            self.paused_at = None

    def set_master(self, gain, seconds=0.1):
        self.master = number(gain, "master", 0, 1)
        self._mix(number(seconds, "seconds"))

    def set_bus(self, bus, gain=None, mute=None, solo=None, effect=None, seconds=0.1):
        if bus not in self.buses:
            raise CueError("알 수 없는 버스")
        b = self.buses[bus]
        solo_changed = solo is not None and bool(solo) != b["solo"]
        if gain is not None:
            b["gain"] = number(gain, "gain", 0, 1)
        if mute is not None:
            b["mute"] = bool(mute)
        if solo is not None:
            b["solo"] = bool(solo)
        if effect is not None:
            if effect not in EFFECTS:
                raise CueError("알 수 없는 효과")
            b["effect"] = effect
            for a in self._matches(bus):
                self._effect(a["channel"], effect if effect != "dry" else a["definition"]["effect"])
        delay = number(seconds, "seconds")
        if solo_changed:
            self._mix(delay)
        elif gain is not None or mute is not None or solo is not None:
            self._mix(delay, buses=(bus,))

    def set_gain(self, target, gain, seconds=0.1):
        gain = number(gain, "gain", 0, 1)
        seconds = number(seconds, "seconds")
        matches = self._matches(target)
        if len(matches) == 1:
            a = matches[0]
            a["definition"]["gain"] = gain
            self._apply_volume(a, self._bus_gain(a["bus"]) * gain, seconds)
            return
        gains = {}
        for a in matches:
            a["definition"]["gain"] = gain
            bus = a["bus"]
            if bus not in gains:
                gains[bus] = self._bus_gain(bus) * gain
            self._apply_volume(a, gains[bus], seconds)

    def set_lowpass(self, target, frequency):
        frequency = number(frequency, "frequency", 80, 20000)
        for a in self._matches(target):
            if hasattr(self.backend, "lowpass"):
                self.backend.lowpass(a["channel"], frequency)

    def set_pan(self, target, pan, seconds=0.1):
        pan = number(pan, "pan", -1, 1)
        matches = self._matches(target)
        if not matches:
            return
        seconds = number(seconds, "seconds")
        for a in matches:
            a["definition"]["pan"] = pan
            self._apply_pan(a, pan, seconds)

    def duck(self, token, buses=("music", "ambience", "foley"), amount=0.35, seconds=0.15, duration=None):
        buses = tuple(buses)
        if any(b not in self.buses for b in buses):
            raise CueError("알 수 없는 duck 버스")
        until = None if duration is None else self.now() + number(duration, "duration")
        amount = number(amount, "amount", 0, 1)
        delay = number(seconds, "seconds")
        previous = self.ducks.get(token)
        self.ducks[token] = dict(buses=buses, amount=amount, until=until)
        affected = set(buses)
        if previous is not None:
            affected.update(previous["buses"])
        if affected:
            self._mix(delay, buses=affected)
        return token

    def unduck(self, token, seconds=0.3):
        delay = number(seconds, "seconds")
        previous = self.ducks.pop(token, None)
        if previous is not None and previous["buses"]:
            self._mix(delay, buses=previous["buses"])

    def _refresh_voice_duck(self):
        speaking = (any(a["bus"] == "voice" for a in self.active.values()) or
                    any(a["bus"] == "voice" for a in self.retiring.values()))
        if speaking and "__voice__" not in self.ducks:
            self.duck("__voice__")
        elif not speaking and "__voice__" in self.ducks:
            self.unduck("__voice__")

    def snapshot(self):
        return dict(master=self.master, buses=copy.deepcopy(self.buses))

    def restore(self, snapshot, seconds=0.5):
        master = number(snapshot.get("master", 0.8), "master", 0, 1)
        fresh = copy.deepcopy(self.buses)
        for bus, values in snapshot.get("buses", {}).items():
            if bus not in fresh:
                raise CueError("알 수 없는 버스")
            fresh[bus]["gain"] = number(values["gain"], "gain", 0, 1)
            fresh[bus]["mute"] = bool(values["mute"])
            fresh[bus]["solo"] = bool(values["solo"])
            if values["effect"] not in EFFECTS:
                raise CueError("알 수 없는 효과")
            fresh[bus]["effect"] = values["effect"]
        self.master, self.buses = master, fresh
        for a in self.active.values():
            self._effect(a["channel"], self.buses[a["bus"]]["effect"] if self.buses[a["bus"]]["effect"] != "dry" else a["definition"]["effect"])
        self._mix(number(seconds, "seconds"))

    def schedule(self, delay, cue_id, group="scene", **kwargs):
        if cue_id not in self.cues:
            raise CueError("등록되지 않은 CUE: " + cue_id)
        delay = number(delay, "delay")
        due = self.now() + delay
        self._serial += 1
        token = self._serial
        heapq.heappush(self.events, (due, token, group, cue_id, copy.deepcopy(kwargs)))
        self.log("schedule", "%s / +%.3fs" % (group, delay), cue_id, token)
        return token

    def cancel(self, target=None):
        self.events = [e for e in self.events if target is not None and e[1] != target and e[2] != target]
        heapq.heapify(self.events)

    def sequence(self, steps, group="scene", replace=True):
        # Validate the complete sheet before replacing an existing group.
        fresh = []
        for row in steps:
            r = dict(row)
            at = number(r.pop("at"), "at")
            cue_id = r.pop("cue")
            if cue_id not in self.cues:
                raise CueError("등록되지 않은 CUE: " + str(cue_id))
            fresh.append((at, cue_id, r))
        if replace:
            self.cancel(group)
        return [self.schedule(at, k, group=group, **kw) for at, k, kw in fresh]

    def scene(self, name, seconds=1.0):
        """Apply an atmosphere profile; cancel previous scene's pending spots."""
        if name not in self.scenes:
            self.log("missing", "등록되지 않은 장면", str(name))
            return []
        seconds = number(seconds, "seconds")
        profile = self.scenes[name]
        self.emitters.clear()
        for h in list(self.layers):
            self.stop(h, fadeout=seconds)
        self.layers.clear()
        self.tension = profile.get("tension", 0.0)
        self.cancel("__scene__")
        self.cancel("__clock__")
        self.unduck("__moment__", seconds=seconds)
        wanted = {self.cues[row["cue"]]["bus"] for row in profile.get("beds", [])}
        for bus in ("music", "ambience"):
            self.clear_queue(bus)
            if bus not in wanted:
                self.stop(bus, fadeout=seconds)
        handles = []
        for row in profile.get("beds", []):
            kw = dict(row)
            cue_id = kw.pop("cue")
            handles.append(self.crossfade(cue_id, seconds=seconds, if_changed=True, **kw))
        for row in profile.get("spots", []):
            kw = dict(row)
            at = kw.pop("at", 0)
            cue_id = kw.pop("cue")
            self.schedule(at, cue_id, group="__scene__", **kw)
        for row in profile.get("layers", []):
            h = self.play(row["cue"], gain=self._layer_gain(row),
                          pan=row.get("pan"), fadein=seconds, loop=True)
            if h is not None:
                self.layers[h] = copy.deepcopy(row)
                handles.append(h)
        self.set_bus("bell", effect=profile.get("bell_effect", "dry"), seconds=0)
        for row in profile.get("emitters", []):
            emitter = copy.deepcopy(row)
            emitter["due"] = self.now() + self.rng.uniform(*row.get("first", [1, 2]))
            emitter["last"] = None
            self.emitters.append(emitter)
        self.scene_name = name
        self.log("scene", name)
        for fn in self.callbacks["scene"]: fn(name)
        return handles

    def _layer_gain(self, row):
        v = self.tension * self.tension * (3 - 2 * self.tension)
        floor = row.get("floor", 1.0)
        return row.get("gain", 0.5) * (floor + (1 - floor) * v)

    def set_tension(self, value=None, seconds=1.0):
        """Blend physical scene layers without changing master volume or the bed."""
        self.tension = number(self.tension if value is None else value, "tension", 0, 1)
        for h, row in list(self.layers.items()):
            if h in self.active:
                self.set_gain(h, self._layer_gain(row), seconds=seconds)
            else:
                del self.layers[h]
        for fn in self.callbacks["tension"]: fn(self.tension)
        return self.tension

    def place(self, cue_id, distance=0, pan=0, room="dry", gain=None, **kwargs):
        """Distance attenuation + room coloration; this is stereo staging, not HRTF."""
        distance = number(distance, "distance", 0, 100)
        pan = number(pan, "pan", -1, 1)
        if room not in EFFECTS:
            raise CueError("알 수 없는 공간 음색")
        if cue_id not in self.cues:
            return self.play(cue_id)
        gain = self.cues[cue_id]["gain"] if gain is None else number(gain, "gain", 0, 1)
        return self.play(cue_id, gain=gain / (1 + 0.22 * distance), pan=pan, effect=room, **kwargs)

    def silence(self, seconds=0.25, include_bell=False):
        """End the scene's beds and pending spots, leaving future explicit cues usable."""
        for fn in self.callbacks["silence"]: fn()
        self.layers.clear()
        self.emitters.clear()
        self.cancel("__scene__")
        self.cancel("__clock__")
        for bus in ("music", "ambience", "foley", "sfx", "voice", "ui") + (("bell",) if include_bell else ()):
            self.clear_queue(bus)
            self.stop(bus, fadeout=seconds)

    def moment(self, seconds=2.5, amount=0.03):
        return self.duck("__moment__", amount=amount, duration=seconds, seconds=0.12)

    def queue(self, cue_id, bus=None, **kwargs):
        if cue_id not in self.cues:
            raise CueError("등록되지 않은 CUE")
        target = bus or self.cues[cue_id]["bus"]
        if target not in self.queues:
            raise CueError("알 수 없는 버스")
        self.queues[target].append((cue_id, dict(kwargs, bus=target)))
        self.log("queue", target, cue_id)
        return len(self.queues[target])

    def clear_queue(self, bus):
        self.queues[bus].clear()

    def seek(self, handle, position):
        a = self.active.get(handle)
        if not a:
            return False
        d = a["definition"]
        pos = number(position, "position", d["start"])
        if d["end"] is not None and pos >= d["end"]:
            raise CueError("재생 위치는 end보다 작아야 합니다.")
        self.backend.play(a["channel"], [audio_spec(a["file"], d, start=pos)],
                          loop=d["loop"], fadein=0, gain=1.0, sync=False)
        a["began"], a["seen"] = (self.clock() if a["bus"] == "preview" else self.now()), False
        if a["paused"]:
            self.backend.pause(a["channel"], True)
        return True

    def status(self):
        rows = []
        for a in self.active.values():
            rows.append(dict(handle=a["handle"], id=a["id"], bus=a["bus"], file=a["file"],
                             position=self.backend.position(a["channel"]),
                             paused=a["paused"], gain=round(self._bus_gain(a["bus"]) * a["definition"]["gain"], 3)))
        return rows

    def tick(self):
        if self._in_tick:
            return
        self._in_tick = True
        try:
            now = self.now()
            wall = self.clock()
            for ch, a in list(self.retiring.items()):
                channel_now = wall if a["bus"] == "preview" else now
                if channel_now >= a["until"] and not a["paused"]:
                    del self.retiring[ch]
            for handle, a in list(self.active.items()):
                if a["paused"]:
                    continue
                # Newly started and finite voices retain per-tick checks. Once
                # a loop is confirmed, it cannot end normally before a stop.
                looping = a["definition"]["loop"]
                if looping and a["seen"] and wall < a.get("next_poll", 0.0):
                    continue
                playing = self.backend.playing(a["channel"])
                if playing:
                    a["seen"] = True
                    if looping:
                        a["next_poll"] = wall + LOOP_CHANNEL_POLL_SECONDS
                elif a["seen"] or (wall if a["bus"] == "preview" else now) - a["began"] > 1.0:
                    del self.active[handle]
                    self.log("end", a["bus"], a["id"], handle)
            self._refresh_voice_duck()
            for key, value in list(self.ducks.items()):
                if value["until"] is not None and now >= value["until"]:
                    self.unduck(key)
            # No scheduler progression or queued playback during transport pause.
            if self.transport_pause_at is None:
                for em in self.emitters:
                    if now >= em["due"]:
                        choices = [k for k in em["cues"] if k != em["last"]] or em["cues"]
                        cue_id = self.rng.choice(choices)
                        self.place(cue_id, distance=em.get("distance", 0), pan=em.get("pan", 0),
                                   room=em.get("room", "dry"), gain=em.get("gain", 0.3))
                        em["last"] = cue_id
                        em["due"] = now + self.rng.uniform(*em.get("interval", [10, 20]))
                due = []
                while self.events and self.events[0][0] <= now:
                    due.append(heapq.heappop(self.events))
                for _, token, group, cue_id, kwargs in due:
                    self.play(cue_id, **kwargs)
                for bus, q in self.queues.items():
                    if q and bus not in self.paused_buses and not self._matches(bus) and not any(a["bus"] == bus for a in self.retiring.values()):
                        cue_id, kw = q.popleft()
                        self.play(cue_id, **kw)
        finally:
            self._in_tick = False

    def reset(self):
        self.stop_all()
        self.resume_all()
        self.freeze_time(False)
        self.paused_buses.clear()
        for channels in self.channels.values():
            for ch in channels:
                self.backend.pause(ch, False)
        self._last_play.clear()
        self._last_file.clear()
        self.scene_name = None
        self.log("reset", "세션 초기화")
