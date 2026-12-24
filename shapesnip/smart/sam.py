"""Segment Anything on ONNX Runtime."""

from __future__ import annotations

import threading
from dataclasses import dataclass

import cv2
import numpy as np

from .model import DECODER, ENCODER

SIDE = 1024  # the encoder's input size
MIN_SCORE = 0.5


@dataclass(frozen=True)
class Embedding:
    """An encoded image, ready for any number of quick selections."""

    tensor: np.ndarray
    scale: float
    scaled: tuple[int, int]  # height, width sent to the encoder
    original: tuple[int, int]  # height, width of the image


class Sam:
    def __init__(self) -> None:
        import onnxruntime

        options = onnxruntime.SessionOptions()
        options.log_severity_level = 3
        providers = ["CPUExecutionProvider"]
        self._encoder = onnxruntime.InferenceSession(str(ENCODER.path), options, providers=providers)
        self._decoder = onnxruntime.InferenceSession(str(DECODER.path), options, providers=providers)
        self._lock = threading.Lock()

    def embed(self, rgb: np.ndarray) -> Embedding:
        """The slow step. Runs once per screenshot."""
        height, width = rgb.shape[:2]
        scale = SIDE / max(height, width)
        rh, rw = max(1, round(height * scale)), max(1, round(width * scale))
        method = cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR
        resized = cv2.resize(rgb, (rw, rh), interpolation=method).astype(np.float32)
        with self._lock:
            tensor = self._encoder.run(None, {"input_image": resized})[0]
        return Embedding(tensor, scale, (rh, rw), (height, width))

    def select(
        self,
        embedding: Embedding,
        point: tuple[float, float] | None = None,
        box: tuple[float, float, float, float] | None = None,
    ) -> np.ndarray | None:
        """The object at a point, or inside a box given as x0, y0, x1, y1."""
        if box is not None:
            coords, labels = [[box[0], box[1]], [box[2], box[3]]], [2, 3]
        elif point is not None:
            coords, labels = [list(point), [0, 0]], [1, -1]  # the second entry is padding
        else:
            raise ValueError("Give a point or a box")
        inputs = {
            "image_embeddings": embedding.tensor,
            "point_coords": np.array([coords], np.float32) * embedding.scale,
            "point_labels": np.array([labels], np.float32),
            "mask_input": np.zeros((1, 1, 256, 256), np.float32),
            "has_mask_input": np.zeros(1, np.float32),
            "orig_im_size": np.array([SIDE, SIDE], np.float32),
        }
        with self._lock:
            # This export's full-size "masks" output is scaled wrongly for some
            # image shapes, so the low-resolution output is enlarged here instead.
            _, scores, low = self._decoder.run(None, inputs)
        if float(scores[0, 0]) < MIN_SCORE:
            return None
        rh, rw = embedding.scaled
        height, width = embedding.original
        logits = cv2.resize(low[0, 0], (SIDE, SIDE), interpolation=cv2.INTER_LINEAR)[:rh, :rw]
        mask = cv2.resize(logits, (width, height), interpolation=cv2.INTER_LINEAR) > 0
        return mask if mask.any() else None

    def select_fine(self, rgb: np.ndarray, embedding: Embedding, point=None, box=None) -> np.ndarray | None:
        """Like select, with a second closer look at small objects such as icons."""
        mask = self.select(embedding, point, box)
        if mask is None:
            return None
        x, y, w, h = cv2.boundingRect(mask.astype(np.uint8))
        height, width = mask.shape
        if embedding.scale >= 1 or max(w, h) > max(height, width) * 0.08:
            return mask
        pad = max(w, h, 16)
        x0, y0, x1, y1 = max(0, x - pad), max(0, y - pad), min(width, x + w + pad), min(height, y + h + pad)
        closer = self.embed(rgb[y0:y1, x0:x1])
        if box is not None:
            local = self.select(closer, box=(box[0] - x0, box[1] - y0, box[2] - x0, box[3] - y0))
        else:
            local = self.select(closer, point=(point[0] - x0, point[1] - y0))
        if local is None:
            return mask
        rough = mask[y0:y1, x0:x1]
        agreement = (local & rough).sum() / max(1, (local | rough).sum())
        if agreement < 0.5:
            return mask  # the closer look found something else
        fine = np.zeros_like(mask)
        fine[y0:y1, x0:x1] = local
        return fine
