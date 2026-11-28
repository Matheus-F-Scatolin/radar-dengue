"""Fine-tune a transformers DETR-family detector (D-FINE, DEIMv2, RT-DETRv2, LW-DETR) on the two-class UFMG set.

Data: out/alt/twoclass/ from make_twoclass.py (512 px tiles at 0.28 m/px; the class a tile's humans did not label is
pseudo-labelled by the product models). The model sees the tiles at 512 px, no resize, like the product.

Run (repo root):
    .venv/bin/python -I scanner/speed/alt/train_hf.py --model dfine_n --epochs 72 --batch 8
    .venv/bin/python -I scanner/speed/alt/train_hf.py --model dfine_n --smoke        # timing + memory only

--init coco (default) starts from the COCO checkpoint on the Hugging Face Hub (safetensors, about 15 MB for the N
sizes; the class head is re-initialised for 2 classes). --init random builds from config.json alone.
--drop-pseudo trains on human labels only (the partial-label baseline the pseudo labels are compared with).

Augmentation: random flips and 90-degree rotations (aerial tiles have no up), mild colour jitter. Optimiser AdamW,
backbone at 0.5x the learning rate, grad clip 0.1, cosine decay with a short warm-up. Validation after each epoch:
per-class precision and recall at IoU 0.5 and score 0.4, each class scored only on the tiles where humans labelled
it. Writes out/alt/runs/<model>/ (best/ with save_pretrained, log.jsonl, train_meta.json).
"""
import argparse
import json
import math
import random
import sys
import time
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
import common  # noqa: E402
import models  # noqa: E402

DATA = common.OUT / "alt" / "twoclass"
RUNS = common.OUT / "alt" / "runs"
HF_REPO = {
    "dfine_n": "ustc-community/dfine-nano-coco",
    "dfine_s": "ustc-community/dfine-small-coco",
    "deimv2_n": "harshaljanjani/DEIMv2_HGNetv2_N_COCO_Transformers",
    "deimv2_pico": "harshaljanjani/DEIMv2_HGNetv2_PICO_COCO_Transformers",
    "rtdetrv2_r18": "PekingU/rtdetr_v2_r18vd",
    "lwdetr_tiny": "AnnaZhang/lwdetr_tiny_60e_coco",
    "lwdetr_small": "AnnaZhang/lwdetr_small_60e_coco",
}
CLASSES = ["pool", "water_tank"]


class Tiles:
    def __init__(self, split, drop_pseudo=False, limit=None, augment=False, seed=0):
        d = json.loads((DATA / split / "_annotations.coco.json").read_text())
        cat = {c["id"]: CLASSES.index(c["name"]) for c in d["categories"]}
        anns = {}
        for a in d["annotations"]:
            if drop_pseudo and a.get("pseudo"):
                continue
            anns.setdefault(a["image_id"], []).append((cat[a["category_id"]], a["bbox"]))
        ims = d["images"]
        if limit:
            rng = random.Random(seed)
            ims = rng.sample(ims, min(limit, len(ims)))
        self.items = [(DATA / split / im["file_name"], anns.get(im["id"], []), im.get("labelled")) for im in ims]
        self.augment = augment

    def __len__(self):
        return len(self.items)

    def get(self, i, rng):
        path, anns, labelled = self.items[i]
        im = cv2.cvtColor(cv2.imread(str(path)), cv2.COLOR_BGR2RGB)
        H, W = im.shape[:2]
        b = np.array([a[1] for a in anns], np.float32).reshape(-1, 4)  # x, y, w, h
        c = np.array([a[0] for a in anns], np.int64)
        if self.augment:
            if rng.random() < 0.5:
                im = im[:, ::-1]
                b[:, 0] = W - b[:, 0] - b[:, 2]
            if rng.random() < 0.5:
                im = im[::-1]
                b[:, 1] = H - b[:, 1] - b[:, 3]
            if rng.random() < 0.5:  # transpose = rotate 90 + flip
                im = im.transpose(1, 0, 2)
                b = b[:, [1, 0, 3, 2]]
            if rng.random() < 0.5:
                f = rng.uniform(0.85, 1.15)
                im = np.clip(im.astype(np.float32) * f + rng.uniform(-12, 12), 0, 255).astype(np.uint8)
        im = np.ascontiguousarray(im)
        cxcywh = np.stack([(b[:, 0] + b[:, 2] / 2) / W, (b[:, 1] + b[:, 3] / 2) / H, b[:, 2] / W, b[:, 3] / H], 1)
        return im, c, cxcywh.reshape(-1, 4), labelled


