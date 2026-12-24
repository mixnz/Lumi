# /// script
# requires-python = ">=3.12,<3.13"
# dependencies = ["vietocr==0.3.12", "torch", "torchvision", "onnx", "onnxscript"]
# ///
"""Export the VietOCR seq2seq text-line model to ONNX (development only; the app has no PyTorch).

    uv run scripts/export_vietocr.py <output folder>

Writes ``encoder.onnx`` (line image to attention memory; its metadata holds the character list)
and ``decoder.onnx`` (one decoding step). The pretrained weights are downloaded by VietOCR.
"""

import sys
from pathlib import Path

import onnx
import torch
from vietocr.tool.config import Cfg
from vietocr.tool.translate import build_model
from vietocr.tool.utils import download_weights

OPSET = 17


class Encoder(torch.nn.Module):
    def __init__(self, model):
        super().__init__()
        self.cnn, self.sequence = model.cnn, model.transformer

    def forward(self, image):
        # The CNN's own forward, with the last permutation written without negative axes:
        # ``permute(-1, 0, 1)`` is exported as such and ONNX Runtime refuses to load it.
        vgg = self.cnn.model
        features = vgg.last_conv_1x1(vgg.dropout(vgg.features(image)))
        columns = features.transpose(2, 3).flatten(2).permute(2, 0, 1)
        hidden, outputs = self.sequence.forward_encoder(columns)
        return hidden, outputs


class DecoderStep(torch.nn.Module):
    def __init__(self, model):
        super().__init__()
        self.decoder = model.transformer.decoder

    def forward(self, token, hidden, outputs):
        logits, hidden, _ = self.decoder(token, hidden, outputs)
        return logits, hidden


def main(folder: Path) -> None:
    config = Cfg.load_config_from_name("vgg_seq2seq")
    config["device"] = "cpu"
    config["cnn"]["pretrained"] = False  # the full weights are loaded below
    model, _ = build_model(config)
    model.load_state_dict(torch.load(download_weights(config["weights"]), map_location="cpu"))
    model.eval()
    folder.mkdir(parents=True, exist_ok=True)

    image = torch.zeros(1, 3, 32, 320)
    with torch.no_grad():
        hidden, outputs = Encoder(model)(image)
        torch.onnx.export(
            Encoder(model), (image,), folder / "encoder.onnx", opset_version=OPSET, dynamo=False,
            input_names=["image"], output_names=["hidden", "outputs"],
            dynamic_axes={"image": {3: "width"}, "outputs": {0: "steps"}},
        )
        torch.onnx.export(
            DecoderStep(model), (torch.tensor([1]), hidden, outputs), folder / "decoder.onnx",
            opset_version=OPSET, dynamo=False,
            input_names=["token", "hidden", "outputs"], output_names=["logits", "next_hidden"],
            dynamic_axes={"outputs": {0: "steps"}},
        )

    encoder = onnx.load(folder / "encoder.onnx")
    onnx.helper.set_model_props(encoder, {"character": config["vocab"]})
    onnx.save(encoder, folder / "encoder.onnx")
    for name in ("encoder.onnx", "decoder.onnx"):
        onnx.checker.check_model(str(folder / name))
        print(f"{name}: {(folder / name).stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(Path(sys.argv[1]))
