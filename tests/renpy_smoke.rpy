## Copy this file into game/ only when running the Ren'Py integration test.
## renpy.sh <project> test cue_smoke
testcase cue_smoke:
    run Start()
    pause 0.6
    assert eval (len(cue.cues) >= 20)
    keysym "K_F8"
    pause 0.4
    assert eval (renpy.get_screen("mia_cue_studio") is not None)
    $ renpy.screenshot(config.basedir + "/cue_library_test.png")
    run Function(cue_studio.select, "test.tone")
    click "미리듣기" pos (0.5, 0.5)
    pause 0.2
    assert eval (cue_studio.last_preview is not None)
    assert eval (any(a['bus'] == 'preview' for a in cue.active.values()))
    pause 1.2
    assert eval (not any(a['bus'] == 'preview' for a in cue.active.values()))
    click "믹서" pos (0.5, 0.5)
    pause 0.3
    $ renpy.screenshot(config.basedir + "/cue_mixer_test.png")
    click "큐 시트" pos (0.5, 0.5)
    pause 0.3
    run Function(cue_studio.add_sheet)
    assert eval (len(cue_studio.sheet) == 1)
    click "처음부터 실행" pos (0.5, 0.5)
    pause 1.2
    assert eval (any(r['cue'] == 'test.tone' and r['kind'] == 'play' for r in cue.history))
    click "상태 / 로그" pos (0.5, 0.5)
    pause 0.3
    $ renpy.screenshot(config.basedir + "/cue_log_test.png")
    click "모두 정지" pos (0.5, 0.5)
    assert eval (not cue.active and not cue.events)
    click "닫기 · F8" pos (0.5, 0.5)
    assert eval (renpy.get_screen("mia_cue_studio") is None)
    assert eval (mia_elapsed() < 2.0)
    run Function(cue.play, "test.bed_a")
    pause 0.4
    assert eval (cue.backend.playing(cue.active[next(iter(cue.active))]['channel']))
    run Function(cue.crossfade, "test.bed_b", seconds=0.4)
    pause 0.6
    run Function(cue.play, "test.voice")
    pause 0.3
    assert eval ('__voice__' in cue.ducks)
    pause 2.3
    assert eval ('__voice__' not in cue.ducks)
    run Function(cue.stop_all)
    run Function(cue.preview, "test.bed_a")
    pause 0.2
    run Function(cue.set_bus, "preview", effect="telephone")
    pause 0.1
    run Function(cue.set_bus, "preview", effect="muffled")
    pause 0.1
    run Function(cue.set_bus, "preview", effect="hall")
    pause 0.1
    run Function(cue.set_bus, "preview", effect="dry")
    run Function(cue_studio.select, "test.tone")
    run Function(cue_studio.save)
    run Function(cue_studio.export)
    assert eval (_cue_os.path.exists(_cue_os.path.join(cue_user_dir(), "cues.json")))
    assert eval (cue_reload())
    run Function(cue.stop_all)
    assert eval (not [r for r in cue.history if r['kind'] == 'error'])

testcase cue_spaces:
    run Start()
    pause 0.3
    keysym "K_F8"
    pause 0.3
    click "공간" pos (0.5, 0.5)
    click "부엌" pos (0.5, 0.5)
    pause 0.4
    assert eval (cue.scene_name == 'memory' and len(cue.layers) == 2)
    click "음악 끄기" pos (0.5, 0.5)
    $ renpy.screenshot(config.basedir + "/cue_spaces_test.png")
    click "가까운 발걸음" pos (0.5, 0.5)
    pause 0.3
    click "먼 발걸음" pos (0.5, 0.5)
    click "닫기 · F8" pos (0.5, 0.5)
    run Function(cue.scene, "memory", seconds=0.1)
    pause 0.5
    assert eval (len(cue.layers) == 2)
    run Function(cue.scene, "lab", seconds=0.1)
    pause 2.4
    assert eval (any(r['cue'] == 'space.glass' and r['kind'] == 'play' for r in cue.history))
    run Function(cue.scene, "corridor", seconds=0.1)
    pause 2.4
    assert eval (any(r['cue'] == 'suspense.own_0' and r['kind'] == 'play' for r in cue.history))
    run Function(cue.scene, "eden", seconds=0.1)
    pause 0.4
    assert eval (any(i["name"] == "perception.pressure" and len(i["voices"]) >= 3 for i in evt.instances.values()))
    run Function(cue.set_tension, 0.9, seconds=0.1)
    pause 0.2
    assert eval (cue.tension == 0.9)
    run Function(cue.scene, "tail", seconds=0.1)
    run SetVariable("firedoor", True)
    run Function(bell)
    pause 0.6
    assert eval (any(r['cue'] == 'space.shutter' and r['kind'] == 'play' for r in cue.history))
    run Function(cue.silence, seconds=0)
    assert eval (not cue.layers and not cue.emitters and not evt.instances)
    run Function(cue.stop_all)
    assert eval (not [r for r in cue.history if r['kind'] in ('error', 'invalid', 'missing')])

testcase cue_events:
    run Start()
    pause 0.3
    keysym "K_F9"
    pause 0.4
    assert eval (renpy.get_screen("mia_event_desk"))
    click "에덴 공간과 함께" pos (0.5, 0.5)
    pause 0.6
    assert eval (any(i['name'] == 'perception.pressure' for i in evt.instances.values()))
    click "접근" pos (0.5, 0.5)
    pause 0.6
    assert eval (evt.parameters['Distance'] < 10)
    assert eval (evt.parameters['Tension'] > .5)
    $ renpy.screenshot(config.basedir + "/mia_events_test.png")
    click "정지" pos (0.5, 0.5)
    pause 0.7
    assert eval ('suspended' in evt.snapshots)
    click "전체 정지" pos (0.5, 0.5)
    assert eval (not evt.instances and not cue.active)
    click "닫기 · F9" pos (0.5, 0.5)
    assert eval (mia_elapsed() < 2)
    assert eval (not [r for r in cue.history if r['kind'] in ('error', 'invalid', 'missing')])

testcase cue_encounter:
    run Start()
    pause 0.2
    keysym "K_F9"
    pause 0.3
    assert eval (event_desk.selected == 'perception.encounter')
    click "재생" pos (0.5, 0.5)
    pause 1.8
    assert eval (any(r['cue'] == 'suspense.own_0' and r['kind'] == 'play' for r in cue.history))
    assert eval (any(i['name'] == 'perception.encounter' for i in evt.instances.values()))
    pause 3.0
    pause 3.0
    pause 3.0
    assert eval (any(r['cue'] == 'suspense.other_mid_0' and r['kind'] == 'play' for r in cue.history))
    pause 2.0
    assert eval (any(a['id'] == 'suspense.air' for a in cue.active.values()))
    assert eval (not any(a['bus'] == 'sfx' and a['id'] != 'suspense.air' for a in cue.active.values()))
    assert eval (all(a['gain'] <= .1 for a in cue.status() if a['id'] == 'suspense.air'))
    click "전체 정지" pos (0.5, 0.5)
    pause 3
    assert eval (not evt.instances and not cue.active)
    assert eval (not [r for r in cue.history if r['kind'] in ('error','invalid','missing')])
