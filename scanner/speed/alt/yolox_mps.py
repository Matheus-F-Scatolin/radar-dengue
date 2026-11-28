"""YOLOX (Megvii, Apache-2.0, pip `yolox` 0.3.0) built and patched for MPS.

yolox 0.3.0 casts its anchor grids with `.type(x.type())`, a legacy type string ('torch.mps.FloatTensor') that MPS
rejects, in the training path (get_output_and_grid), the SimOTA IoU (bboxes_iou), the IoU loss (IOUloss) and the inference decode
(decode_outputs). The patch
casts with `.to(dtype, device)` instead; nothing else changes. Its SimOTA assignment has a CPU fallback that calls
.cuda(): it only runs after an out-of-memory error, which we do not catch.
"""
import torch
from yolox.models import YOLOX, YOLOPAFPN, YOLOXHead
from yolox.utils import meshgrid
import yolox.models.yolo_head as _yolo_head
from yolox.models.losses import IOUloss

SIZES = {"nano": (0.33, 0.25, True), "tiny": (0.33, 0.375, False), "s": (0.33, 0.50, False)}
WEIGHTS = {  # COCO checkpoints from the YOLOX GitHub release 0.1.1rc0 (Apache-2.0)
    "nano": "https://github.com/Megvii-BaseDetection/YOLOX/releases/download/0.1.1rc0/yolox_nano.pth",
    "tiny": "https://github.com/Megvii-BaseDetection/YOLOX/releases/download/0.1.1rc0/yolox_tiny.pth",
    "s": "https://github.com/Megvii-BaseDetection/YOLOX/releases/download/0.1.1rc0/yolox_s.pth",
}


def _get_output_and_grid(self, output, k, stride, dtype):
    grid = self.grids[k]
    batch_size = output.shape[0]
    n_ch = 5 + self.num_classes
    hsize, wsize = output.shape[-2:]
    if grid.shape[2:4] != output.shape[2:4] or grid.device != output.device:
        yv, xv = meshgrid([torch.arange(hsize), torch.arange(wsize)])
        grid = torch.stack((xv, yv), 2).view(1, 1, hsize, wsize, 2).to(output.device, output.dtype)
        self.grids[k] = grid
    output = output.view(batch_size, self.n_anchors, n_ch, hsize, wsize)
    output = output.permute(0, 1, 3, 4, 2).reshape(batch_size, self.n_anchors * hsize * wsize, -1)
    grid = grid.view(1, -1, 2)
    output[..., :2] = (output[..., :2] + grid) * stride
    output[..., 2:4] = torch.exp(output[..., 2:4]) * stride
    return output, grid


def _decode_outputs(self, outputs, dtype):
    grids, strides = [], []
    for (hsize, wsize), stride in zip(self.hw, self.strides):
        yv, xv = meshgrid([torch.arange(hsize), torch.arange(wsize)])
        grid = torch.stack((xv, yv), 2).view(1, -1, 2)
        grids.append(grid)
        strides.append(torch.full((*grid.shape[:2], 1), stride))
    grids = torch.cat(grids, dim=1).to(outputs.device, outputs.dtype)
    strides = torch.cat(strides, dim=1).to(outputs.device, outputs.dtype)
    outputs[..., :2] = (outputs[..., :2] + grids) * strides
    outputs[..., 2:4] = torch.exp(outputs[..., 2:4]) * strides
    return outputs


