"""Review-only local order and joint hypotheses on trusted analysis bundles."""
import argparse
import json
from pathlib import Path
from time import perf_counter

import cv2
import numpy as np
from PIL import Image

from .details import region_union, read_mask, digest, bbox
from .refine import proximal_edge


def nearby(m, radius):
    return cv2.dilate(m.astype('uint8'),np.ones((2*radius+1,)*2,'uint8'))>0


def separate(rgb,hair,cloth,body,protected):
    # Use nearby unambiguous interior pixels as colour examples on each side.
    radius = max(2,round(len(hair)*.006))
    zone = nearby(hair,radius) & nearby(cloth,radius) & body & ~protected
    h,c = hair.copy(),cloth.copy()
    unknown = np.zeros_like(h)
    if zone.any():
        lab = cv2.cvtColor(rgb,cv2.COLOR_RGB2LAB).astype('float32')
        roi = nearby(zone,3*radius)
        cores = [roi & m & ~zone & ~protected for m in (hair,cloth)]
        if min(int(m.sum()) for m in cores) >= 10:
            y,x = np.nonzero(roi)
            samples = np.column_stack([lab[roi],y*.65,x*.65]).astype('float32')
            train = np.concatenate([samples[m[roi]] for m in cores])
            labels = np.repeat([0,1],[m.sum() for m in cores]).astype('float32')
            _,indices = cv2.batchDistance(samples[zone[roi]],train,cv2.CV_32F,K=7)
            ratio = labels[indices].mean(axis=1)
            # Keep exclusive observations. Only adjudicate conflicts and gaps.
            # An arm union includes loose prompts. Prefer the independent hair
            # mask unless all neighbours agree it is clothing.
            gap = ~hair[zone] & ~cloth[zone]
            overlap = hair[zone] & cloth[zone]
            h[zone] = (hair[zone] & ~(overlap & (ratio==1))) | (gap & (ratio==0))
            c[zone] = (cloth[zone] & ~hair[zone]) | (overlap & (ratio==1)) | (gap & (ratio>=.75))
            unknown[zone] = gap & (ratio>0) & (ratio<.75)
    conflict = h & c
    return h & ~conflict,c & ~conflict,unknown | conflict


def tip_ratio(mask,elbow):
    y,x = np.nonzero(mask)
    if x.size<20 or np.ptp(x)<10:
        return None
    distal = (x-x.min())/np.ptp(x)
    if elbow[0]>x.mean():
        distal = 1-distal
    # A sharp wedge at a contact can indicate a disappearing contour.
    middle = (distal>=.25) & (distal<.55)
    return float(3*(distal>=.90).sum()/max(1,middle.sum()))


def relations(masks,doc):
    edges = []
    h = len(masks['hair'])
    r = max(2,round(h*.006))

    def contact(a,b,front,reason,aa=None,bb=None):
        ma = masks[a] if aa is None else aa
        mb = masks[b] if bb is None else bb
        common = ma & nearby(mb,r)
        if common.sum() < 8:
            return
        edges.append(dict(pair=[a,b],front=front,reason=reason,
                          contact_box=bbox(common),contact_px=int(common.sum()),
                          status='hypothesis' if front else 'unknown'))

    hair = masks['hair']
    face = masks['face']
    if face.any():
        x,y,u,v = bbox(face)
        yy,xx = np.indices(face.shape)
        # A fringe descending into the upper central part of the face box.
        fringe = hair & (xx>x+.15*(u-x)) & (xx<u-.15*(u-x)) & (yy<y+.45*(v-y)) & (yy>=y)
        contact('hair','face','hair' if fringe.sum()>.025*face.sum() else None,
                'fringe_in_face_box',fringe)
        long = hair & (yy>v+.04*h)
        for key in ('cloak','arm','hand'):
            # Only outer contacts with hanging hair. No order at the collar.
            outer = long & (abs(xx-(x+u)/2) > (u-x)*1.15)
            contact(key,'hair',key,'outer_contact_with_hanging_hair',bb=outer)

    weapon = masks['weapon']
    if weapon.any():
        for reg in doc['regions']:
            if reg['label'] != 'hand' or not reg['box']:
                continue
            x,y,u,v = reg['box']
            grip = np.zeros_like(weapon)
            grip[y:v,x:u] = masks['hand'][y:v,x:u]
            shaft = weapon[:,x:u]
            through = shaft[:y].sum()>v-y and shaft[v:].sum()>v-y
            contact('hand','weapon','hand' if through else None,'shaft_on_both_sides',grip)
    if 'left_forearm' in masks and 'right_forearm' in masks:
        a,b = 'left_forearm','right_forearm'
        elbows = doc['pose']['keypoints'][13:15]
        if all(e['xy'] for e in elbows):
            ta,tb = [tip_ratio(masks[k],e['xy']) for k,e in zip((a,b),elbows)]
            front = None
            if ta is not None and tb is not None and min(ta,tb)<.4 and max(ta,tb)>2*min(ta,tb):
                front = a if ta>tb else b
            contact(a,b,front,'distal_taper')
    if 'fingers' in masks:
        for s in ('left_sleeve','right_sleeve'):
            if s in masks:
                contact('fingers',s,'fingers','small_finger_patch_on_sleeve')
    return edges


