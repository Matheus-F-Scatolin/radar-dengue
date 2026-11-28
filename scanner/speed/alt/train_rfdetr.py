"""Train one two-class RF-DETR (Nano or Small) on the pseudo-labelled UFMG set, or time a smoke run.

One two-class model replaces the product's two one-class Small models (pools028, tanks028): one forward pass per
window instead of two. Data: out/alt/twoclass/ (make_twoclass.py). The run folder it writes is what
scanner/detector/infer.py reads (checkpoint_best_total.pth + detector_meta.json), so the harness can score it with
`accuracy.py --variant baseline:runs=["<run dir>"]` (the baseline variant accepts runs).

Run (repo root):
    .venv/bin/python -I scanner/speed/alt/train_rfdetr.py --model small --epochs 30          # full
    .venv/bin/python -I scanner/speed/alt/train_rfdetr.py --model nano --smoke               # 1 epoch, 96 tiles

Full runs start from the COCO checkpoint rfdetr downloads (rf-detr-small.pth is cached in ~/.roboflow/models;
rf-detr-nano.pth is not yet). --smoke uses --init random so nothing is downloaded: it measures time and memory only.
Training settings follow the product runs (scanner/detector/README.md): batch 1, accum 16, multi-scale off,
lr 1e-4, workers 0 (16 GB Mac). A thread samples RSS and MPS driver memory every 0.5 s for the peak.
"""
import argparse
import json
import os
import random
import shutil
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import common  # noqa: E402

DATA = common.OUT / "alt" / "twoclass"
RUNS = common.OUT / "alt" / "runs"


def subset(n_train, n_valid, n_test, seed=0):
    """A smaller copy of the two-class set (symlinked tiles) for smoke runs."""
    dst = common.OUT / "alt" / f"twoclass_sub{n_train}"
    if dst.exists():
        shutil.rmtree(dst)
    rng = random.Random(seed)
    for sp, n in (("train", n_train), ("valid", n_valid), ("test", n_test)):
        d = json.loads((DATA / sp / "_annotations.coco.json").read_text())
        ims = rng.sample(d["images"], min(n, len(d["images"])))
        keep = {im["id"] for im in ims}
        d["images"] = ims
        d["annotations"] = [a for a in d["annotations"] if a["image_id"] in keep]
        (dst / sp).mkdir(parents=True)
        for im in ims:
            os.symlink((DATA / sp / im["file_name"]).resolve(), dst / sp / im["file_name"])
        (dst / sp / "_annotations.coco.json").write_text(json.dumps(d))
    shutil.copy(DATA / "detector_meta.json", dst / "detector_meta.json")
    return dst


class MemSampler(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True)
        self.peak_rss = 0.0
        self.peak_mps = 0.0
        self.stop = False

    def run(self):
        import psutil
        import torch
        p = psutil.Process()
        while not self.stop:
            try:
                rss = p.memory_info().rss + sum(c.memory_info().rss for c in p.children(recursive=True))
                self.peak_rss = max(self.peak_rss, rss / 2 ** 20)
                if torch.backends.mps.is_available():
                    self.peak_mps = max(self.peak_mps, torch.mps.driver_allocated_memory() / 2 ** 20)
            except Exception:
                pass
            time.sleep(0.5)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", choices=["nano", "small"], default="small")
    ap.add_argument("--resolution", type=int, default=512)
    ap.add_argument("--epochs", type=int, default=30)
    ap.add_argument("--batch", type=int, default=1)
    ap.add_argument("--accum", type=int, default=16)
    ap.add_argument("--lr", type=float, default=1e-4)
    ap.add_argument("--init", choices=["coco", "random"], default="coco")
    ap.add_argument("--smoke", action="store_true", help="1 epoch on 96 train / 32 valid / 32 test tiles, random init")
    ap.add_argument("--out")
    a = ap.parse_args()
    os.environ.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")
    import logging
    import rfdetr
    logging.getLogger("rf-detr").setLevel(logging.WARNING)
    data = DATA
    if a.smoke:
        a.epochs, a.init = 1, "random"
        data = subset(96, 32, 32)
    out = Path(a.out) if a.out else RUNS / (f"rfdetr_{a.model}{a.resolution}_2cls" + ("_smoke" if a.smoke else ""))
    out.mkdir(parents=True, exist_ok=True)
    cls = {"nano": rfdetr.RFDETRNano, "small": rfdetr.RFDETRSmall}[a.model]
    kw = dict(resolution=a.resolution)
    if a.init == "random":
        kw["pretrain_weights"] = None
    model = cls(**kw)
    mem = MemSampler()
    mem.start()
    t0 = time.perf_counter()
    model.train(dataset_dir=str(data), epochs=a.epochs, batch_size=a.batch, grad_accum_steps=a.accum, lr=a.lr,
                output_dir=str(out), run_test=True, progress_bar="tqdm", num_workers=0, multi_scale="off",
                expanded_scales=False)
    secs = time.perf_counter() - t0
    mem.stop = True
    meta = json.loads((data / "detector_meta.json").read_text())
    n_train = len(json.loads((data / "train" / "_annotations.coco.json").read_text())["images"])
    n_full = len(json.loads((DATA / "train" / "_annotations.coco.json").read_text())["images"])
    meta.update(model=a.model, resolution=a.resolution, checkpoint="checkpoint_best_total.pth", epochs=a.epochs,
                batch=a.batch, accum=a.accum, lr=a.lr, init=a.init, multi_scale=False,
                rfdetr_version=getattr(rfdetr, "__version__", None), train_minutes=round(secs / 60, 2),
                train_tiles=n_train, peak_rss_mb=round(mem.peak_rss), peak_mps_driver_mb=round(mem.peak_mps),
                est_minutes_per_full_epoch=round(secs / 60 / a.epochs * n_full / n_train, 2) if a.smoke else None,
                note="smoke: includes valid+test eval on 32 tiles each; estimate scales the whole run by tile count"
                if a.smoke else "")
    (out / "detector_meta.json").write_text(json.dumps(meta, indent=1))
    print(json.dumps({k: meta[k] for k in ("model", "train_minutes", "train_tiles", "peak_rss_mb",
                                          "peak_mps_driver_mb", "est_minutes_per_full_epoch")}, indent=1))


if __name__ == "__main__":
    main()
