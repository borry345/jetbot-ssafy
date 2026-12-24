import torch
import numpy as np
from pathlib import Path

device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
dtype = torch.float16 if device.type == "cuda" else torch.float32

def load(name):
    path = Path(__file__).with_name(name + "_weights.npz")
    with np.load(str(path), allow_pickle=False) as arrays:
        return {k:torch.from_numpy(arrays[k]).to(device=device, dtype=dtype) for k in arrays.files}