def batch_tensors(samples, device):
    import torch
    x = torch.from_numpy(np.stack([s[0] for s in samples])).permute(0, 3, 1, 2).float().div_(255).to(device)
    labels = [dict(class_labels=torch.from_numpy(s[1]).to(device), boxes=torch.from_numpy(s[2]).float().to(device))
              for s in samples]
    return x, labels


def build_model(name, init, device):
    from transformers import AutoModelForObjectDetection
    id2label = dict(enumerate(CLASSES))
    if init == "coco":
        m = AutoModelForObjectDetection.from_pretrained(
            HF_REPO[name], num_labels=2, id2label=id2label, label2id={v: k for k, v in id2label.items()},
            ignore_mismatched_sizes=True, use_safetensors=True, cache_dir=str(common.OUT / "alt" / "hf_cache"))
        if getattr(m.config, "eval_size", None) is not None:
            m.config.eval_size = [512, 512]
        return m.to(device)
    return models.build(name, device, num_classes=2)["module"]


def iou_xyxy(a, b):
    x0, y0 = np.maximum(a[:, None, 0], b[None, :, 0]), np.maximum(a[:, None, 1], b[None, :, 1])
    x1, y1 = np.minimum(a[:, None, 2], b[None, :, 2]), np.minimum(a[:, None, 3], b[None, :, 3])
    inter = np.clip(x1 - x0, 0, None) * np.clip(y1 - y0, 0, None)
    aa = (a[:, 2] - a[:, 0]) * (a[:, 3] - a[:, 1])
    bb = (b[:, 2] - b[:, 0]) * (b[:, 3] - b[:, 1])
    return inter / (aa[:, None] + bb[None, :] - inter + 1e-9)


