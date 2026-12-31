"""Package existing M0.5 observations without re-running inference."""
import argparse
import hashlib
import json
import math
import re
import shutil
from itertools import combinations
from pathlib import Path

import jsonschema
import numpy as np
from PIL import Image

DOCS = Path(__file__).resolve().parents[1]/'docs'/'architecture'
STAGES = dict(baseline='analysis.json', arms='refinement.json', details='details.json',
              visibility='visibility.json')


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def local(folder, name):
    if not re.fullmatch(r'[a-z0-9_]+\.[a-z0-9]+', name):
        raise ValueError(f'Invalid file name {name}')
    path = folder/name
    if path.resolve().parent != folder.resolve():
        raise ValueError('File outside bundle')
    return path


def verify_chain(data):
    base,arms,details,vis = [data[k] for k in STAGES]
    hashes = data['inputs']
    for stage in (arms,details,vis):
        if stage['analysis_sha256'] != hashes['baseline']:
            raise ValueError('Wrong baseline')
    for stage in (arms,details):
        if (stage['input_sha256'] != base['image']['sha256'] or
                stage['sam_sha256'] != base['models']['sam']['sha256']):
            raise ValueError('Wrong image or SAM')
    if (details['arms_sha256'] != hashes['arms'] or vis['arms_sha256'] != hashes['arms']
            or vis['details_sha256'] != hashes['details']):
        raise ValueError('Mixed refinement runs')


def common_box(boxes):
    x,y,u,v = zip(*boxes)
    return max(x)<min(u) and max(y)<min(v)


def order_conflicts(edges):
    # Cycles are contradictory only in a common contact area.
    graph = {}
    for edge in edges:
        front = edge['front']
        if front is None:
            continue
        a,b = edge['pair']
        if a==b or front not in (a,b):
            raise ValueError('Invalid local order')
        graph.setdefault(front,[]).append((b if a==front else a,edge['contact_box']))
    def walk(path,boxes):
        for target,box in graph.get(path[-1],[]):
            if not common_box(boxes+[box]):
                continue
            if target==path[0]:
                yield path
            elif target>path[0] and target not in path:
                yield from walk(path+[target],boxes+[box])
    for start in graph:
        yield from walk([start],[])


def conflicts(data, masks):
    base = data['baseline']
    issues = []
    def flag(code,level,targets,message):
        issues.append(dict(code=code,level=level,targets=targets,message=message))

    for k,p in data['visibility']['joints'].items():
        if p['xy'] is None:
            flag('withheld_joint','unresolved',[k],'Chưa đủ bằng chứng để đặt khớp. Không dùng làm điểm xoay.')
        elif p['raw']:
            distance = math.dist(p['raw'],p['xy'])
            if distance > .05*base['image']['height']:
                flag('joint_shift','review',[k],f'Ước lượng mới cách điểm Pose gốc {distance:.1f} px.')

    for cycle in order_conflicts(data['visibility']['relations']):
        flag('order_cycle','unresolved',cycle,'Thứ tự tạo thành vòng tại vùng tiếp xúc chung.')
    for a,b in [('hair','apparel_contact'),('left_forearm','right_forearm')]:
        if a in masks and b in masks:
            shared = int((masks[a]&masks[b]).sum())
            if shared:
                flag('ownership','unresolved',[a,b],f'{shared} pixel được gán cho cả hai vùng.')
    uncertain = int(masks['unknown'].sum())
    if uncertain:
        flag('boundary','unresolved',['unknown'],f'{uncertain} pixel chưa phân biệt được tóc với trang phục.')
    missing = int((masks['weapon'] & ~masks['foreground_with_weapon']).sum())
    outside = int((masks['weapon'] & ~masks['silhouette']).sum())
    if missing:
        flag('weapon_loss','unresolved',['weapon','foreground_with_weapon'],f'Tiền cảnh thiếu {missing} pixel vũ khí.')
    elif outside:
        flag('weapon_preserved','resolved',['weapon'],f'Đã giữ {outside} pixel vũ khí ngoài đường bao SAM.')
    rejected = [r['id'] for r in base['regions'] if r['label']=='cape']
    if rejected and not masks['cloak'].any():
        flag('cloak_rejected','review',rejected,'Đề xuất áo choàng gốc bị loại. Kiểm tra vạt áo hoặc áo choàng ngắn.')
    def duplicate(a,b):
        return (a&b).sum() > .9*(a|b).sum()
    for r in base['regions']:
        if duplicate(masks[r['id']],masks['silhouette']):
            flag('whole_body','review',[r['id']],f"Vùng {r['label']} trùng gần toàn bộ nhân vật.")
    for a,b in combinations(base['regions'],2):
        if duplicate(masks[a['id']],masks[b['id']]):
            flag('duplicate','review',[a['id'],b['id']],'Hai vùng gốc có IoU trên 90%.')
    labels = {r['id']:r['label'] for r in base['regions']}
    for edge in base['occlusions']:
        if not edge['front']:
            continue
        def semantic(k):
            return {'cape':'cloak','sword spear':'weapon'}.get(labels[k],labels[k])
        for refined in data['visibility']['relations']:
            if (refined['front'] and set(map(semantic,edge['pair']))==set(refined['pair'])
                    and semantic(edge['front'])!=refined['front']):
                flag('order_disagreement','review',refined['pair'],'Thứ tự cục bộ khác giả thuyết độ sâu gốc.')
    return issues


