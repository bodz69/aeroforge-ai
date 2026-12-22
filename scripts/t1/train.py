"""T1 training worker. Run only from the isolated wisdom1 training directory."""

import argparse
import json
import math
import random
import shutil
import subprocess
import time
from pathlib import Path

import bitsandbytes as bnb
import torch
from accelerate import init_empty_weights
from data import build, check_file, digest
from peft import LoraConfig, get_peft_model
from stage import CACHE, sha
from transformers.models.qwen3_5.modeling_qwen3_5 import (
    Qwen3_5ForCausalLM, Qwen3_5TextConfig,
)
from tokenizers import Tokenizer

SEED = 710004
TRAIN_SHA = "3f553ead60963ba96b7e808244bd613c5beeb5d6d04be6b1fb10ec68f3cfe024"
TARGETS = ["q_proj", "k_proj", "v_proj", "o_proj"]
BF = torch.bfloat16


def guard():
    if Path("../../runtime/learner.enabled").exists() or not Path("../../runtime/learner.enabled.paused-t1").is_file():
        raise RuntimeError("Learner marker")
    states = subprocess.run(["systemctl", "--user", "is-active", "aeroforge-ollama",
                             "aeroforge-learner"], text=True, stdout=subprocess.PIPE).stdout.splitlines()
    if states != ["inactive", "inactive"] or shutil.disk_usage(".").free < 9_500_000_000:
        raise RuntimeError(f"Service or disk guard: {states}")


def examples():
    data = build()
    check_file(Path("train.jsonl"), data)
    if digest(data) != TRAIN_SHA:
        raise ValueError("Unregistered training content")
    path = Path("base/tokenizer.json")
    if sha(path) != "5f9e4d4901a92b997e463c1f46055088b6cca5ca61a6522d1b9f64c4bb81cb42":
        raise ValueError("Tokenizer mismatch")
    tokenizer = Tokenizer.from_file(str(path))
    result = []
    for line in data.splitlines():
        row = json.loads(line)
        system, user, assistant = row["messages"]
        # Official chat_template.jinja with enable_thinking=False, no tools.
        prompt = "".join(f"<|im_start|>{m['role']}\n{m['content']}<|im_end|>\n"
                         for m in (system, user)) + "<|im_start|>assistant\n<think>\n\n</think>\n\n"
        prefix = tokenizer.encode(prompt, add_special_tokens=False).ids
        answer = tokenizer.encode(assistant["content"] + "<|im_end|>", add_special_tokens=False).ids
        ids = prefix + answer
        if len(ids) > 4608 or answer[-1] != 248046:
            raise ValueError("Invalid token sequence")
        result.append((torch.tensor([ids], dtype=torch.long), len(answer), row["skill"]))
    return result


def mapped(path, dtype, shape):
    n = math.prod(shape)
    if path.stat().st_size != n * dtype.itemsize:
        raise ValueError(path)
    return torch.from_file(str(path), size=n, dtype=dtype).reshape(shape)


