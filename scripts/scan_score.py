"""Validate exported layers, then score frozen predictions on the reference set."""
import argparse
import math
from collections import Counter
from pathlib import Path
from statistics import median
import numpy as np
from PIL import Image
from processing.unify import validate
from scripts.scan import read,save,sha
from scripts.evaluate_trial import evaluate,verify


def validate_run(geometry,trial):
    result = {}
    for path in sorted(geometry.glob('*/analysis.json')):
        src = path.parent
        out = trial/src.name
        doc = read(path)
        validate(src,doc)
        d = read(out/'trial.json')
        if d['source']!=sha(path):
            raise ValueError('Wrong analysis '+src.name)
        missing = verify(out,src,d)
        def mask(p):
            return np.asarray(Image.open(p))>0
        pending = mask(out/'pending.png')
        count = sum(mask(out/('own_'+k+'.png')) for k in d['owners'])
        if not np.array_equal(count+pending,mask(src/'own_domain.png')) or pending.sum()!=d['pending']:
            raise ValueError('Invalid partition '+src.name)
        result[src.name] = dict(layers=len(d['layers']),pending=d['pending'],opaque_missing=missing,
                                residual=d['missing'],hidden=len(d['joints']),cycles=d['graph']['cyclic_pairs'])
    if not result or set(result)!={p.parent.name for p in trial.glob('*/trial.json')}:
        raise ValueError('Mismatched cases')
    return result


def wrists(folder):
    from scripts.evaluate import MARKS
    errors = []
    for name,(offset,marks) in MARKS.items():
        joints = read(folder/name/'analysis.json')['fusion']['joints']
        for key,ref in zip(('left_wrist','right_wrist'),marks[2:],strict=True):
            if ref is not None:
                errors.append(math.dist(joints[key]['selected'],[ref[0]-offset,ref[1]]))
    return median(errors)


def compare(old,new):
    result = {}
    for k,v in old.items():
        a,b = (v[-1],new[k][-1]) if isinstance(v,list) else (v,new[k])
        result[k] = dict(reference=a,current=b,delta=b-a)
    return result


def review_changes(trial):
    cases={}
    reasons=Counter()
    for path in sorted(trial.glob('*/trial.json')):
        name=path.parent.name
        d=read(path)
        contacts=[r for r in d['order'] if 'strip_depth' in r]
        reasons.update(r['reason'] for r in contacts)
        joints={k:{**r['check'],'xy':r['xy'],'p90':r['p90'],'limb_ratio':r['limb_ratio'],
                   'samples':len(r['samples'])} for k,r in d['joints'].items() if 'check' in r}
        entry=dict(contacts=contacts,joints=joints,split=d.get('split',{}),
                   fragment_contacts=d['graph'].get('fragment_contacts',[]),
                   cycles=d['graph']['cyclic_pairs'])
        ref=Path('runs/trial-02')/name/'own_rear_hem.png'
        if ref.exists() and 'rear_hem' in d['owners']:
            a,b=[np.asarray(Image.open(p))>0 for p in (ref,path.parent/ref.name)]
            entry['rear_comparison']=dict(iou=float((a&b).sum()/(a|b).sum()),
                                           changed=int((a^b).sum()),reference_sha256=sha(ref))
        cases[name]=entry
    return dict(reasons=dict(reasons),cases=cases)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('geometry',type=Path)
    parser.add_argument('trial',type=Path)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--benchmark',action='store_true')
    a = parser.parse_args()
    a.out.mkdir()
    cases = validate_run(a.geometry,a.trial)
    save(a.out/'validation.json',cases)
    lines = [f'Đã kiểm tra ghép lớp và phân vùng cho {len(cases)} ảnh.']
    if a.benchmark:
        baseline = Path('runs/trial-02/report.json')
        old = read(baseline)
        evaluate(a.geometry,a.trial,a.out,read(Path('scripts/contact_marks.json')))
        new = read(a.out/'report.json')
        old['summary']['wrist_median_px'] = wrists(Path('runs/geometry-04'))
        new['summary']['wrist_median_px'] = wrists(a.geometry)
        delta = compare(old['summary'],new['summary'])
        per_case = {}
        for name,c in old['cases'].items():
            def flatten(row):
                return {**{k:v for k,v in row.items() if k not in ('cycles','iou')},**row['iou']}
            per_case[name] = compare(flatten(c),flatten(new['cases'][name]))
        save(a.out/'delta.json',dict(reference=str(baseline),sha256=sha(baseline),summary=delta,cases=per_case))
        changes=review_changes(a.trial)
        save(a.out/'review.json',changes)
        lines.append('Chỉ số | trial-02 | tự động | chênh lệch')
        for k,v in delta.items():
            lines.append(f"{k} | {v['reference']:.6g} | {v['current']:.6g} | {v['delta']:+.6g}")
        lines.append('IoU dùng cột sau tách. Điểm tiếp xúc chỉ dùng khi chấm.')
        lines.append('Xử lý bổ sung theo loại bằng chứng '+str(changes['reasons']))
        for name,c in changes['cases'].items():
            if 'rear_comparison' in c:
                lines.append(f"{name} IoU tà sau so với trial-02 {c['rear_comparison']['iou']:.4%}")
            for key,j in c['joints'].items():
                lines.append(f"{name} {key} | P90 {j['p90']:.1f} px | ổn định {j['stable']} | chưa xác minh vị trí thật")
    else:
        lines.append('Ảnh ngoài bộ chuẩn chỉ được kiểm tra tính toàn vẹn.')
    (a.out/'summary.txt').write_text('\n'.join(lines)+'\n',encoding='utf8')


if __name__=='__main__':
    main()
