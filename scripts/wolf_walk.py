"""Render just Walk for the red-scarf FIX4 rig."""
from pathlib import Path
import sys, json, math, shutil
from PIL import Image
import wolf_walk_ik as ik
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from processing.wolf_fix4 import _prepare_fix4_scene, _render_single_frame, eval_fix3_idle

A = ROOT / 'runs/wolf-lab/fix4/A'
OUT = A / 'walk_ik_v3'
N = 24


def walk(i):
    t = math.tau*i/N
    s, c = math.sin(t), math.cos(t)
    pose = eval_fix3_idle(60*i/N)
    a, d = pose['angles'], pose['trans']
    d['torso'] = (0, .9*math.sin(2*t-.5))
    a.update(head=.65*s, torso=-.85*s, sleeve_L=1-6*c, forearm_L=-2*c-2,
             arm_R=5*c-1, tail_root=2*s, scarf_tail_root=4*math.sin(t-.6))
    return pose


def main():
    live = A/'frames_walk'
    if live.is_dir() and not (A/'walk_ik_v1').exists():
        shutil.copytree(live, A/'walk_ik_v1')
    rig = json.loads((A/'rig.json').read_bytes())
    spec = rig['rig_spec']
    scene = _prepare_fix4_scene(A,json.loads((A/'w02_manifest.json').read_bytes()),spec)
    ik.bind(spec, scene)
    OUT.mkdir(exist_ok=True)
    frames, lines = [], []
    for i in range(N):
        rgba, seg, flipped, _ = _render_single_frame(ik.apply(walk(i),spec,i/N),spec,scene)
        assert not flipped, (i, flipped)
        im = Image.fromarray(rgba)
        im.save(OUT/f'{i:03}.png')
        lines.append(seg)
        bg = Image.new('RGB', im.size, '#adbfd1')
        bg.paste(im,mask=im.getchannel('A'))
        frames.append(bg)
    box = np.array([Image.open(OUT/f'{i:03}.png').getbbox() for i in range(N)])
    crop = (*np.maximum(0,box[:,:2].min(0)-12),*np.minimum(im.size,box[:,2:].max(0)+12))
    frames = [f.crop(crop) for f in frames]
    frames[0].save(OUT/'walk.gif',save_all=True,append_images=frames[1:],duration=50,loop=0)
    clip = dict(label_vi='Đi bộ', label_en='Walk',dir='frames_walk',frames_dir='frames_walk',
                frames=N,fps=20,frame_duration_ms=50,duration_sec=N/20,lines=lines)
    (OUT/'clip.json').write_text(json.dumps(clip),encoding='utf8')


    if '--install' in sys.argv:
        shutil.copytree(OUT, live, dirs_exist_ok=True)


if __name__ == '__main__':
    main()


