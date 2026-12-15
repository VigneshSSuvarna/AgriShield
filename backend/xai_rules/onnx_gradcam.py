"""Lightweight Grad-CAM implementation using ONNX Runtime and NumPy only.

Designed for memory-constrained environments (such as Render 512 MB instances)
where TensorFlow is not installed. Computes exact analytical gradients through
the MobileNetV2 tail (Conv_1 -> BatchNorm -> ReLU6 -> GAP -> Dense -> Softmax)
from an in-memory patched view of ``models/best_agri_finetuned.onnx`` without
modifying any model files on disk.
"""

from __future__ import annotations

import gc
import json
import struct
import time
from pathlib import Path
from typing import Any, Dict, Iterable, List, Tuple

import numpy as np
import onnxruntime as ort

PROJECT_ROOT = Path(__file__).resolve().parents[2]
ONNX_MODEL_PATH = PROJECT_ROOT / "models" / "best_agri_finetuned.onnx"
CLASS_PATH = PROJECT_ROOT / "models" / "class_names.json"

CONV_OUTPUT_NAME = "/km/Cast_221_output_0"
RELU_OUTPUT_NAME = "/km/Cast_224_output_0"
BN_SCALE_INITIALIZER = "onnx::Mul_6108"
DENSE_WEIGHTS_INITIALIZER = "onnx::MatMul_6111"


def _read_varint(buf: bytes, pos: int) -> Tuple[int, int]:
    val = 0
    shift = 0
    while True:
        byte = buf[pos]
        pos += 1
        val |= (byte & 0x7F) << shift
        if not (byte & 0x80):
            return val, pos
        shift += 7


def _encode_varint(value: int) -> bytes:
    out = bytearray()
    while True:
        byte = value & 0x7F
        value >>= 7
        if value:
            out.append(byte | 0x80)
        else:
            out.append(byte)
            return bytes(out)


def _encode_field(field_num: int, wire_type: int, payload: bytes | int) -> bytes:
    tag = _encode_varint((field_num << 3) | wire_type)
    if wire_type == 2:
        assert isinstance(payload, (bytes, bytearray))
        return tag + _encode_varint(len(payload)) + payload
    if wire_type == 0:
        assert isinstance(payload, int)
        return tag + _encode_varint(payload)
    assert isinstance(payload, (bytes, bytearray))
    return tag + payload


def _iter_fields(buf: bytes) -> Iterable[Tuple[int, int, Any]]:
    pos = 0
    total = len(buf)
    while pos < total:
        tag, pos = _read_varint(buf, pos)
        field_num = tag >> 3
        wire_type = tag & 7
        if wire_type == 0:
            val, pos = _read_varint(buf, pos)
        elif wire_type == 1:
            val = buf[pos : pos + 8]
            pos += 8
        elif wire_type == 2:
            length, pos = _read_varint(buf, pos)
            val = buf[pos : pos + length]
            pos += length
        elif wire_type == 5:
            val = buf[pos : pos + 4]
            pos += 4
        else:
            raise ValueError(f"Unsupported protobuf wire type: {wire_type}")
        yield field_num, wire_type, val


def _make_float_value_info(name: str) -> bytes:
    tensor_type = _encode_field(1, 0, 1)  # TensorProto.FLOAT == 1
    type_proto = _encode_field(1, 2, tensor_type)
    return _encode_field(1, 2, name.encode("utf-8")) + _encode_field(2, 2, type_proto)


def _extract_float_tensor(tensor_proto: bytes) -> np.ndarray:
    dims: List[int] = []
    data_type = 0
    raw_data = b""
    float_data: List[float] = []

    for field_num, wire_type, val in _iter_fields(tensor_proto):
        if field_num == 1:
            dims.append(int(val))
        elif field_num == 2:
            data_type = int(val)
        elif field_num == 4:
            if wire_type == 2:
                count = len(val) // 4
                float_data.extend(struct.unpack(f"<{count}f", val))
            else:
                float_data.append(struct.unpack("<f", val)[0])
        elif field_num == 9:
            raw_data = val

    if data_type != 1:
        raise RuntimeError(f"Expected FLOAT initializer, got data_type={data_type}")

    if raw_data:
        arr = np.frombuffer(raw_data, dtype="<f4").copy()
    else:
        arr = np.asarray(float_data, dtype=np.float32)

    return arr.reshape(dims)


