"""Wall-clock and queue measurements for prerecorded playback."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread
from time import monotonic
import json

import cv2
import numpy as np
import torch

from src.api.camera import CameraInspectionService
from src.api.domain import InspectionState, TrackingConfig
from src.api.runtime_diagnostics import LatestFrameQueue
from src.inference.candidate_verification import CandidateVerificationConfig
from src.inference.yolo_fish_detector import YoloFishDetector, resolve_yolo_fish_detector_model_path
from src.inference.yolo_quality_model import YoloQualityModel, resolve_yolo_quality_model_path


def memory_snapshot(device):
    result = {}
    try:
        import psutil
        memory = psutil.Process().memory_info()
        result['process_rss_mib'] = round(memory.rss/2**20, 2)
        if hasattr(memory, 'peak_wset'):
            result['process_peak_working_set_mib'] = round(memory.peak_wset/2**20, 2)
    except ImportError:
        pass
    if str(device).startswith('cuda'):
        props = torch.cuda.get_device_properties(device)
        result.update(gpu=props.name, gpu_capacity_mib=round(props.total_memory/2**20, 2),
                      torch_peak_allocated_mib=round(torch.cuda.max_memory_allocated(device)/2**20, 2),
                      torch_peak_reserved_mib=round(torch.cuda.max_memory_reserved(device)/2**20, 2))
    return result


def generate_motion_workload(archive, output, frame_count, fps):
    from src.evaluation.replay_supporting_features import read_archive

    source, _, _ = read_archive(archive)
    height, width = source.shape[:2]
    scale = min(960/width, 720/height)
    size = (2*round(width*scale/2), 2*round(height*scale/2))
    pixels = cv2.resize(source, size, interpolation=cv2.INTER_AREA)
    writer = cv2.VideoWriter(str(output), cv2.VideoWriter_fourcc(*'mp4v'), fps, size)
    if not writer.isOpened():
        raise RuntimeError('Synthetic playback video could not be encoded.')
    try:
        for index in range(frame_count):
            phase = index/max(1, frame_count-1)
            affine = np.array([[1., 0., (phase-.5)*size[0]*.08], [0., 1., 0.]], np.float32)
            writer.write(cv2.warpAffine(pixels, affine, size, borderMode=cv2.BORDER_REPLICATE))
    finally:
        writer.release()


def playback(video, service, *, start, samples, playback_fps):
    queue = LatestFrameQueue()
    finished, stop = Event(), Event()
    clip_properties = {}
    read_times, errors = [], []
    wall_started = monotonic()

    def acquisition():
        capture = cv2.VideoCapture(str(video))
        try:
            if not capture.isOpened():
                raise ValueError(f'Could not open {video}')
            clip_properties.update(source_fps=capture.get(cv2.CAP_PROP_FPS),
                resolution=[int(capture.get(cv2.CAP_PROP_FRAME_WIDTH)), int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))])
            capture.set(cv2.CAP_PROP_POS_FRAMES, start)
            deadline = monotonic()
            for _ in range(samples):
                if stop.wait(max(0., deadline-monotonic())):
                    break
                decode = monotonic()
                ok, frame = capture.read()
                read_times.append((monotonic()-decode)*1000)
                if not ok:
                    break
                queue.offer(frame, captured_at=monotonic())
                deadline += 1./playback_fps
        except (ValueError, cv2.error) as exc:
            errors.append(str(exc))
        finally:
            capture.release()
            finished.set()

    processor_ms, capture_to_jpeg_ms, encode_ms, wait_ms = [], [], [], []
    thread = Thread(target=acquisition, name='diagnostic-video-playback', daemon=True)
    thread.start()
    try:
        while not finished.is_set() or queue.snapshot()['depth']:
            packet = queue.take(timeout=.05)
            if packet is None:
                continue
            started = monotonic()
            frame = service.process_frame(packet.frame, cv2, captured_at=packet.captured_at)
            rendered = monotonic()
            ok, _ = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 82])
            encoded = monotonic()
            if not ok:
                raise ValueError('Replay JPEG encoding failed.')
            processor_ms.append((rendered-started)*1000)
            wait_ms.append((started-packet.captured_at)*1000)
            encode_ms.append((encoded-rendered)*1000)
            capture_to_jpeg_ms.append((encoded-packet.captured_at)*1000)
    finally:
        stop.set()
        thread.join()
    if errors or not processor_ms:
        raise RuntimeError(f"Playback produced no usable run: {errors}")
    seconds = monotonic()-wall_started
    diagnostics = service.runtime_diagnostics()
    counts = queue.snapshot()

    def stats(values):
        return {'p50': round(float(np.median(values)), 3), 'p95': round(float(np.quantile(values, .95)), 3)}

    return {**clip_properties, **counts, 'configured_playback_fps': playback_fps,
            'wall_seconds': seconds, 'published_fps': len(processor_ms)/seconds,
            'drop_fraction': counts['dropped_frames']/counts['captured_frames'],
            'decode_ms': stats(read_times), 'processing_ms': stats(processor_ms), 'jpeg_ms': stats(encode_ms),
            'queue_wait_ms': stats(wait_ms), 'capture_to_jpeg_ms': stats(capture_to_jpeg_ms),
            'model_calls': diagnostics['performance']['counters'], 'sam_schedule': diagnostics['sam_schedule'],
            'confirmed_counts': service.state.tracking.counters(),
            'grade_counts': service.state.tracking.quality_counters()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('video', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--device', default='auto')
    parser.add_argument('--start', type=int, default=120)
    parser.add_argument('--frames', type=int, default=90)
    parser.add_argument('--fps', type=float, default=30.)
    parser.add_argument('--source-kind', choices=('annotated', 'synthetic_motion', 'original'), default='annotated')
    args = parser.parse_args()
    if args.frames < 1 or args.fps <= 0 or args.start < 0:
        parser.error('Provide positive frames and FPS, and a nonnegative start.')
    project = Path(__file__).resolve().parents[2]
    cv2.setNumThreads(1)
    torch.set_num_threads(1)
    conveyor = TrackingConfig()
    model1 = YoloFishDetector(resolve_yolo_fish_detector_model_path(project), device=args.device, image_size=768,
        conveyor=conveyor, candidate_config=CandidateVerificationConfig(reject_confidence=0., reject_observations=1))
    model2 = YoloQualityModel(resolve_yolo_quality_model_path(project), device=args.device, image_size=768,
                             quality_inference_mode='full_frame')
    if not model1.load() or not model2.load():
        raise RuntimeError(model1.error or model2.error)
    report = {'source': args.video.name if args.source_kind == 'synthetic_motion' else args.video.parent.name+'/'+args.video.name,
              'start_frame': args.start, 'source_kind': args.source_kind,
              'source_scope': 'Performance-only replay with a one-frame queue.',
              'exclusions': 'No physical camera, unannotated specimens, network, browser, SQLite writes or expert crossing times.',
              'profiles': {}}
    with TemporaryDirectory() as tmp:
        video = args.video
        if args.source_kind == 'synthetic_motion' and video.suffix.casefold() == '.zip':
            video = Path(tmp)/'source_motion.mp4'
            generate_motion_workload(args.video, video, args.start+args.frames, args.fps)
        for profile in ('realtime', 'research'):
            model1.reset_tracker()
            model2.reset_tracks()
            # Warm the same detector and segmenter with a decoded frame. The
            # measured queue window starts only after this setup.
            capture = cv2.VideoCapture(str(video))
            capture.set(cv2.CAP_PROP_POS_FRAMES, args.start)
            ok, frame = capture.read()
            if ok:
                model1.detect(frame)
                model2._infer_parts(frame)
            capture.release()
            if model2.compute.device.startswith('cuda'):
                torch.cuda.reset_peak_memory_stats(model2.compute.device)
            service = CameraInspectionService(InspectionState(conveyor), model1, quality_model=model2,
                quality_inference_mode='full_frame', camera_profile_path=Path(tmp)/'camera.yaml',
                segmentation_backend='mobilesam_experimental', performance_profile=profile)
            metrics = playback(video, service, start=args.start, samples=args.frames, playback_fps=args.fps)
            report['profiles'][profile] = {**metrics, 'memory': memory_snapshot(model2.compute.device)}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
