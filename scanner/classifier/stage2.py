"""Second stage for scan.py: classify each colour-detector candidate from a 24 m crop.

Frozen RemoteCLIP ViT-B/32 image embedding, then the logistic regression in model.json (trained on the
five-city eval set; the training scripts are in git history at ab09525; see README.md). Classes: pool,
water_tank, tarp, not_a_target.

    from classifier.stage2 import load
    clf = load()                      # raises if torch, open_clip or the weights are missing
    clf.classify(im_bgr, [(px, py), ...], mpp)  -> [(label, p, p_target), ...]

The crop must match the training crops exactly (scanner/eval/common.crop with mark=False, out_px=224):
same size in metres, same zero padding at the mosaic edge, same cubic resize.
"""
import json
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
MODEL = HERE / "model.json"
_LOADED = None


def crop(im, px, py, size_m, mpp, out_px):
    """Same as scanner/eval/common.crop(..., mark=False)."""
    half = int(size_m / mpp / 2)
    y0, x0 = py - half, px - half
    c = im[max(0, y0):py + half, max(0, x0):px + half]
    top, left = max(0, -y0), max(0, -x0)
    c = cv2.copyMakeBorder(c, top, max(0, 2 * half - c.shape[0] - top), left, max(0, 2 * half - c.shape[1] - left),
                           cv2.BORDER_CONSTANT)
    return cv2.resize(c, (out_px, out_px), interpolation=cv2.INTER_CUBIC)


class Stage2:
    def __init__(self, spec_path=MODEL):
        import open_clip
        import torch
        from huggingface_hub import hf_hub_download

        s = json.loads(Path(spec_path).read_text())
        self.spec, self.model_id, self.classes = s, s["model_id"], s["classes"]
        self.size_m, self.out_px = s["crop"]["size_m"], s["crop"]["out_px"]
        self.mean, self.scale = np.array(s["scaler_mean"]), np.array(s["scaler_scale"])
        self.coef, self.intercept = np.array(s["coef"]), np.array(s["intercept"])
        self.torch = torch
        self.dev = "mps" if torch.backends.mps.is_available() else "cpu"
        b = s["backbone"]
        ck = hf_hub_download(b["hf_repo"], b["hf_file"])
        m = open_clip.create_model(b["open_clip_arch"])
        m.load_state_dict(torch.load(ck, map_location="cpu"))
        self.net = m.eval().to(self.dev)
        self.img_mean = torch.tensor(s["crop"]["mean"]).view(1, 3, 1, 1)
        self.img_std = torch.tensor(s["crop"]["std"]).view(1, 3, 1, 1)

    def embed(self, crops_rgb, batch=32):
        out = []
        with self.torch.no_grad():
            for i in range(0, len(crops_rgb), batch):
                x = self.torch.from_numpy(np.stack(crops_rgb[i:i + batch])).permute(0, 3, 1, 2).float() / 255
                x = ((x - self.img_mean) / self.img_std).to(self.dev)
                out.append(self.net.encode_image(x).float().cpu().numpy())
        return np.concatenate(out) if out else np.zeros((0, len(self.mean)))

    def proba(self, X):
        X = X / np.linalg.norm(X, axis=1, keepdims=True)
        X = (X - self.mean) / self.scale
        z = X @ self.coef.T + self.intercept
        z = np.exp(z - z.max(1, keepdims=True))
        return z / z.sum(1, keepdims=True)

    def classify(self, im_bgr, points, mpp):
        """points: [(px, py)] in mosaic pixels. Returns [(label, p of that label, p_target)], where p_target is
        1 - P(not_a_target)."""
        crops = [cv2.cvtColor(crop(im_bgr, int(round(px)), int(round(py)), self.size_m, mpp, self.out_px),
                              cv2.COLOR_BGR2RGB) for px, py in points]
        P = self.proba(self.embed(crops))
        nat = self.classes.index("not_a_target")
        return [(self.classes[int(i)], round(float(p[i]), 3), round(1 - float(p[nat]), 3))
                for p, i in zip(P, P.argmax(1))]


def load():
    """The model, loaded once per process (the API scans many times)."""
    global _LOADED
    if _LOADED is None:
        _LOADED = Stage2()
    return _LOADED
