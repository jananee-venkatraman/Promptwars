from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np

from ..config import settings

logger = logging.getLogger(__name__)

try:
    from ultralytics import YOLO

    ULTRALYTICS_AVAILABLE = True
except Exception:
    YOLO = None  # type: ignore
    ULTRALYTICS_AVAILABLE = False

# COCO class IDs relevant to disaster assessment (person, bicycle, car, motorcycle, bus, train, truck, boat)
RELEVANT_CLASSES = {
    0: "person",
    1: "bicycle",
    2: "car",
    3: "motorcycle",
    5: "bus",
    6: "train",
    7: "truck",
    8: "boat",
}


@dataclass
class RawDetection:
    object_class: str
    assessment_label: str
    needs_review: bool
    confidence: float
    bbox_pixel: List[float]
    frame_index: Optional[int]
    track_id: Optional[int]
    timestamp_offset_sec: float = 0.0


class VisionAnalyzer:
    """
    Lazy-loaded YOLOv8 + OpenCV vision analyzer.
    - Loads model weights once as a singleton.
    - Reads video incrementally via cv2.VideoCapture without loading entire video into memory.
    - Never claims ordinary object detection proves structural damage; labels ambiguous findings
      as 'possible damage / needs review'.
    """

    def __init__(self) -> None:
        self._model = None
        self._model_load_attempted = False
        self._model_error: Optional[str] = None

    def _get_model(self):
        if self._model is not None or self._model_load_attempted:
            return self._model
        self._model_load_attempted = True
        if not settings.enable_yolo_runtime or not ULTRALYTICS_AVAILABLE:
            self._model_error = "Ultralytics YOLO runtime disabled or unavailable."
            return None
        try:
            models_dir = settings.output_dir / "models"
            models_dir.mkdir(parents=True, exist_ok=True)
            model_candidate = Path(settings.yolo_model_name)
            if not model_candidate.is_absolute() and not model_candidate.exists():
                model_candidate = models_dir / model_candidate.name

            # If weights are not cached locally, do a quick reachability check to avoid long retry stalls offline
            if not model_candidate.exists():
                import urllib.request

                try:
                    urllib.request.urlopen("https://github.com", timeout=3.0).close()
                except Exception as net_exc:
                    self._model_error = (
                        f"YOLO weights not cached locally and download host unreachable ({type(net_exc).__name__}); "
                        "using OpenCV contour fallback."
                    )
                    logger.warning(self._model_error)
                    return None

            self._model = YOLO(str(model_candidate))
            return self._model
        except Exception as exc:
            self._model_error = f"YOLO weights unavailable ({type(exc).__name__}); using OpenCV fallback detector."
            logger.warning(self._model_error)
            return None

    def _classify_assessment_label(self, obj_class: str, conf: float) -> Tuple[str, bool]:
        if obj_class == "person":
            return "person detected (verify welfare)", True
        if obj_class in ("boat",):
            return "watercraft / rescue boat observed", True
        if obj_class in ("car", "truck", "bus", "motorcycle"):
            return f"{obj_class} detected (check road blockage / possible damage)", True
        return f"{obj_class} — possible damage / needs review", True

    def _run_inference_on_frame(
        self, frame_bgr: np.ndarray, frame_index: Optional[int], ts_offset: float
    ) -> List[RawDetection]:
        model = self._get_model()
        detections: List[RawDetection] = []

        if model is not None:
            try:
                results = model.predict(
                    source=frame_bgr,
                    conf=settings.yolo_confidence_threshold,
                    verbose=False,
                )
                for res in results:
                    if res.boxes is None:
                        continue
                    names = res.names or {}
                    for box in res.boxes:
                        cls_id = int(box.cls[0])
                        conf = float(box.conf[0])
                        cls_name = str(names.get(cls_id, RELEVANT_CLASSES.get(cls_id, f"class_{cls_id}")))
                        # Keep disaster-relevant classes or high-confidence objects
                        if cls_id not in RELEVANT_CLASSES and conf < 0.45:
                            continue
                        x1, y1, x2, y2 = [round(float(v), 1) for v in box.xyxy[0].tolist()]
                        label, needs_review = self._classify_assessment_label(cls_name, conf)
                        detections.append(
                            RawDetection(
                                object_class=cls_name,
                                assessment_label=label,
                                needs_review=needs_review,
                                confidence=round(conf, 3),
                                bbox_pixel=[x1, y1, x2, y2],
                                frame_index=frame_index,
                                track_id=None,
                                timestamp_offset_sec=ts_offset,
                            )
                        )
                return detections
            except Exception as exc:
                logger.warning("YOLO inference error, falling back to OpenCV contour analyzer: %s", exc)

        # OpenCV deterministic fallback (useful offline when YOLO weights are not cached)
        return self._opencv_contour_fallback(frame_bgr, frame_index, ts_offset)

    def _opencv_contour_fallback(
        self, frame_bgr: np.ndarray, frame_index: Optional[int], ts_offset: float
    ) -> List[RawDetection]:
        h, w = frame_bgr.shape[:2]
        gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
        blurred = cv2.GaussianBlur(gray, (5, 5), 0)
        edges = cv2.Canny(blurred, 60, 160)
        contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        min_area = max(400.0, (w * h) * 0.004)
        max_area = (w * h) * 0.65
        detections: List[RawDetection] = []
        for cnt in sorted(contours, key=cv2.contourArea, reverse=True)[:6]:
            area = cv2.contourArea(cnt)
            if area < min_area or area > max_area:
                continue
            x, y, bw, bh = cv2.boundingRect(cnt)
            aspect = bw / max(1, bh)
            obj_class = "structure_or_debris" if aspect > 0.8 else "possible_object"
            detections.append(
                RawDetection(
                    object_class=obj_class,
                    assessment_label="possible damage / needs review (OpenCV fallback)",
                    needs_review=True,
                    confidence=0.35,
                    bbox_pixel=[float(x), float(y), float(x + bw), float(y + bh)],
                    frame_index=frame_index,
                    track_id=None,
                    timestamp_offset_sec=ts_offset,
                )
            )
        return detections

    def draw_annotations(
        self, frame_bgr: np.ndarray, detections: List[RawDetection], out_path: Path
    ) -> None:
        canvas = frame_bgr.copy()
        for det in detections:
            x1, y1, x2, y2 = [int(v) for v in det.bbox_pixel]
            if det.object_class == "person":
                color = (68, 68, 239)  # BGR red
            elif "vehicle" in det.assessment_label or det.object_class in ("car", "truck", "bus"):
                color = (11, 158, 245)  # BGR amber
            else:
                color = (248, 189, 56)  # BGR cyan/blue
            cv2.rectangle(canvas, (x1, y1), (x2, y2), color, 2)
            tag = f"{det.object_class} {det.confidence:.0%}"
            if det.track_id is not None:
                tag += f" #{det.track_id}"
            (tw, th), _ = cv2.getTextSize(tag, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
            cv2.rectangle(canvas, (x1, max(0, y1 - th - 8)), (x1 + tw + 8, y1), color, -1)
            cv2.putText(
                canvas,
                tag,
                (x1 + 4, max(th + 2, y1 - 4)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.5,
                (10, 15, 28),
                1,
                cv2.LINE_AA,
            )
        cv2.imwrite(str(out_path), canvas)

    def _assign_simple_tracks(self, all_frame_dets: List[List[RawDetection]]) -> None:
        """Lightweight centroid tracker across sampled frames without extra heavy dependencies."""
        next_track_id = 1
        prev_centroids: List[Tuple[int, str, float, float]] = []
        for frame_dets in all_frame_dets:
            curr_centroids: List[Tuple[int, str, float, float]] = []
            for det in frame_dets:
                cx = (det.bbox_pixel[0] + det.bbox_pixel[2]) / 2.0
                cy = (det.bbox_pixel[1] + det.bbox_pixel[3]) / 2.0
                best_tid = None
                best_dist = 80.0  # pixel threshold
                for tid, p_cls, px, py in prev_centroids:
                    if p_cls != det.object_class:
                        continue
                    dist = math.hypot(cx - px, cy - py)
                    if dist < best_dist:
                        best_dist = dist
                        best_tid = tid
                if best_tid is None:
                    best_tid = next_track_id
                    next_track_id += 1
                det.track_id = best_tid
                curr_centroids.append((best_tid, det.object_class, cx, cy))
            prev_centroids = curr_centroids

    def analyze_image(
        self, image_path: Path, annotated_out_path: Path
    ) -> Tuple[List[RawDetection], int, int, str]:
        frame_bgr = cv2.imread(str(image_path))
        if frame_bgr is None:
            # Handle multi-band GeoTIFF via rasterio if OpenCV imread couldn't decode 16-bit/float TIFF
            frame_bgr = self._read_geotiff_preview_bgr(image_path)
        if frame_bgr is None:
            raise ValueError("Unable to decode image content with OpenCV or rasterio.")

        h, w = frame_bgr.shape[:2]
        dets = self._run_inference_on_frame(frame_bgr, frame_index=None, ts_offset=0.0)
        self.draw_annotations(frame_bgr, dets, annotated_out_path)
        model_label = settings.yolo_model_name if self._model is not None else "opencv-contour-fallback"
        return dets, w, h, model_label

    def _read_geotiff_preview_bgr(self, image_path: Path) -> Optional[np.ndarray]:
        try:
            import rasterio

            with rasterio.open(image_path) as src:
                count = min(3, src.count)
                arr = src.read(list(range(1, count + 1)))
                if arr.shape[0] == 1:
                    band = arr[0]
                    norm = cv2.normalize(band, None, 0, 255, cv2.NORM_MINMAX).astype(np.uint8)
                    return cv2.cvtColor(norm, cv2.COLOR_GRAY2BGR)
                rgb = np.transpose(arr[:3], (1, 2, 0))
                if rgb.dtype != np.uint8:
                    rgb = cv2.normalize(rgb, None, 0, 255, cv2.NORM_MINMAX).astype(np.uint8)
                return cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
        except Exception:
            return None

    def analyze_video(
        self,
        video_path: Path,
        output_dir: Path,
        media_id: str,
        frame_interval_sec: float,
        enable_tracking: bool,
    ) -> Tuple[List[RawDetection], List[Path], int, int, int, str]:
        cap = cv2.VideoCapture(str(video_path))
        if not cap.isOpened():
            raise ValueError("Unable to open video stream.")

        try:
            fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
            if fps <= 0 or math.isnan(fps):
                fps = 25.0
            step_frames = max(1, int(round(fps * frame_interval_sec)))
            width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
            height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)

            frame_idx = 0
            sampled_count = 0
            all_frame_dets: List[List[RawDetection]] = []
            sampled_frames: List[Tuple[int, np.ndarray, List[RawDetection]]] = []

            while sampled_count < settings.max_video_frames:
                ok, frame = cap.read()
                if not ok:
                    break
                if frame_idx % step_frames == 0:
                    ts_offset = round(frame_idx / fps, 2)
                    dets = self._run_inference_on_frame(frame, frame_index=frame_idx, ts_offset=ts_offset)
                    all_frame_dets.append(dets)
                    sampled_frames.append((frame_idx, frame, dets))
                    sampled_count += 1
                frame_idx += 1
        finally:
            cap.release()

        if enable_tracking and all_frame_dets:
            self._assign_simple_tracks(all_frame_dets)

        annotated_paths: List[Path] = []
        flat_dets: List[RawDetection] = []
        for f_idx, frame, dets in sampled_frames:
            out_path = output_dir / f"{media_id}_frame_{f_idx}.jpg"
            self.draw_annotations(frame, dets, out_path)
            annotated_paths.append(out_path)
            flat_dets.extend(dets)

        model_label = settings.yolo_model_name if self._model is not None else "opencv-contour-fallback"
        return flat_dets, annotated_paths, width, height, sampled_count, model_label


vision_analyzer = VisionAnalyzer()
