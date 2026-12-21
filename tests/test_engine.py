"""Behavior tests with a controllable clock and observable audio backend."""
import io
import math
import random
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'game' / 'python-packages'))
from mia_cue.engine import CueEngine, CueError, audio_spec, warm_audio_files
from mia_cue.audio_pcm import load_pcm_variants, PCM_SOURCES


class Clock:
    def __init__(self): self.t = 10.0
    def __call__(self): return self.t
    def advance(self, t): self.t += t


class Backend:
    def __init__(self):
        self.files = {'a.ogg', 'b.ogg', 'v.ogg', 's.ogg'}
        self.on = {}
        self.calls = []
        self.gains = {}
    def register(self, ch, mixer): self.calls.append(('register', ch, mixer))
    def exists(self, path): return path in self.files
    def play(self, ch, files, **kwargs):
        self.calls.append(('play', ch, files, kwargs)); self.on[ch] = True
    def stop(self, ch, fadeout):
        self.calls.append(('stop', ch, fadeout)); self.on[ch] = False
    def volume(self, ch, value, seconds): self.gains[ch] = value
    def pan(self, ch, value, seconds): self.calls.append(('pan', ch, value))
    def pause(self, ch, value): self.calls.append(('pause', ch, value))
    def playing(self, ch): return self.on.get(ch, False)
    def position(self, ch): return None
    def effect(self, ch, name): self.calls.append(('fx', ch, name)); return True


