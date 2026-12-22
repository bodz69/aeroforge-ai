"""Stream one SHA-verified Qwen shard into a disk-bounded NF4 training cache."""

import argparse
import hashlib
import json
import math
import shutil
from pathlib import Path

import numpy as np

REVISION = "c202236235762e1c871ad0ccb60c8ee5ba337b9a"
SHAS = {
    1: "db6f444b43d318c92f360a13a25561a6a65b10c0631b8ed305a426dbaa6c380e",
    2: "31c7d7e2dd5d207840b31cc59083c8f4c4718959149e0358c0364052bb9a0330",
    3: "7ec36ba3a4176a44c3c0876ad80c56a2f70c84bf008d82e9501df642f17dadec",
    4: "b62b0c4cd7e44edee103ee8f4fe225f246d5e768e07bfd5f25b63a8aa1fdd0c6",
}
# bitsandbytes 0.49.2 NF4 lookup table, nearest code, high nibble first.
CODES = np.array([
    -1, -.696192801, -.525073051, -.394917488, -.284441382, -.184773430, -.0910500363, 0,
    .0795802996, .160930201, .246112302, .337915242, .440709829, .562617004, .722956836, 1,
], dtype=np.float32)
MID = (CODES[:-1] + CODES[1:]) * .5
CACHE = Path("nf4")


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def free_check():
    if shutil.disk_usage(".").free < 10_000_000_000:
        raise RuntimeError("Staging stopped at disk guard")


def nf4(buf):
    floats = (np.frombuffer(buf, "<u2").astype("<u4") << 16).view("<f4").reshape(-1, 64)
    scales = np.max(np.abs(floats), axis=1)
    floats /= np.where(scales > 0, scales, 1)[:, None]
    codes = np.searchsorted(MID, floats.reshape(-1)).astype(np.uint8)
    return (codes[::2] << 4) | codes[1::2], scales


def stage(index):
    path = Path("base") / f"model.safetensors-{index:05d}-of-00004.safetensors"
    if sha(path) != SHAS[index]:
        raise ValueError("Wrong source shard")
    CACHE.mkdir(exist_ok=True)
    records = {}
    with path.open("rb") as f:
        header = json.loads(f.read(int.from_bytes(f.read(8), "little")))
        start = f.tell()
        for key, meta in header.items():
            if key != "lm_head.weight" and not key.startswith("model.language_model."):
                continue  # Vision and MTP are frozen and copied untouched at export.
            name = key.replace("model.language_model.", "model.")
            shape = meta["shape"]
            pack = len(shape) == 2 and ".layers." in name
            keep = ".self_attn." in name and name.endswith("_proj.weight")
            if pack and (meta["dtype"] != "BF16" or math.prod(shape) % 64):
                raise ValueError(name)
            a, b = meta["data_offsets"]
            f.seek(start + a)
            target = CACHE / name
            files = [target]
            if pack:
                files.append(CACHE / (name + ".scale"))
            if keep:
                files.append(CACHE / (name + ".original"))
            from contextlib import ExitStack
            with ExitStack() as stack:
                handles = [stack.enter_context(p.open("wb")) for p in files]
                for pos in range(a, b, 4 << 20):
                    free_check()
                    size = min(b - pos, 4 << 20)
                    buf = f.read(size)
                    if len(buf) != size:
                        raise EOFError(name)
                    if pack:
                        codes, scales = nf4(buf)
                        codes.tofile(handles[0])
                        scales.tofile(handles[1])
                    if not pack or keep:
                        handles[-1].write(buf)
            records[name] = dict(shape=shape, dtype=meta["dtype"], nf4=pack,
                                 files={p.name: sha(p) for p in files})
    (CACHE / f"index{index}.json").write_text(json.dumps(records, indent=2) + "\n")
    print(index, SHAS[index], len(records), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("index", type=int, choices=SHAS)
    stage(parser.parse_args().index)