def validate(folder,data):
    for key,file in [('baseline','analysis.schema.json'),(None,'unified.schema.json')]:
        schema = json.loads((DOCS/file).read_text(encoding='utf8'))
        jsonschema.validate(data[key] if key else data,schema)
    verify_chain(data)
    base = data['baseline']
    im = base['image']
    size = (im['width'],im['height'])
    if digest(local(folder,im['source']))!=im['sha256']:
        raise ValueError('Wrong source')
    for name,sha in data['files'].items():
        if digest(local(folder,name))!=sha:
            raise ValueError('Changed file '+name)
    with Image.open(folder/im['original']) as original, Image.open(folder/im['source']) as src:
        if original.mode!='RGBA' or original.size!=size or not np.array_equal(original,src.convert('RGBA')):
            raise ValueError('Invalid original')
    with Image.open(folder/base['depth']['path']) as depth:
        if depth.size!=size or np.asarray(depth).dtype!=np.uint16:
            raise ValueError('Invalid depth')
    masks = {}
    for k,m in data['masks'].items():
        with Image.open(local(folder,m['path'])) as img:
            a = np.asarray(img)
            if img.mode!='L' or img.size!=size or not ((a==0)|(a==255)).all():
                raise ValueError('Invalid mask '+k)
            masks[k] = a>0
            if m['area']!=int(masks[k].sum()):
                raise ValueError('Wrong area '+k)
    required = {im['source'],im['original'],base['depth']['path']} | {m['path'] for m in data['masks'].values()}
    if 'fusion' in data:
        required.add('fusion_alpha.png')
        with Image.open(local(folder,'fusion_alpha.png')) as alpha:
            if alpha.size!=size or alpha.mode!='L' or np.any(np.asarray(alpha)[masks['weapon']]!=255):
                raise ValueError('Invalid fusion alpha or unprotected weapon')
        if (masks['fusion_added'] & (masks['own_pending'] | masks['unknown'] | masks['own_disputed'])).any():
            raise ValueError('Forbidden assignment')
        if int(masks['fusion_added'].sum())!=data['ownership']['audit']['after']['single']-data['fusion']['before']['single']:
            raise ValueError('Stale fusion counts')
        if data['fusion']['parts'].keys()!=data['ownership']['palette'].keys():
            raise ValueError('Invalid fusion labels')
        for name,part in data['fusion']['parts'].items():
            if int((masks['fusion_added']&masks['own_'+name]).sum())!=part['added']:
                raise ValueError('Incorrect added area')
        for k,j in data['visibility']['joints'].items():
            selected = data['fusion']['joints'][k]['selected']
            if (j['xy'] is None)!=(selected is None) or (selected and not (0<=selected[0]<size[0] and 0<=selected[1]<size[1])):
                raise ValueError('Invalid fused joint')
    if 'geometry' in data:
        geo = data['geometry']
        if geo['source']!=data['fusion']['source']:
            raise ValueError('Geometry source mismatch')
        for k,h in geo['hidden'].items():
            x,y = h['xy']
            if (data['fusion']['joints'][k]['selected'] is not None or
                not (0<=x<size[0] and 0<=y<size[1] and math.isfinite(h['spread_px']) and h['spread_px']>=0)):
                raise ValueError('Invalid hidden candidate')
        if int((masks['own_overlap']&masks['fusion_added']).sum())!=geo['seams']['selected']:
            raise ValueError('Seam count mismatch')
        if 'own_rear_hem' in masks:
            pairs = data['ownership']['audit']['order_after']['comparable']
            if not all(p in pairs for p in (['hem','leg'],['leg','rear_hem'])):
                raise ValueError('Missing local layer evidence')
    if required!=set(data['files']):
        raise ValueError('Incomplete manifest')
    if not {'arm','cloak','weapon','hair','apparel_contact','unknown','face','hand',
            'silhouette','pose','foreground_with_weapon'} <= masks.keys():
        raise ValueError('Missing required masks')
    if not np.array_equal(masks['foreground_with_weapon'],masks['silhouette']|masks['weapon']):
        raise ValueError('Incorrect extended foreground')
    for p in data['arms']['upper']+data['arms']['estimates']:
        if p['mask'] not in required or p.get('cuff_mask',p['mask']) not in required:
            raise ValueError('Missing arm evidence')
    for p in data['details']['prompts']:
        if p['name'] not in masks:
            raise ValueError('Missing detail evidence')
    for r in base['regions']:
        if r['mask']!=data['masks'][r['id']]['path'] or r['area']!=data['masks'][r['id']]['area']:
            raise ValueError('Region mismatch')
    pts = {p['id']:p['xy'] for p in base['pose']['keypoints']}
    for name,j in data['visibility']['joints'].items():
        if j['raw']!=pts[name]:
            raise ValueError('Wrong joint source')
        for xy in [j['xy'],j.get('limit')]:
            if xy is not None and not (0<=xy[0]<size[0] and 0<=xy[1]<size[1]):
                raise ValueError('Joint outside canvas')
        if (j['method'] in ('visible_limit','abstain')) != (j['xy'] is None):
            raise ValueError('Inconsistent joint status')
    for edge in data['visibility']['relations']:
        x,y,u,v = edge['contact_box']
        if not set(edge['pair'])<=masks.keys() or not (0<=x<u<=size[0] and 0<=y<v<=size[1]):
            raise ValueError('Invalid contact')
    if conflicts(data,masks)!=data['conflicts']:
        raise ValueError('Stale conflict index')
    if 'ownership' in data:
        verify_partition(data['ownership'],masks)


