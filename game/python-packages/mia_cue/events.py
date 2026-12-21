"""Event bank, parameter automation, mix snapshots and perceptual direction.

Audio is delegated to CueEngine. Scheduling here uses its monotonic 20 Hz clock;
this is intentionally distinct from the Web Audio editor's sample clock.
"""
import collections
import copy
import math
import random
from bisect import bisect_left
from operator import itemgetter
from .engine import CueError, number, BUS_LAYOUT

LINEAR_CURVE_LIMIT = 16
INDEXED_CLIP_LIMIT = 16
LOWPASS_BYPASS_HZ = 19500.0
LOWPASS_MIN_CHANGE_HZ = 35.0
_CURVE_X = itemgetter(0)


def cutoff_update_needed(previous, target, relative_threshold=0.0):
    """Keep the applied cutoff within the deadband; always handle bypass changes."""
    if previous >= LOWPASS_BYPASS_HZ:
        return target < LOWPASS_BYPASS_HZ
    if target >= LOWPASS_BYPASS_HZ:
        return True
    return abs(target - previous) > max(LOWPASS_MIN_CHANGE_HZ,
                                      previous * relative_threshold)


def curve(points, x):
    if x <= points[0][0]: return points[0][1]
    if len(points) > LINEAR_CURVE_LIMIT:
        # CPython's native bisect is faster than scanning longer curves.
        index = bisect_left(points, x, key=_CURVE_X)
        if index == len(points):return points[-1][1]
        a, b = points[index-1], points[index]
    else:
        iterator = iter(points)
        a = next(iterator)
        for b in iterator:
            if x <= b[0]:break
            a = b
        else:return points[-1][1]
    t = (x-a[0])/(b[0]-a[0])
    return a[1]+(b[1]-a[1])*t