def fallback(doc,folder,wrist,elbow):
    if not elbow['xy'] or not wrist['xy'] or elbow['visibility']<.35:
        return None
    height = doc['image']['height']
    candidates = []
    for reg in doc['regions']:
        if reg['label']!='hand' or not reg['area']:
            continue
        x,y,u,v = reg['box']
        if max(u-x,v-y)>.15*height:
            continue
        center = np.array([(x+u)/2,(y+v)/2])
        distance = np.linalg.norm(center-elbow['xy'])
        other = doc['pose']['keypoints'][14 if elbow['id']=='left_elbow' else 13]
        if other['xy'] and np.linalg.norm(center-other['xy']) < distance:
            continue
        if .045*height < distance < .23*height and np.linalg.norm(center-wrist['xy']) < .28*height:
            candidates.append((reg,center))
    if not candidates:
        return None
    # A cuff can also be labelled hand. Keep the distal proposal only if
    # competing boxes are aligned along the same forearm.
    reg,center = max(candidates,key=lambda item:np.linalg.norm(item[1]-elbow['xy']))
    direction = center-elbow['xy']
    if any(np.linalg.norm(other-center)>.06*height and
           (other-elbow['xy']) @ direction < .9*np.linalg.norm(other-elbow['xy'])*np.linalg.norm(direction)
           for _,other in candidates):
        return None
    pixels = np.argwhere(read_mask(folder/reg['mask']))[:,::-1]
    edge = proximal_edge(pixels,elbow['xy'])
    # Extend the proximal hand edge slightly toward the forearm under occlusion.
    axis = np.array(elbow['xy'])-center
    point = edge+.012*height*axis/np.linalg.norm(axis)
    if np.linalg.norm(point-wrist['xy'])<.04*height:
        point = (point+wrist['xy'])/2
    if np.any(point<0) or np.any(point >= [doc['image']['width'],height]):
        return None
    return dict(xy=point.tolist(), hand=reg['id'], method='partial_hand', confidence='low')


def short_hand(doc,folder,estimate,arm_folder):
    # A compact hand mask can end well before the wrist. Use a weak length
    # prior only when the arm prompt and hand centre are clearly separated.
    hand = next(r for r in doc['regions'] if r['id']==estimate['hand'])
    mask = read_mask(folder/hand['mask'])
    pixels = np.argwhere(mask)[:,::-1]
    scale = doc['image']['height']
    if len(pixels)<20 or np.ptp(pixels,axis=0).max()>=.06*scale:
        return None
    center = pixels.mean(axis=0)
    axis = estimate['points'][0]-center
    if np.linalg.norm(axis)<.05*scale:
        return None
    # Prefer the local direction for a bent forearm. A far-off elbow can
    # otherwise project the wrist across the sleeve instead of toward it.
    other = np.argwhere(read_mask(arm_folder/estimate['mask']) & ~mask)[:,::-1]
    near = other[np.linalg.norm(other-center,axis=1)<.1*scale]
    if len(near) >= .1*len(pixels):
        local = near.mean(axis=0)-center
        if np.linalg.norm(local)>.03*scale:
            if local @ axis <= 0:
                return None
            axis = local
    projected = center + .04*scale*axis/np.linalg.norm(axis)
    if np.any(projected<0) or np.any(projected>=[doc['image']['width'],scale]):
        return None
    return projected.tolist()


