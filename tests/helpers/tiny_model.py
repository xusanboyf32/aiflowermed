"""
Testlar uchun mitti ONNX model: rasm → har bir rang kanalining o'rtachasi → toifa.
qizil rasm → 0-toifa, yashil → 1-toifa, ko'k → 2-toifa. Haqiqiy model (16 MB) kerak emas.
"""

import hashlib
import json
from pathlib import Path

import onnx
from onnx import TensorProto, helper

CROP = 32


def build_tiny_model(path: Path) -> None:
    nodes = [
        helper.make_node("GlobalAveragePool", ["image"], ["pooled"]),
        helper.make_node("Flatten", ["pooled"], ["flat"]),
        helper.make_node("Mul", ["flat", "scale"], ["logits"]),
    ]
    graph = helper.make_graph(
        nodes, "tiny",
        [helper.make_tensor_value_info("image", TensorProto.FLOAT, [None, 3, CROP, CROP])],
        [helper.make_tensor_value_info("logits", TensorProto.FLOAT, [None, 3])],
        initializer=[helper.make_tensor("scale", TensorProto.FLOAT, [], [5.0])],
    )
    model = helper.make_model(graph, opset_imports=[helper.make_opsetid("", 18)])
    model.ir_version = 9
    onnx.save(model, str(path))


def make_model_dir(directory: Path, classes=("red", "green", "blue"), name="tiny") -> Path:
    """Mitti model + uning pasportini yaratadi. Pasport yo'lini qaytaradi."""
    onnx_path = directory / f"{name}.onnx"
    build_tiny_model(onnx_path)
    passport = {
        "name": name, "file": onnx_path.name,
        "sha256": hashlib.sha256(onnx_path.read_bytes()).hexdigest(),
        "classes": list(classes),
        "preprocessing": {"resize_shorter_side": 36, "center_crop": CROP,
                          "mean": [0.485, 0.456, 0.406], "std": [0.229, 0.224, 0.225]},
    }
    path = directory / f"{name}.json"
    path.write_text(json.dumps(passport))
    return path