def validate_bank(doc, cues):
    if not isinstance(doc, dict) or doc.get('schema') != 1 or doc.get('kind') != 'mia_event_bank':
        raise CueError('schema=1, kind=mia_event_bank가 필요합니다.')
    d=copy.deepcopy(doc)
    parameters=d.setdefault('parameters', {})
    if not isinstance(parameters,dict):raise CueError('parameters는 객체입니다.')
    for name,p in parameters.items():
        lo=number(p.get('min',0),name,-100000,100000)
        hi=number(p.get('max',1),name,lo,100000)
        if hi==lo:raise CueError('매개변수 범위가 0입니다.')
        if 'min' in p:p['min'] = lo
        if 'max' in p:p['max'] = hi
        if 'default' in p:p['default'] = number(p['default'],name,lo,hi)
        if 'smooth' in p:p['smooth'] = number(p['smooth'],'smooth',0,20)
        if p.get('scope','global') not in ('global','local'):raise CueError('scope는 global/local입니다.')
    events=d.setdefault('events',{})
    if not isinstance(events,dict):raise CueError('events는 객체입니다.')
    for name,e in events.items():
        duration=number(e.get('duration',24),'duration',.05,600)
        e['duration']=duration
        if 'release' in e:e['release'] = number(e['release'],'release',0,20)
        n=number(e.get('max_instances',1),'max_instances',1,32)
        if int(n)!=n:raise CueError('max_instances는 정수입니다.')
        if 'max_instances' in e:e['max_instances'] = int(n)
        clips=e.setdefault('clips',[])
        if not isinstance(clips,list) or len(clips)>512:raise CueError('이벤트 클립은 최대 512개입니다.')
        ids=set()
        for i,c in enumerate(clips):
            cid=c.get('id','clip_%d'%i)
            if cid in ids:raise CueError('중복 클립 ID: '+cid)
            ids.add(cid);c['id']=cid
            start=number(c.get('at',0),'at',0,duration)
            length=number(c.get('duration',1),'clip duration',.02,duration)
            if start+length>duration+.0001:raise CueError('클립이 이벤트 끝을 넘습니다.')
            c['at']=start;c['duration']=length
            choices=c.get('choices',[]) or ([c['cue']] if 'cue' in c else [])
            if not isinstance(choices,list) or not choices or any(k not in cues for k in choices):raise CueError('클립의 CUE를 확인하세요.')
            if c.get('bus',cues[choices[0]]['bus']) not in BUS_LAYOUT:raise CueError('알 수 없는 버스')
            for key,lo,hi in [('gain',0,1),('pan',-1,1),('probability',0,1),('jitter',0,2),('source_start',0,600),('attack',0,20),('release',0,20)]:
                if key in c:c[key] = number(c[key],key,lo,hi)
            for property,a in c.get('automation',{}).items():
                if property not in ('gain','pan','cutoff','distance'):raise CueError('알 수 없는 자동화: '+property)
                param=a.get('parameter')
                if param not in parameters:raise CueError('자동화 매개변수가 없습니다.')
                points=a.get('points',[])
                if not isinstance(points,list) or len(points)<2:raise CueError('자동화 점이 두 개 이상 필요합니다.')
                previous=None
                for pair in points:
                    if not isinstance(pair,list) or len(pair)!=2:raise CueError('자동화 점은 [x,y]입니다.')
                    x=number(pair[0],'curve x',parameters[param].get('min',0),parameters[param].get('max',1))
                    limits={'gain':(0,1),'pan':(-1,1),'cutoff':(80,20000),'distance':(0,100)}[property]
                    pair[0], pair[1] = x, number(pair[1],'curve y',*limits)
                    if previous is not None and x<=previous:raise CueError('자동화 x는 증가해야 합니다.')
                    previous=x
            if c.get('jitter_parameter') and c['jitter_parameter'] not in parameters:raise CueError('시각 변형 매개변수가 없습니다.')
            condition=c.get('condition')
            if condition:
                if condition.get('parameter') not in parameters:raise CueError('조건 매개변수가 없습니다.')
                lo = number(condition.get('min',-100000),'condition min',-100000,100000)
                if 'min' in condition:condition['min'] = lo
                if 'max' in condition:condition['max'] = number(condition['max'],'condition max',lo,100000)
    bus_gains = d.get('mixer',{}).get('bus_gains',{})
    for bus,gain in bus_gains.items():
        if bus not in BUS_LAYOUT:raise CueError('이벤트 믹서 버스가 없습니다.')
        bus_gains[bus] = number(gain,'event bus gain',0,1)
    snapshots=d.setdefault('snapshots',{})
    for name,s in snapshots.items():
        if 'attack' in s:s['attack'] = number(s['attack'],'snapshot attack',0,20)
        if 'release' in s:s['release'] = number(s['release'],'snapshot release',0,20)
        for bus,gain in s.get('buses',{}).items():
            if bus not in BUS_LAYOUT:raise CueError('스냅샷 버스가 없습니다.')
            s['buses'][bus] = number(gain,'snapshot gain',0,1)
    for e in events.values():
        if any(s not in snapshots for s in e.get('snapshots',[])):raise CueError('스냅샷이 없습니다.')
    return d


