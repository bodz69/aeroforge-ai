"""Merge only adapted BF16 projections and stream a new Q4_K_M blob to AeroForge."""

import ctypes as ct
import hashlib
import http.client
import json
import shutil
import struct
from pathlib import Path
from urllib.request import urlopen

import numpy as np
from safetensors.numpy import load_file
from stage import CACHE, sha

BASE = "6488c96fa5faab64bb65cbd30d4289e20e6130ef535a93ef9a49f42eda893ea7"
BLOB = Path("../../ollama-models/blobs/sha256-dec52a44569a2a25341c4e4d3fee25846eed4f6f0b936278e3a3c900bb99d37c")
NAME = "qwen3.5-af-ft1:latest"
URL = "http://127.0.0.1:11436"
PARAMS = dict(presence_penalty=1.5, temperature=1, top_k=20, top_p=.95)


def offsets():
    """Read tensor offsets from the pinned little-endian GGUF v3 file."""
    with BLOB.open("rb") as f:
        def number(fmt):
            return struct.unpack("<" + fmt, f.read(struct.calcsize("<" + fmt)))[0]

        def string():
            return f.read(number("Q")).decode()

        if f.read(4) != b"GGUF" or number("I") != 3:
            raise ValueError("GGUF version")
        count = number("Q")
        for _ in range(number("Q")):
            key, kind, n = string(), number("I"), 1
            if kind == 9:
                kind, n = number("I"), number("Q")
            if kind == 8:
                for _ in range(n):
                    f.seek(number("Q"), 1)
            elif key == "general.alignment":
                if number("I") != 32:
                    raise ValueError("Unexpected alignment")
            else:
                f.seek(n * struct.calcsize("<" + "BbHhIif?xxQqd"[kind]), 1)
        tensors = {}
        for _ in range(count):
            name = string()
            shape = tuple(number("Q") for _ in range(number("I")))
            tensors[name] = (shape[::-1], number("I"), number("Q"))
        base = (f.tell() + 31) // 32 * 32
    return {k: (shape, kind, base + pos) for k, (shape, kind, pos) in tensors.items()}


def replacements():
    ggml = ct.CDLL("llama/out/ggml/src/libggml-base.so")
    quantize = ggml.ggml_quantize_chunk
    quantize.argtypes = [ct.c_int, ct.c_void_p, ct.c_void_p, ct.c_int64, ct.c_int64, ct.c_int64, ct.c_void_p]
    quantize.restype = ct.c_size_t
    weights = load_file("adapter/adapter_model.safetensors")
    config = json.loads(Path("adapter/adapter_config.json").read_bytes())
    if config["r"] != 16 or config["lora_alpha"] != 32 or config["fan_in_fan_out"]:
        raise ValueError("Adapter mismatch")
    tensors = offsets()
    chunks = []
    for block in range(3, 32, 4):
        for short, gg in (("q", "q"), ("k", "k"), ("v", "v"), ("o", "output")):
            name = f"model.layers.{block}.self_attn.{short}_proj"
            shape, kind, pos = tensors[f"blk.{block}.attn_{gg}.weight"]
            path = CACHE / (name + ".weight.original")
            source = np.memmap(path, mode="r", dtype="<u2", shape=shape)
            a, b = [weights.pop(f"base_model.model.{name}.lora_{x}.weight").astype(np.float32)
                    for x in ("A", "B")]
            if (b.shape[0], a.shape[1]) != shape or a.shape[0] != 16 or b.shape[1] != 16:
                raise ValueError(name)
            out = Path("merged") / name
            size = {12: 144, 14: 210}[kind] * shape[1] // 256
            with out.open("wb") as target:
                for i in range(0, shape[0], 128):
                    x = (source[i:i+128].astype(np.uint32) << 16).view(np.float32)
                    x += 2 * (b[i:i+128] @ a)
                    if not np.isfinite(x).all():
                        raise FloatingPointError(name)
                    raw = np.empty(size * len(x), dtype=np.uint8)
                    if quantize(kind, x.ctypes.data, raw.ctypes.data, 0, len(x), shape[1], None) != raw.size:
                        raise RuntimeError(name)
                    raw.tofile(target)
            chunks.append((pos, out))
    if len(chunks) != 32 or weights:
        raise ValueError("Incomplete merge")
    return sorted(chunks)


def stream(chunks):
    with BLOB.open("rb") as src:
        for pos, path in [*chunks, (BLOB.stat().st_size, None)]:
            if src.tell() > pos:
                raise ValueError("Overlapping replacements")
            while src.tell() < pos:
                data = src.read(min(4 << 20, pos - src.tell()))
                if not data:
                    raise EOFError
                yield data
            if path:
                src.seek(path.stat().st_size, 1)
                yield path.read_bytes()


def api(endpoint, body=None):
    data = None if body is None else json.dumps(body).encode()
    with urlopen(URL + endpoint, data, timeout=600) as r:
        return json.load(r)


def tags():
    return {m["name"]: m["digest"] for m in api("/api/tags")["models"]}


def main():
    before = tags()
    if NAME in before or before.get("qwen3.5:latest") != BASE or sha(BLOB) != BLOB.name[7:]:
        raise RuntimeError("Existing target or unexpected base")
    if shutil.disk_usage(".").free < BLOB.stat().st_size + 10_000_000_000:
        raise RuntimeError("Insufficient space")
    Path("merged").mkdir(exist_ok=True)
    chunks = replacements()
    digest = hashlib.sha256()
    for block in stream(chunks):
        digest.update(block)
    blob = "sha256:" + digest.hexdigest()
    if blob[7:] == BLOB.name[7:]:
        raise ValueError("No change to quantized model")
    print("merged", blob, flush=True)
    conn = http.client.HTTPConnection("127.0.0.1", 11436, timeout=600)
    conn.request("POST", "/api/blobs/" + blob, body=stream(chunks),
                 headers={"Content-Length": str(BLOB.stat().st_size)})
    response = conn.getresponse()
    if response.status != 201:
        raise RuntimeError(response.status, response.read())
    conn.close()
    base = api("/api/show", {"model": "qwen3.5:latest"})
    if NAME in tags():
        raise RuntimeError("Tag exists")
    result = api("/api/create", dict(model=NAME, files={"model.gguf": blob}, stream=False,
                 renderer=base["renderer"], parser=base["parser"], parameters=PARAMS,
                 license=base["license"], template=base["template"]))
    if result.get("status") != "success":
        raise RuntimeError(result)
    after = tags()
    if any(after.get(k) != v for k, v in before.items()):
        raise RuntimeError("Tag verification failed")
    ft = api("/api/show", {"model": NAME})
    for field in ("renderer", "parser", "template", "model_info"):
        if base[field] != ft[field]:
            raise ValueError(field)
    if sorted(base["parameters"].split()) != sorted(ft["parameters"].split()):
        raise ValueError("Sampling mismatch")
    print(json.dumps(after))


if __name__ == "__main__":
    main()
