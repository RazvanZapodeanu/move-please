"""Crowd counting on a video frame with LWCC, on CPU.

Why density maps (LWCC: DM-Count, CSRNet) and not a person detector: in a dense crowd people
overlap and detectors miss most of them; a density map is trained exactly for that, and its
sum over a zone is the count in the zone. DM-Count trained on ShanghaiTech A (dense crowds) is
the default; CSRNet on ShanghaiTech B (sparser streets) is the fallback.

lwcc.LWCC.get_count() only accepts file paths, and frames are never written to disk, so we
preprocess the frame in memory exactly like lwcc.util.functions.load_image and call the model.
Speed measured on the demo laptop (12 threads): ~0.6 s per frame at 640 px, ~1.3 s at 960 px.
"""
import os

import cv2
import numpy as np
import torch

IMAGENET_MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
IMAGENET_STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)


class CrowdCounter:
    def __init__(self, model_name="DM-Count", weights="SHA", long_side=640, threads=None):
        from lwcc import LWCC  # imported here: loading lwcc pulls in torchvision

        torch.set_num_threads(threads or os.cpu_count() or 1)
        self.model = LWCC.load_model(model_name, weights)  # weights cached in <drive>:\.lwcc\weights
        self.model.eval()
        self.long_side = long_side

    def preprocess(self, bgr):
        h, w = bgr.shape[:2]
        f = self.long_side / max(h, w)
        img = cv2.resize(bgr, (int(round(w * f)), int(round(h * f))), interpolation=cv2.INTER_AREA)
        rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
        chw = ((rgb - IMAGENET_MEAN) / IMAGENET_STD).transpose(2, 0, 1)
        return torch.from_numpy(np.ascontiguousarray(chw)).unsqueeze(0)

    def density_map(self, bgr):
        """(h, w) float32 map, ~1/8 of the resized frame; its sum is the number of people."""
        with torch.inference_mode():
            out = self.model(self.preprocess(bgr))
        return out[0, 0].numpy().astype(np.float32)
