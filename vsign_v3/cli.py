"""Official CLI: extract/train/validate/predict. Separate commands preserve C3 split rules."""
from __future__ import annotations
import argparse, csv, json, hashlib, sys
from pathlib import Path
import numpy as np
import torch
from sklearn.metrics import accuracy_score,f1_score,confusion_matrix
from .features import extract_video,PROTOCOL,FRAMES,DIM
from .protocol import LABELS,SCHEMA,manifest,verified_sources,sha256,assert_split_safety
from .learning import audit_training,model_from_checkpoint,probabilities,load_cache

HOME=Path(__file__).resolve().parents[1]

def default_hand():
    root=HOME.parent
    known=[root/'models/hand_landmarker.task',root/'VSign_C4_1_VSCode_Kit/hand_landmarker.task']
    known.extend((root/'models').rglob('hand_landmarker.task') if (root/'models').is_dir() else [])
    for x in known:
        if x.is_file():return x
    return HOME/'models/hand_landmarker.task'

def default_pose():return HOME/'models/pose_landmarker_lite.task'

def output_dir():
    p=HOME/'outputs';p.mkdir(parents=True,exist_ok=True);return p

def load_or_extract(args):
    split=args.split
    if split=='val' and not args.i_understand_val_is_reused:
        raise ValueError('Validation has been examined already. Set --i-understand-val-is-reused for descriptive results only')
    rows,p=manifest(split)
    dest=output_dir()/f'V3_{split}_features.npz'
    tasks={'hand_task':sha256(args.hand_task),'pose_task':sha256(args.pose_task)}
    if dest.exists() and not args.force:
        X,y,g,s,meta=load_cache(dest)
        if (meta.get('source_manifest_sha')==sha256(p) and
            meta.get('model_task_sha')==tasks and
            len(X)==len(rows) and list(s)==[r['sha256'] for r in rows]):
            print(f'VERIFIED CACHE: {dest} ({len(X)} videos)');return dest
        raise ValueError('Cache provenance mismatch. Do not overwrite; inspect or use --force explicitly')
    assert_split_safety()
    source=args.source_root
    features=[];labels=[];groups=[];hashes=[];diag=[]
    for i,(r,path) in enumerate(verified_sources(source,split,rehash=True),1):
        feat,q=extract_video(path,args.hand_task,args.pose_task,max_samples=args.max_samples)
        features.append(feat);labels.append(r['label']);groups.append(r['group_id']);hashes.append(r['sha256'])
        q['sha256']=r['sha256'];q['label']=r['label'];q['path']=r['path'];diag.append(q)
        print(f'{split.upper()} [{i}/{len(rows)}] {r["path"]}: hand={q["hand_coverage"]}, pose={q["pose_coverage"]}',flush=True)
    meta={'split':split,'schema':SCHEMA,'feature_protocol':PROTOCOL,
          'source_manifest_sha':sha256(p),'model_task_sha':tasks,
          'source_root':str(Path(source).resolve()),'num_samples':len(features)}
    np.savez_compressed(dest,X=np.stack(features),labels=np.array(labels),groups=np.array(groups),
                        sha256=np.array(hashes),meta=np.array(json.dumps(meta,ensure_ascii=False)))
    (output_dir()/f'V3_{split}_diagnostics.json').write_text(json.dumps(diag,ensure_ascii=False,indent=2),encoding='utf-8')
    print('SAVED',dest,'SHA256',sha256(dest));return dest

def command_preflight(args):
    assert_split_safety()
    tr,p=manifest('train');vl,p2=manifest('val')
    print('Train:',len(tr),'Groups:',len(set(r['group_id'] for r in tr)),'SHA ref',sha256(p))
    print('Validation:',len(vl),'SHA ref',sha256(p2))
    print('Hand model:',args.hand_task, 'OK' if args.hand_task.is_file() else 'MISSING')
    print('Pose model:',args.pose_task, 'OK' if args.pose_task.is_file() else 'MISSING')
    print('Torch:',torch.__version__,'CUDA:',torch.cuda.is_available())
    print('No SVM, VideoMAE, sealed Test, or unapproved Train scanning')

def command_train(args):
    cache=output_dir()/'V3_train_features.npz'
    if not cache.exists():raise FileNotFoundError('First run: python -m vsign_v3.cli extract --split train')
    audit_training(cache,epochs=args.epochs,output_dir=output_dir(),device=args.device)

