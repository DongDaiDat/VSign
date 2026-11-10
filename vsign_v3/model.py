"""New small temporal sign classifier. NO SVM / VideoMAE code or weights."""
from __future__ import annotations
import torch
from torch import nn
from .features import DIM,FRAMES

class TemporalBlock(nn.Module):
    def __init__(self,channels,dilation,dropout=.25):
        super().__init__()
        self.conv=nn.Sequential(
            nn.Conv1d(channels,channels,5,padding=2*dilation,dilation=dilation,groups=channels),
            nn.Conv1d(channels,channels,1),nn.GroupNorm(8,channels),nn.GELU(),nn.Dropout(dropout),
            nn.Conv1d(channels,channels,1),nn.GroupNorm(8,channels))
        self.act=nn.GELU()
    def forward(self,x):return self.act(x+self.conv(x))

class PoseMotionNet(nn.Module):
    def __init__(self,channels=128,num_classes=5,dropout=.3):
        super().__init__()
        self.stem=nn.Sequential(nn.LayerNorm(DIM),nn.Linear(DIM,channels),nn.GELU(),nn.Dropout(dropout))
        self.temporal=nn.Sequential(*[TemporalBlock(channels,d,dropout) for d in [1,2,4,8]])
        self.attention=nn.Linear(channels,1)
        self.head=nn.Sequential(nn.LayerNorm(channels*3),nn.Linear(channels*3,128),nn.GELU(),
                                nn.Dropout(dropout),nn.Linear(128,num_classes))
    def forward(self,x):
        if x.ndim!=3 or x.shape[1:]!=(FRAMES,DIM):raise ValueError(f'Expected B,{FRAMES},{DIM}')
        z=self.stem(x).transpose(1,2)
        z=self.temporal(z).transpose(1,2)
        w=torch.softmax(self.attention(z),dim=1)
        a=(w*z).sum(1)
        return self.head(torch.cat([a,z.mean(1),z.amax(1)],dim=1))
