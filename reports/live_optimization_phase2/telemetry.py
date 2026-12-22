"""Offline telemetry adapter for replay only. Append scalar samples to disk, never to live history."""
import csv,json,threading,time,os
from pathlib import Path
from collections import Counter
import psutil, torch
from src.api.runtime_diagnostics import RuntimeDiagnostics
from src.inference.inspection_runtime import PREVIEWS

class Monitor(RuntimeDiagnostics):
    def __init__(self, folder):
        super().__init__(sample_limit=600)
        self.path = folder
        self.t0=time.monotonic()
        self.lock=threading.Lock()
        self.raw=(folder/'stage.csv').open('x',newline='',buffering=1024*256)
        self.writer=csv.writer(self.raw)
        self.writer.writerow(['elapsed','stage','ms','parents','overlap','quality_pending'])
        self.density=(0,False,False)
        self.age=0.
        self.trace=(folder/'trace.jsonl').open('x',buffering=1024*256)
        self.source=(-1,-1)
        self.last_frame=(0,0)
        self.raw_counter=Counter()

    def record_latency(self,name,seconds):
        super().record_latency(name,seconds)
        if seconds is not None and seconds>=0:
            if name=='capture_to_publish': self.age=seconds*1000
            with self.lock:
                self.writer.writerow([round(time.monotonic()-self.t0,4),name,round(seconds*1000,5),*self.density])

    def record_call(self,name,**kwargs):
        super().record_call(name,**kwargs)
        self.raw_counter[name]+=1

    def install(self,app,source):
        s=app.service
        offer=s._latest_frames.offer
        take=s._latest_frames.take
        # Frame number is tied to the actual image object at acquisition.
        sources={}
        def put(frame,**kwargs):
            sources[id(frame)]=(source.loop,source.frame_number)
            if len(sources)>100: sources.pop(next(iter(sources)))
            return offer(frame,**kwargs)
        def receive(**kw):
            packet=take(**kw)
            if packet is not None:
                self.source=sources.get(id(packet.frame),(-1,-1))
            return packet
        s._latest_frames.offer=put
        s._latest_frames.take=receive
        original=app.live_audit.emit
        def audit(session,kind,**fields):
            if kind=='frame':
                self.last_frame=self.source
                fields['loop'],fields['position']=self.last_frame
                fields['overlap']=any(v.get("overlapping") for v in s._frame_damage_flags.values())
                fields['pending']=s._pending_quality is not None
                fields['attempts']=[d.track_id for d in s._pending_quality[0].selected] if fields["pending"] and s._pending_quality[0].index==fields["frame_id"] else []
                self.density=(len(fields['detections']),fields['overlap'],fields['pending'])
            if kind in {'frame','quality_result','quality_error','camera_interruption','camera_recovered','processing_failure'}:
                with self.lock:
                    self.trace.write(json.dumps(dict(kind=kind,t=round(time.monotonic()-self.t0,5),**fields),default=str,separators=(',',':'))+'\n')
            return original(session,kind,**fields)
        app.live_audit.emit=audit
        self.sample_file=(self.path/'memory.csv').open('x',newline='')
        self.samples=csv.writer(self.sample_file)
        self.samples.writerow('seconds rss_mib private_mib system_used_mib system_percent gpu_allocated_mib gpu_reserved_mib gpu_peak_mib active_ids grades overlays events locked archive queue pending persist_pending audit_pending threads preview published quality source latest_age_ms previews preview_bytes trails retired_ack_waiting engine_tracks feature_windows'.split())
        self.proc=psutil.Process()

    def sample(self,app,sec):
        s=app.service
        m=self.proc.memory_info()
        v=psutil.virtual_memory()
        def mib(b):return round(b/2**20,2)
        t=s.state.tracking
        self.samples.writerow([round(sec,2),mib(m.rss),mib(m.private),mib(v.used),v.percent,
               mib(torch.cuda.memory_allocated()),mib(torch.cuda.memory_reserved()),mib(torch.cuda.max_memory_allocated()),
               len(t._tracks),len(s._track_grades),len(s._latest_part_overlays),len(t._events_by_track),
               len(t._locked_grades),len(t._archive),s._latest_frames.snapshot()['depth'],int(s._pending_quality is not None),
               app._event_persistence_snapshot()['pending'],app.live_audit.queue.qsize(),threading.active_count(),
               self.raw_counter['raw_preview_received'],self.raw_counter['processed_frame'],self.raw_counter['model2'],
               s._latest_frames.snapshot()['captured_frames'],round(self.age,2),len(PREVIEWS.items),PREVIEWS.bytes,len(s._trails),
               len(t._saved_retired),len(app.quality_model._grading_engine._tracks),len(app.quality_model._feature_windows)])
        self.sample_file.flush()
        with self.lock:
            self.trace.flush()
            self.raw.flush()
    def close(self):
        self.trace.close()
        self.raw.close()
        self.sample_file.close()