class EngineTests(unittest.TestCase):
    def setUp(self):
        self.clock, self.backend = Clock(), Backend()
        self.e = CueEngine(self.backend, self.clock)
        self.e.register('a', files=['a.ogg'], bus='music', loop=True, gain=0.5)
        self.e.register('b', files=['b.ogg'], bus='music', loop=True)
        self.e.register('v', files=['v.ogg'], bus='voice')
        self.e.register('s', files=['s.ogg'], bus='sfx', max_instances=8)

    def test_missing_replacement_leaves_music_running(self):
        h = self.e.play('a')
        self.e.register('missing', files=['absent.ogg'], bus='music')
        self.assertIsNone(self.e.crossfade('missing'))
        self.assertIn(h, self.e.active)
        self.assertEqual(self.e.history[-1]['kind'], 'missing')

    def test_audio_warmup_deduplicates_paths_and_stays_within_budget(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'a.ogg').write_bytes(b'a' * 100)
            (root / 'b.ogg').write_bytes(b'b' * 200)
            paths = ('missing.ogg', 'a.ogg', 'a.ogg', 'b.ogg')
            self.assertEqual(warm_audio_files(directory, paths, budget=150), 150)
            self.assertEqual(warm_audio_files(directory, paths, budget=500), 300)

    def test_pcm_variants_require_matching_source_and_decoded_file(self):
        game = Path(__file__).resolve().parents[1] / 'game'
        open_asset = lambda path: (game / path).open('rb')
        expected = {path: path[:-4] + '.wav' for path in PCM_SOURCES}
        self.assertEqual(load_pcm_variants(open_asset), expected)
        for changed in (PCM_SOURCES[0], expected[PCM_SOURCES[0]]):
            def altered(path):
                if path == changed:
                    return io.BytesIO(b'changed audio')
                return open_asset(path)
            self.assertEqual(load_pcm_variants(altered),
                             {k: v for k, v in expected.items() if k != PCM_SOURCES[0]})
        def missing(path):
            if path == 'audio/pcm_variants.json':
                raise FileNotFoundError(path)
            return open_asset(path)
        self.assertEqual(load_pcm_variants(missing), {})

    def test_confirmed_loop_polls_less_often_and_finite_voice_polls_every_tick(self):
        loop = self.e.play('a')
        finite = self.e.play('s')
        loop_channel = self.e.active[loop]['channel']
        finite_channel = self.e.active[finite]['channel']
        calls = []
        original = self.backend.playing
        self.backend.playing = lambda ch: (calls.append(ch), original(ch))[1]
        self.e.tick()
        self.clock.advance(.1); self.e.tick()
        self.assertEqual(calls.count(loop_channel), 1)
        self.assertEqual(calls.count(finite_channel), 2)
        self.backend.on[loop_channel] = False
        self.backend.on[finite_channel] = False
        self.clock.advance(.1); self.e.tick()
        self.assertIn(loop, self.e.active)
        self.assertNotIn(finite, self.e.active)
        self.clock.advance(.1); self.e.tick()
        self.assertNotIn(loop, self.e.active)
        self.assertEqual(calls.count(loop_channel), 2)

    def test_loop_resume_and_seek_force_immediate_poll(self):
        handle = self.e.play('a')
        channel = self.e.active[handle]['channel']
        self.e.tick()
        self.e.pause('music', True)
        self.e.pause('music', False)
        self.backend.on[channel] = False
        self.e.tick()
        self.assertNotIn(handle, self.e.active)
        handle = self.e.play('a')
        self.e.tick()
        self.e.seek(handle, .1)
        self.e.tick()
        self.assertTrue(self.e.active[handle]['seen'])

    def test_backend_failure_does_not_cut_existing_music(self):
        old = self.e.play('a')
        original_play = self.backend.play
        def fail_after_start(channel, files, **kwargs):
            original_play(channel, files, **kwargs)
            raise OSError('decoder failure')
        self.backend.play = fail_after_start
        self.assertIsNone(self.e.crossfade('b'))
        self.assertIn(old, self.e.active)
        self.assertTrue(self.backend.on[self.e.active[old]['channel']])
        self.assertEqual(sum(self.backend.on.values()), 1)

    def test_stop_all_fades_each_channel_once(self):
        h = self.e.play('s')
        channel = self.e.active[h]['channel']
        self.e.stop_all(fadeout=1)
        self.assertEqual(self.backend.calls.count(('stop', channel, 1.0)), 1)

    def test_pause_stop_releases_channel_immediately(self):
        h = self.e.play('s')
        self.e.pause('sfx')
        channel = self.e.active[h]['channel']
        self.e.stop(h, fadeout=1)
        self.assertNotIn(channel, self.e.retiring)
        self.assertIn(('stop', channel, 0), self.backend.calls)

    def test_preview_timeout_uses_wall_clock_when_transport_paused(self):
        self.e.pause_all()
        h = self.e.preview('s')
        self.backend.on[self.e.active[h]['channel']] = False
        self.clock.advance(1.1); self.e.tick()
        self.assertNotIn(h, self.e.active)

    def test_preview_fade_releases_channel_during_transport_pause(self):
        self.e.pause_all()
        h = self.e.preview('s')
        ch = self.e.active[h]['channel']
        self.e.stop(h, fadeout=.25)
        self.clock.advance(.3); self.e.tick()
        self.assertNotIn(ch, self.e.retiring)

    def test_numeric_schedule_delay_is_normalized_before_logging(self):
        self.e.schedule('0.5', 's')
        self.clock.advance(.6); self.e.tick()
        self.assertTrue(self.e.active)

    def test_numeric_scene_values_are_normalized_before_play(self):
        self.e.register('layer', files=['s.ogg'], bus='foley', loop=True)
        doc = self.e.document()
        doc['scenes']['room'] = {
            'tension': '.5',
            'layers': [{'cue': 'layer', 'gain': '.6', 'floor': '.2', 'pan': '.1'}],
            'emitters': [{'cues': ['s'], 'first': ['.1', '.1'], 'interval': ['1', '1']}],
        }
        self.e.load(doc); self.e.scene('room')
        self.assertAlmostEqual(self.e.tension, .5)
        self.clock.advance(.2); self.e.tick()
        self.assertTrue(any(a['id'] == 's' for a in self.e.active.values()))

    def test_immediate_stop_clears_matching_fade_tail(self):
        h = self.e.play('s')
        ch = self.e.active[h]['channel']
        self.e.stop(h, fadeout=3)
        self.e.stop(h, fadeout=0)
        self.assertNotIn(ch, self.e.retiring)
        self.assertIn(('stop', ch, 0), self.backend.calls)

    def test_gain_update_only_touches_matching_channel(self):
        a = self.e.play('a'); b = self.e.play('s')
        calls = []
        self.backend.volume = lambda ch, value, seconds: calls.append((ch, value, seconds))
        self.e.set_gain(b, .25, seconds=.5)
        self.assertEqual(calls, [(self.e.active[b]['channel'], .2, .5)])
        self.assertEqual(self.e.active[a]['definition']['gain'], .5)

    def test_mix_skips_identical_targets_but_can_accelerate_ramp(self):
        h = self.e.play('a')
        ch = self.e.active[h]['channel']
        calls = []
        self.backend.volume = lambda *args: calls.append(args)
        self.e.set_master(.8)
        self.e.set_gain(h, .5)
        self.assertEqual(calls, [])
        self.e.set_gain(h, .25, seconds=1)
        self.e.set_gain(h, .25, seconds=1)
        self.assertEqual(calls, [(ch, .2, 1)])
        self.e.set_gain(h, .25, seconds=0)
        self.assertEqual(calls, [(ch, .2, 1), (ch, .2, 0)])
        self.e.set_gain(h, .25, seconds=0)
        self.assertEqual(len(calls), 2)

    def test_pan_reuses_target_and_preserves_faster_ramp(self):
        h = self.e.play('s')
        channel = self.e.active[h]['channel']
        calls = []
        self.backend.pan = lambda *args: calls.append(args)
        self.e.set_pan(h, 0)
        self.e.set_pan(h, .5, seconds=1)
        self.e.set_pan(h, .5, seconds=1)
        self.e.set_pan(h, .5, seconds=0)
        self.e.set_pan(h, .5, seconds=0)
        self.assertEqual(calls, [(channel, .5, 1), (channel, .5, 0)])
        self.e.stop(h, 0)
        self.e.play('s')
        self.assertEqual(calls[-1], (channel, 0, 0))

    def test_duck_replacement_only_updates_old_and_new_buses(self):
        music = self.e.play('a')
        effect = self.e.play('s')
        self.e.register('room', files=['s.ogg'], bus='ambience', loop=True)
        room = self.e.play('room')
        self.e.set_gain(effect, .25, seconds=3)
        calls = []
        self.backend.volume = lambda *args: calls.append(args)
        self.e.duck('test', buses=('music',), amount=.5, seconds=.1)
        self.assertEqual([call[0] for call in calls], [self.e.active[music]['channel']])
        calls.clear()
        self.e.duck('test', buses=('ambience',), amount=.5, seconds=.1)
        self.assertEqual({call[0] for call in calls},
                         {self.e.active[music]['channel'], self.e.active[room]['channel']})
        calls.clear()
        self.e.unduck('test', seconds=.1)
        self.e.unduck('not-present', seconds=0)
        self.assertEqual([call[0] for call in calls], [self.e.active[room]['channel']])
        self.assertAlmostEqual(self.e.active[effect]['mix_until'], self.clock() + 3)

    def test_bus_gain_matches_original_float_calculation(self):
        rng = random.Random(10)
        engine = self.e
        for _ in range(100):
            engine.master = rng.random()
            engine.ducks = {i: dict(buses=tuple(bus for bus in engine.buses if rng.random() < .5),
                                   amount=rng.random(), until=None)
                            for i in range(rng.randrange(5))}
            engine.bus_mods = {i: {bus: rng.random() for bus in engine.buses if rng.random() < .5}
                               for i in range(rng.randrange(5))}
            for values in engine.buses.values():
                values.update(gain=rng.random(), mute=rng.random() < .2, solo=rng.random() < .15)
            solos = any(v['solo'] for bus, v in engine.buses.items() if bus != 'preview')
            for bus, values in engine.buses.items():
                if values['mute'] or (bus != 'preview' and solos and not values['solo']):
                    expected = 0.0
                else:
                    ducks = [duck['amount'] for duck in engine.ducks.values() if bus in duck['buses']]
                    mod = math.prod(v.get(bus, 1.0) for v in engine.bus_mods.values())
                    expected = engine.master * values['gain'] * min(ducks or [1.0]) * mod
                self.assertEqual(engine._bus_gain(bus), expected)

    def test_crossfade_uses_different_channel_and_keeps_tail(self):
        h = self.e.play('a'); old = self.e.active[h]['channel']
        j = self.e.crossfade('b', seconds=2)
        self.assertNotEqual(old, self.e.active[j]['channel'])
        self.assertIn(old, self.e.retiring)
        self.assertIn(('stop', old, 2.0), self.backend.calls)
        self.clock.advance(2.1); self.e.tick()
        self.assertNotIn(old, self.e.retiring)

    def test_rapid_crossfades_reclaim_old_fading_slot(self):
        self.e.play('a'); self.e.crossfade('b', 4); h = self.e.crossfade('a', 4)
        self.assertIsNotNone(h)
        self.assertEqual(len(self.e.active), 1)
        self.assertEqual(len(self.e.retiring), 1)

    def test_voice_duck_is_reference_counted_and_manual_duck_survives(self):
        self.e.play('a'); v1 = self.e.play('v'); v2 = self.e.play('v')
        self.assertAlmostEqual(self.e._bus_gain('music'), 0.8 * 0.35)
        self.e.duck('scene', amount=0.2)
        self.e.stop(v1, 0); self.assertIn('__voice__', self.e.ducks)
        self.e.stop(v2, 0); self.assertNotIn('__voice__', self.e.ducks)
        self.assertAlmostEqual(self.e._bus_gain('music'), 0.16)
        self.e.unduck('scene'); self.assertAlmostEqual(self.e._bus_gain('music'), 0.8)

    def test_natural_voice_end_restores_bed(self):
        h = self.e.play('v'); ch = self.e.active[h]['channel']
        self.e.tick(); self.backend.on[ch] = False; self.e.tick()
        self.assertNotIn('__voice__', self.e.ducks)

    def test_cooldown_does_not_affect_preview(self):
        self.e.register('cool', files=['s.ogg'], cooldown=1)
        self.assertIsNotNone(self.e.play('cool'))
        self.assertIsNone(self.e.play('cool'))
        self.assertIsNotNone(self.e.preview('cool'))
        self.clock.advance(1.1)
        self.assertIsNotNone(self.e.play('cool'))

    def test_priority_protects_pool(self):
        self.e.register('critical', files=['s.ogg'], priority=90, max_instances=8)
        for _ in range(8): self.assertIsNotNone(self.e.play('critical'))
        self.assertIsNone(self.e.play('s'))
        self.assertEqual(len(self.e.active), 8)

    def test_oldest_same_cue_is_replaced_at_instance_limit(self):
        self.e.register('single', files=['s.ogg'], max_instances=1)
        h = self.e.play('single'); j = self.e.play('single')
        self.assertNotIn(h, self.e.active); self.assertIn(j, self.e.active)

    def test_variant_random_never_immediately_repeats(self):
        self.e.register('random', files=['a.ogg', 'b.ogg'])
        paths = []
        for _ in range(12):
            h = self.e.play('random'); paths.append(self.e.active[h]['file'])
        self.assertTrue(all(a != b for a,b in zip(paths, paths[1:])))

    def test_scheduler_absolute_offsets_cancel_and_stable_order(self):
        self.e.sequence([{'at': 1, 'cue': 's'}, {'at': 1, 'cue': 'v'}], 'g')
        token = self.e.schedule(0.2, 'a', group='obsolete'); self.e.cancel(token)
        self.clock.advance(1.01); self.e.tick()
        self.assertEqual([r['cue'] for r in self.e.history if r['kind']=='play'], ['s','v'])
        self.assertFalse(self.e.events)

    def test_pause_freezes_scheduler_but_preview_remains_usable(self):
        self.e.schedule(2, 's'); self.e.pause_all(); self.clock.advance(10)
        self.e.tick(); self.assertFalse(self.e.active)
        h = self.e.preview('s')
        self.assertIsNotNone(h); self.assertFalse(self.e.active[h]['paused'])
        self.e.resume_all(); self.clock.advance(2.1); self.e.tick()
        self.assertTrue(any(a['bus']=='sfx' for a in self.e.active.values()))

    def test_individual_pause_survives_transport_pause(self):
        self.e.pause('music'); self.e.pause_all(); self.e.resume_all()
        self.assertEqual(self.e.paused_buses, {'music'})

    def test_queue_waits_for_end_not_queue_empty_callback(self):
        h = self.e.play('s'); ch = self.e.active[h]['channel']
        self.e.queue('s'); self.e.tick()
        self.assertEqual(len(self.e.queues['sfx']),1)
        self.backend.on[ch] = False; self.e.tick()
        self.assertEqual(len(self.e.queues['sfx']),0)
        self.assertEqual(len(self.e.active),1)

    def test_panic_clears_schedules_queues_and_fading_tails(self):
        self.e.play('a'); self.e.crossfade('b',3)
        self.e.schedule(5,'s'); self.e.queue('s'); self.e.duck('temp')
        self.e.stop_all(); self.clock.advance(10); self.e.tick()
        self.assertFalse(self.e.active); self.assertFalse(self.e.retiring)
        self.assertFalse(self.e.events); self.assertFalse(self.e.ducks)
        self.assertTrue(all(not q for q in self.e.queues.values()))

    def test_bus_solo_mute_and_master_multiply(self):
        h = self.e.play('a'); ch = self.e.active[h]['channel']
        self.e.set_master(0.5); self.e.set_bus('music',gain=0.4)
        self.assertAlmostEqual(self.backend.gains[ch],0.1)
        self.e.set_bus('sfx',solo=True); self.assertEqual(self.backend.gains[ch],0)
        self.e.set_bus('music',solo=True); self.assertAlmostEqual(self.backend.gains[ch],0.1)
        self.e.set_bus('music',mute=True); self.assertEqual(self.backend.gains[ch],0)

    def test_live_gain_and_pan(self):
        h=self.e.play('s'); ch=self.e.active[h]['channel']
        self.e.set_gain(h,0.25); self.assertAlmostEqual(self.backend.gains[ch],0.2)
        self.e.set_pan(h,-0.5); self.assertIn(('pan',ch,-0.5),self.backend.calls)

    def test_snapshot_restores_mute_solo_gain(self):
        original=self.e.snapshot(); self.e.set_bus('sfx',gain=0.2,mute=True,solo=True)
        self.e.set_master(0.1); self.e.restore(original)
        self.assertEqual(original,self.e.snapshot())

    def test_invalid_doc_is_transactional(self):
        before=self.e.document()
        with self.assertRaises(CueError): self.e.load({'schema':1,'cues':{'bad':{'files':[]}}})
        self.assertEqual(before,self.e.document())

    def test_nan_path_traversal_and_loop_boundaries_rejected(self):
        for d in [{'gain':float('nan')},{'files':['../x.ogg']},{'start':5,'end':4},
                  {'loop':True,'loop_start':8,'end':4},{'max_instances':1.5}]:
            raw=dict(files=['s.ogg']); raw.update(d)
            with self.assertRaises(CueError): self.e.register('bad',**raw)

    def test_fallback_and_partial_range(self):
        self.e.register('f',files=['missing.ogg'],fallback=['s.ogg'],loop=True,start=1,end=5,loop_start=2)
        self.assertEqual(self.e.available('f'),['s.ogg'])
        h=self.e.play('f'); play=[c for c in self.backend.calls if c[0]=='play'][-1]
        self.assertEqual(play[2],['<from 1.000000 to 5.000000 loop 2.000000>s.ogg'])
        self.e.seek(h,3); play=[c for c in self.backend.calls if c[0]=='play'][-1]
        self.assertIn('from 3.000000',play[2][0])
        with self.assertRaises(CueError): self.e.seek(h,5)

    def test_if_changed_and_repeat(self):
        h=self.e.play('a'); self.assertEqual(h,self.e.play('a',if_changed=True))
        self.e.play('s',repeat=3)
        self.assertEqual([c for c in self.backend.calls if c[0]=='play'][-1][2],['s.ogg']*3)

    def test_scene_change_cancels_previous_spots_and_clears_music_queue(self):
        doc=self.e.document()
        doc['scenes']={'one':{'beds':[{'cue':'a'}],'spots':[{'at':3,'cue':'s'}]},
                       'two':{'beds':[],'spots':[]}}
        self.e.load(doc)
        self.e.scene('one'); self.e.queue('b')
        self.e.scene('two',seconds=0)
        self.clock.advance(4);self.e.tick()
        self.assertFalse(self.e.active);self.assertFalse(self.e.events)
        self.assertEqual(self.e.scene_name,'two')

    def test_invalid_scene_does_not_replace_live_document(self):
        before=self.e.document()
        doc=self.e.document();doc['scenes']={'bad':{'beds':[{'cue':'absent'}]}}
        with self.assertRaises(CueError):self.e.load(doc)
        self.assertEqual(before,self.e.document())

    def test_silence_preserves_bell_and_cancels_scene_spots(self):
        self.e.register('bell',files=['s.ogg'],bus='bell')
        h=self.e.play('bell');self.e.play('a');self.e.schedule(5,'s',group='__scene__')
        self.e.silence(seconds=0)
        self.assertEqual(set(self.e.active),{h});self.assertFalse(self.e.events)

    def test_timed_moment_recovers_and_bus_effect_overrides_cue_effect(self):
        self.e.play('a');self.e.moment(seconds=2,amount=0)
        self.assertEqual(self.e._bus_gain('music'),0)
        self.clock.advance(2.1);self.e.tick()
        self.assertEqual(self.e._bus_gain('music'),.8)
        self.e.register('phone',files=['s.ogg'],effect='telephone')
        h=self.e.play('phone');ch=self.e.active[h]['channel']
        self.e.set_bus('sfx',effect='hall')
        self.assertIn(('fx',ch,'hall'),self.backend.calls)
        self.e.set_bus('sfx',effect='dry')
        self.assertEqual(self.backend.calls[-1],('fx',ch,'telephone'))

    def test_fallback_is_ordered_not_random(self):
        self.e.register('fallback',files=['absent.ogg'],fallback=['a.ogg','b.ogg'])
        for i in range(5):
            h=self.e.play('fallback')
            self.assertEqual(self.e.active[h]['file'],'a.ogg')

    def _space_document(self):
        self.e.register('layer', files=['s.ogg'], bus='foley', loop=True)
        doc=self.e.document()
        doc['scenes']={'room':{'beds':[{'cue':'a'}], 'tension':0,
            'layers':[{'cue':'layer','gain':.8,'floor':.25}],
            'emitters':[{'cues':['s'],'first':[1,1],'interval':[3,3]}]}}
        return doc

    def test_scene_layers_blend_without_changing_bed_or_master(self):
        self.e.load(self._space_document());self.e.scene('room',seconds=0)
        h=next(iter(self.e.layers));bed=next(a for a in self.e.active.values() if a['bus']=='music')
        self.assertAlmostEqual(self.e.active[h]['definition']['gain'],.2)
        gain=bed['definition']['gain'];self.e.set_tension(1,seconds=.5)
        self.assertAlmostEqual(self.e.active[h]['definition']['gain'],.8)
        self.assertEqual(bed['definition']['gain'],gain);self.assertEqual(self.e.master,.8)

    def test_space_emitters_respect_pause_and_do_not_burst_after_resume(self):
        self.e.load(self._space_document());self.e.scene('room',seconds=0)
        self.e.pause_all();self.clock.advance(50);self.e.tick()
        self.assertFalse([a for a in self.e.active.values() if a['bus']=='sfx'])
        self.e.resume_all();self.clock.advance(1.1);self.e.tick()
        self.assertEqual(len([a for a in self.e.active.values() if a['bus']=='sfx']),1)
        self.e.tick();self.assertEqual(len([a for a in self.e.active.values() if a['bus']=='sfx']),1)

    def test_silence_and_panic_stop_future_room_events(self):
        self.e.load(self._space_document());self.e.scene('room',seconds=0)
        self.e.silence(seconds=0)
        self.assertFalse(self.e.layers);self.assertFalse(self.e.emitters)
        self.clock.advance(4);self.e.tick();self.assertFalse(self.e.active)
        self.e.scene('room');self.e.stop_all();self.assertFalse(self.e.emitters)

    def test_distance_placement_attenuates_and_rejects_bad_geometry(self):
        near=self.e.place('s',distance=0,pan=.2,gain=.6)
        far=self.e.place('s',distance=10,pan=-.2,gain=.6,room='corridor')
        self.assertGreater(self.e.active[near]['definition']['gain'],self.e.active[far]['definition']['gain'])
        self.assertEqual(self.e.active[far]['definition']['effect'],'corridor')
        with self.assertRaises(CueError):self.e.place('s',distance=-1)
        with self.assertRaises(CueError):self.e.place('s',room='unknown')

    def test_invalid_space_definitions_are_transactional(self):
        doc=self._space_document();before=self.e.document()
        for extra in ({'layers':[{'cue':'s'}]}, {'layers':[{'cue':'layer'}]*7},
                      {'emitters':[{'cues':['s'],'interval':[0,0]}]},
                      {'emitters':[{'cues':['nope']}]}, {'tension':float('nan')}):
            fresh=__import__('copy').deepcopy(doc);fresh['scenes']['room'].update(extra)
            with self.assertRaises(CueError):self.e.load(fresh)
            self.assertEqual(self.e.document(),before)

    def test_override_migration_keeps_user_gain_and_new_recordings(self):
        from mia_cue.spaces import merge_overrides
        from mia_cue.engine import normalize
        previous={'schema':1,'cues':{'a':{'files':['a.ogg'],'gain':.5}},'scenes':{'room':{'beds':[]}}}
        current={'schema':1,'revision':2,'cues':{'a':{'files':['b.ogg'],'gain':.5}},'scenes':{'room':{'beds':[],'layers':[{'cue':'x'}]}}}
        saved={'schema':1,'cues':{'a':normalize('a',previous['cues']['a'])},'scenes':previous['scenes']}
        saved['cues']['a']['gain']=.23
        result=merge_overrides(current,saved,previous,normalize)
        self.assertEqual(result['cues']['a']['files'],['b.ogg'])
        self.assertEqual(result['cues']['a']['gain'],.23)
        self.assertIn('layers',result['scenes']['room'])

    def test_reset_clears_pause_and_cooldown(self):
        self.e.pause_all(); self.e.reset()
        self.assertIsNone(self.e.transport_pause_at); self.assertFalse(self.e.paused_buses)
        self.assertIsNotNone(self.e.play('s'))


if __name__ == '__main__': unittest.main(verbosity=2)
