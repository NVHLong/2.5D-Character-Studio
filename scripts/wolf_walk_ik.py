"""Two-link leg IK for FIX4. Coordinates in half-scale working pixels."""
from math import sin, cos, pi, radians, sqrt
import numpy as np

# Hip, rest knee, ankle, and link lengths for the three-quarter view.
LEGS = {
    'L': ((218,475),(201,558),(174,655),91,98),
    'R': ((299,475),(316,558),(319,655),91,98),
}


def bind(spec, scene):
    from pathlib import Path
    from processing.wolf_fix1 import _load_s, _prep_crop
    # Full transparent sprite. The shaft axis lies at 44% of texture width.
    asset = Path(__file__).parent/'assets/wolf/boot_v3.png'
    tex, origin = _prep_crop(_load_s(asset, (158,163)))
    for side,(hip,knee,ankle,_,_) in LEGS.items():
        top, shin, boot = f'leg_{side}_top', f'shin_{side}', f'boot_{side}'
        next(b for b in spec['bones'] if b['name']==top).update(pivot=hip,tip=knee)
        x = ankle[0]
        next(b for b in spec['bones'] if b['name']==boot).update(pivot=(x,721),tip=(x,603))
        sprite = next(it for it in scene['items'] if it['name']==boot)
        sprite.update(tex=tex,origin=(x-(71 if side=="L" else 69)+origin[0],575+origin[1]))
        spec['bones'].append(dict(name=shin,parent=top,pivot=knee,tip=ankle,kind='limb'))
        for it in scene['items']:
            if it['name'] not in (f'leg_{side}',f'patch:leg_{side}_joint_margins'):
                continue
            mesh = it['mesh']
            y = mesh['uv'][:,1]
            # Keep shorts and boot overlaps attached to the adjoining rigid parts.
            upper = np.clip((530-y)/25,0,1)
            lower = np.clip((y-568)/43,0,1)
            bend = np.clip((y-519)/78,0,1)
            middle = 1-upper-lower
            mesh['weights'] = {'hips':upper,top:middle*(1-bend),shin:middle*bend,boot:lower}
            mesh['bone_names'] = list(mesh['weights'])


def solve(h, target, a, b, projection):
    delta = target-h
    d = np.linalg.norm(delta)
    if not abs(a-b)<d<a+b:
        raise ValueError(f'Unreachable foot target {d}')
    u = delta/d
    along = (a*a-b*b+d*d)/(2*d)
    radius = sqrt(a*a-along*along)
    # Knee points partly towards the viewer. Preserve both lengths in 3D.
    pole = np.array([u[1],-u[0]])*projection
    k = h+along*u+radius*pole
    depth = radius*sqrt(1-projection**2)
    for end,length in ((h,a),(target,b)):
        assert abs(np.linalg.norm(np.r_[k-end,depth])-length)<1e-6
    return k


def apply(pose, spec, phase):
    angles, trans = pose['angles'], pose['trans']
    # L is screen-left. Shift toward the opposite (supporting) boot.
    t = 2*pi*phase
    trans['hips'] = (5*sin(t-.22), 6+3.7*sin(2*t+.04))
    for side,shift in [('L',0),('R',.5)]:
        p = ((phase+shift)%1)*2
        boot = 'boot_'+side
        # Relative foot travel along the projected floor, with double support.
        # 0 = rear contact, .5 = passing, 1 = front contact.
        u = min(1.,max(0.,(p-.08)/.84))
        travel = -1-2*p+4*u*u*(3-2*u)
        rise = sin(pi*u)**2
        # Roll around toe before release and heel as weight lands.
        rear = min(p,2-p)
        toe = max(0.,1-rear/.32)**2*(1+2*rear/.32)
        heel = max(0.,1-abs(p-1)/.25)**2*(1+2*abs(p-1)/.25)
        angles[boot] = 4*toe-3*heel+rise*(2+6*cos(pi*u))
        pitch = radians(angles[boot])
        roll = (49 if pitch>0 else -36)*sin(pitch)
        center = 15 if side=='L' else -1
        # Align the soles in depth, accounting for the original offset.
        trans[boot] = (center+14*travel, 4*travel-16*rise-roll)
        hip,knee,ankle,a,b = LEGS[side]
        pivot = np.array(next(x['pivot'] for x in spec['bones'] if x['name']==boot))
        theta = radians(angles[boot])
        rot = np.array([[cos(theta),-sin(theta)],[sin(theta),cos(theta)]])
        goal = pivot+trans[boot]+rot@(ankle-pivot)
        h = np.array(hip)+trans['hips']
        k = solve(h,goal,a,b,.30)
        # Inverse-bind transforms for projected thigh and shin.
        for name,src,dst in [(f'leg_{side}_top',np.subtract(knee,hip),k-h),
                             (f'shin_{side}',np.subtract(ankle,knee),goal-k)]:
            m = np.eye(2)+np.outer(dst-src,src)/(src@src)
            offset = h-m@hip if name.startswith('leg') else k-m@knee
            pose.setdefault('ik_world',{})[name] = np.vstack((np.column_stack((m,offset)),[0,0,1]))
    return pose

