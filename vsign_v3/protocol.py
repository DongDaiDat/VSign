"""C3 immutable protocol; do not scan Train directory or open Test data."""
from __future__ import annotations
import csv, hashlib, json
from pathlib import Path, PurePosixPath
LABELS = ('Nhà','Thức dậy','Chân','Rẽ trái','Mời vào')
SCHEMA='VSIGN_V3_POSEMOTION_C3_V1'
BUNDLED=Path(__file__).resolve().parents[1]/'refs'
COUNTS={'train':162,'val':35}
EXPECTED_MANIFEST_SHA={'train':'b65631f7b25d6551b7517f4f6c6bf2cd58923c0bf899ef2729a9b96df8361aa8',
                       'val':'28744ca9b7b27f078e01b4aa664fc91e6c6c337dc29abff261094815c593e024'}


def sha256(path):
    h=hashlib.sha256()
    with open(path,'rb') as f:
        for b in iter(lambda:f.read(4*1024*1024),b''):h.update(b)
    return h.hexdigest()


def manifest(split):
    if split not in COUNTS:raise ValueError('Only C3 train/val splits; Test is forbidden')
    p=BUNDLED/('C4_Pilot_Train_162.csv' if split=='train' else 'C4_Pilot_Validation_35.csv')
    if sha256(p)!=EXPECTED_MANIFEST_SHA[split]:raise ValueError('Bundled C3 manifest changed: STOP')
    with p.open(encoding='utf-8-sig',newline='') as f: rows=list(csv.DictReader(f))
    if len(rows)!=COUNTS[split]:raise ValueError('Manifest count mismatch')
    for r in rows:
        rp=PurePosixPath(r['path'])
        if (rp.is_absolute() or len(rp.parts)!=2 or '..' in rp.parts or
            rp.parts[0]!=r['label'] or rp.suffix.lower()!='.mp4' or
            r['label'] not in LABELS or r['split']!=split or
            int(r['class_id'])!=LABELS.index(r['label']) or
            len(r['sha256'])!=64 or not r['group_id']):
            raise ValueError('Unsafe or inconsistent C3 manifest row')
    if len(set(r['sha256'] for r in rows))!=len(rows):raise ValueError('Duplicate SHA')
    return rows,p


def assert_split_safety():
    train,_=manifest('train'); val,_=manifest('val')
    if set(r['sha256'] for r in train)&set(r['sha256'] for r in val):
        raise ValueError('Train/Val SHA overlap')
    if set(r['group_id'] for r in train)&set(r['group_id'] for r in val):
        raise ValueError('Train/Val group overlap')


def verified_sources(root,split,rehash=True):
    root=Path(root).expanduser().resolve(strict=True)
    if not root.is_dir():raise ValueError('Source directory missing')
    if 'test' in [p.lower() for p in root.parts]:raise ValueError('Test path not permitted')
    rows,ref=manifest(split)
    for r in rows:
        target=(root/r['path']).resolve(strict=True)
        if not target.is_relative_to(root):raise ValueError('Outside approved root')
        if rehash and sha256(target)!=r['sha256']:raise ValueError('SHA mismatch: '+r['path'])
        yield r,target
