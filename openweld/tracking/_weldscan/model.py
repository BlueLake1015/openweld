import numpy as np
import torch
from torch import nn

from .profiles import interpolate_nan
from .synthetic import make_profile

STRIDE = 4


def pick_device():
    if torch.cuda.is_available():
        return torch.device("cuda")
    if torch.backends.mps.is_available():
        return torch.device("mps")
    return torch.device("cpu")


def prepare(profiles):
    # Two channels: the profile minus its median over 100 units (dropouts linearly filled), and
    # the dropout mask. Reflections are left in for the network to deal with.
    out = np.zeros((len(profiles), 2, profiles.shape[1]), dtype=np.float32)
    for i, p in enumerate(profiles):
        valid = ~np.isnan(p)
        out[i, 0] = (interpolate_nan(p) - np.nanmedian(p)) / 100.0
        out[i, 1] = valid
    return torch.from_numpy(out)


class Block(nn.Module):
    def __init__(self, ch, dilation):
        super().__init__()
        self.conv = nn.Conv1d(ch, ch, 5, padding=2 * dilation, dilation=dilation)
        self.act = nn.ReLU()

    def forward(self, x):
        return x + self.act(self.conv(x))


class KeypointNet(nn.Module):
    # Fully convolutional, so a shifted groove gives shifted heatmaps. The three outputs (left
    # edge, root, right edge) are heatmaps over the stride-4 grid; a keypoint is read off as the
    # soft-argmax in a window around the peak.
    def __init__(self, ch=48):
        super().__init__()
        self.stem = nn.Sequential(
            nn.Conv1d(2, 24, 7, padding=3),
            nn.ReLU(),
            nn.Conv1d(24, 32, 5, stride=2, padding=2),
            nn.ReLU(),
            nn.Conv1d(32, ch, 5, stride=2, padding=2),
            nn.ReLU(),
        )
        self.blocks = nn.Sequential(*[Block(ch, d) for d in (1, 2, 4, 8, 16, 32)])
        self.head = nn.Conv1d(ch, 3, 1)

    def forward(self, x):
        return self.head(self.blocks(self.stem(x)))

    def keypoints(self, x, window=3):
        h = self.forward(x)
        peak = h.argmax(-1, keepdim=True)
        cells = torch.arange(h.shape[-1], device=x.device)
        near = (cells[None, None, :] - peak).abs() <= window
        w = torch.softmax(h.masked_fill(~near, float("-inf")), dim=-1)
        return (w * (cells * STRIDE + (STRIDE - 1) / 2)).sum(-1)


def heatmap_targets(labels, cells, sigma=2.0):
    centre = (labels - (STRIDE - 1) / 2) / STRIDE
    grid = torch.arange(cells, device=labels.device, dtype=labels.dtype)
    g = torch.exp(-0.5 * ((grid[None, None, :] - centre[:, :, None]) / sigma) ** 2)
    return g / g.sum(-1, keepdim=True)


def make_batch(rng, n, severities=(0, 1, 2)):
    ys, ls = [], []
    for _ in range(n):
        y, label = make_profile(rng, int(rng.choice(severities)))
        ys.append(y)
        ls.append(label)
    return np.stack(ys), np.stack(ls).astype(np.float32)


def train(seed, steps=3000, batch=32, lr=1e-3, device=None, log=None):
    device = device or pick_device()
    torch.manual_seed(seed)
    rng = np.random.default_rng(seed)
    net = KeypointNet().to(device)
    opt = torch.optim.AdamW(net.parameters(), lr=lr, weight_decay=1e-4)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=lr, total_steps=steps)
    for step in range(steps):
        y, labels = make_batch(rng, batch)
        x, t = prepare(y).to(device), torch.from_numpy(labels).to(device)
        h = net(x)
        loss = -(heatmap_targets(t, h.shape[-1]) * torch.log_softmax(h, -1)).sum(-1).mean()
        opt.zero_grad()
        loss.backward()
        nn.utils.clip_grad_norm_(net.parameters(), 1.0)
        opt.step()
        sched.step()
        if log and (step % 250 == 0 or step == steps - 1):
            log(step, loss.item())
    return net.eval()


@torch.no_grad()
def predict(net, profiles, device=None):
    device = device or next(net.parameters()).device
    out = [
        net.keypoints(prepare(profiles[i : i + 64]).to(device)).cpu().numpy()
        for i in range(0, len(profiles), 64)
    ]
    return np.concatenate(out)
