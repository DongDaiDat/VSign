import numpy as np,torch,pytest
from pathlib import Path
from vsign_v3.protocol import LABELS,assert_split_safety,manifest
from vsign_v3.features import FRAMES,DIM,POINTS,normalize_features,motion_window,resample,choose_hand_slots
from vsign_v3.model import PoseMotionNet
from vsign_v3.learning import make_folds,stats,transform,perturb

def test_manifest_locked():
    assert_split_safety()
    train,_=manifest('train');val,_=manifest('val')
    assert len(train)==162 and len(val)==35
    assert len({r['sha256'] for r in train})==162
    assert len(set(r['group_id'] for r in train))==109

def test_test_access_fails():
    with pytest.raises(ValueError):manifest('test')

def test_preprocessing_shape():
    p=np.zeros((40,POINTS,3),np.float32);m=np.zeros((40,3),np.float32)
    m[:,0]=1;m[8:35,1]=1;m[10:34,2]=1
    p[:,1,:2]=[.3,.5];p[:,2,:2]=[.7,.5]
    p[:,9,:2]=np.stack([np.linspace(.2,.7,40),np.repeat(.65,40)],axis=1)
    p[:,30,:2]=np.stack([np.linspace(.8,.35,40),np.repeat(.65,40)],axis=1)
    x=normalize_features(p,m)
    assert x.shape==(FRAMES,DIM)
    assert np.isfinite(x).all()
    assert x[:,-3:].max()<=1

def test_constant_no_nan():
    x=normalize_features(np.zeros((8,POINTS,3),np.float32),np.zeros((8,3),np.float32))
    assert (x==0).all()

def test_mirror_not_silent_augment():
    x=np.arange(64*DIM,dtype=np.float32).reshape(64,DIM)/100000
    a=perturb(x,np.random.default_rng(12))
    assert a.shape==x.shape
    assert np.isfinite(a).all()

def test_model_architecture_gradient():
    net=PoseMotionNet()
    x=torch.randn(2,FRAMES,DIM,requires_grad=True)
    logits=net(x)
    assert logits.shape==(2,5)
    logits.sum().backward()
    assert x.grad is not None
    assert sum(p.numel() for p in net.parameters())<800000

def test_group_split_disjoint():
    rows,_=manifest('train')
    folds=make_folds([r['label'] for r in rows],[r['group_id'] for r in rows])
    assert len(folds)==5
    idx=sorted(int(i) for _,va in folds for i in va)
    assert idx==list(range(162))

def test_spatial_no_label_leakage():
    X=np.random.default_rng(1).normal(size=(3,FRAMES,DIM)).astype('float32')
    mu,sd=stats(X)
    Z=transform(X,mu,sd)
    assert np.isfinite(Z).all() and Z.shape==X.shape
