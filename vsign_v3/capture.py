"""Record labeled 4-5s webcam clips locally WITHOUT feeding expected label to AI.

Run this separately from the training and evaluation. Capture authentic independent signers.
"""
from __future__ import annotations
import argparse,csv,datetime,hashlib,re,uuid,time
from pathlib import Path
import cv2
from .protocol import LABELS,sha256

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--label',required=True,choices=LABELS)
    p.add_argument('--signer-id',required=True)
    p.add_argument('--session-id',required=True)
    p.add_argument('--duration',type=float,default=4.0)
    p.add_argument('--camera-index',type=int,default=0)
    p.add_argument('--output',type=Path,default=Path('VSign_V3_PoseMotionNet/webcam_data'))
    args=p.parse_args()
    if not re.fullmatch(r'[a-zA-Z0-9_-]{2,40}',args.signer_id):p.error('Use pseudonymous alphanumeric signer-id')
    if not re.fullmatch(r'[a-zA-Z0-9_-]{2,40}',args.session_id):p.error('Use alphanumeric session-id')
    if not 2<=args.duration<=10:p.error('2 <= duration <= 10')
    root=args.output.resolve();root.mkdir(parents=True,exist_ok=True)
    targetdir=root/args.label;targetdir.mkdir(parents=True,exist_ok=True)
    cap=cv2.VideoCapture(args.camera_index)
    if not cap.isOpened():raise RuntimeError('Cannot open webcam')
    frame_hz=20
    try:
        for i in (3,2,1):
            print('Countdown',i,flush=True);time.sleep(1)
        path=targetdir/(uuid.uuid4().hex+'.mp4')
        writer=None;recorded=0
        start=time.monotonic();next_sample=start
        while time.monotonic()-start<args.duration:
            ok,frame=cap.read()
            if not ok:raise RuntimeError('Webcam read failed')
            now=time.monotonic()
            if now<next_sample:continue
            next_sample=now+1/frame_hz
            if writer is None:
                h,w=frame.shape[:2]
                writer=cv2.VideoWriter(str(path),cv2.VideoWriter_fourcc(*'mp4v'),frame_hz,(w,h))
                if not writer.isOpened():raise RuntimeError('Cannot encode MP4')
            writer.write(frame);recorded+=1
        if writer:writer.release()
        if recorded<15:raise RuntimeError('Too few recorded frames; delete bad capture')
        print('Captured',recorded,'frames into',path)
    finally:cap.release()
    with (root/'webcam_manifest.csv').open('a',newline='',encoding='utf-8-sig') as f:
        w=csv.writer(f)
        if f.tell()==0:w.writerow(['path','label','signer_id','session_id','sha256','collection_status'])
        w.writerow([path.relative_to(root).as_posix(),args.label,args.signer_id,args.session_id,sha256(path),'UNVERIFIED_SELF_DECLARED'])
    print('Manifest updated. Do NOT use this clip to compute independent accuracy after training on it.')
if __name__=='__main__':main()