def command_validate(args):
    if not args.i_understand_val_is_reused:
        raise ValueError('Pass --i-understand-val-is-reused. This is NOT a clean independent Test.')
    cache=output_dir()/'V3_val_features.npz'
    if not cache.exists():raise FileNotFoundError('Extract val separately and explicitly first')
    X,labels,groups,hashes,meta=load_cache(cache)
    if meta.get('split')!='val' or len(X)!=35:raise ValueError('Not the original 35 Val samples')
    c=Path(args.checkpoint or output_dir()/'V3_PoseMotionNet_Train162.pt')
    net,mean,std=model_from_checkpoint(c,args.device)
    probs=probabilities(net,X,mean,std,device=args.device)
    pred=probs.argmax(1);y=np.array([LABELS.index(x) for x in labels])
    report={'schema':SCHEMA,'source':'REUSED_C3_VALIDATION_DESCRIPTIVE_ONLY',
            'n':len(y),'accuracy':float(accuracy_score(y,pred)),
            'macro_f1':float(f1_score(y,pred,labels=list(range(5)),average='macro',zero_division=0)),
            'confusion':confusion_matrix(y,pred,labels=list(range(5))).tolist(),
            'model_sha256':sha256(c),'all_35_in_denominator':True,
            'not_a_new_blind_test':True}
    (output_dir()/'V3_Val_Summary.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    with (output_dir()/'V3_Val_Predictions.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f);w.writerow(['sha256','true_label','pred_label','score_uncalibrated'])
        for i in range(len(y)):w.writerow([hashes[i],labels[i],LABELS[pred[i]],round(float(probs[i,pred[i]]),5)])
    print(json.dumps(report,ensure_ascii=False,indent=2))

def command_predict(args):
    path=args.video.expanduser().resolve(strict=True)
    if any(k in ('test','sealed_test','holdout') for k in map(str.lower,path.parts)):
        raise ValueError('Sealed Test paths prohibited')
    c=Path(args.checkpoint or output_dir()/'V3_PoseMotionNet_Train162.pt')
    net,mean,std=model_from_checkpoint(c,args.device)
    X,q=extract_video(path,args.hand_task,args.pose_task,max_samples=args.max_samples)
    p=probabilities(net,X[None],mean,std,device=args.device)[0]
    order=np.argsort(p)[::-1];top=int(order[0]);second=int(order[1]);margin=float(p[top]-p[second])
    # Always show a predicted class plus a warning, not convert low scores to fake class labels.
    result={'schema':SCHEMA,'model':'PoseMotionNet_V3','status':'PREDICTED_WITH_WARNING' if margin<.15 else 'PREDICTED',
            'label':LABELS[top], 'runner_up':LABELS[second],
            'score_uncalibrated':round(float(p[top]),4), 'margin_uncalibrated':round(margin,4),
            'input_quality':q,'all_class_scores_uncalibrated':{LABELS[i]:round(float(p[i]),4) for i in range(5)},
            'warning':('Low separation: do not treat as certain' if margin<.15 else None),
            'note':'Experimental 5-class recognition; probabilities NOT calibrated and labels NOT expert verified'}
    print(json.dumps(result,ensure_ascii=False,indent=2))

def main(argv=None):
    p=argparse.ArgumentParser(description='VSign V3 one-model pilot; no SVM/VideoMAE')
    sub=p.add_subparsers(dest='command',required=True)
    for name in ('preflight','extract','train','validate','predict'):
        q=sub.add_parser(name)
        if name in ('preflight','extract','predict'):
            q.add_argument('--hand-task',type=Path,default=default_hand())
            q.add_argument('--pose-task',type=Path,default=default_pose())
        if name in ('extract','predict'):
            q.add_argument('--max-samples',type=int,default=96)
        if name=='extract':
            q.add_argument('--split',choices=['train','val'],required=True)
            q.add_argument('--source-root',default=str(Path.home()/'Downloads/dataset/train'))
            q.add_argument('--force',action='store_true')
            q.add_argument('--i-understand-val-is-reused',action='store_true')
        if name=='train':
            q.add_argument('--epochs',type=int,default=45)
            q.add_argument('--device',default='cuda' if torch.cuda.is_available() else 'cpu')
        if name in ('validate','predict'):
            q.add_argument('--checkpoint',type=Path)
            q.add_argument('--device',default='cuda' if torch.cuda.is_available() else 'cpu')
        if name=='validate':q.add_argument('--i-understand-val-is-reused',action='store_true')
        if name=='predict':q.add_argument('--video',required=True,type=Path)
    a=p.parse_args(argv)
    if a.command=='preflight':command_preflight(a)
    elif a.command=='extract':load_or_extract(a)
    elif a.command=='train':command_train(a)
    elif a.command=='validate':command_validate(a)
    elif a.command=='predict':command_predict(a)

if __name__=='__main__':main()