def evaluate(model, ds, device, threshold=0.4, batch=8):
    """Per-class P/R at IoU 0.5, each class only on tiles whose humans labelled it."""
    import torch
    model.eval()
    tp, npred, ngt = np.zeros(2), np.zeros(2), np.zeros(2)
    rng = random.Random(0)
    t0 = time.perf_counter()
    with torch.inference_mode():
        for i in range(0, len(ds), batch):
            samples = [ds.get(j, rng) for j in range(i, min(i + batch, len(ds)))]
            x, _ = batch_tensors(samples, device)
            out = model(pixel_values=x)
            logits, boxes = out.logits.sigmoid().float().cpu().numpy(), out.pred_boxes.float().cpu().numpy()
            for (im, c, gt, labelled), lg, bx in zip(samples, logits, boxes):
                H, W = im.shape[:2]
                k = CLASSES.index(labelled) if labelled in CLASSES else None
                if k is None:
                    continue
                sc = lg[:, k]
                sel = sc >= threshold
                pb = bx[sel]
                pb = np.stack([(pb[:, 0] - pb[:, 2] / 2) * W, (pb[:, 1] - pb[:, 3] / 2) * H,
                               (pb[:, 0] + pb[:, 2] / 2) * W, (pb[:, 1] + pb[:, 3] / 2) * H], 1)
                order = np.argsort(-sc[sel])
                pb = pb[order]
                g = gt[c == k]
                g = np.stack([(g[:, 0] - g[:, 2] / 2) * W, (g[:, 1] - g[:, 3] / 2) * H,
                              (g[:, 0] + g[:, 2] / 2) * W, (g[:, 1] + g[:, 3] / 2) * H], 1) if len(g) else \
                    np.zeros((0, 4))
                npred[k] += len(pb)
                ngt[k] += len(g)
                if len(pb) and len(g):
                    io = iou_xyxy(pb, g)
                    used = np.zeros(len(g), bool)
                    for r in range(len(pb)):
                        j = int(np.argmax(np.where(used, -1, io[r])))
                        if io[r, j] >= 0.5 and not used[j]:
                            used[j] = True
                            tp[k] += 1
    model.train()
    return {c: dict(precision=round(float(tp[k] / max(npred[k], 1)), 4), recall=round(float(tp[k] / max(ngt[k], 1)), 4),
                    pred=int(npred[k]), gt=int(ngt[k]), tp=int(tp[k])) for k, c in enumerate(CLASSES)} | \
        dict(seconds=round(time.perf_counter() - t0, 1), tiles=len(ds))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", required=True, choices=sorted(HF_REPO))
    ap.add_argument("--init", choices=["coco", "random"], default="coco")
    ap.add_argument("--epochs", type=int, default=72)
    ap.add_argument("--batch", type=int, default=8)
    ap.add_argument("--lr", type=float, default=4e-4)
    ap.add_argument("--wd", type=float, default=1e-4)
    ap.add_argument("--drop-pseudo", action="store_true")
    ap.add_argument("--train-limit", type=int)
    ap.add_argument("--valid-limit", type=int)
    ap.add_argument("--max-iters", type=int, help="stop after this many iterations (timing)")
    ap.add_argument("--smoke", action="store_true", help="1 epoch on 96 train tiles, valid on 32: time and memory")
    ap.add_argument("--device", default=None)
    ap.add_argument("--out")
    a = ap.parse_args()
    if a.smoke:
        a.epochs, a.train_limit, a.valid_limit = 1, a.train_limit or 96, a.valid_limit or 32
    import torch
    device = a.device or ("mps" if torch.backends.mps.is_available() else "cpu")
    torch.manual_seed(0)
    out = Path(a.out) if a.out else RUNS / (a.model + ("_smoke" if a.smoke else ""))
    out.mkdir(parents=True, exist_ok=True)
    train = Tiles("train", a.drop_pseudo, a.train_limit, augment=True)
    valid = Tiles("valid", False, a.valid_limit)
    t0 = time.perf_counter()
    model = build_model(a.model, a.init, device)
    load_s = time.perf_counter() - t0
    model.train()
    bb = [p for n, p in model.named_parameters() if "backbone" in n]
    rest = [p for n, p in model.named_parameters() if "backbone" not in n]
    opt = torch.optim.AdamW([dict(params=bb, lr=a.lr * 0.5), dict(params=rest, lr=a.lr)], weight_decay=a.wd)
    steps_per_epoch = math.ceil(len(train) / a.batch)
    total = steps_per_epoch * a.epochs
    warm = min(500, total // 10 + 1)
    sched = torch.optim.lr_scheduler.LambdaLR(
        opt, lambda s: min(1.0, (s + 1) / warm) * 0.5 * (1 + math.cos(math.pi * min(s, total) / total)))
    rng = random.Random(0)
    log = open(out / "log.jsonl", "a")
    it, best, iter_times, peak_mps = 0, -1.0, [], 0.0
    started = time.perf_counter()
    for ep in range(a.epochs):
        order = list(range(len(train)))
        rng.shuffle(order)
        for i in range(0, len(order), a.batch):
            t1 = time.perf_counter()
            x, labels = batch_tensors([train.get(j, rng) for j in order[i:i + a.batch]], device)
            outp = model(pixel_values=x, labels=labels)
            loss = outp.loss
            opt.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 0.1)
            opt.step()
            sched.step()
            lv = float(loss.detach())
            if device == "mps":
                torch.mps.synchronize()
                peak_mps = max(peak_mps, torch.mps.driver_allocated_memory() / 2 ** 20)
            iter_times.append(time.perf_counter() - t1)
            it += 1
            if it % 10 == 0 or it == 1:
                print(f"ep {ep} it {it}/{total} loss {lv:.3f} {iter_times[-1]:.2f} s/it "
                      f"mps {peak_mps:.0f} MB rss {common.peak_rss_mb()} MB", flush=True)
            if a.max_iters and it >= a.max_iters:
                break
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
            model.save_pretrained(out / "best")
        if a.max_iters and it >= a.max_iters:
            break
    its = iter_times[3:] or iter_times
    meta = dict(model=a.model, repo=HF_REPO[a.model], init=a.init, epochs_run=ep + 1, iters=it, batch=a.batch,
                lr=a.lr, drop_pseudo=a.drop_pseudo, train_tiles=len(train), valid_tiles=len(valid),
                load_s=round(load_s, 1), s_per_iter_median=round(float(np.median(its)), 3),
                s_per_epoch_full_train_est=round(float(np.median(its)) * math.ceil(
                    len(Tiles("train").items) / a.batch), 1),
                valid_eval_s=ev["seconds"], valid_eval_tiles=ev["tiles"],
                peak_mps_driver_mb=round(peak_mps), peak_rss_mb=common.peak_rss_mb(),
                minutes=round((time.perf_counter() - started) / 60, 2), best_mean_f1=best, device=device)
    (out / "train_meta.json").write_text(json.dumps(meta, indent=1))
    print(json.dumps(meta, indent=1))


if __name__ == "__main__":
    main()