class EventRack:
    def __init__(self, engine, rng=None):
        self.engine=engine;self.rng=rng or random.Random()
        self.bank={'schema':1,'kind':'mia_event_bank','parameters':{},'events':{},'snapshots':{}}
        self.parameters={};self.targets={};self.instances={};self.snapshots={}
        self._compile_native_controls = None
        self._native_point_budget = 0
        self._snapshot_mix_pending = False
        self._snapshot_dirty = False
        self.cutoff_relative_threshold = 0.0
        self.serial=0;self.last_time=engine.now();self.profile=collections.deque(maxlen=1200)  # 최근 1200칸만(목록 복사 없이)
        self.global_budget=24
        engine.callbacks['stop_all'].append(self.panic)
        engine.callbacks['silence'].append(self.panic)

    def load(self, doc):
        fresh=validate_bank(doc,self.engine.cues)
        native_compile = None
        native_budget = 0
        try:
            from .native_controls import compile_controls, prepare_library, MAX_NATIVE_POINTS_PER_INSTANCE
        except ImportError:
            pass  # ctypes may not be present on every Ren'Py platform.
        else:
            if prepare_library(fresh['events']):
                native_compile = compile_controls
                native_budget = MAX_NATIVE_POINTS_PER_INSTANCE
        self.panic();self.bank=fresh
        self._compile_native_controls = native_compile
        self._native_point_budget = native_budget
        self.parameters={k:v.get('default',v.get('min',0)) for k,v in fresh['parameters'].items() if v.get('scope','global')=='global'}
        self.targets=dict(self.parameters);self.last_time=self.engine.now()
        self.engine.bus_mods['event_bank_mixer']=dict(fresh.get('mixer',{}).get('bus_gains',{}))
        self.engine._mix(0)
        return len(fresh['events'])

    def document(self):return copy.deepcopy(self.bank)

    def parameter(self,name,value,instance=None,immediate=False):
        spec=self.bank['parameters'].get(name)
        if spec is None:raise CueError('없는 매개변수: '+name)
        value=number(value,name,spec.get('min',0),spec.get('max',1))
        if spec.get('scope','global')=='global':
            self.targets[name]=value
            if immediate:self.parameters[name]=value
        else:
            if instance not in self.instances:raise CueError('로컬 매개변수에는 실행 인스턴스가 필요합니다.')
            ins=self.instances[instance];ins['targets'][name]=value
            if immediate:ins['local'][name]=value
        return value

    def _value(self, ins, name):
        return ins['local'].get(name,self.parameters.get(name,self.bank['parameters'][name].get('default',0)))

    def start(self,name,parameters=None,seed=None):
        if name not in self.bank['events']:raise CueError('없는 이벤트: '+name)
        for p,v in (parameters or {}).items():
            if p not in self.bank['parameters']:raise CueError('없는 매개변수: '+p)
            spec=self.bank['parameters'][p];number(v,p,spec.get('min',0),spec.get('max',1))
        e=copy.deepcopy(self.bank['events'][name]);same=[i for i in self.instances.values() if i['name']==name and i['state']=='playing']
        if len(same)>=e.get('max_instances',1):
            self.stop(min(same,key=lambda i:i['started'])['id'],immediate=True)
        if len(self.instances)>=32:raise CueError('이벤트 인스턴스 예산 32개를 넘었습니다.')
        self.serial+=1;key=self.serial
        local={k:p.get('default',p.get('min',0)) for k,p in self.bank['parameters'].items() if p.get('scope','global')=='local'}
        ins=dict(id=key,name=name,definition=e,started=self.engine.now(),cycle=0,position=0.,state='playing',local=local,targets=dict(local),voices={},fired=set(),last_choices={},rng=random.Random(seed if seed is not None else self.rng.randrange(2**31)),muted_buses=set())
        ins['native_controls'] = {}
        if self._compile_native_controls is not None:
            point_budget = self._native_point_budget
            for clip in e['clips']:
                compiled = self._compile_native_controls(clip, point_budget)
                if compiled is not None:
                    ins['native_controls'][clip['id']] = compiled
                    point_budget -= compiled.point_count
        self.instances[key]=ins;self._cycle_schedule(ins)
        for k,v in (parameters or {}).items():self.parameter(k,v,instance=key,immediate=True)
        for snap in e.get('snapshots',[]):self.snapshot(snap,1,owner=key)
        self.engine.log('event','start '+name,handle=key)
        self.tick();return key

    def _cycle_schedule(self,ins):
        rng=ins['rng'];ins['schedule']={};ins['jitter_units']={}
        ins['remaining_clips']={}
        indexed = len(ins['definition']['clips']) > INDEXED_CLIP_LIMIT
        ins['waiting_clips'] = []
        ins['ready_clips'] = {} if indexed else None
        for order, c in enumerate(ins['definition']['clips']):
            ins['remaining_clips'][c['id']] = c
            unit=rng.uniform(-1,1);ins['jitter_units'][c['id']]=unit
            factor=self._value(ins,c['jitter_parameter']) if c.get('jitter_parameter') else 1
            at=c.get('at',0)+unit*c.get('jitter',0)*factor
            at = max(0,min(ins['definition']['duration']-c['duration'],at))
            ins['schedule'][c['id']] = at
            if not indexed:
                continue
            if c.get('jitter_parameter'):
                ins['ready_clips'][c['id']] = order
            else:
                ins['waiting_clips'].append((at, order, c['id']))
        # Static start times are ordered once per cycle. Pop due clips from the
        # end, leaving future clips out of the periodic automation loop.
        ins['waiting_clips'].sort(reverse=True)

    def snapshot(self,name,weight=1,owner='manual'):
        if name not in self.bank['snapshots']:raise CueError('없는 스냅샷')
        weight=number(weight,'weight',0,1)
        s = self.snapshots.get(name)
        if s is None:
            s = dict(value=0., owners={})
            self.snapshots[name] = s
            self._snapshot_dirty = True
        if s['owners'].get(owner, 0) != weight:
            self._snapshot_dirty = True
        if weight:s['owners'][owner]=weight
        else:s['owners'].pop(owner,None)

    def _mix_snapshots(self,dt):
        if not self._snapshot_dirty and not self._snapshot_mix_pending:
            return
        previous = self.engine.bus_mods.get('event_snapshots')
        self._snapshot_dirty = False
        values={b:1. for b in BUS_LAYOUT}
        for name,state in list(self.snapshots.items()):
            definition=self.bank['snapshots'][name];target=max(state['owners'].values(),default=0)
            duration=definition.get('attack',.2) if target>state['value'] else definition.get('release',.5)
            delta=dt/duration if duration else 1
            state['value']+=max(-delta,min(delta,target-state['value']))
            if not state['owners'] and state['value']<=.00001:
                del self.snapshots[name]
                continue
            if state['value'] != target:
                self._snapshot_dirty = True
            for bus,gain in definition.get('buses',{}).items():values[bus]*=1+(gain-1)*state['value']
        if not self.snapshots:
            self.engine.bus_mods.pop('event_snapshots', None)
        else:
            self.engine.bus_mods['event_snapshots']=values
        if values != previous or self._snapshot_mix_pending:
            old_values = previous or {}
            changed = {bus for bus, gain in values.items()
                       if self._snapshot_mix_pending or gain != old_values.get(bus, 1.)}
            if changed:
                # A partial backend failure leaves the flag set for the next tick.
                self._snapshot_mix_pending = True
                self.engine._mix(.05, buses=changed)
                self._snapshot_mix_pending = False

    def stop(self,target=None,immediate=False,release=None):
        now=self.engine.now()
        for key,ins in list(self.instances.items()):
            if target is not None and target not in (key,ins['name']):continue
            duration=0 if immediate else (ins['definition'].get('release',.4) if release is None else number(release,'release',0,20))
            if ins['state']=='releasing':
                if duration:continue
                for handle in ins['released_handles']:
                    self.engine.stop(handle,fadeout=0)
                del self.instances[key]
                continue
            ins['released_handles']=[voice['handle'] for voice in ins['voices'].values()]
            for voice in ins['voices'].values():self.engine.stop(voice['handle'],fadeout=duration)
            ins['voices'].clear();ins['state']='releasing';ins['until']=now+duration
            for s in self.snapshots.values():
                if key in s['owners']:
                    del s['owners'][key]
                    self._snapshot_dirty = True
            if not duration:del self.instances[key]
            self.engine.log('event','stop '+ins['name'],handle=key)

    def panic(self):
        self.stop(immediate=True);self.snapshots.clear()
        self._snapshot_dirty = False
        if self.engine.bus_mods.pop('event_snapshots',None) is not None or self._snapshot_mix_pending:
            self._snapshot_mix_pending = True
            self.engine._mix(.05)
            self._snapshot_mix_pending = False

    def mute_bus(self,instance,bus):
        if instance not in self.instances:return
        ins=self.instances[instance];ins['muted_buses'].add(bus)
        for clip_id, voice in list(ins['voices'].items()):
            if voice['bus']==bus:
                self.engine.stop(voice['handle'],fadeout=.2)
                del ins['voices'][clip_id]

    def _controls(self, ins, c, age):
        compiled = ins.get('native_controls')
        if compiled:
            native = compiled.get(c['id'])
            if native is not None:
                for i, name in enumerate(native.parameters):
                    native.values[i] = self._value(ins, name)
                return native.evaluate(age)
        gain=c.get('gain',.5);pan=c.get('pan',0);cutoff=20000.;distance=0.
        for prop,a in c.get('automation',{}).items():
            value=curve(a['points'],self._value(ins,a['parameter']))
            if prop=='gain':gain*=value
            elif prop=='pan':pan=value
            elif prop=='cutoff':cutoff=value
            else:distance=value
        attack=c.get('attack',.03);release=c.get('release',.15)
        if attack:gain*=min(1,max(0,age/attack))
        if release:gain*=min(1,max(0,(c['duration']-age)/release))
        gain/=1+.22*distance
        return max(0,min(1,gain)),pan,max(80,min(20000,cutoff))

    def _fire(self,ins,c,age):
        choices=c.get('choices') or [c['cue']]
        choices=[k for k in choices if k!=ins['last_choices'].get(c['id'])] or choices
        cid=ins['rng'].choice(choices);ins['last_choices'][c['id']]=cid
        bus=c.get('bus',self.engine.cues[cid]['bus'])
        if bus in ins['muted_buses']:return
        condition=c.get('condition')
        if condition:
            x=self._value(ins,condition['parameter'])
            if not condition.get('min',-100000)<=x<=condition.get('max',100000):return
        if ins['rng'].random()>=c.get('probability',1):
            self.engine.log('omission',ins['name']+' / '+c['id']);return
        count=sum(len(i['voices']) for i in self.instances.values())
        if count>=self.global_budget:
            self.engine.log('budget','event voice rejected',cid);return
        attack=c.get('attack',.03)
        gain,pan,cutoff=self._controls(ins,c,max(age,attack) if attack<=.075 else age)
        # Envelope starts at a small gain; the next tick follows the curve.
        h=self.engine.play(cid,bus=bus,gain=gain,pan=pan,loop=c.get('loop',False),fadein=attack if attack<=.075 else 0,fadeout=0,start=self.engine.cues[cid]['start']+c.get('source_start',0),sync=True)
        if h is not None:
            ins['voices'][c['id']]=dict(handle=h,cue=cid,bus=bus,last=(gain,pan,cutoff))
            if cutoff < LOWPASS_BYPASS_HZ:self.engine.set_lowpass(h,cutoff)

    def tick(self):
        now=self.engine.now();dt=max(0,min(1,now-self.last_time));self.last_time=now
        if self.engine.transport_pause_at is not None:return
        for name,target in self.targets.items():
            if self.parameters[name] == target:continue
            tau=self.bank['parameters'][name].get('smooth',.2)
            alpha=1 if not tau else 1-math.exp(-dt/tau)
            self.parameters[name]+=(target-self.parameters[name])*alpha
        for key,ins in list(self.instances.items()):
            if ins['state']=='releasing':
                if now>=ins['until']:del self.instances[key]
                continue
            for name,target in ins['targets'].items():
                if ins['local'][name] == target:continue
                tau=self.bank['parameters'][name].get('smooth',.2);alpha=1 if not tau else 1-math.exp(-dt/tau)
                ins['local'][name]+=(target-ins['local'][name])*alpha
            e=ins['definition'];elapsed=now-ins['started'];duration=e['duration']
            cycle=int(elapsed/duration)
            if cycle and not e.get('loop',False):self.stop(key);continue
            if cycle!=ins['cycle']:
                for v in ins['voices'].values():self.engine.stop(v['handle'],fadeout=.04)
                ins['voices'].clear();ins['fired'].clear();ins['cycle']=cycle;self._cycle_schedule(ins)
            pos=elapsed%duration;ins['position']=pos
            if 'Timeline' in ins['local']:ins['local']['Timeline']=pos
            # Up to 512 clips per instance; completed clips leave the tick loop
            # until a new cycle is scheduled.
            remaining = ins['remaining_clips']
            fired, voices, schedule = ins['fired'], ins['voices'], ins['schedule']
            waiting, ready = ins['waiting_clips'], ins['ready_clips']
            if ready is None:
                candidates = list(remaining.items())
            else:
                if waiting and waiting[-1][0] <= pos:
                    while waiting and waiting[-1][0] <= pos:
                        _, order, clip_id = waiting.pop()
                        ready[clip_id] = order
                    # Preserve document order when several clips share a tick.
                    ready = dict(sorted(ready.items(), key=itemgetter(1)))
                    ins['ready_clips'] = ready
                candidates = [(clip_id, remaining[clip_id]) for clip_id in ready]
            for clip_id, c in candidates:
                at=schedule[clip_id]
                if c.get('jitter_parameter') and clip_id not in fired:
                    at=max(0,min(duration-c['duration'],c['at']+ins['jitter_units'][clip_id]*c.get('jitter',0)*self._value(ins,c['jitter_parameter'])))
                    schedule[clip_id]=at
                age=pos-at
                if clip_id not in fired and age>=0:
                    fired.add(clip_id)
                    if age<c['duration']:self._fire(ins,c,age)
                    if clip_id not in voices:
                        del remaining[clip_id]
                        if ready is not None:del ready[clip_id]
                    continue
                voice=voices.get(clip_id)
                if voice:
                    h=voice['handle']
                    if age>=c['duration'] or h not in self.engine.active:
                        self.engine.stop(h,fadeout=.02)
                        del voices[clip_id]
                        del remaining[clip_id]
                        if ready is not None:del ready[clip_id]
                        continue
                    gain,pan,cutoff=self._controls(ins,c,age);old=voice['last']
                    if abs(gain-old[0])>.001:self.engine.set_gain(h,gain,seconds=.045)
                    else:gain=old[0]
                    if abs(pan-old[1])>.002:self.engine.set_pan(h,pan,seconds=.045)
                    else:pan=old[1]
                    if cutoff != old[2] and cutoff_update_needed(old[2], cutoff, self.cutoff_relative_threshold):
                        self.engine.set_lowpass(h,cutoff)
                    else:cutoff=old[2]
                    voice['last']=(gain,pan,cutoff)
                elif clip_id in fired:
                    del remaining[clip_id]
                    if ready is not None:del ready[clip_id]
        self._mix_snapshots(dt)
        self.profile.append(dict(time=now,instances=len(self.instances),voices=sum(len(i['voices']) for i in self.instances.values())))

    def status(self):
        return [dict(id=i['id'],event=i['name'],state=i['state'],position=round(i.get('position',0),2),voices=len(i['voices'])) for i in self.instances.values()]