def verify_partition(ownership,masks):
    labels = ownership['palette']
    if not labels or not all(re.fullmatch('[a-z_]+',k) and re.fullmatch('[a-f0-9]{6}',v)
                             for k,v in labels.items()):
        raise ValueError('Invalid ownership palette')
    domain = masks['own_domain']
    assigned = sum(masks['own_'+k].astype('int32') for k in labels)
    if not np.array_equal(assigned+masks['own_pending'],domain):
        raise ValueError('Owners duplicate pixels or leave undocumented gaps')
    if not np.array_equal(masks['own_disputed'],masks['own_pending'] & masks['own_overlap']):
        raise ValueError('Incorrect pending overlap mask')
    audit = ownership['audit']
    if (audit['after']['single']!=int(assigned.sum()) or audit['after']['total']!=int(domain.sum())
            or audit['before']['overlap']!=int(masks['own_overlap'].sum())
            or audit['contested_remaining']!=int(masks['own_disputed'].sum())):
        raise ValueError('Ownership statistics mismatch')


def build(paths,target):
    sources = {k:local(paths[k],v) for k,v in STAGES.items()}
    data = {k:json.loads(p.read_text(encoding='utf8')) for k,p in sources.items()}
    data.update(version='0.5.1',inputs={k:digest(p) for k,p in sources.items()},masks={},files={})
    verify_chain(data)
    base = data['baseline']
    jsonschema.validate(base,json.loads((DOCS/'analysis.schema.json').read_text()))
    target.mkdir(parents=True,exist_ok=False)
    masks = {}
    def copy(stage,name):
        if name in data['files']:
            raise ValueError('Duplicate file '+name)
        dest = target/name
        shutil.copyfile(local(paths[stage],name),dest)
        data['files'][name] = digest(dest)
    def register(k,stage,name,enabled=True):
        if k in masks:
            raise ValueError('Duplicate mask '+k)
        if stage!='derived':
            copy(stage,name)
        with Image.open(target/name) as img:
            masks[k] = np.asarray(img)>0
        data['masks'][k] = dict(path=name,stage=stage,area=int(masks[k].sum()),enabled=enabled)
    for name in (base['image']['source'],base['image']['original'],base['depth']['path']):
        copy('baseline',name)
    register('pose','baseline',base['pose']['mask'])
    register('silhouette','baseline',base['character']['mask'])
    for r in base['regions']:
        register(r['id'],'baseline',r['mask'])
    for p in data['arms']['estimates']+data['arms']['upper']:
        register(Path(p['mask']).stem,'arms',p['mask'],p.get('use',True))
        if 'cuff_mask' in p:
            register(Path(p['cuff_mask']).stem,'arms',p['cuff_mask'],p['use_cuff'])
    for k in ['arm_coverage','cloak','weapon','foreground_with_weapon']:
        register('arm' if k=='arm_coverage' else k,'details',k+'.png')
    for p in data['details']['prompts']:
        register(p['name'],'details',p['name']+'.png',p['use'])
    for k in ['hair','apparel_contact','unknown']:
        register(k,'visibility',k+'.png')
    for k in ('face','hand'):
        union = np.zeros_like(masks['pose'])
        for r in base['regions']:
            if k in r['label'].split():
                union |= masks[r['id']]
        name = k+'.png'
        Image.fromarray(union.astype('uint8')*255).save(target/name)
        data['files'][name] = digest(target/name)
        register(k,'derived',name)
    data['conflicts'] = conflicts(data,masks)
    validate(target,data)
    (target/'analysis.json').write_text(json.dumps(data,indent=2,allow_nan=False),encoding='utf8')
    return {k:sum(i['level']==k for i in data['conflicts']) for k in ('unresolved','review','resolved')}


def main():
    parser = argparse.ArgumentParser()
    for k in STAGES:
        parser.add_argument(k,type=Path)
    parser.add_argument('--out',type=Path,required=True)
    args = parser.parse_args()
    inputs = {k:getattr(args,k) for k in STAGES}
    names = sorted(p.parent.name for p in args.baseline.glob('*/analysis.json'))
    if not names or any({p.parent.name for p in inputs[k].glob('*/'+v)}!=set(names) for k,v in STAGES.items()):
        parser.error('All stages must contain the same nonempty set of cases')
    args.out.mkdir(parents=True,exist_ok=False)
    result = {}
    for name in names:
        result[name] = build({k:path/name for k,path in inputs.items()},args.out/name)
    (args.out/'audit.json').write_text(json.dumps(result,indent=2))
    print(result)


if __name__=='__main__':
    main()
