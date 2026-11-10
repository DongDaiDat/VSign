"""Train-only group CV and training one V3 model. Fixed schedule; no Validation optimization."""
from __future__ import annotations
import csv,json,random,os
from collections import Counter
from pathlib import Path
import numpy as np
import torch
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.metrics import accuracy_score,f1_score,confusion_matrix
from .model import PoseMotionNet
from .protocol import LABELS,SCHEMA,sha256
from .features import FRAMES,DIM,PROTOCOL

SEED=20261104

def seed_all(seed):
    random.seed(seed);np.random.seed(seed);torch.manual_seed(seed)
    if torch.cuda.is_available():torch.cuda.manual_seed_all(seed)
    torch.set_num_threads(min(6,max(1,os.cpu_count() or 2)))

def stats(X):
    mean=X.mean(axis=(0,1)).astype(np.float32)
    std=X.std(axis=(0,1)).astype(np.float32)
    std=np.maximum(std,.08).astype(np.float32)
    return mean,std

def transform(X,mean,std):return ((X-mean[None,None,:])/std[None,None,:]).astype('float32')

def perturb(x,rng):
    """Label-preserving mild jitter; NEVER horizontal flip for directional vocabulary."""
    z=x.copy()
    # Entire clip temporal shift under 2 frames, reflect to avoid edge gaps.
    shift=int(rng.integers(-2,3))
    if shift:
        z=np.roll(z,shift,axis=0)
        if shift>0:z[:shift]=z[shift]
        else:z[shift:]=z[shift-1]
    z[:,:-3]+=rng.normal(0,.008,z[:,:-3].shape).astype(np.float32)
    return z

def train_one(X,y,*,epochs=45,seed=SEED,device='cpu',batch=16):
    if epochs<1:raise ValueError('epochs >=1')
    seed_all(seed)
    net=PoseMotionNet().to(device)
    mean,std=stats(X);data=transform(X,mean,std)
    labels=np.asarray(y,dtype=int)
    cnt=np.bincount(labels,minlength=5)
    if np.any(cnt==0):raise ValueError('Missing class in fold')
    weight=np.sqrt(np.max(cnt)/cnt).astype(np.float32)
    criterion=torch.nn.CrossEntropyLoss(weight=torch.tensor(weight,device=device))
    opt=torch.optim.AdamW(net.parameters(),lr=.0008,weight_decay=.02)
    sch=torch.optim.lr_scheduler.CosineAnnealingLR(opt,T_max=epochs)
    rng=np.random.default_rng(seed)
    for epoch in range(epochs):
        net.train()
        perm=rng.permutation(len(labels));loss_total=0.
        for start in range(0,len(labels),batch):
            ids=perm[start:start+batch]
            aug=np.stack([perturb(data[i],rng) for i in ids]);inp=torch.from_numpy(aug).to(device)
            yy=torch.from_numpy(labels[ids]).to(device)
            opt.zero_grad(set_to_none=True)
            logits=net(inp);loss=criterion(logits,yy)
            loss.backward();torch.nn.utils.clip_grad_norm_(net.parameters(),2.0)
            opt.step();loss_total+=float(loss.item())*len(ids)
        sch.step()
        if epoch==0 or (epoch+1)%10==0 or epoch==epochs-1:
            print(f'  epoch {epoch+1:03d}/{epochs:03d} loss={loss_total/len(labels):.5f}',flush=True)
    net.eval()
    return net,mean,std

@torch.no_grad()
def probabilities(net,X,mean,std,device='cpu',batch=32):
    net.eval();data=transform(X,mean,std);res=[]
    for off in range(0,len(data),batch):
        x=torch.from_numpy(data[off:off+batch]).to(device)
        res.append(torch.softmax(net(x),dim=-1).float().cpu().numpy())
    return np.concatenate(res)

def load_cache(npz):
    with np.load(npz,allow_pickle=False) as a:
        X=np.asarray(a['X'],dtype=np.float32)
        labels=a['labels'].astype(str)
        sha=a['sha256'].astype(str)
        groups=a['groups'].astype(str)
        meta=json.loads(str(a['meta'].item()))
    if X.ndim!=3 or X.shape[1:]!=(FRAMES,DIM) or len(X)!=len(labels) or not np.isfinite(X).all():
        raise ValueError('Invalid feature cache or schema')
    if not all(l in LABELS for l in labels):raise ValueError('Unknown label')
    if meta.get('schema')!=SCHEMA or meta.get('feature_protocol')!=PROTOCOL:raise ValueError('Cache provenance mismatch')
    if len(set(sha))!=len(sha):raise ValueError('Duplicate video SHA in cache')
    return X,labels,groups,sha,meta

