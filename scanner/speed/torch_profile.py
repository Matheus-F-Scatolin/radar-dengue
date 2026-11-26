"""Where the forward pass spends its time, per sub-module, for the source fp32 model and the fp16 snapshot.

Run (repo root):
    .venv/bin/python -I scanner/speed/torch_profile.py [--loc vendanova_bh] [--n 64] [--batch 8] [--rounds 3]

Forward pre/post hooks synchronise MPS and time: backbone encoder (DINOv2 windowed ViT-S), backbone projector,
transformer (two-stage encoder output + 3 decoder layers), and the heads (rest). Also reports the attention
implementation the backbone uses. Hooks add syncs, so the total is a little above an unhooked pass. Writes
out/torch_profile.json.
"""
import argparse
import logging
import statistics as st
import sys
import time
from collections import defaultdict
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))  # -I drops the script folder
import common  # noqa: E402
from torch_explore import cut  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--loc", default="vendanova_bh")
    ap.add_argument("--n", type=int, default=64)
    ap.add_argument("--batch", type=int, default=8)
    ap.add_argument("--rounds", type=int, default=3)
    a = ap.parse_args()
    import torch
    import rfdetr
    logging.getLogger("rf-detr").setLevel(logging.ERROR)
    ck = common.DETECTOR_RUNS[0] / "checkpoint_best_total.pth"
    crops = cut(common.load_mosaic(a.loc)["im"], a.n)
    B = a.batch
    batches = [crops[i:i + B] for i in range(0, len(crops), B)]
    mean = torch.tensor([0.485, 0.456, 0.406], device="mps").view(1, 3, 1, 1)
    std = torch.tensor([0.229, 0.224, 0.225], device="mps").view(1, 3, 1, 1)
    xs = [((torch.from_numpy(np.stack(b)).to("mps").permute(0, 3, 1, 2).float() / 255) - mean) / std for b in batches]

    rec = {}
    for label in ("source_fp32", "snapshot_fp32", "snapshot_fp16"):
        src = rfdetr.from_checkpoint(str(ck))
        src.predict([crops[0]], threshold=0.4)
        if label == "source_fp32":
            net, dt = src.model.model.eval(), torch.float32
        else:
            dt = torch.float16 if label.endswith("fp16") else torch.float32
            net = src.inference(compile=False, dtype=dt)._native_model.model.inference_model
        enc = net.backbone[0].encoder
        attn_impl = getattr(getattr(enc, "encoder", enc), "config", None)
        attn_impl = getattr(attn_impl, "_attn_implementation", None) if attn_impl is not None else None
        parts = {"backbone.encoder (ViT-S)": net.backbone[0].encoder, "backbone.projector": net.backbone[0].projector,
                 "transformer": net.transformer}
        T = defaultdict(float)
        t0s = {}

        def pre(name):
            def f(mod, inp):
                torch.mps.synchronize()
                t0s[name] = time.perf_counter()
            return f

        def post(name):
            def f(mod, inp, out):
                torch.mps.synchronize()
                T[name] += time.perf_counter() - t0s[name]
            return f
        hs = []
        for n, mod in parts.items():
            hs.append(mod.register_forward_pre_hook(pre(n)))
            hs.append(mod.register_forward_hook(post(n)))
        totals = []
        with torch.inference_mode():
            for x in xs[:1]:
                net(x.to(dt))
            T.clear()
            for _ in range(a.rounds):
                torch.mps.synchronize()
                t0 = time.perf_counter()
                for x in xs:
                    net(x.to(dt))
                torch.mps.synchronize()
                totals.append(time.perf_counter() - t0)
        for h in hs:
            h.remove()
        nwin = a.rounds * len(crops)
        tot = sum(totals)
        d = {k: round(1000 * v / nwin, 2) for k, v in T.items()}
        d["rest (heads, glue)"] = round(1000 * (tot - sum(T.values())) / nwin, 2)
        d["total"] = round(1000 * tot / nwin, 2)
        rec[label] = dict(ms_per_window=d, attn_implementation=attn_impl,
                          share={k: round(v / d["total"], 3) for k, v in d.items() if k != "total"})
        print(label, attn_impl, d, flush=True)
        del net, src
        common.free_variant(None)
    common.dump(common.OUT / "torch_profile.json", rec)


if __name__ == "__main__":
    main()
