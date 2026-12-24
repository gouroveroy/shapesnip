"""Download and check the optional AI model.

The model is MobileSAM's image encoder with the matching Segment Anything
decoder, both Apache 2.0. They are fetched once from a public GitHub release
and checked against the hashes below. Nothing is ever uploaded.
"""

from __future__ import annotations

import hashlib
import os
import ssl
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from ..paths import models_dir

_RELEASE = "https://github.com/CVHub520/X-AnyLabeling/releases/download/v0.2.0/"


@dataclass(frozen=True)
class ModelFile:
    name: str
    size: int
    sha256: str

    @property
    def url(self) -> str:
        return _RELEASE + self.name

    @property
    def path(self) -> Path:
        return models_dir() / self.name


ENCODER = ModelFile(
    "mobile_sam.encoder.onnx",
    28157093,
    "2961df55d9092ef6a804796b02a744923797772893fa3de2ad5d9fa26685fd21",
)
DECODER = ModelFile(
    "sam_vit_h_4b8939.decoder.quant.onnx",
    8742600,
    "4865d73355fca9b8a87a1d52f3b49163b158bc7c0c19b4e85762a771d4b38c3f",
)
FILES = (ENCODER, DECODER)
TOTAL_MB = round(sum(file.size for file in FILES) / 1_000_000)


class DownloadError(RuntimeError):
    pass


def is_installed() -> bool:
    return all(file.path.is_file() and file.path.stat().st_size == file.size for file in FILES)


def remove() -> None:
    for file in FILES:
        file.path.unlink(missing_ok=True)


def _context() -> ssl.SSLContext:
    context = ssl.create_default_context()
    try:
        import certifi

        context.load_verify_locations(certifi.where())
    except (ImportError, OSError):
        pass
    return context


def download(progress: Callable[[int], None] = lambda percent: None) -> None:
    """Fetch any missing file. progress receives 0 to 100."""
    total, received = sum(file.size for file in FILES), 0
    context = _context()
    for file in FILES:
        if file.path.is_file() and file.path.stat().st_size == file.size:
            received += file.size
            continue
        partial = file.path.with_suffix(".part")
        digest = hashlib.sha256()
        try:
            with urllib.request.urlopen(file.url, timeout=30, context=context) as source, partial.open("wb") as target:
                while chunk := source.read(256 * 1024):
                    target.write(chunk)
                    digest.update(chunk)
                    received += len(chunk)
                    progress(min(100, received * 100 // total))
        except OSError as error:
            partial.unlink(missing_ok=True)
            raise DownloadError(f"The model could not be downloaded: {error}") from error
        if digest.hexdigest() != file.sha256:
            partial.unlink(missing_ok=True)
            raise DownloadError("The downloaded model did not match its checksum, so it was deleted.")
        os.replace(partial, file.path)
    progress(100)
