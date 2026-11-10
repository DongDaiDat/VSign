"""Summarize the user's old webcam JSONs; NOT training data (no raw video/labels)."""
from __future__ import annotations
import argparse,json
from collections import Counter
from pathlib import Path

def audit(path):
    d=json.loads(Path(path).read_text(encoding='utf-8'))
    trials=d.get('trials',[]);s=Counter();errors=[]
    for t in trials:
        r=t.get('result') or {};q=r.get('quality') or {}
        a=r.get('svm') or {};b=r.get('videomae') or {}
        s['attempts']+=1
        s['declared_label_present']+=t.get('declared_label') is not None
        if q.get('status')=='RETAKE':s['retakes']+=1;continue
        s['quality_pass']+=1
        if a.get('status')=='PREDICTED' and b.get('status')=='PREDICTED':
            if a.get('predicted_label')==b.get('predicted_label'):s['agree']+=1
            else:
                s['disagree']+=1
                if a.get('predicted_label')=='Rẽ trái':s['svm_left_v2_diff']+=1
                if a.get('predicted_label')=='Rẽ trái' and b.get('predicted_label')=='Mời vào':
                    s['svm_left_v2_invite']+=1
        elif b.get('status')=='ABSTAIN':s['v2_abstain']+=1
    s['NOT_GROUND_TRUTH']='Agreement counts are not accuracy. No videos in JSON.'
    return dict(s)

if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('json_paths',nargs='+');q=a.parse_args()
    for f in q.json_paths:print(f,json.dumps(audit(f),ensure_ascii=False,indent=2))
