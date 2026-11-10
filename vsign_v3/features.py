"""MediaPipe Tasks: pretrained hand + pose extractors; 64-frame motion features."""
from __future__ import annotations
import contextlib
from pathlib import Path
import cv2, numpy as np

POSE_IDS=(0,11,12,13,14,15,16,23,24)  # nose, shoulders, elbows, wrists, hips
POINTS=9+21+21
FRAMES=64
DIM=POINTS*3*2+3
PROTOCOL='V3_POSE9_HAND42_XYZ_VELOCITY_PRESENCE_T64_V1'


def decoded_frames(file,max_frames=900,max_edge=720):
    cap=cv2.VideoCapture(str(file))
    if not cap.isOpened():raise ValueError('Unopenable video '+str(file))
    fps=cap.get(cv2.CAP_PROP_FPS)
    if not np.isfinite(fps) or fps<1:fps=25.
    frames=[]
    try:
        while len(frames)<max_frames:
            ok,bgr=cap.read()
            if not ok:break
            if bgr is None or bgr.size==0:continue
            h,w=bgr.shape[:2]
            if max(h,w)>max_edge:
                scale=max_edge/max(h,w)
                bgr=cv2.resize(bgr,(max(2,round(w*scale)),max(2,round(h*scale))))
            frames.append(cv2.cvtColor(bgr,cv2.COLOR_BGR2RGB))
        # Protection: reject extremely long/corrupt sources rather than silently omit ending
        if len(frames)==max_frames:
            ok,_=cap.read()
            if ok:raise ValueError('Video > max_frames; intentionally rejected')
    finally:cap.release()
    if len(frames)<4:raise ValueError('Clip has fewer than 4 frames')
    return frames,float(fps)


def sample_indices(total, max_samples=96):
    return np.unique(np.rint(np.linspace(0,total-1,min(total,max_samples))).astype(int))


def resample(arr,count=FRAMES):
    a=np.asarray(arr,dtype=np.float32)
    if len(a)<1:raise ValueError('Empty sequence')
    old=np.arange(len(a),dtype=float); new=np.linspace(0,len(a)-1,count)
    out=np.stack([np.interp(new,old,a[:,i]) for i in range(a.shape[1])],axis=-1)
    return out.astype(np.float32)


def motion_window(points,presence):
    """Conservative temporal crop: retain likely active sign, not only detected frames."""
    n=len(points)
    if n<14:return 0,n
    wrists=points[:,[9,30],:2]  # 9 pose joints followed by left/right hand wrist
    valid=presence[:,1:]>.5
    speed=np.linalg.norm(np.diff(wrists,axis=0),axis=-1)
    usable=valid[1:] & valid[:-1]
    energy=np.where(usable,speed,0).sum(axis=1)
    if not np.isfinite(energy).all() or np.max(energy)<0.004:return 0,n
    smooth=np.convolve(energy,np.ones(5)/5,mode='same')
    threshold=max(float(np.max(smooth)*0.22),float(np.percentile(smooth,65)*0.5),.004)
    active=np.flatnonzero(smooth>=threshold)
    if not len(active):return 0,n
    pad=max(2,int(n*.12)); start=max(0,int(active[0])-pad); stop=min(n,int(active[-1])+pad+2)
    # Never overcrop: retain at least 55% of source, else no crop
    if stop-start<int(n*.55):return 0,n
    return start,stop


def interpolate_xyz(raw,per_joint_mask):
    raw=np.asarray(raw,dtype=np.float32).copy()
    n,j,_=raw.shape
    for k in range(j):
        valid=np.flatnonzero(per_joint_mask[:,k]>.5)
        if len(valid)<2:continue
        for c in range(3):
            raw[:,k,c]=np.interp(np.arange(n),valid,raw[valid,k,c])
    return raw


