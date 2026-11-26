"""Builders for alternative detector architectures, for timing (random or COCO init) and for training.

Each builder returns a dict: module (nn.Module in eval mode on the device), res (input side in px), forward
(callable(x) -> raw outputs, x is a normalised float B x 3 x res x res tensor on the device), params, licence, note.

Architectures come from packages already in the worktree venv (rfdetr, transformers, yolox, ultralytics). The HF
architectures are built from the checkpoints' config.json only (downloaded to out/alt/hf_configs/), with random
weights: speed does not depend on the weights. Licences are of the code and of the COCO weights a later training
would start from.
"""
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SPEED = HERE.parent
sys.path.insert(0, str(SPEED))
import common  # noqa: E402

HF_CONFIGS = common.OUT / "alt" / "hf_configs"
os.environ.setdefault("YOLO_CONFIG_DIR", str(common.OUT / "alt" / "ultralytics_cfg"))
os.environ.setdefault("YOLO_OFFLINE", "1")

# name: (family, spec, res, licence, two_class_capable_note)
CANDIDATES = {
    # The product: RF-DETR Small, fine-tuned weights, one class per model (two models per scan).
    "rfdetr_small_512_ref": ("rfdetr_ckpt", "pools028", 512, "Apache-2.0 (code and Small/Nano/Medium weights)"),
    "rfdetr_small_384": ("rfdetr", "small", 384, "Apache-2.0"),
    "rfdetr_nano_512": ("rfdetr", "nano", 512, "Apache-2.0"),
    "rfdetr_nano_384": ("rfdetr", "nano", 384, "Apache-2.0"),
    "dfine_n": ("hf", "ustc-community_dfine-nano-coco", 512, "Apache-2.0 (D-FINE code and weights)"),
    "dfine_s": ("hf", "ustc-community_dfine-small-coco", 512, "Apache-2.0"),
    "deimv2_n": ("hf", "harshaljanjani_DEIMv2_HGNetv2_N_COCO_Transformers", 512,
                 "Apache-2.0 (DEIMv2 HGNetv2 variants; the S and larger use DINOv3, own licence)"),
    "deimv2_pico": ("hf", "harshaljanjani_DEIMv2_HGNetv2_PICO_COCO_Transformers", 512, "Apache-2.0"),
    "rtdetrv2_r18": ("hf", "PekingU_rtdetr_v2_r18vd", 512, "Apache-2.0"),
    "lwdetr_tiny": ("hf", "AnnaZhang_lwdetr_tiny_60e_coco", 512, "Apache-2.0"),
    "lwdetr_small": ("hf", "AnnaZhang_lwdetr_small_60e_coco", 512, "Apache-2.0"),
    "yolox_nano": ("yolox", (0.33, 0.25, True), 512, "Apache-2.0"),
    "yolox_tiny": ("yolox", (0.33, 0.375, False), 512, "Apache-2.0"),
    "yolox_s": ("yolox", (0.33, 0.50, False), 512, "Apache-2.0"),
    "yolox_nano_post": ("yolox_post", "nano", 512, "Apache-2.0"),
    "yolox_tiny_post": ("yolox_post", "tiny", 512, "Apache-2.0"),
    "yolo11n": ("ultra", "yolo11n.yaml", 512, "AGPL-3.0 (Ultralytics): reference only"),
    "yolo11s": ("ultra", "yolo11s.yaml", 512, "AGPL-3.0 (Ultralytics): reference only"),
    "yolov8n": ("ultra", "yolov8n.yaml", 512, "AGPL-3.0 (Ultralytics): reference only"),
    "yolov8n_p2": ("ultra", "yolov8n-p2.yaml", 512, "AGPL-3.0 (Ultralytics): reference only; stride-4 head"),
}


def n_params(m):
    return sum(p.numel() for p in m.parameters())


