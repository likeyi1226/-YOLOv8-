from __future__ import annotations

from pathlib import Path
from typing import Any

from app.utils.annotate import annotate_frame


def analyze_video(
    pipeline: Any,
    video_path: str | Path,
    *,
    sample_every: int = 5,
    max_frames: int | None = None,
    save_video: str | Path | None = None,
    conf_ppe: float | None = None,
    conf_person: float | None = None,
    include_ppe: bool = True,
    include_person: bool = True,
    rule_engine: Any | None = None,
) -> dict:
    """对视频抽样检测，可选保存带框视频，返回逐帧检测结果、违规事件与统计。"""
    import cv2

    path = Path(video_path)
    if not path.exists():
        raise FileNotFoundError(f"视频不存在: {path}")
    sample_every = max(1, int(sample_every))
    capture = cv2.VideoCapture(str(path))
    if not capture.isOpened():
        raise ValueError(f"无法打开视频: {path}")
    fps = float(capture.get(cv2.CAP_PROP_FPS) or 0.0)
    total_frames = int(capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
    height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)

    writer = None
    annotated_path: str | None = None
    if save_video:
        out_path = Path(save_video)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_fps = max(1.0, fps / sample_every) if fps else 1.0
        writer = cv2.VideoWriter(
            str(out_path),
            cv2.VideoWriter_fourcc(*"mp4v"),
            out_fps,
            (width, height),
        )
        if not writer.isOpened():
            capture.release()
            raise RuntimeError(f"无法创建输出视频: {out_path}")
        annotated_path = str(out_path)

    frames: list[dict] = []
    events: list[dict] = []
    class_counts: dict[str, int] = {}
    processed = 0
    frame_index = 0
    try:
        while True:
            ok, frame = capture.read()
            if not ok:
                break
            if frame_index % sample_every == 0:
                result = pipeline.detect_frame(
                    frame,
                    conf_ppe=conf_ppe,
                    conf_person=conf_person,
                    include_ppe=include_ppe,
                    include_person=include_person,
                )
                frames.append(
                    {
                        "frame_index": frame_index,
                        "timestamp_sec": (
                            round(frame_index / fps, 3) if fps else None
                        ),
                        "person_count": result.person_count,
                        "ppe_count": result.ppe_count,
                        "detections": [
                            detection.model_dump(mode="json")
                            for detection in result.detections
                        ],
                    }
                )
                processed += 1
                if rule_engine is not None:
                    timestamp = round(frame_index / fps, 3) if fps else None
                    for event in rule_engine.process_frame(
                        result, frame_index=frame_index, timestamp=timestamp
                    ):
                        events.append(event.model_dump(mode="json"))
                for detection in result.detections:
                    key = f"{detection.model}:{detection.class_name}"
                    class_counts[key] = class_counts.get(key, 0) + 1
                if writer is not None:
                    writer.write(annotate_frame(frame, result.detections))
                if max_frames is not None and processed >= max_frames:
                    break
            frame_index += 1
    finally:
        capture.release()
        if writer is not None:
            writer.release()

    return {
        "video": str(path),
        "fps": fps,
        "frame_count": total_frames,
        "width": width,
        "height": height,
        "sample_every": sample_every,
        "processed_frames": processed,
        "class_counts": class_counts,
        "annotated_video": annotated_path,
        "event_count": len(events),
        "events": events,
        "frames": frames,
    }