def normalize_features(points,presence, *, crop=True):
    """Return float32 (64,309), with no horizontal flip (directional label)."""
    p=np.asarray(points,dtype=np.float32)
    mask=np.asarray(presence,dtype=np.float32)
    if p.ndim!=3 or p.shape[1:]!=(POINTS,3):raise ValueError('Expected (T,51,3)')
    if mask.shape!=(len(p),3):raise ValueError('Presence shape must be (T,3)')
    if not np.isfinite(p).all() or not np.isfinite(mask).all():raise ValueError('Nonfinite landmarks')
    if len(p)<4:raise ValueError('At least four sampled frames needed')
    if crop:
        a,b=motion_window(p,mask);p,mask=p[a:b],mask[a:b]
    per_joint=np.zeros((len(p),POINTS),dtype=np.float32)
    per_joint[:,:9]=mask[:,[0]]
    per_joint[:,9:30]=mask[:,[1]]
    per_joint[:,30:]=mask[:,[2]]
    p=interpolate_xyz(p,per_joint)
    # shoulder anchored, preserving horizontal direction and motion through video
    shoulders=p[:,1:3,:2]; valid=mask[:,0]>.5
    lengths=np.linalg.norm(shoulders[:,0]-shoulders[:,1],axis=1)
    good=lengths[valid & (lengths>.025)]
    if len(good):
        scale=float(np.median(good))
        centers=(shoulders[:,0]+shoulders[:,1])/2
        center=np.median(centers[valid],axis=0)
    else:
        wrists=p[:,[9,30],:2]
        goodw=mask[:,1:]>.5
        values=wrists[goodw]
        center=np.median(values,axis=0) if len(values) else np.array([.5,.5])
        scale=.20  # fixed fallback, no per-sample bounding-box distortion
    scale=max(.06,min(scale,.6))
    p[:,:,:2]=(p[:,:,:2]-center[None,None,:])/scale
    p[:,:,2]/=scale
    p=np.clip(p,-4,4)
    # zero unrecoverable points (mask all zero) to avoid bogus 0,0 motion
    absent=(per_joint.sum(0)==0)
    p[:,absent]=0
    p_flat=p.reshape(len(p),-1)
    p64=resample(p_flat); m64=np.clip(resample(mask),0,1)
    vel=np.zeros_like(p64);vel[1:]=p64[1:]-p64[:-1]
    vec=np.concatenate([p64,vel,m64],axis=1).astype('float32')
    if vec.shape!=(FRAMES,DIM) or not np.isfinite(vec).all():raise AssertionError('Invalid V3 features')
    return vec


def choose_hand_slots(hands,handedness):
    """Prefer MediaPipe handedness; assign collisions by horizontal wrist position."""
    slots=[None,None]
    for h,cats in zip(hands,handedness):
        cat=(cats[0].category_name.lower() if cats else '')
        side=0 if cat=='left' else (1 if cat=='right' else None)
        if side is not None and slots[side] is None: slots[side]=h
        else:
            remaining=[i for i,x in enumerate(slots) if x is None]
            if remaining:slots[remaining[0]]=h
    return slots


def extract_video(video,hand_task,pose_task,max_samples=96):
    """No training labels enter extractor; pose+hand models are frozen pretrained .task files."""
    import mediapipe as mp
    hand_task=Path(hand_task);pose_task=Path(pose_task)
    if not hand_task.is_file() or not pose_task.is_file():
        raise FileNotFoundError('Both hand_landmarker.task and pose_landmarker_lite.task are required')
    frames,fps=decoded_frames(video)
    chosen=sample_indices(len(frames),max_samples)
    hand_opts=mp.tasks.vision.HandLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_path=str(hand_task)),
        running_mode=mp.tasks.vision.RunningMode.VIDEO,num_hands=2)
    pose_opts=mp.tasks.vision.PoseLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_path=str(pose_task)),
        running_mode=mp.tasks.vision.RunningMode.VIDEO,num_poses=1)
    landmarks=np.zeros((len(chosen),POINTS,3),np.float32)
    pres=np.zeros((len(chosen),3),np.float32)
    with mp.tasks.vision.HandLandmarker.create_from_options(hand_opts) as hand, \
         mp.tasks.vision.PoseLandmarker.create_from_options(pose_opts) as pose:
        for i,fi in enumerate(chosen):
            rgb=np.ascontiguousarray(frames[fi]); img=mp.Image(image_format=mp.ImageFormat.SRGB,data=rgb)
            ts=round(float(fi)/fps*1000)
            hr=hand.detect_for_video(img,ts)
            pr=pose.detect_for_video(img,ts)
            if pr.pose_landmarks:
                arr=pr.pose_landmarks[0]
                for k,ix in enumerate(POSE_IDS):
                    lm=arr[ix];landmarks[i,k]=[lm.x,lm.y,lm.z]
                pres[i,0]=1
            hl=hr.hand_landmarks or []
            categories=hr.handedness or []
            for slot,h in enumerate(choose_hand_slots(hl,categories)):
                if h is None:continue
                pres[i,slot+1]=1
                begin=9+slot*21
                for k,lm in enumerate(h[:21]):landmarks[i,begin+k]=[lm.x,lm.y,lm.z]
    feat=normalize_features(landmarks,pres,crop=True)
    return feat,{
        'decoded_frames':len(frames),'sampled_frames':len(chosen),
        'hand_coverage':round(float(np.mean(np.any(pres[:,1:]>0,axis=1))),4),
        'pose_coverage':round(float(np.mean(pres[:,0])),4),
        'hand_missing_frames':int(np.sum(~np.any(pres[:,1:]>0,axis=1))),
        'sampling':PROTOCOL, 'fps_estimate':round(fps,2)
    }
