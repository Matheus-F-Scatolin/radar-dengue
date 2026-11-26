"""Fine-tune a two-class YOLOX (nano, tiny or s; Apache-2.0) on the pseudo-labelled UFMG set, on MPS.

Data: out/alt/twoclass/ (make_twoclass.py), 512 px tiles at 0.28 m/px, no resize. YOLOX's own loss (IoU + objectness
+ class BCE, SimOTA assignment, L1 in the last epochs), our loop: SGD momentum 0.9, nesterov, lr 0.01 * batch / 64,
weight decay 5e-4, cosine with warm-up, flips and 90-degree rotations (no mosaic or mixup: the tiles are already
crops of a larger image, and mosaic would cut tiny tanks). Input is RGB 0-255, as YOLOX expects (legacy=False).

Run (repo root):
    .venv/bin/python -I scanner/speed/alt/train_yolox.py --size tiny --epochs 150 --batch 16 --coco PATH.pth
    .venv/bin/python -I scanner/speed/alt/train_yolox.py --size tiny --smoke          # timing + memory only

--coco loads the COCO checkpoint (alt/yolox_mps.py WEIGHTS lists the release URLs; download it yourself to
out/alt/weights/). Without it the model starts from random init (only good for the smoke run). Validation each
epoch: per-class P/R at IoU 0.5 and score 0.4, each class on the tiles where humans labelled it (train_hf.evaluate's
rule). Writes out/alt/runs/yolox_<size>/ (best.pt, log.jsonl, train_meta.json).
"""
import argparse
import json
import math
import random
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
import common  # noqa: E402
import train_hf  # noqa: E402  (Tiles, iou_xyxy)
import yolox_mps  # noqa: E402

CLASSES = train_hf.CLASSES


def yolox_batch(samples, device, max_obj=120):
    import torch
    x = torch.from_numpy(np.stack([s[0] for s in samples])).permute(0, 3, 1, 2).float().to(device)
    lab = np.zeros((len(samples), max_obj, 5), np.float32)
    for i, (im, c, cxcywh, _) in enumerate(samples):
        H, W = im.shape[:2]
        n = min(len(c), max_obj)
        lab[i, :n, 0] = c[:n]
        lab[i, :n, 1:] = cxcywh[:n] * [W, H, W, H]
    return x, torch.from_numpy(lab).to(device)