class ONNXGradCAMService:
    """Computes MobileNetV2 Grad-CAM heatmaps using only ONNX Runtime and NumPy."""

    def __init__(
        self,
        onnx_path: Path = ONNX_MODEL_PATH,
        class_path: Path = CLASS_PATH,
    ) -> None:
        start = time.perf_counter()

        with open(class_path, "r", encoding="utf-8") as file:
            self.class_names: List[str] = json.load(file)

        model_bytes = Path(onnx_path).read_bytes()
        other_fields: List[bytes] = []
        graph_bytes: bytes | None = None

        for field_num, wire_type, val in _iter_fields(model_bytes):
            if field_num == 7:
                graph_bytes = val
            else:
                other_fields.append(_encode_field(field_num, wire_type, val))

        if graph_bytes is None:
            raise RuntimeError("ONNX model does not contain a computation graph")

        wanted_initializers = {BN_SCALE_INITIALIZER, DENSE_WEIGHTS_INITIALIZER}
        weights: Dict[str, np.ndarray] = {}
        existing_outputs: List[str] = []
        node_outputs = set()

        for field_num, _, val in _iter_fields(graph_bytes):
            if field_num == 1:
                for node_field, _, node_val in _iter_fields(val):
                    if node_field == 2:
                        node_outputs.add(node_val.decode("utf-8", "replace"))
            elif field_num == 5:
                init_name = ""
                for tensor_field, _, tensor_val in _iter_fields(val):
                    if tensor_field == 8:
                        init_name = tensor_val.decode("utf-8", "replace")
                        break
                if init_name in wanted_initializers:
                    weights[init_name] = _extract_float_tensor(val)
            elif field_num == 12:
                for out_field, _, out_val in _iter_fields(val):
                    if out_field == 1:
                        existing_outputs.append(out_val.decode("utf-8", "replace"))

        missing_inits = wanted_initializers - set(weights.keys())
        if missing_inits:
            raise RuntimeError(
                f"Missing ONNX initializers for Grad-CAM: {sorted(missing_inits)}"
            )

        for required_tensor in (CONV_OUTPUT_NAME, RELU_OUTPUT_NAME):
            if required_tensor not in node_outputs:
                raise RuntimeError(
                    f"Missing ONNX intermediate tensor for Grad-CAM: {required_tensor}"
                )

        extra_outputs = b""
        for tensor_name in (CONV_OUTPUT_NAME, RELU_OUTPUT_NAME):
            if tensor_name not in existing_outputs:
                extra_outputs += _encode_field(
                    12, 2, _make_float_value_info(tensor_name)
                )

        patched_graph = graph_bytes + extra_outputs
        patched_model = b"".join(other_fields) + _encode_field(7, 2, patched_graph)

        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 1
        opts.inter_op_num_threads = 1
        self.session = ort.InferenceSession(
            patched_model,
            sess_options=opts,
            providers=["CPUExecutionProvider"],
        )

        del model_bytes, other_fields, graph_bytes, patched_graph, patched_model
        gc.collect()

        self.input_name = self.session.get_inputs()[0].name
        self.prob_output_name = self.session.get_outputs()[0].name
        self.conv_output_name = CONV_OUTPUT_NAME
        self.relu_output_name = RELU_OUTPUT_NAME
        self.bn_scale = weights[BN_SCALE_INITIALIZER].reshape(-1).astype(np.float32)
        self.dense_w = weights[DENSE_WEIGHTS_INITIALIZER].astype(np.float32)
        self.initialization_time = round(time.perf_counter() - start, 3)

    def generate_from_batch(self, image_array: np.ndarray) -> Dict[str, Any]:
        start = time.perf_counter()

        batch = np.asarray(image_array, dtype=np.float32)
        if batch.shape != (1, 224, 224, 3):
            raise ValueError("Invalid image batch shape")
        if not np.isfinite(batch).all():
            raise ValueError("Invalid image batch values")
        if batch.min() < -1.0 or batch.max() > 1.0:
            raise ValueError("Image batch must be normalized to [-1, 1]")

        probs, conv_out, relu6_out = self.session.run(
            [self.prob_output_name, self.conv_output_name, self.relu_output_name],
            {self.input_name: batch},
        )

        prob_vec = np.asarray(probs[0], dtype=np.float32).ravel()
        predicted_index = int(np.argmax(prob_vec))
        confidence = float(prob_vec[predicted_index]) * 100.0

        # Exact analytical gradient of post-softmax class probability w.r.t. Conv_1:
        # Softmax -> Dense -> GlobalAveragePooling2D -> ReLU6(Clip[0,6]) -> BatchNorm
        dz = -prob_vec[predicted_index] * prob_vec
        dz[predicted_index] += prob_vec[predicted_index]
        dg = self.dense_w @ dz

        spatial_size = float(conv_out.shape[1] * conv_out.shape[2])
        d_relu6 = dg / spatial_size
        relu_mask = ((relu6_out[0] > 0.0) & (relu6_out[0] < 6.0)).astype(np.float32)
        d_conv = (relu_mask * d_relu6) * self.bn_scale

        channel_weights = np.mean(d_conv, axis=(0, 1))
        heatmap = np.sum(conv_out[0] * channel_weights, axis=-1)
        heatmap = np.maximum(heatmap, 0.0)
        max_val = float(np.max(heatmap))
        if max_val > 0.0:
            heatmap = heatmap / max_val

        if not np.isfinite(heatmap).all():
            raise RuntimeError("Invalid heatmap values")

        return {
            "prediction": self.class_names[predicted_index],
            "confidence": round(confidence, 2),
            "heatmap": heatmap.tolist(),
            "heatmap_shape": list(heatmap.shape),
            "heatmap_nonzero": bool(np.any(heatmap > 0)),
            "execution_time": round(time.perf_counter() - start, 3),
        }