def load():
    if sha(Path("base/config.json")) != "d0883072e01861ed0b2d47be3c16c36a8e81c224c7ffaa310c6558fb3f932b05":
        raise ValueError("Config mismatch")
    cfg = Qwen3_5TextConfig(**json.loads(Path("base/config.json").read_bytes())["text_config"])
    cfg.use_cache = False
    cfg._attn_implementation = "sdpa"
    with init_empty_weights(include_buffers=False):
        model = Qwen3_5ForCausalLM(cfg)
    expected = {k: tuple(v.shape) for k, v in model.named_parameters()}
    meta = {}
    for i in range(1, 5):
        meta.update(json.loads((CACHE / f"index{i}.json").read_bytes()))
    if set(meta) != set(expected) or sum(map(math.prod, expected.values())) != 8953803264:
        raise ValueError(f"Text parameter mismatch: {set(meta) ^ set(expected)}")
    for name, spec in meta.items():
        shape = tuple(spec["shape"])
        if expected[name] != shape:
            raise ValueError(name)
        for f, checksum in spec["files"].items():
            if sha(CACHE / f) != checksum:
                raise ValueError(f)
        path = CACHE / name
        if spec["nf4"]:
            n = math.prod(shape)
            layer = bnb.nn.Linear4bit(shape[1], shape[0], bias=False, compute_dtype=BF,
                                      compress_statistics=False, quant_type="nf4", device="meta")
            scales = mapped(CACHE / (name + ".scale"), torch.float32, (n // 64,)).cuda()
            packed = mapped(path, torch.uint8, (n // 2, 1)).cuda()
            state = bnb.functional.QuantState(
                absmax=scales, shape=torch.Size(shape), code=bnb.functional.get_4bit_type("nf4", device="cuda"),
                blocksize=64, quant_type="nf4", dtype=BF,
            )
            layer.weight = bnb.nn.Params4bit(packed, requires_grad=False, quant_state=state,
                                              blocksize=64, compress_statistics=False, quant_type="nf4",
                                              bnb_quantized=True, module=layer)
            layer.quant_state = state
            parent, child, _ = name.rsplit(".", 2)
            setattr(model.get_submodule(parent), child, layer)
        else:
            tensor = mapped(path, {"BF16": BF, "F32": torch.float32}[spec["dtype"]], shape)
            # Frozen embeddings use CPU mmap. Only selected rows go to the GPU.
            if name != "model.embed_tokens.weight":
                tensor = tensor.cuda()
            parent, param = name.rsplit(".", 1)
            setattr(model.get_submodule(parent), param, torch.nn.Parameter(tensor, requires_grad=False))
    model.model.rotary_emb.cuda()
    model.is_loaded_in_4bit = True
    model.requires_grad_(False)
    model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    model = get_peft_model(model, LoraConfig(r=16, lora_alpha=32, lora_dropout=.05, bias="none",
                                            target_modules=TARGETS, task_type="CAUSAL_LM"))
    trainable = [(k, p) for k, p in model.named_parameters() if p.requires_grad]
    if len(trainable) != 64 or any("lora_" not in k or not p.is_cuda for k, p in trainable):
        raise RuntimeError("Adapter placement mismatch")
    print("adapter parameters", sum(p.numel() for _, p in trainable), flush=True)
    return model.train(), [p for _, p in trainable]


def run(pilot):
    guard()
    data = examples()
    torch.manual_seed(SEED)
    rng = random.Random(SEED)
    guard()
    model, params = load()
    opt = torch.optim.AdamW(params, lr=.0001, weight_decay=0.0)
    guard()
    start = time.monotonic()
    step = updates = pending = epoch = 0
    losses = []
    norm = None
    order = list(range(len(data)))
    while pilot or epoch < 2:
        rng.shuffle(order)
        batch_order = order.copy()
        if pilot and epoch == 0:
            batch_order.insert(0, max(order, key=lambda i: data[i][0].numel()))
        epoch += 1
        for idx in batch_order:
            if step % 8 == 0:
                guard()
            ids, count, skill = data[idx]
            inputs = model.get_input_embeddings()(ids[:, :-1]).cuda()
            with torch.autocast("cuda", dtype=BF):
                logits = model(inputs_embeds=inputs, logits_to_keep=count, use_cache=False).logits
                loss = torch.nn.functional.cross_entropy(logits[0].float(), ids[0, -count:].cuda())
            value = loss.item()
            if not math.isfinite(value):
                raise FloatingPointError("Nonfinite loss")
            loss.backward()
            del loss, logits, inputs
            losses.append(value)
            pending += 1
            step += 1
            if pending == 8 or (not pilot and step == 2 * len(data)):
                for p in params:
                    p.grad.div_(pending)
                norm = torch.nn.utils.clip_grad_norm_(params, 1., error_if_nonfinite=True).item()
                opt.step()
                opt.zero_grad(set_to_none=True)
                updates += 1
                pending = 0
            torch.cuda.synchronize()
            elapsed = time.monotonic() - start
            stats = dict(epoch=epoch, step=step, updates=updates, seconds=elapsed, it_s=step/elapsed,
                         allocated_mib=torch.cuda.max_memory_allocated()/2**20,
                         reserved_mib=torch.cuda.max_memory_reserved()/2**20, loss=value,
                         mean20=sum(losses[-20:])/min(20, step), norm=norm, skill=skill, tokens=ids.numel())
            print(json.dumps(stats, allow_nan=False), flush=True)
            if pilot and elapsed >= 1800:
                if not updates or not any(p.detach().count_nonzero().item() for p in params[1::2]):
                    raise RuntimeError("No update")
                return
    guard()
    model.save_pretrained("adapter", safe_serialization=True, save_embedding_layers=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("pilot", "full"))
    run(parser.parse_args().mode == "pilot")