def evaluate(model, ds, device, threshold=0.4, batch=8):
    import torch
    model.eval()
    model.head.decode_in_inference = True
    tp, npred, ngt = np.zeros(2), np.zeros(2), np.zeros(2)
    rng = random.Random(0)
    t0 = time.perf_counter()
    with torch.inference_mode():
        for i in range(0, len(ds), batch):
            samples = [ds.get(j, rng) for j in range(i, min(i + batch, len(ds)))]
            x, _ = yolox_batch(samples, device)
            for (im, c, gt, labelled), (xyxy, sc, k) in zip(samples, yolox_mps.postprocess(model(x), threshold)):
                if labelled not in CLASSES:
                    continue
                kk = CLASSES.index(labelled)
                pb = xyxy[k == kk][np.argsort(-sc[k == kk])]
                H, W = im.shape[:2]
                g = gt[c == kk] * [W, H, W, H]
                g = np.stack([g[:, 0] - g[:, 2] / 2, g[:, 1] - g[:, 3] / 2, g[:, 0] + g[:, 2] / 2,
                              g[:, 1] + g[:, 3] / 2], 1) if len(g) else np.zeros((0, 4))
                npred[kk] += len(pb)
                ngt[kk] += len(g)
                if len(pb) and len(g):
                    io = train_hf.iou_xyxy(pb, g)
                    used = np.zeros(len(g), bool)
                    for r in range(len(pb)):
                        j = int(np.argmax(np.where(used, -1, io[r])))
                        if io[r, j] >= 0.5 and not used[j]:
                            used[j] = True
                            tp[kk] += 1
    model.train()
    return {c: dict(precision=round(float(tp[k] / max(npred[k], 1)), 4), recall=round(float(tp[k] / max(ngt[k], 1)), 4),
                    pred=int(npred[k]), gt=int(ngt[k]), tp=int(tp[k])) for k, c in enumerate(CLASSES)} | \
        dict(seconds=round(time.perf_counter() - t0, 1), tiles=len(ds))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--size", choices=sorted(yolox_mps.SIZES), default="tiny")
    ap.add_argument("--coco", help="COCO checkpoint .pth (yolox_mps.WEIGHTS)")
    ap.add_argument("--epochs", type=int, default=150)
    ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--lr", type=float, default=None, help="default 0.01 * batch / 64")
    ap.add_argument("--l1-last", type=int, default=15, help="epochs at the end with the L1 loss on (YOLOX's recipe)")
    ap.add_argument("--drop-pseudo", action="store_true")
    ap.add_argument("--train-limit", type=int)
    ap.add_argument("--valid-limit", type=int)
    ap.add_argument("--smoke", action="store_true", help="1 epoch on 96 train tiles, valid on 32")
    ap.add_argument("--out")
    a = ap.parse_args()
    if a.smoke:
        a.epochs, a.train_limit, a.valid_limit = 1, a.train_limit or 96, a.valid_limit or 32
    import torch
    device = "mps" if torch.backends.mps.is_available() else "cpu"
    torch.manual_seed(0)
    out = Path(a.out) if a.out else train_hf.RUNS / (f"yolox_{a.size}" + ("_smoke" if a.smoke else ""))
    out.mkdir(parents=True, exist_ok=True)
    train = train_hf.Tiles("train", a.drop_pseudo, a.train_limit, augment=True)
    valid = train_hf.Tiles("valid", False, a.valid_limit)
    model = yolox_mps.build(a.size)
    loaded = yolox_mps.load_coco(model, a.coco) if a.coco else None
    model = model.to(device).train()
    lr = a.lr or 0.01 * a.batch / 64
    decay, no_decay = [], []
    for n, p in model.named_parameters():
        (no_decay if p.ndim <= 1 else decay).append(p)
    opt = torch.optim.SGD([dict(params=decay, weight_decay=5e-4), dict(params=no_decay, weight_decay=0)],
                          lr=lr, momentum=0.9, nesterov=True)
    spe = math.ceil(len(train) / a.batch)
    total = spe * a.epochs
    warm = min(spe * 5, total // 10 + 1)
    sched = torch.optim.lr_scheduler.LambdaLR(
        opt, lambda s: min(1.0, (s + 1) / warm) * (0.05 + 0.95 * 0.5 * (1 + math.cos(math.pi * min(s, total) / total))))
    rng = random.Random(0)
    log = open(out / "log.jsonl", "a")
    it, best, times, peak = 0, -1.0, [], 0.0
    started = time.perf_counter()
    for ep in range(a.epochs):
        model.head.use_l1 = ep >= a.epochs - a.l1_last
        order = list(range(len(train)))
        rng.shuffle(order)
        for i in range(0, len(order), a.batch):
            t1 = time.perf_counter()
            x, lab = yolox_batch([train.get(j, rng) for j in order[i:i + a.batch]], device)
            losses = model(x, lab)
            loss = losses["total_loss"]
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step()
            sched.step()
            lv = float(loss.detach())
            if device == "mps":
                torch.mps.synchronize()
                peak = max(peak, torch.mps.driver_allocated_memory() / 2 ** 20)
            times.append(time.perf_counter() - t1)
            it += 1
            if it % 10 == 0 or it == 1:
                print(f"ep {ep} it {it}/{total} loss {lv:.3f} {times[-1]:.2f} s/it mps {peak:.0f} MB "
                      f"rss {common.peak_rss_mb()} MB", flush=True)
        ev = evaluate(model, valid, device)
        f1 = np.mean([2 * ev[c]["precision"] * ev[c]["recall"] / max(ev[c]["precision"] + ev[c]["recall"], 1e-9)
                      for c in CLASSES])
        rec = dict(epoch=ep, iters=it, loss=lv, valid=ev, mean_f1=round(float(f1), 4),
                   minutes=round((time.perf_counter() - started) / 60, 2))
        log.write(json.dumps(rec) + "\n")
        log.flush()
        print(json.dumps(rec), flush=True)
        if f1 > best and not a.smoke:
            best = f1
            torch.save(dict(model=model.state_dict(), size=a.size, classes=CLASSES), out / "best.pt")
    its = times[3:] or times
    n_full = len(train_hf.Tiles("train").items)
    meta = dict(model=f"yolox_{a.size}", coco_init=a.coco, coco_tensors_loaded=loaded, epochs_run=a.epochs,
                iters=it, batch=a.batch, lr=lr, train_tiles=len(train), s_per_iter_median=round(float(np.median(its)), 3),
                s_per_epoch_full_train_est=round(float(np.median(its)) * math.ceil(n_full / a.batch), 1),
                valid_eval_s=ev["seconds"], valid_eval_tiles=ev["tiles"], peak_mps_driver_mb=round(peak),
                peak_rss_mb=common.peak_rss_mb(), minutes=round((time.perf_counter() - started) / 60, 2),
                best_mean_f1=best, device=device)
    (out / "train_meta.json").write_text(json.dumps(meta, indent=1))
    print(json.dumps(meta, indent=1))


if __name__ == "__main__":
    main()
