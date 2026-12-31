"""Robust hypotheses only. Never promote hidden points to visible pivots."""
import numpy as np


def wrist(old,vit,dw,elbow):
    from scipy.optimize import least_squares
    visible = old.get('xy')
    anchor = np.array(visible or old.get('limit') or old['raw'],float)
    if visible and old['method']!='partial_hand':
        return anchor.tolist()
    # Keep visible-end evidence, discount a pose far from the other two.
    evidence = np.array([anchor,vit,dw],float)
    distances = np.linalg.norm(evidence-anchor,axis=1)
    spread = np.linalg.norm(evidence[1]-evidence[2])
    if visible and (spread>16 or min(distances[1:])>32):
        return anchor.tolist()
    elbow = np.asarray(elbow)
    lengths = np.linalg.norm(evidence-elbow,axis=1)
    weights = np.where(distances>32,.12,1.)
    weights[0] = 1.2 if visible else .65
    def residual(x):
        return np.r_[((x-evidence)*weights[:,None]).ravel(),
                     .45*(np.linalg.norm(x-elbow)-np.median(lengths))]
    return least_squares(residual,anchor,loss='soft_l1',f_scale=8).x.tolist()


def legs(hips,observations,shape):
    from scipy.optimize import least_squares
    hips = np.asarray(hips)
    data = np.asarray(observations,float)  # side, joint, detector, xy
    start = np.median(data,axis=2)
    def residual(x):
        p = x.reshape(2,2,2)
        chain = np.concatenate((hips[:,None],p),axis=1)
        vectors = np.diff(chain,axis=1)
        lengths = np.linalg.norm(vectors,axis=2)
        return np.r_[((p[:,:,None]-data)*np.array([.8,1,.7])[None,None,:,None]).ravel(),
                     lengths[0]-lengths[1],.55*(lengths[:,0]-lengths[:,1]),
                     .45*(vectors[:,0,0]-vectors[:,1,0]),np.minimum(0,vectors[:,:,1]).ravel()]
    return least_squares(residual,start.ravel(),loss='soft_l1',f_scale=12,
                         bounds=(0,np.tile(np.array(shape[::-1])-1,4))).x.reshape(2,2,2)


def hypotheses(doc,shape):
    joints = doc['fusion']['joints']
    previous = doc['visibility']['joints']
    pts = doc['baseline']['pose']['keypoints']
    keys = [s+'_'+j for s in ('left','right') for j in ('knee','ankle')]
    output = {}
    if all(k in joints and not joints[k]['selected'] and previous[k]['raw'] for k in keys):
        data = [[previous[k]['raw'],joints[k]['vitpose'],joints[k]['dwpose']] for k in keys]
        hips = [p['xy'] for p in pts[23:25]]
        if all(hips):
            fitted = legs(hips,np.array(data).reshape(2,2,3,2),shape)
            output.update(zip(keys,fitted.reshape(4,2).tolist()))
    for i,k in enumerate(('left_wrist','right_wrist')):
        j = joints[k]
        elbow = pts[13+i]['xy']
        if not j['selected'] and elbow and (previous[k].get('limit') or previous[k]['raw']):
            output[k] = wrist(previous[k],j['vitpose'],j['dwpose'],elbow)
    return {k:dict(xy=xy,spread_px=round(max(np.linalg.norm(np.subtract(xy,p))
                  for p in [joints[k]['vitpose'],joints[k]['dwpose'],previous[k]['raw']] if p),2))
            for k,xy in output.items() if 0<=xy[0]<shape[1] and 0<=xy[1]<shape[0]}
