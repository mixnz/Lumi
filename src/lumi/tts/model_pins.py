"""Pinned Hugging Face revisions and per-profile download lists.

The SDK would otherwise fetch the latest commit of each repo and run the
repo's Python code (``trust_remote_code``). Pinning makes runs reproducible and
stops upstream changes from reaching this machine unreviewed. To upgrade,
review the new commit, change the hash here and run ``pytest -m slow``.

Each engine profile (see ``engine.py``) downloads only the files it needs.
Patterns are matched with ``fnmatch`` against the path inside the repo, where
``*`` also matches ``/``: keep them explicit.
"""

import logging
from dataclasses import dataclass

logger = logging.getLogger(__name__)

BACKBONE_REPO = "pnnbao-ump/VieNeu-TTS-v3-Turbo"
MOSS_REPO = "OpenMOSS-Team/MOSS-Audio-Tokenizer-Nano"
MOSS_ONNX_REPO = "OpenMOSS-Team/MOSS-Audio-Tokenizer-Nano-ONNX"
NANO_REPO = "pnnbao-ump/VieNeu-TTS-v3-Nano"

PINNED_REVISIONS = {
    BACKBONE_REPO: "b5daee790bf7f94da74232259b4d8388dd2b80a7",
    MOSS_REPO: "6aa02b01e445cc585582cf0ba480bc3ea6c8dd68",
    MOSS_ONNX_REPO: "ceff0d0749bfb3fa2d61149794ec6feef0d1e1ae",
    NANO_REPO: "58743fbdfbc6675cfdbe7b6f6d75489660cb16d9",
}

_BACKBONE_ROOT_FILES = ["config.json", "denoiser.onnx", "speaker_encoder.onnx"]

# profile -> {repo: allow_patterns or None for the whole repo}; the first repo is
# ``ModelPaths.main``, the optional second one is ``ModelPaths.extra``.
PROFILE_DOWNLOADS: dict[str, dict[str, list[str] | None]] = {
    "gpu": {
        BACKBONE_REPO: [*_BACKBONE_ROOT_FILES, "update/*"],
        MOSS_REPO: None,
    },
    "cpu": {
        BACKBONE_REPO: [*_BACKBONE_ROOT_FILES, "onnx_update/*"],
        MOSS_ONNX_REPO: None,
    },
    "cpu-light": {
        NANO_REPO: None,
    },
}


# One file per repo of a profile whose presence means the profile was downloaded completely.
_DOWNLOAD_MARKERS: dict[str, list[tuple[str, str]]] = {
    "gpu": [(BACKBONE_REPO, "update/model.safetensors"), (MOSS_REPO, "config.json")],
    "cpu": [
        (BACKBONE_REPO, "onnx_update/vieneu_prefill.onnx"),
        (MOSS_ONNX_REPO, "moss_audio_tokenizer_decode_full.onnx"),
    ],
    "cpu-light": [(NANO_REPO, "vector_estimator.onnx")],
}


def is_downloaded(profile: str, *, is_cached=None) -> bool:
    """Whether the pinned files of ``profile`` are in the local cache (no network)."""
    if is_cached is None:
        from huggingface_hub import try_to_load_from_cache

        def is_cached(repo: str, filename: str, revision: str) -> bool:
            return isinstance(try_to_load_from_cache(repo, filename, revision=revision), str)

    return all(
        is_cached(repo, filename, PINNED_REVISIONS[repo]) for repo, filename in _DOWNLOAD_MARKERS[profile]
    )


@dataclass(frozen=True)
class ModelPaths:
    main: str
    extra: str | None = None


def resolve_model_paths(profile: str) -> ModelPaths:
    """Download (or reuse from the local cache) the pinned snapshots of ``profile``."""
    import huggingface_hub

    downloads = PROFILE_DOWNLOADS[profile]  # KeyError for an unknown profile

    def fetch(repo: str, patterns: list[str] | None) -> str:
        for attempt in (1, 2):
            try:
                return str(
                    huggingface_hub.snapshot_download(
                        repo, revision=PINNED_REVISIONS[repo], allow_patterns=patterns
                    )
                )
            except OSError:
                # Seen on Windows without Developer Mode: the first download into a fresh
                # cache fails while probing symlink support; the next one falls back to copies.
                if attempt == 2:
                    raise
                logger.warning("Download of %s failed, retrying once.", repo, exc_info=True)
        raise AssertionError("unreachable")

    paths = [fetch(repo, patterns) for repo, patterns in downloads.items()]
    return ModelPaths(main=paths[0], extra=paths[1] if len(paths) > 1 else None)