def build(name, device, num_classes=2, res=None):
    import torch
    fam, spec, r0, lic = CANDIDATES[name]
    res = res or r0
    note = ""
    if fam == "rfdetr_ckpt":
        import logging
        logging.getLogger("rf-detr").setLevel(logging.ERROR)
        import rfdetr
        run = common.SCANNER / "detector" / "runs" / spec
        w = rfdetr.from_checkpoint(str(run / "checkpoint_best_total.pth"))
        mod = w.model.model.to(device).eval()
        note = "product weights (pools028), raw module forward"
        fwd = mod
        keep = w
    elif fam == "rfdetr":
        import logging
        logging.getLogger("rf-detr").setLevel(logging.ERROR)
        import rfdetr
        cls = {"nano": rfdetr.RFDETRNano, "small": rfdetr.RFDETRSmall}[spec]
        w = cls(resolution=res, pretrain_weights=None, num_classes=num_classes, device=str(device))
        mod = w.model.model.to(device).eval()
        fwd = mod
        keep = w
        note = "random init (rfdetr, pretrain_weights=None)"
    elif fam == "hf":
        from transformers import AutoModelForObjectDetection
        from transformers.models.auto.configuration_auto import CONFIG_MAPPING
        raw = json.loads((HF_CONFIGS / f"{spec}.json").read_text())
        cfg = CONFIG_MAPPING[raw["model_type"]].from_dict(raw)
        cfg.id2label = {i: c for i, c in enumerate(common.CLASSES[:num_classes])}
        cfg.label2id = {c: i for i, c in cfg.id2label.items()}
        if getattr(cfg, "eval_size", None) is not None:
            cfg.eval_size = [res, res]
        mod = AutoModelForObjectDetection.from_config(cfg).to(device).eval()
        fwd = lambda x: mod(pixel_values=x)  # noqa: E731
        keep = None
        note = "random init from config.json (transformers)"
    elif fam == "yolox":
        from yolox.models import YOLOX, YOLOPAFPN, YOLOXHead
        d, wd, dw = spec
        inc = [256, 512, 1024]
        mod = YOLOX(YOLOPAFPN(d, wd, in_channels=inc, depthwise=dw),
                    YOLOXHead(num_classes, wd, in_channels=inc, depthwise=dw)).to(device).eval()
        # yolox 0.3.0 decode_outputs casts grids with .type('torch.mps.FloatTensor'), which MPS rejects; the decode
        # is a few elementwise ops on 5376 x 7 per image, so time the raw head output and decode outside.
        mod.head.decode_in_inference = False
        fwd = mod
        keep = None
        note = "random init (yolox 0.3.0); head decode off (MPS dtype bug), output needs decode + NMS"
    elif fam == "yolox_post":
        # The whole per-window cost with the MPS-patched head (alt/yolox_mps.py): decode, the 300 best boxes per
        # window (a busy tile has up to 95 tanks), copy to CPU, class-wise NMS. Random init gives scores near 1e-4,
        # so a threshold would leave nothing to suppress; top-300 stands in for a busy window.
        import sys as _sys
        _sys.path.insert(0, str(Path(__file__).resolve().parent))
        import torchvision
        import yolox_mps
        mod = yolox_mps.build(spec, num_classes).to(device).eval()
        mod.head.decode_in_inference = True

        def fwd(x, mod=mod):
            o = mod(x)
            sc, k = o[..., 5:].max(-1)
            sc = sc * o[..., 4]
            top = sc.topk(300, dim=1).indices
            o = torch.gather(o, 1, top[..., None].expand(-1, -1, o.shape[-1])).cpu()
            sc, k = torch.gather(sc, 1, top).cpu(), torch.gather(k, 1, top).cpu()
            for oi, si, ki in zip(o, sc, k):
                b = torch.cat([oi[:, :2] - oi[:, 2:4] / 2, oi[:, :2] + oi[:, 2:4] / 2], 1)
                torchvision.ops.batched_nms(b, si, ki, 0.5)
            return o
        keep = None
        note = "random init, MPS-patched head with decode + top-300 + CPU class-wise NMS (the full per-window cost)"
    elif fam == "ultra":
        from ultralytics.nn.tasks import DetectionModel
        mod = DetectionModel(spec, nc=num_classes, verbose=False).to(device).eval()
        fwd = mod
        keep = None
        note = "random init from yaml (ultralytics); output needs NMS"
    else:
        raise ValueError(fam)
    return dict(module=mod, forward=fwd, res=res, params=n_params(mod), licence=lic, note=note, keep=keep,
                family=fam)


def windows(n, tile, overlap):
    """Windows per side, the same starts() arithmetic as infer.py."""
    if n <= tile:
        return 1
    s = list(range(0, n - tile + 1, tile - overlap))
    if s[-1] != n - tile:
        s.append(n - tile)
    return len(s)
