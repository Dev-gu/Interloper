"""How far away everything in a picture is, in metres: Depth Anything 3, metric, large (ByteDance Seed, Apache 2.0).

Its own program is fetched next to the model, see fetch.py. Only the two parts of it that are needed are loaded here, so none of what the rest wants has to be installed.
"""
import importlib.machinery
import json
import os
import sys
import types

import numpy as np


def parts(root):
    """The two classes that make up the network, without the package around them."""
    home = os.path.join(root, "code_depth3", "src", "depth_anything_3")
    if "addict" not in sys.modules:  # a dictionary whose entries are also attributes, that is all it is wanted for
        class Dict(dict):
            __getattr__, __setattr__ = dict.get, dict.__setitem__
        sys.modules["addict"] = types.ModuleType("addict")
        sys.modules["addict"].Dict = Dict
    for name, at in (("depth_anything_3", home), ("depth_anything_3.model", os.path.join(home, "model"))):
        if name not in sys.modules:
            m = types.ModuleType(name)
            m.__path__, m.__spec__ = [at], importlib.machinery.ModuleSpec(name, None, is_package=True)
            sys.modules[name] = m
    from depth_anything_3.model.dinov2.dinov2 import DinoV2
    from depth_anything_3.model.dpt import DPT
    return DinoV2, DPT


def network(root, dev, long=896):
    """A function from a picture (blue, green, red) and its lens in picture widths to metres straight ahead, a bit smaller than the picture."""
    import cv2
    import torch
    from safetensors.torch import load_file
    DinoV2, DPT = parts(root)
    at = os.path.join(root, "models", "depth3")
    with open(os.path.join(at, "config.json"), encoding="utf8") as f:
        c = json.load(f)["config"]
    some = lambda q: {k: v for k, v in q.items() if k != "__object__"}
    net = torch.nn.Module()
    net.backbone, net.head = DinoV2(**some(c["net"])), DPT(**some(c["head"]))
    net.load_state_dict({k.removeprefix("model."): v for k, v in load_file(os.path.join(at, "model.safetensors")).items()})
    net.to(dev).eval()
    off, by = np.float32((.485, .456, .406)), np.float32((.229, .224, .225))

    def one(f, zoom):
        h, w = f.shape[:2]
        z = long / max(h, w)
        H, W = (max(1, round(q * z / 14)) * 14 for q in (h, w))
        x = (cv2.resize(f, (W, H), interpolation=cv2.INTER_AREA if z < 1 else cv2.INTER_CUBIC)[..., ::-1].astype(np.float32) / 255 - off) / by
        with torch.inference_mode(), torch.autocast(dev, torch.float16, enabled=dev == "cuda"):
            y = net.backbone(torch.from_numpy(x).permute(2, 0, 1)[None, None].to(dev))
            with torch.autocast(dev, enabled=False):
                y = net.head([tuple(q.float() for q in p) for p in y[0]], H, W, patch_start_idx=0)
        return y["depth"].float().reshape(H, W).cpu().numpy() * zoom * W / 300  # the network answers for a lens of 300 pixels
    return one
