"""Exact CoordAttn forward supplied by the owner for the trained YOLOv10 checkpoint."""
import sys

from torch import nn
import torch


class CoordAttn(nn.Module):
    def __init__(self, c1=None, c2=None, reduction=16):
        super().__init__()
        self.reduction = reduction
        self.initialized = False
        if c1 is not None:
            self._init_layers(c1, c1 if c2 is None else c2)

    def _init_layers(self, c1, c2):
        self.pool_h = nn.AdaptiveAvgPool2d((None, 1))
        self.pool_w = nn.AdaptiveAvgPool2d((1, None))
        mip = max(8, c1 // self.reduction)
        self.conv1 = nn.Conv2d(c1, mip, kernel_size=1, stride=1, padding=0)
        self.bn1 = nn.BatchNorm2d(mip)
        self.act = nn.SiLU()
        self.conv_h = nn.Conv2d(mip, c2, kernel_size=1, stride=1, padding=0)
        self.conv_w = nn.Conv2d(mip, c2, kernel_size=1, stride=1, padding=0)
        self.initialized = True

    def forward(self, x):
        if not self.initialized:
            c = x.size(1)
            self._init_layers(c, c)
            self.to(x.device)
        identity = x
        n, c, h, w = x.size()
        x_h = self.pool_h(x)
        x_w = self.pool_w(x).permute(0, 1, 3, 2)
        y = self.act(self.bn1(self.conv1(torch.cat([x_h, x_w], dim=2))))
        x_h, x_w = torch.split(y, [h, w], dim=2)
        x_w = x_w.permute(0, 1, 3, 2)
        return identity * self.conv_w(x_w).sigmoid() * self.conv_h(x_h).sigmoid()


def register_coord_attention():
    """Register both Ultralytics names and the legacy notebook pickle namespace."""
    import ultralytics.nn.modules as modules
    import ultralytics.nn.tasks as tasks

    for module in (modules, tasks, sys.modules["__main__"]):
        setattr(module, "CoordAttn", CoordAttn)