def joints(doc,folder,arms,masks,arm_folder=None):
    pts = {p['id']:p for p in doc['pose']['keypoints']}
    prior = {p['id']:p for p in arms['estimates'] if p['xy']}
    result = {}
    for side in ('left','right'):
        key = side+'_wrist'
        raw,elbow = pts[key],pts[side+'_elbow']
        entry = dict(raw=raw['xy'],xy=None,method='abstain')
        if key in prior:
            entry.update(xy=prior[key]['xy'],method='arms_04',hand=prior[key]['hand'])
            projected = short_hand(doc,folder,prior[key],arm_folder)
            if projected is not None:
                entry.update(xy=projected,method='short_hand_projection',confidence='low')
        elif side+'_forearm' in masks and elbow['xy']:
            forearm = masks[side+'_forearm']
            pixels = np.argwhere(forearm)[:,::-1]
            if len(pixels):
                d = np.linalg.norm(pixels-elbow['xy'],axis=1)
                end = pixels[d>=np.quantile(d,.94)].mean(axis=0)
                entry.update(method='visible_limit',limit=end.tolist(),confidence='low')
        else:
            guess = fallback(doc,folder,raw,elbow)
            if guess:
                entry.update(guess)
        result[key] = entry
        for part in ('knee','ankle'):
            k = side+'_'+part
            p = pts[k]
            usable = p['xy'] is not None and p['visibility']>=.5
            result[k] = dict(raw=p['xy'],xy=p['xy'] if usable else None,
                             method='pose' if usable else 'abstain')
    left,right = result['left_wrist'],result['right_wrist']
    if left.get('hand') and left.get('hand')==right.get('hand'):
        for entry in (left,right):
            entry.update(xy=None,method='abstain')
    return result


def process(folder,arms,details,out):
    start = perf_counter()
    doc = json.loads((folder/'analysis.json').read_text())
    arm_path = arms/'refinement.json'
    arm_info = json.loads(arm_path.read_text())
    sha = digest(folder/'analysis.json')
    if doc['version']!='0.5.0' or arm_info['analysis_sha256']!=sha:
        raise ValueError('Analysis and refinement mismatch')
    masks = {}
    info = dict(analysis_sha256=sha, arms_sha256=digest(arm_path), code_sha256=digest(Path(__file__)))
    rasters = {}
    if details:
        path = details/'details.json'
        meta = json.loads(path.read_text())
        if meta['analysis_sha256']!=sha or meta['arms_sha256']!=info['arms_sha256']:
            raise ValueError('Details mismatch')
        info['details_sha256'] = digest(path)
        for label in ('hair','face','hand'):
            masks[label] = region_union(folder,doc,{label})
        for key,file in [('cloak','cloak'),('arm','arm_coverage'),('weapon','weapon')]:
            masks[key] = read_mask(details/(file+'.png'))
        for p in meta['prompts']:
            if p['use']:
                masks[p['name']] = read_mask(details/(p['name']+'.png'))
        body = read_mask(folder/doc['character']['mask'])
        with Image.open(folder/doc['image']['original']) as src:
            rgb = np.array(src.convert('RGB'))
        apparel = (masks['cloak'] | masks['arm']) & ~masks['hand']
        h,c,unknown = separate(rgb,masks['hair'],apparel,body,masks['hand']|masks['face']|masks['weapon'])
        rasters.update(hair=h, apparel_contact=c, unknown=unknown)
        masks['hair'] = h
        info['relations'] = relations(masks,doc)
    info['joints'] = joints(doc,folder,arm_info,masks,arms)
    target = out/folder.name
    target.mkdir(parents=True,exist_ok=False)
    for key,m in rasters.items():
        Image.fromarray(m.astype('uint8')*255).save(target/(key+'.png'))
    info['elapsed_ms'] = round((perf_counter()-start)*1000)
    (target/'visibility.json').write_text(json.dumps(info,indent=2,allow_nan=False))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('root',type=Path)
    parser.add_argument('arms',type=Path)
    parser.add_argument('--details',type=Path)
    parser.add_argument('--out',type=Path,required=True)
    args = parser.parse_args()
    cv2.setNumThreads(1)
    paths = sorted(args.root.glob('*/analysis.json'))
    if not paths:
        parser.error('Missing inputs')
    for path in paths:
        n = path.parent.name
        process(path.parent,args.arms/n,args.details/n if args.details else None,args.out)


if __name__=='__main__':
    main()