def make_folds(labels,groups):
    y=np.asarray([LABELS.index(x) for x in labels]);g=np.asarray(groups)
    splitter=StratifiedGroupKFold(n_splits=5,shuffle=True,random_state=SEED)
    splits=list(splitter.split(np.zeros(len(y)),y,g))
    visited=[]
    for k,(train,val) in enumerate(splits):
        if set(g[train])&set(g[val]):raise ValueError('Group leakage')
        if set(y[train])!=set(range(5)):raise ValueError(f'Fold {k} misses training class')
        visited.extend(val.tolist())
    if sorted(visited)!=list(range(len(y))):raise ValueError('OOF index duplicate/missing')
    return splits

def audit_training(cache,epochs=45,output_dir=None,device=None):
    X,labels,groups,sha,meta=load_cache(cache)
    if meta['split']!='train' or len(X)!=162:raise ValueError('Only C3 Train-162 cache accepted')
    device=device or ('cuda' if torch.cuda.is_available() else 'cpu')
    output_dir=Path(output_dir or Path(cache).parent);output_dir.mkdir(parents=True,exist_ok=True)
    y=np.asarray([LABELS.index(k) for k in labels]);oof=np.zeros((len(y),5),np.float32)
    for k,(tr,va) in enumerate(make_folds(labels,groups),1):
        print(f'\n=== GROUP FOLD {k}/5: train={len(tr)}, valid={len(va)} ===',flush=True)
        net,mean,std=train_one(X[tr],y[tr],epochs=epochs,seed=SEED+k,device=device)
        oof[va]=probabilities(net,X[va],mean,std,device)
        del net
        if str(device).startswith('cuda'):torch.cuda.empty_cache()
    pred=oof.argmax(1); acc=float(accuracy_score(y,pred));f1=float(f1_score(y,pred,labels=list(range(5)),average='macro',zero_division=0))
    print('\n=== TRAIN ONLY OOF ===\n',{'accuracy':acc,'macro_f1':f1,'n':len(y)},flush=True)
    with (output_dir/'V3_Train_OOF.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f);w.writerow(['sha256','group_id','true_label','pred_label','top_score_uncalibrated','correct'])
        for i in range(len(y)):w.writerow([sha[i],groups[i],labels[i],LABELS[pred[i]],round(float(oof[i,pred[i]]),5),int(pred[i]==y[i])])
    (output_dir/'V3_OOF_Summary.json').write_text(json.dumps({
        'schema':SCHEMA,'train_samples':162,'source':'TRAIN_ONLY_GROUP_OOF',
        'group_count':len(set(groups)),'epochs_per_fold':epochs,'seed':SEED,
        'accuracy':acc,'macro_f1':f1,
        'confusion':confusion_matrix(y,pred,labels=list(range(5))).tolist(),
        'class_order':LABELS,'no_val_or_test_used':True,
        'model_scores_uncalibrated':True
    },ensure_ascii=False,indent=2),encoding='utf-8')
    print('\n=== FIT FINAL TRAIN 162 (NO VALIDATION) ===',flush=True)
    net,mean,std=train_one(X,y,epochs=epochs,seed=SEED,device=device)
    weights=output_dir/'V3_PoseMotionNet_Train162.pt'
    torch.save({'state_dict':net.cpu().state_dict(),'mean':torch.from_numpy(mean),'std':torch.from_numpy(std),
                'labels':LABELS,'schema':SCHEMA,'feature_protocol':PROTOCOL,
                'train_cache_sha256':sha256(cache),'train_samples':162,'seed':SEED,
                'epochs':epochs},weights)
    print('MODEL SAVED:',weights,'SHA:',sha256(weights))
    return weights

def model_from_checkpoint(path,device='cpu'):
    # Never load untrusted checkpoints. weights_only avoids arbitrary python pickle execution.
    obj=torch.load(path,map_location='cpu',weights_only=True)
    if (obj.get('schema')!=SCHEMA or obj.get('feature_protocol')!=PROTOCOL
        or tuple(obj.get('labels',()))!=LABELS or obj.get('train_samples')!=162):
        raise ValueError('Unapproved or incompatible V3 checkpoint')
    net=PoseMotionNet()
    net.load_state_dict(obj['state_dict'],strict=True)
    net=net.to(device).eval()
    return net,obj['mean'].numpy(),obj['std'].numpy()