def _bboxes_iou(bboxes_a, bboxes_b, xyxy=True):
    if xyxy:
        tl = torch.max(bboxes_a[:, None, :2], bboxes_b[:, :2])
        br = torch.min(bboxes_a[:, None, 2:], bboxes_b[:, 2:])
        area_a = torch.prod(bboxes_a[:, 2:] - bboxes_a[:, :2], 1)
        area_b = torch.prod(bboxes_b[:, 2:] - bboxes_b[:, :2], 1)
    else:
        tl = torch.max(bboxes_a[:, None, :2] - bboxes_a[:, None, 2:] / 2, bboxes_b[:, :2] - bboxes_b[:, 2:] / 2)
        br = torch.min(bboxes_a[:, None, :2] + bboxes_a[:, None, 2:] / 2, bboxes_b[:, :2] + bboxes_b[:, 2:] / 2)
        area_a = torch.prod(bboxes_a[:, 2:], 1)
        area_b = torch.prod(bboxes_b[:, 2:], 1)
    en = (tl < br).to(tl.dtype).prod(dim=2)
    area_i = torch.prod(br - tl, 2) * en
    return area_i / (area_a[:, None] + area_b - area_i)


YOLOXHead.get_output_and_grid = _get_output_and_grid
YOLOXHead.decode_outputs = _decode_outputs
_yolo_head.bboxes_iou = _bboxes_iou  # the SimOTA assignment's IoU (yolox.utils.boxes) has the same .type() cast


def _iou_loss_forward(self, pred, target):
    """yolox.models.losses.IOUloss.forward with the cast fixed (loss_type 'iou', the default YOLOXHead uses)."""
    pred, target = pred.view(-1, 4), target.view(-1, 4)
    tl = torch.max(pred[:, :2] - pred[:, 2:] / 2, target[:, :2] - target[:, 2:] / 2)
    br = torch.min(pred[:, :2] + pred[:, 2:] / 2, target[:, :2] + target[:, 2:] / 2)
    area_p, area_g = torch.prod(pred[:, 2:], 1), torch.prod(target[:, 2:], 1)
    area_i = torch.prod(br - tl, 1) * (tl < br).to(tl.dtype).prod(dim=1)
    iou = area_i / (area_p + area_g - area_i + 1e-16)
    assert self.loss_type == "iou"
    loss = 1 - iou ** 2
    return loss.mean() if self.reduction == "mean" else loss.sum() if self.reduction == "sum" else loss


IOUloss.forward = _iou_loss_forward


def build(size, num_classes=2):
    d, w, dw = SIZES[size]
    inc = [256, 512, 1024]
    m = YOLOX(YOLOPAFPN(d, w, in_channels=inc, depthwise=dw), YOLOXHead(num_classes, w, in_channels=inc, depthwise=dw))
    for mod in m.modules():  # YOLOX's init: BN eps/momentum and the prior on the class/objectness biases
        if isinstance(mod, torch.nn.BatchNorm2d):
            mod.eps, mod.momentum = 1e-3, 0.03
    m.head.initialize_biases(1e-2)
    return m


def load_coco(m, path):
    """COCO weights except the class head (80 classes there)."""
    sd = torch.load(path, map_location="cpu", weights_only=True)
    sd = sd.get("model", sd)
    own = m.state_dict()
    keep = {k: v for k, v in sd.items() if k in own and own[k].shape == v.shape}
    m.load_state_dict(keep, strict=False)
    return len(keep), len(own)


def postprocess(out, threshold=0.4, iou=0.5):
    """Decoded head output [B, N, 5 + C] (cx, cy, w, h, obj, cls...) -> per image (xyxy, score, class) on CPU,
    class-wise NMS (torchvision)."""
    import torchvision
    res = []
    out = out.float()
    for o in out:
        cls_conf, cls = o[:, 5:].max(1)
        score = o[:, 4] * cls_conf
        sel = score >= threshold
        o, score, cls = o[sel], score[sel], cls[sel]
        xyxy = torch.stack([o[:, 0] - o[:, 2] / 2, o[:, 1] - o[:, 3] / 2, o[:, 0] + o[:, 2] / 2,
                            o[:, 1] + o[:, 3] / 2], 1)
        xyxy, score, cls = xyxy.cpu(), score.cpu(), cls.cpu()
        k = torchvision.ops.batched_nms(xyxy, score, cls, iou)
        res.append((xyxy[k].numpy(), score[k].numpy(), cls[k].numpy()))
    return res
