"""M1 pilot. Read a verified CPU scan, leave it immutable, export a new test bundle."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import uuid
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scripts.scan import ROOT, AUTO, index, read, save, sha, lock
from scripts.evaluate_trial import verify

PILOT=Path('runs/m1')
SIDES=('left_','right_')
PARTS=('upper_arm','forearm','hand','thigh','shin','boot')
EXPECTED={'face','neck','hair','torso','belt','hem'}|{s+p for s in SIDES for p in PARTS}


def rgba(path):
    with Image.open(path) as im:
        return np.array(im.convert('RGBA'))


def write(path,array):
    path.parent.mkdir(parents=True,exist_ok=True)
    Image.fromarray(array).save(path)


def families(name):
    # A donor may continue only under a specified occluder. Widths in source pixels.
    if name=='crossed':
        return {'rear_hem':{'bag':12,'hem':12,'left_thigh':8,'right_thigh':8}}
    donors={'face':{'hair':9},'neck':{'face':8,'hair':6,'torso':7},
            'torso':{'belt':12,'hair':6,'neck':5},'hem':{'belt':10}}
    for s in SIDES:
        donors['torso'][s+'upper_arm']=10
        donors[s+'upper_arm']={'torso':8,s+'forearm':9}
        donors[s+'forearm']={s+'upper_arm':9,s+'hand':8}
        donors[s+'hand']={s+'forearm':6}
        donors[s+'thigh']={'hem':14,'belt':10,s+'shin':10}
        donors[s+'shin']={s+'thigh':10,s+'boot':10}
        donors[s+'boot']={s+'shin':7}
    return donors


def reconstruct(layers,name):
    """Extend only opaque interior samples. No source texture from the occluder."""
    from scipy.ndimage import distance_transform_edt
    shape=next(iter(layers.values())).shape[:2]
    best=np.full(shape,np.inf)
    winner=np.zeros(shape,np.int16)
    output={}
    for i,(k,src) in enumerate(layers.items(),1):
        limits=families(name).get(k,{})
        if not limits:
            continue
        support=(src[:,:,3]==255).astype('uint8')
        if k=='face':
            # Exclude eyelashes, brows and deep shadows when extending the forehead.
            r,g,b=src[:,:,:3].astype(int).transpose(2,0,1)
            support[(r<180)|(g<115)|(r<g)|(g<b-8)]=0
        core=cv2.erode(support,np.ones((5,5),'uint8'))>0
        if not core.any():
            continue
        distance,nearest=distance_transform_edt(~core,return_indices=True)
        for other,limit in limits.items():
            target=(layers[other][:,:,3]==255)&(distance<=limit+2)&(distance<best)
            winner[target]=i
            best[target]=distance[target]
        y,x=np.where(winner==i)
        sy,sx=nearest[:,y,x]
        # Reflect a short distance into the donor. Fall back to its own interior at corners.
        ry=np.clip(2*sy-y,0,shape[0]-1)
        rx=np.clip(2*sx-x,0,shape[1]-1)
        ok=core[ry,rx]
        patch=np.zeros_like(src)
        patch[y,x]=src[np.where(ok,ry,sy),np.where(ok,rx,sx)]
        output[k]=patch
    for i,k in enumerate(layers,1):
        if k in output:
            output[k][winner!=i]=0
    return {k:p for k,p in output.items() if p[:,:,3].any()}


def pivot(k,doc,mask):
    if k=='rear_hem':
        y,x=np.where(mask)
        return [int(np.median(x[y<=y.min()+6])),int(y.min()+3)]
    pts={p['id']:p['xy'] for p in doc['baseline']['pose']['keypoints']}
    for s in SIDES:
        if k.startswith(s):
            joint=s+dict(zip(PARTS,('shoulder','elbow','wrist','hip','knee','ankle')))[k[len(s):]]
            point=doc['fusion']['joints'].get(joint,{}).get('selected') or pts[joint]
            return np.rint(point).astype(int).tolist()
    y,x=np.where(mask)
    if k in ('face','hair','neck'):
        return [int(np.median(x)),int(np.percentile(y,90))]
    return [int(np.median(x)),int(np.percentile(y,8))]


def z_order(k):
    # Local display order for isolated tests, not an inferred global rig.
    return {'rear_hem':0,'neck':1,'shin':2,'thigh':3,'boot':4,'torso':5,'hem':6,
            'belt':7,'face':8,'upper_arm':9,'forearm':10,'hand':11,'hair':12}.get(
                k.removeprefix('left_').removeprefix('right_'),13)


def make_case(name,src,trial,dst):
    dst.mkdir(parents=True)
    doc=read(src/'analysis.json')
    d=read(trial/'trial.json')
    if d['source']!=sha(src/'analysis.json') or doc['baseline']['image']['sha256']!=sha(Path('fixtures')/(name+'.png')):
        raise ValueError('Wrong source for '+name)
    verify(trial,src,d)
    original=rgba(src/'original.png')
    target=original.copy()
    target[:,:,3]=np.asarray(Image.open(src/'fusion_alpha.png'))
    target[target[:,:,3]==0]=0
    layers={k:rgba(trial/'layers'/(k+'.png')) for k in d['layers']}
    residual=rgba(trial/'residual.png')
    coverage=np.zeros(target.shape[:2],np.uint16)
    merged=np.zeros_like(target)
    hashes=set()
    for k,layer in {**layers,'residual':residual}.items():
        if layer.shape!=target.shape:
            raise ValueError('Canvas '+k)
        active=layer[:,:,3]>0
        if k!='residual':
            digest=d['layers'][k]['sha256']
            if not active.any() or digest in hashes:
                raise ValueError('Empty or duplicate '+k)
            hashes.add(digest)
        merged[active]=layer[active]
        coverage+=active
        write(dst/'layers'/(k+'.png'),layer)
    diff=cv2.absdiff(merged,target)
    if diff.any() or coverage.max()>1:
        raise ValueError('Lossy reassembly or overlap')
    write(dst/'original.png',original)
    write(dst/'foreground_mask.png',target[:,:,3])
    write(dst/'reassembled.png',merged)
    write(dst/'difference.png',diff.max(axis=2))
    patches=reconstruct(layers,name)
    total=np.zeros_like(target)
    evidence={}
    for k,patch in patches.items():
        m=patch[:,:,3]>0
        if np.any(m&((target[:,:,3]!=255)|(layers[k][:,:,3]>0)|(total[:,:,3]>0))):
            raise ValueError('Invalid hidden support '+k)
        total[m]=patch[m]
        write(dst/'recovered'/(k+'.png'),patch)
        write(dst/'masks'/(k+'.png'),patch[:,:,3])
        evidence[k]={other:int((m&(layer[:,:,3]>0)).sum()) for other,layer in layers.items()
                     if (m&(layer[:,:,3]>0)).any()}
    write(dst/'recovered.png',total)
    keys=list(layers) if name=='front' else ['rear_hem']
    if not set(keys)<=layers.keys() or name=='front' and EXPECTED!=set(keys):
        raise ValueError('Review pilot layer set')
    parts={}
    for k in keys:
        m=layers[k][:,:,3]>0
        lower=np.zeros_like(target)
        upper=residual.copy()
        for other,layer in layers.items():
            if k==other:
                continue
            active=layer[:,:,3]>0
            canvas=lower if z_order(other)<z_order(k) else upper
            canvas[active]=layer[active]
        fixed=total.copy()
        fixed[~m]=0
        extension=patches.get(k,np.zeros_like(target))
        for key,array in [('below',lower),('above',upper),('fixed',fixed),('extension',extension)]:
            write(dst/'motion'/k/(key+'.png'),array)
        parts[k]=dict(pivot=pivot(k,doc,m),pixels=int(m.sum()),fixed=int((fixed[:,:,3]>0).sum()),
                      extension=int((extension[:,:,3]>0).sum()))
    # Distinguish segmentation gaps from real gaps revealed by motion.
    report=dict(canvas=list(target.shape[1::-1]),layers=len(layers),empty=0,duplicates=0,
                overlap=int((coverage>1).sum()),rest_difference=int((diff.max(axis=2)>0).sum()),
                alpha_difference=int((diff[:,:,3]>0).sum()),partial_alpha=int(((target[:,:,3]>0)&(target[:,:,3]<255)).sum()),
                residual=int((residual[:,:,3]>0).sum()),recovered=int((total[:,:,3]>0).sum()),
                missing_labels=sorted(EXPECTED-set(layers)),anatomy_verified=False,
                recovery_by_occluder=evidence,confidence='low')
    save(dst/'quality_report.json',report)
    save(dst/'metadata.json',dict(name=name,parts=parts,source=sha(src/'analysis.json'),
         trial=sha(trial/'trial.json'),canvas=report['canvas'],source_layers=d['layers'],
         recovery='local interior reflection, low confidence',order={k:z_order(k) for k in layers}))
    return keys


def godot(folder,check):
    exe=os.getenv('GODOT_EXE') or shutil.which('godot') or r'D:\Godot_v4.7.2-stable_win64_console.exe'
    cmd=[exe,'--path','godot','--log-file',str((folder/'viewer.log').resolve())]
    if check:
        cmd+=['--headless']
    cmd+=['res://m1.tscn','--',folder.resolve().as_posix()]
    if check:
        for option,expected in [('--check','M1_CHECK_OK 190'),('--check-ui','M1_UI_OK')]:
            r=subprocess.run(cmd+[option],capture_output=True,encoding='utf8',errors='replace',timeout=180)
            print(r.stdout,r.stderr)
            (folder/(option[2:]+'.log')).write_text(r.stdout+r.stderr,encoding='utf8')
            if r.returncode or 'ERROR:' in r.stderr+r.stdout or expected not in r.stdout:
                raise RuntimeError('M1 Godot validation failed')
    else:
        subprocess.run(cmd,check=True)


def summarize(folder,cases):
    results={}
    for name,parts in cases.items():
        path=folder/name
        target=rgba(path/'reassembled.png')
        report=read(path/'quality_report.json')
        rows={}
        for k in parts:
            moving=rgba(path/'layers'/(k+'.png'))[:,:,3]>=128
            static=(target[:,:,3]>=128)&~moving
            near=moving&(cv2.distanceTransform((~static).astype('uint8'),cv2.DIST_L2,5)<=10)
            top=rgba(path/'motion'/k/'above.png')[:,:,3]==255
            rows[k]={}
            for dx,angle in [(-9,0),(9,0),(0,-6),(0,6)]:
                frames=[rgba(path/'checks'/f'{k}_{dx}_{angle}_{i}.png') for i in (0,1)]
                if any(im.shape!=target.shape or not np.array_equal(im[top],target[top]) for im in frames):
                    raise ValueError('Moved protected foreground '+k)
                holes=[moving&(im[:,:,3]<128) for im in frames]
                if np.any(holes[1]&~holes[0]):
                    raise ValueError('Recovery introduced holes')
                if not np.any(frames[0]!=target):
                    raise ValueError('Static test '+k)
                row=dict(before=int(holes[0].sum()),after=int(holes[1].sum()),
                         near_before=int((near&holes[0]).sum()),near_after=int((near&holes[1]).sum()),
                         exposed_recovery=int(np.any(frames[0]!=frames[1],axis=2).sum()))
                if dx==9 and row['before']!=read(path/'metadata.json')['source_layers'][k]['vacated']:
                    raise ValueError('M0.5 shift mismatch '+k)
                rows[k][f'{dx}_{angle}']=row
        summary={pose:{key:sum(r[pose][key] for r in rows.values()) for key in row} for pose in rows[k]}
        report.update(motion=rows,summary=summary,frames=len(parts)*10,
                      near_definition='within 10 px of static alpha >=128, inside original moving layer',
                      count_definition='sum over independent poses, not distinct character pixels')
        save(path/'quality_report.json',report)
        results[name]=dict(frames=report['frames'],summary=summary,recovered=report['recovered'])
        print(name,results[name])
    save(folder/'summary.json',results)
    preview(folder)


def preview(folder):
    examples=[('front','left_upper_arm',9,0,'Vai trái'),('front','belt',0,6,'Thắt lưng'),
              ('front','hem',9,0,'Tà trước'),('crossed','rear_hem',0,6,'Tà sau')]
    def font(size):
        return ImageFont.truetype('segoeui.ttf',size)
    sheet=Image.new('RGB',(1010,1170),'#111c2b')
    draw=ImageDraw.Draw(sheet)
    for i,title in enumerate(['Tư thế gốc','Khi di chuyển','Có phục dựng','Vùng hở đã lấp']):
        draw.text((194+225*i,24),title,fill='#67ecd1',font=font(18),anchor='mt')
    for j,(name,k,dx,angle,label) in enumerate(examples):
        p=folder/name
        m=rgba(p/'layers'/(k+'.png'))[:,:,3]>=128
        a,b=[rgba(p/'checks'/f'{k}_{dx}_{angle}_{i}.png') for i in (0,1)]
        base=rgba(p/'reassembled.png')
        closed=m&(a[:,:,3]<128)&(b[:,:,3]>=128)
        overlay=b.copy()
        overlay[:,:,:3]//=3
        overlay[closed]=[103,236,209,255]
        y,x=np.where(m)
        box=(max(0,x.min()-28),max(0,y.min()-28),min(m.shape[1],x.max()+29),min(m.shape[0],y.max()+29))
        top=64+j*275
        draw.text((10,top+5),label,fill='white',font=font(14))
        draw.text((10,top+28),f'{dx:+} px' if dx else f'{angle:+}°',fill='#ffc97a',font=font(14))
        draw.text((10,top+52),f'{closed.sum()} px',fill='#67ecd1',font=ImageFont.load_default(14))
        for i,im in enumerate((base,a,b,overlay)):
            region=Image.fromarray(im).crop(box)
            ratio=min(210/region.width,250/region.height)
            region=region.resize((round(region.width*ratio),round(region.height*ratio)),Image.Resampling.NEAREST)
            left=194+225*i
            draw.rectangle((left-107,top,left+107,top+256),fill='#303d50')
            sheet.paste(region,(left-region.width//2,top+128-region.height//2),region)
    sheet.save(folder/'preview.png')


def main():
    os.chdir(ROOT)
    parser=argparse.ArgumentParser()
    parser.add_argument('--view',action='store_true')
    parser.add_argument('--build-only',action='store_true')
    parser.add_argument('--m1-02',action='store_true',
                        help='Run M1-02 isolated comparison (reflection, telea, hybrid) without modifying latest.json')
    parser.add_argument('--source-m1',type=Path,default=PILOT/'20261229-175700-78967',
                        help='Read-only M1 pilot bundle reused by --m1-02')
    parser.add_argument('--out',type=Path,default=None,
                        help='Output folder for --m1-02 (default runs/m1-02/<timestamp>)')
    parser.add_argument('--skip-godot',action='store_true',
                        help='Build --m1-02 branches without invoking Godot (e.g. for separate headless pass)')
    parser.add_argument('--verify-godot-only',action='store_true',
                        help='Verify existing Godot check frames and render closeups for --m1-02 --out <dir>')
    parser.add_argument('--sentinel-dir',type=Path,default=None,
                        help='Directory with independent white/ and black/ Godot sentinel renders')
    parser.add_argument('--m1-03',action='store_true',
                        help='Run M1-03 sentinel verification, holdout benchmark, and seam_guarded branch')
    parser.add_argument('--m1-02-dir',type=Path,default=ROOT/'runs'/'m1-02'/'20261229-223500',
                        help='Read-only M1-02 run directory for before/after comparison in --m1-03')
    parser.add_argument('--seed',type=int,default=20261229)
    args=parser.parse_args()
    if args.m1_03:
        from scripts import m1_recovery, m1_seams
        out_dir=args.out.resolve() if args.out else (ROOT/'runs'/'m1-03'/time.strftime('%Y%m%d-%H%M%S'))
        src_dir=args.source_m1.resolve()
        m102_dir=args.m1_02_dir.resolve()
        sentinel_dir=args.sentinel_dir.resolve() if args.sentinel_dir else (out_dir/'sentinels')
        sg_branch=out_dir/'branches'/'seam_guarded'
        if args.verify_godot_only:
            res_sg=m1_recovery.verify_godot_branch(sg_branch,src_dir,sentinel_dir=sentinel_dir)
            sheets=m1_seams.render_m103_closeup_sheets(
                m102_dir/'branches'/'reflection',m102_dir/'branches'/'hybrid',sg_branch,out_dir
            )
            summary_path=out_dir/'m1_03_summary.json'
            summary=read(summary_path) if summary_path.is_file() else {}
            summary['seam_guarded_godot_verification']=res_sg
            summary['closeup_sheets']=sheets
            save(summary_path,summary)
            print('M1_03_GODOT_VERIFY:',res_sg['all_checks_ok'],res_sg['front_near_after'],res_sg['crossed_near_after'],'viol=',len(res_sg['violations']),flush=True)
            if not res_sg['all_checks_ok']:
                raise SystemExit(1)
            return
        if not (sentinel_dir/'white').is_dir() or not (sentinel_dir/'black').is_dir():
            m1_seams.build_sentinel_branches(src_dir,sentinel_dir)
            if not args.skip_godot:
                for lbl in ('white','black'):
                    godot(sentinel_dir/lbl,True)
        holdout=m1_seams.run_holdout_benchmark(src_dir,out_dir)
        sg_build=m1_seams.build_seam_guarded_branch(src_dir,sg_branch,seed=args.seed)
        summary={'run_id':out_dir.name,'source_m1_dir':str(src_dir),'holdout_benchmark':holdout,'seam_guarded_branch':sg_build}
        if not args.skip_godot:
            godot(sg_branch,True)
            res_sg=m1_recovery.verify_godot_branch(sg_branch,src_dir,sentinel_dir=sentinel_dir)
            summary['seam_guarded_godot_verification']=res_sg
            summary['closeup_sheets']=m1_seams.render_m103_closeup_sheets(
                m102_dir/'branches'/'reflection',m102_dir/'branches'/'hybrid',sg_branch,out_dir
            )
            save(out_dir/'m1_03_summary.json',summary)
            if not res_sg['all_checks_ok']:
                raise SystemExit(1)
            return
        save(out_dir/'m1_03_summary.json',summary)
        for m,st in holdout['aggregates'].items():
            print(f"HOLDOUT {m:12s}: fill={st['fill_rate']*100:5.1f}% visit_MAE={st['own_filled_by_visit']['mae_rgb']} uniq_MAE={st['own_filled_by_unique_position']['mae_rgb']} ({st['own_filled_by_unique_position']['unique_positions']} uniq)",flush=True)
        return
    if args.m1_02:
        from scripts import m1_recovery
        out_dir=args.out.resolve() if args.out else (ROOT/'runs'/'m1-02'/time.strftime('%Y%m%d-%H%M%S'))
        src_dir=args.source_m1.resolve()
        if args.verify_godot_only:
            sentinel_dir=args.sentinel_dir.resolve() if args.sentinel_dir else (out_dir/'sentinels')
            branches={m:out_dir/'branches'/m for m in ('reflection','telea','hybrid')}
            godot_res={m:m1_recovery.verify_godot_branch(branches[m],src_dir,sentinel_dir=sentinel_dir) for m in ('reflection','telea','hybrid')}
            sheets=m1_recovery.render_motion_closeup_sheets(branches,out_dir)
            summary_path=out_dir/'m1_02_summary.json'
            summary=read(summary_path) if summary_path.is_file() else {}
            summary['godot_verification']=godot_res
            summary['closeup_sheets']=sheets
            save(summary_path,summary)
            print('M1_02_GODOT_VERIFY:',{m:(v['all_checks_ok'],v['front_near_after'],v['crossed_near_after']) for m,v in godot_res.items()},flush=True)
            if not all(v['all_checks_ok'] for v in godot_res.values()):
                raise SystemExit(1)
            return
        res=m1_recovery.run_m1_02_pipeline(
            src_dir,out_dir,seed=args.seed,godot_runner=godot,skip_godot=args.skip_godot
        )
        print('M1_02_OUT:',out_dir,flush=True)
        for m,st in res['synthetic_hybrid_benchmark']['aggregates'].items():
            print(f"SYNTH {m:10s}: fill={st['fill_rate']*100:5.1f}% visit_MAE={st['own_filled_by_visit']['mae_rgb']} uniq_MAE={st['own_filled_by_unique_position']['mae_rgb']} ({st['own_filled_by_unique_position']['unique_positions']} uniq)",flush=True)
        return
    PILOT.mkdir(parents=True,exist_ok=True)
    if args.view:
        godot(PILOT/read(PILOT/'latest.json'),False)
        return
    sys.path.insert(0,str(Path('models/vitpose-deps').resolve()))
    folder=PILOT/(time.strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:5])
    bench=AUTO/'benchmark'
    with lock(bench):
        state=read(bench/'state.json')
        if state['status']!='complete':
            raise ValueError('Complete benchmark first')
        geometry,trial=[Path(state['steps'][k]['out']) for k in ('geometry','trial')]
        for k,p in [('geometry',geometry),('trial',trial)]:
            if index(p)!=state['steps'][k]['files']:
                raise ValueError('Changed input '+k)
        cases={n:make_case(n,geometry/n,trial/n,folder/n) for n in ('front','crossed')}
        save(folder/'cases.json',cases)
    print(folder,flush=True)
    if args.build_only:
        return
    godot(folder,True)
    summarize(folder,cases)
    save(PILOT/'latest.json',folder.name)


if __name__=='__main__':
    main()