class PerceptionDirector:
    """Authored dramatic states. No listener sensing or emotion classification."""
    STATES={
        'calm':dict(Tension=.05,Distance=18,Occlusion=.05,Uncertainty=.0,Memory=.0),
        'doubt':dict(Tension=.32,Distance=12,Occlusion=.55,Uncertainty=.45,Memory=.2),
        'approach':dict(Tension=.72,Distance=4,Occlusion=.25,Uncertainty=.7,Memory=.45),
        'suspended':dict(Tension=.90,Distance=1.5,Occlusion=.8,Uncertainty=.9,Memory=.7),
        'release':dict(Tension=.10,Distance=20,Occlusion=.05,Uncertainty=0,Memory=0),
    }
    def __init__(self,rack):
        self.rack=rack;self.engine=rack.engine;self.state_name='calm';self.overlay=None
        self.engine.callbacks['scene'].append(self.on_scene)
        self.engine.callbacks['tension'].append(lambda value:self.rack.parameter('Tension',value) if 'Tension' in self.rack.bank['parameters'] else None)

    def state(self,name):
        if name not in self.STATES:raise CueError('없는 심리 연출 상태')
        self.state_name=name
        self.engine.tension=self.STATES[name]['Tension']
        for p,v in self.STATES[name].items():
            if p in self.rack.bank['parameters']:self.rack.parameter(p,v)
        if 'suspended' in self.rack.bank['snapshots']:self.rack.snapshot('suspended',1 if name=='suspended' else 0)
        return name

    def on_scene(self,name):
        if self.overlay:self.rack.stop(self.overlay,release=.7)
        self.overlay=None
        if name=='corridor':
            self.state('doubt')
            event=next((e for e in ('perception.encounter','perception.approach') if e in self.rack.bank['events']),None)
            self.overlay=self.rack.start(event) if event else None
        elif name=='eden':
            self.state('approach');self.overlay=self.rack.start('perception.pressure') if 'perception.pressure' in self.rack.bank['events'] else None
        elif name=='tail':
            self.state('suspended');self.overlay=self.rack.start('perception.pressure') if 'perception.pressure' in self.rack.bank['events'] else None
        else:
            self.state('calm')
        self.engine.log('direction',name+' / '+self.state_name)
