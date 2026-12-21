import copy
import json
from pathlib import Path
import unittest
from unittest.mock import patch
from test_engine import Backend, Clock
from mia_cue.engine import CueEngine, CueError
from mia_cue.events import EventRack, PerceptionDirector, curve, validate_bank, cutoff_update_needed


class EventTests(unittest.TestCase):
    def setUp(self):
        self.clock=Clock();self.backend=Backend();self.e=CueEngine(self.backend,self.clock)
        self.e.register('s',files=['s.ogg'],bus='foley',loop=True,max_instances=8)
        self.e.register('a',files=['a.ogg'],bus='sfx',max_instances=8)
        self.bank={'schema':1,'kind':'mia_event_bank','parameters':{
          'Tension':dict(min=0,max=1,default=0,smooth=.4,scope='global'),
          'Distance':dict(min=0,max=25,default=10,smooth=.5,scope='global'),
          'Occlusion':dict(min=0,max=1,default=0,smooth=.2,scope='global'),
          'Uncertainty':dict(min=0,max=1,default=0,smooth=.2,scope='global'),
          'Memory':dict(min=0,max=1,default=0,smooth=.2,scope='global'),
          'Local':dict(min=0,max=1,default=.1,smooth=0,scope='local'),
          'Timeline':dict(min=0,max=600,default=0,smooth=0,scope='local')},
          'events':{'test':dict(duration=4,loop=True,max_instances=2,release=.3,clips=[dict(id='layer',cue='s',at=0,duration=4,gain=.8,loop=True,attack=.2,release=.2,automation={'gain':dict(parameter='Tension',points=[[0,.1],[1,1]])}),dict(id='spot',cue='a',at=1,duration=.5,gain=.5)])},
          'snapshots':{'focus':dict(attack=.2,release=.4,buses={'music':.2})}}
        self.r=EventRack(self.e);self.r.load(self.bank)
    def advance(self,n):self.clock.advance(n);self.e.tick();self.r.tick()

    def test_curve_interpolation_and_parameter_smoothing(self):
        self.assertEqual(curve([[0,0],[1,1]],.25),.25)
        self.r.parameter('Tension',1);self.advance(.2)
        self.assertGreater(self.r.parameters['Tension'],0);self.assertLess(self.r.parameters['Tension'],1)
        with self.assertRaises(CueError):self.r.parameter('Tension',2)

    def test_long_curve_uses_correct_interpolation_and_endpoints(self):
        points = [[i, i * .25] for i in range(512)]
        for x, expected in [(-1, 0), (0, 0), (127.5, 31.875), (511, 127.75), (999, 127.75)]:
            self.assertEqual(curve(points, x), expected)

    def test_dense_automation_matches_python_and_uses_instance_local_buffers(self):
        from mia_cue.native_controls import _library
        if _library() is None:
            self.skipTest('Optional C library unavailable on this platform')
        clip = self.bank['events']['test']['clips'][0]
        clip['automation'] = {
            'gain': {'parameter': 'Tension', 'points': [[i / 63, .2 + .8 * i / 63] for i in range(64)]},
            'pan': {'parameter': 'Local', 'points': [[0, -1], [.4, .3], [1, 1]]},
            'cutoff': {'parameter': 'Occlusion', 'points': [[0, 20000], [1, 80]]},
            'distance': {'parameter': 'Distance', 'points': [[0, 0], [25, 25]]},
        }
        self.r.load(self.bank)
        first = self.r.start('test', seed=1)
        second = self.r.start('test', seed=2)
        ins = self.r.instances[first]
        compiled = ins['native_controls']
        self.assertIn('layer', compiled)
        self.assertIsNot(compiled['layer'], self.r.instances[second]['native_controls']['layer'])
        self.assertNotIn('spot', compiled)
        clip = ins['definition']['clips'][0]
        for value in (0, .17, .5, 1):
            self.r.parameter('Tension', value, immediate=True)
            self.r.parameter('Local', 1 - value, instance=first, immediate=True)
            self.r.parameter('Occlusion', value, immediate=True)
            self.r.parameter('Distance', value * 25, immediate=True)
            for age in (-.1, 0, .03, .2, 1.0, 3.95, 4.0, 5.0):
                native_result = self.r._controls(ins, clip, age)
                ins['native_controls'] = {}
                python_result = self.r._controls(ins, clip, age)
                ins['native_controls'] = compiled
                for native, python in zip(native_result, python_result):
                    self.assertAlmostEqual(native, python, places=10)

    def test_optional_native_library_failure_keeps_python_playback(self):
        clip = self.bank['events']['test']['clips'][0]
        clip['automation']['gain']['points'] = [[i / 32, i / 32] for i in range(33)]
        with patch('mia_cue.native_controls._library', return_value=None):
            self.r.load(self.bank)
            instance = self.r.start('test')
            self.assertFalse(self.r.instances[instance]['native_controls'])
            self.advance(.3)
            self.assertTrue(self.e.active)

    def test_native_point_budget_keeps_dense_clips_on_python_path(self):
        from mia_cue.native_controls import compile_controls
        clip = self.bank['events']['test']['clips'][0]
        clip['automation']['gain']['points'] = [[i / 32, i / 32] for i in range(33)]
        self.assertIsNone(compile_controls(clip, point_budget=16))

    def test_stable_snapshot_does_not_repeat_volume_commands(self):
        self.e.register('bed', files=['a.ogg'], bus='music', loop=True)
        self.e.play('bed'); self.r.snapshot('focus'); self.advance(.3)
        calls = []
        self.backend.volume = lambda *args: calls.append(args)
        self.advance(.05)
        self.assertEqual(calls, [])
        self.r.panic()
        self.assertTrue(calls)

    def test_settled_snapshot_reuses_mixer_values_until_owner_changes(self):
        self.r.snapshot('focus', .5, owner='one')
        self.advance(.3)
        previous = self.e.bus_mods['event_snapshots']
        self.r.snapshot('focus', .5, owner='one')
        for _ in range(5):
            self.advance(.05)
        self.assertIs(self.e.bus_mods['event_snapshots'], previous)
        self.r.snapshot('focus', 1, owner='two')
        self.advance(.3)
        self.assertAlmostEqual(self.e.bus_mods['event_snapshots']['music'], .2)
        self.r.snapshot('focus', 0, owner='two')
        self.advance(.5)
        self.assertAlmostEqual(self.e.bus_mods['event_snapshots']['music'], .6)
        self.r.snapshot('focus', 0, owner='one')
        self.advance(.5)
        self.assertNotIn('event_snapshots', self.e.bus_mods)

    def test_snapshot_only_updates_affected_bus(self):
        self.e.register('bed', files=['a.ogg'], bus='music', loop=True)
        bed = self.e.play('bed'); self.e.play('a')
        calls = []
        self.backend.volume = lambda ch, *args: calls.append(ch)
        self.r.snapshot('focus'); self.advance(.1)
        self.assertEqual(calls, [self.e.active[bed]['channel']])

    def test_slow_automation_accumulates_until_threshold(self):
        clip = self.bank['events']['test']['clips'][0]
        clip.update(attack=0, release=0)
        self.r.load(self.bank)
        instance = self.r.start('test')
        handle = self.r.instances[instance]['voices']['layer']['handle']
        original = self.e.active[handle]['definition']['gain']
        for i in range(1, 11):
            self.r.parameter('Tension', i * .0005, immediate=True)
            self.advance(.05)
        self.assertGreater(self.e.active[handle]['definition']['gain'], original + .001)

    def test_lowpass_update_respects_deadband_and_bypass(self):
        for relative in (0.0, .01):
            for previous in (80., 500.25, 3500., 18000.5, 19495., 19500., 20000.):
                for target in (80., 535.25, 3535., 18100.5, 19490., 19500., 20000.):
                    update = cutoff_update_needed(previous, target, relative)
                    applied = target if update else previous
                    self.assertEqual(applied >= 19500, target >= 19500)
                    if target < 19500:
                        self.assertLessEqual(abs(applied - target), max(35, previous * relative))
        self.assertTrue(cutoff_update_needed(19495, 19500, .01))
        self.assertTrue(cutoff_update_needed(19500, 19495, .01))
        self.assertFalse(cutoff_update_needed(19500, 20000, .01))

    def test_lite_lowpass_accumulates_against_last_applied_frequency(self):
        clip = self.bank['events']['test']['clips'][0]
        clip['automation'] = {'cutoff': {'parameter': 'Tension',
                                        'points': [[0, 18000], [1, 20000]]}}
        self.r.load(self.bank)
        self.r.cutoff_relative_threshold = .01
        calls = []
        self.backend.lowpass = lambda ch, frequency: calls.append(frequency)
        self.r.start('test')
        self.assertEqual(calls, [18000])
        for value in (.025, .05, .075):
            self.r.parameter('Tension', value, immediate=True)
            self.advance(.05)
        self.assertEqual(calls, [18000])
        self.r.parameter('Tension', .1, immediate=True)
        self.advance(.05)
        self.assertEqual(calls, [18000, 18200])
        self.r.parameter('Tension', .745, immediate=True)
        self.advance(.05)
        self.assertEqual(calls[-1], 19490)
        self.r.parameter('Tension', .75, immediate=True)
        self.advance(.05)
        self.assertEqual(calls[-1], 19500)
        self.r.parameter('Tension', .9, immediate=True)
        self.advance(.05)
        self.assertEqual(calls[-1], 19500)
        self.r.parameter('Tension', .745, immediate=True)
        self.advance(.05)
        self.assertEqual(calls[-1], 19490)
        self.r.cutoff_relative_threshold = 0.0
        self.r.parameter('Tension', .72, immediate=True)
        self.advance(.05)
        self.assertEqual(calls[-1], 19440)

    def test_empty_bank_uses_optional_defaults(self):
        self.assertEqual(self.r.load({'schema':1, 'kind':'mia_event_bank'}), 0)
        self.advance(.05)
        self.assertEqual(self.r.parameters, {})

    def test_numeric_strings_are_normalized_during_bank_load(self):
        self.bank['parameters']['Tension'].update(min='0', max='1', default='.4', smooth='.2')
        self.bank['events']['test']['max_instances'] = '2'
        clip = self.bank['events']['test']['clips'][0]
        clip.update(gain='.8', attack='.2', release='.2')
        clip['automation']['gain']['points'] = [['0', '.1'], ['1', '1']]
        self.bank['snapshots']['focus']['buses']['music'] = '.2'
        self.r.load(self.bank)
        self.r.start('test'); self.r.snapshot('focus'); self.advance(.3)
        self.assertAlmostEqual(self.r.parameters['Tension'], .4)
        self.assertTrue(self.e.active)

    def test_snapshot_retries_failed_mixer_update(self):
        self.e.register('bed', files=['a.ogg'], bus='music', loop=True)
        h = self.e.play('bed'); self.r.snapshot('focus')
        original_volume = self.backend.volume
        def fail(*args):raise OSError('temporary mixer failure')
        self.backend.volume = fail
        self.clock.advance(.3)
        with self.assertRaises(OSError):self.r.tick()
        self.backend.volume = original_volume
        self.advance(.05)
        self.assertAlmostEqual(self.backend.gains[self.e.active[h]['channel']], self.e._bus_gain('music') * .7)

    def test_snapshot_recovers_partial_update_when_released(self):
        self.bank['snapshots']['focus']['buses']['foley'] = .2
        self.r.load(self.bank)
        self.e.register('bed', files=['a.ogg'], bus='music', loop=True)
        bed = self.e.play('bed'); layer = self.e.play('s')
        bed_channel = self.e.active[bed]['channel']
        layer_channel = self.e.active[layer]['channel']
        original_volume = self.backend.volume
        def fail_foley(ch, value, seconds):
            if ch == layer_channel:raise OSError('temporary mixer failure')
            original_volume(ch, value, seconds)
        self.r.snapshot('focus'); self.backend.volume = fail_foley
        self.clock.advance(.3)
        with self.assertRaises(OSError):self.r.tick()
        self.assertLess(self.backend.gains[bed_channel], .8 * .7)
        self.r.snapshot('focus', weight=0)
        self.backend.volume = original_volume
        self.advance(.5)
        self.assertAlmostEqual(self.backend.gains[bed_channel], .8 * .7)
        self.assertAlmostEqual(self.backend.gains[layer_channel], .8 * .7)
    def test_local_parameters_are_independent(self):
        a=self.r.start('test');b=self.r.start('test');self.r.parameter('Local',.8,instance=a,immediate=True)
        self.assertEqual(self.r.instances[a]['local']['Local'],.8)
        self.assertEqual(self.r.instances[b]['local']['Local'],.1)
    def test_snapshot_reference_owners_restore_original_mixer(self):
        self.bank['events']['test']['snapshots']=['focus'];self.r.load(self.bank)
        self.e.set_bus('music',gain=.7);a=self.r.start('test');b=self.r.start('test');self.advance(.2)
        self.assertAlmostEqual(self.e._bus_gain('music'),.8*.7*.2)
        self.r.stop(a,immediate=True);self.assertIn(b,self.r.snapshots['focus']['owners'])
        self.r.stop(b,immediate=True);self.advance(.5)
        self.assertAlmostEqual(self.e._bus_gain('music'),.8*.7)
    def test_stop_cancels_future_clips_and_preserves_release_state(self):
        a=self.r.start('test');self.r.stop(a);self.advance(.15)
        self.assertEqual(self.r.instances[a]['state'],'releasing')
        self.advance(2);self.assertNotIn(a,self.r.instances)
        self.assertFalse([x for x in self.e.history if x['cue']=='a' and x['kind']=='play'])

    def test_panic_stops_an_event_already_fading_out(self):
        a = self.r.start('test')
        self.r.stop(a)
        self.assertTrue(self.e.retiring)
        self.r.panic()
        self.assertFalse(self.e.retiring)
        self.assertFalse(self.r.instances)

    def test_repeated_stop_does_not_extend_release(self):
        a = self.r.start('test')
        self.r.stop(a)
        self.advance(.15); self.r.stop(a)
        self.advance(.16)
        self.assertNotIn(a, self.r.instances)

    def test_mute_targets_the_bus_of_the_chosen_variant(self):
        clip = self.bank['events']['test']['clips'][0]
        clip.pop('cue'); clip['choices'] = ['s', 'a']
        self.r.load(self.bank)
        for seed in range(20):
            a = self.r.start('test', seed=seed)
            voice = self.r.instances[a]['voices']['layer']
            if voice['cue'] == 'a':
                self.r.mute_bus(a, 'sfx')
                self.assertNotIn('layer', self.r.instances[a]['voices'])
                self.assertNotIn(voice['handle'], self.e.active)
                return
            self.r.stop(a, immediate=True)
        self.fail('test seed did not choose the sfx variant')
    def test_global_panic_prevents_restarting_on_later_tick(self):
        self.r.start('test');self.e.stop_all();self.advance(20)
        self.assertFalse(self.r.instances);self.assertFalse(self.e.active)
    def test_silence_cleans_event_instances_and_snapshots(self):
        self.r.start('test');self.r.snapshot('focus');self.e.silence(0);self.advance(1)
        self.assertFalse(self.r.instances);self.assertFalse(self.r.snapshots)
    def test_instance_limit_steals_oldest_only(self):
        a=self.r.start('test');b=self.r.start('test');c=self.r.start('test')
        self.assertNotIn(a,self.r.instances);self.assertIn(b,self.r.instances);self.assertIn(c,self.r.instances)
    def test_pause_freezes_event_timeline(self):
        a=self.r.start('test');self.e.pause_all();self.advance(10)
        self.assertEqual(self.r.instances[a]['position'],0)
        self.e.resume_all();self.advance(.25);self.assertAlmostEqual(self.r.instances[a]['position'],.25)
    def test_one_shot_does_not_loop(self):
        self.bank['events']['test']['loop']=False;self.r.load(self.bank);a=self.r.start('test');self.advance(4.2);self.advance(.4)
        self.assertNotIn(a,self.r.instances)

    def test_completed_clip_leaves_tick_loop_until_next_cycle(self):
        a = self.r.start('test')
        self.advance(1.1); self.advance(.5)
        self.assertNotIn('spot', self.r.instances[a]['remaining_clips'])
        self.advance(2.5)
        self.assertIn('spot', self.r.instances[a]['remaining_clips'])

    def test_dense_schedule_skips_future_clips_and_preserves_document_order(self):
        clips = [dict(id='late_in_time', cue='a', at=.7, duration=.6),
                 dict(id='early_in_time', cue='a', at=.5, duration=.6),
                 dict(id='dynamic', cue='a', at=1.5, duration=.6,
                      jitter=1, jitter_parameter='Tension')]
        clips.extend(dict(id='future_%d' % i, cue='a', at=3, duration=.5)
                     for i in range(20))
        self.bank['events']['test']['clips'] = clips
        self.r.load(self.bank)
        with patch.object(self.r, '_fire') as fire:
            instance = self.r.start('test', seed=5)
            ins = self.r.instances[instance]
            self.assertEqual(len(ins['waiting_clips']), 22)
            self.assertEqual(list(ins['ready_clips']), ['dynamic'])
            ins['jitter_units']['dynamic'] = -1
            self.r.parameter('Tension', 1, immediate=True)
            self.advance(.8)
            self.assertEqual([call.args[1]['id'] for call in fire.call_args_list],
                             ['late_in_time', 'early_in_time', 'dynamic'])
            self.assertEqual(len(ins['waiting_clips']), 20)
            self.assertFalse(ins['ready_clips'])
            self.advance(3.3)
            self.assertEqual(len(ins['waiting_clips']), 22)
            self.assertIn('dynamic', ins['ready_clips'])
    def test_probability_zero_logs_omission(self):
        self.bank['events']['test']['clips'][1]['probability']=0;self.r.load(self.bank)
        self.r.start('test',seed=4);self.advance(1.1)
        self.assertTrue(any(x['kind']=='omission' for x in self.e.history))
        self.assertFalse(any(x['cue']=='a' and x['kind']=='play' for x in self.e.history))
    def test_jitter_is_bounded_and_seed_reproducible(self):
        self.bank['events']['test']['clips'][1]['jitter']=.2;self.r.load(self.bank)
        a=self.r.start('test',seed=1707);at=self.r.instances[a]['schedule']['spot'];self.r.stop(a,immediate=True)
        b=self.r.start('test',seed=1707)
        self.assertEqual(at,self.r.instances[b]['schedule']['spot']);self.assertTrue(.8<=at<=1.2)
    def test_invalid_bank_is_atomic(self):
        a=self.r.start('test');old=self.r.document();bad=copy.deepcopy(self.bank);bad['events']['test']['clips'][0]['at']=100
        with self.assertRaises(CueError):self.r.load(bad)
        self.assertEqual(self.r.document(),old);self.assertIn(a,self.r.instances)
    def test_bad_automation_and_nan_rejected(self):
        for extra in ({'gain':float('nan')},{'probability':2},{'automation':{'gain':{'parameter':'Missing','points':[[0,0],[1,1]]}}}):
            bad=copy.deepcopy(self.bank);bad['events']['test']['clips'][0].update(extra)
            with self.assertRaises(CueError):validate_bank(bad,self.e.cues)
    def test_invalid_start_parameters_leave_no_instance(self):
        with self.assertRaises(CueError):self.r.start('test',parameters={'Tension':9})
        self.assertFalse(self.r.instances)
    def test_muting_instance_bus_prevents_future_retrigger(self):
        a=self.r.start('test');self.r.mute_bus(a,'sfx');self.advance(1.1)
        self.assertFalse([x for x in self.e.history if x['cue']=='a' and x['kind']=='play'])
    def test_bank_mixer_preserves_user_bus_gain(self):
        self.bank['mixer']={'bus_gains':{'foley':.3}}
        self.e.set_bus('foley',gain=.6);self.r.load(self.bank)
        self.assertAlmostEqual(self.e._bus_gain('foley'),.8*.6*.3)
        self.e.stop_all();self.assertAlmostEqual(self.e._bus_gain('foley'),.8*.6*.3)

    def test_custom_bank_without_default_events_does_not_break_scene_direction(self):
        director=PerceptionDirector(self.r)
        director.on_scene('eden')
        self.assertIsNone(director.overlay)
        self.assertGreater(self.r.targets['Tension'],.5)

    def test_shipped_bank_validates_and_contains_missing_13th_beat(self):
        root=Path(__file__).resolve().parents[1];from mia_cue.engine import normalize
        cues=json.loads((root/'game/audio/cues.json').read_text())['cues'];cues={k:normalize(k,v) for k,v in cues.items()}
        doc=json.loads((root/'game/audio/events.json').read_text());validate_bank(doc,cues)
        ticks=doc['events']['perception.omission']['clips'];self.assertEqual(len(ticks),12)
        self.assertFalse(any(c['at']==12 for c in ticks))


if __name__=='__main__':unittest.main()
