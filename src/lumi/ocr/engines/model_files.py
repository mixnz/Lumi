"""Where the engines find their models: beside the program, named by a variable, or in a downloaded component."""

import os
from pathlib import Path

from lumi.components import get_manager
from lumi.ocr.engines.vietocr_model import DECODER_FILE, ENCODER_FILE
from lumi.runtime import app_root

OCR_COMPONENT = "ocr"
OCR_MODEL = "PP-OCRv6_rec_small.onnx"
VI_COMPONENT = "ocr-vi"


def ocr_vi_model_dir() -> Path | None:
    """The folder with the Vietnamese recognition model (and, beside it, the optional syllable table):
    the one named by ``LUMI_OCR_VI_MODEL``, else ``models/vietocr`` beside the program, else the
    ``ocr-vi`` component.

    ``None`` when no such folder has both model files.
    """
    manager = get_manager()
    named = os.environ.get("LUMI_OCR_VI_MODEL")
    folders = [Path(named)] if named else [app_root() / "models" / "vietocr"]
    if not named and manager is not None and (files := manager.files_dir(VI_COMPONENT)) is not None:
        folders.append(files)
    for folder in folders:
        if all((folder / name).is_file() for name in (ENCODER_FILE, DECODER_FILE)):
            if manager is not None:
                manager.activate(OCR_COMPONENT)  # ONNX Runtime comes with it in the packaged app
            return folder
    return None


def ocr_model_path() -> Path | None:
    """The text-recognition model, when the OCR component is installed (``None`` otherwise).

    ``LUMI_OCR_MODEL`` names a model file directly (development and tests).
    """
    override = os.environ.get("LUMI_OCR_MODEL")
    if override:
        return Path(override) if Path(override).exists() else None
    manager = get_manager()
    if manager is None:
        return None
    files = manager.files_dir(OCR_COMPONENT)
    if files is None:
        return None
    manager.activate(OCR_COMPONENT)
    model = files / OCR_MODEL
    return model if model.exists() else None
