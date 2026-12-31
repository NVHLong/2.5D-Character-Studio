"""Local M0.5 runner. All paths stored relative to the project except external inputs."""
import argparse
import hashlib
import json
import os
import shutil
from pathlib import Path
import subprocess
import sys
import time
import uuid
from contextlib import contextmanager

ROOT = Path(__file__).resolve().parents[1]
AUTO = Path('runs/auto')
FIXTURES = [Path('fixtures')/(s+'.png') for s in 'front armor cape spear crossed'.split()]
STEPS = [
    ('base','processing.analyze',''),
    ('arms','processing.refine','base'),
    ('details','processing.details','base arms'),
    ('visibility','processing.visibility','base arms --details details'),
    ('unified','processing.unify','base arms details visibility'),
    ('core','processing.core_proposals','unified'),
    ('ownership','processing.ownership','unified core'),
    ('proposals','processing.core_proposals','ownership --panels'),
    ('surfaces','processing.panels','ownership proposals'),
    ('cpu','processing.cpu_extra','surfaces'),
    ('vit','scripts.check_pose','surfaces --inference-only'),
    ('fusion','processing.fusion','surfaces cpu vit'),
    ('geometry','processing.geometry','fusion cpu'),
    ('stability','scripts.check_hidden_stability','geometry'),
    ('trial','processing.trial','geometry cpu stability'),
    ('score','scripts.scan_score','geometry trial'),
]


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def index(path):
    return {p.relative_to(path).as_posix():sha(p) for p in sorted(path.rglob('*'))
            if p.is_file() and '__pycache__' not in p.parts}


def save(path, obj):
    temp = path.with_suffix('.'+uuid.uuid4().hex+'.tmp')
    with temp.open('w',encoding='utf8') as f:
        json.dump(obj,f,indent=2,ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(temp,path)


def read(path):
    return json.loads(path.read_text(encoding='utf8'))


@contextmanager
def lock(folder):
    import msvcrt
    with (folder/'scan.lock').open('a+b') as f:
        f.seek(0)
        try:
            msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
        except OSError:
            raise RuntimeError('Một lượt quét đang chạy trong thư mục này') from None
        yield


def run(images, benchmark, fresh=False, stop=None):
    inputs = {str(p):sha(p) for p in images}
    if len({p.stem.casefold() for p in images}) != len(images) or not images:
        raise ValueError('Cần ảnh có tên riêng biệt')
    key = 'benchmark' if benchmark else hashlib.sha256(json.dumps(inputs).encode()).hexdigest()[:16]
    folder = AUTO/key
    folder.mkdir(parents=True,exist_ok=True)
    path = folder/'state.json'
    with lock(folder):
        state = read(path) if path.exists() else {}
        if state:
            save(folder/'previous.json',state)
        env = dict(inputs=inputs,models=index(Path('models')),python=sys.version,
                   code={str(p):sha(p) for p in [*Path('processing').glob('*.py'),
                         *Path('.').glob('requirements*.txt'),Path('scripts/check_pose.py'),
                         Path('scripts/check_hidden_stability.py'),Path('scripts/vitpose_model.py')]})
        helpers = {str(p):sha(p) for p in [Path('scripts/models.py'),Path('scripts/cpu_models.py'),
                   Path('scripts/review_geometry.py'),*Path('docs/architecture').glob('*.json')]}
        prior = state.get('helpers')
        if prior is None and 'score' in state.get('steps',{}):
            prior = {p:state['steps']['score']['signature'][2].get(p,h) for p,h in helpers.items()}
        # Only the two terminal modules below are isolated from geometry and earlier steps.
        terminal = {'trial':str(Path('processing/trial.py')),
                    'stability':str(Path('scripts/check_hidden_stability.py'))}
        def upstream(e):
            return dict(e,code={k:v for k,v in e.get('code',{}).items() if k not in terminal.values()})
        if fresh or upstream(state.get('environment',{})) != upstream(env) or prior not in (None,helpers):
            if state:
                save(folder/('history-'+uuid.uuid4().hex[:8]+'.json'),state)
            state = dict(environment=env,steps={},benchmark=benchmark)
        state['environment'] = env
        state['helpers'] = helpers
        steps = state['steps']
        save(AUTO/'latest.json',key)
        outputs = {}
        for i,(name,module,deps) in enumerate(STEPS,1):
            old = steps.get(name)
            signature = [module,deps]
            if name in terminal:
                signature.append(env['code'][terminal[name]])
            if name=='score':
                signature += [{str(p):sha(p) for p in Path('scripts').glob('*.py')}]
                if benchmark:
                    signature += [sha(Path('scripts/contact_marks.json')),sha(Path('runs/trial-02/report.json')),
                                  {p.parent.name:sha(p) for p in Path('runs/geometry-04').glob('*/analysis.json')},
                                  {p.parent.name:sha(p) for p in Path('runs/trial-02').glob('*/own_rear_hem.png')}]
            if old and old['signature']==signature and index(Path(old['out']))==old['files']:
                print('OK',name,flush=True)
                out = Path(old['out'])
            else:
                for later,_,_ in STEPS[i-1:]:
                    steps.pop(later,None)
                out = folder/(name+'-'+uuid.uuid4().hex[:8])
                log = out.with_suffix('.log')
                args = [outputs.get(k,k) for k in deps.split()] if deps else images
                if name=='stability':
                    out.mkdir()
                    args.append(out/'stability.json')
                else:
                    args.extend(['--out',out])
                if name=='score' and benchmark:
                    args.append('--benchmark')
                command = list(map(str,[sys.executable,'-u','-m',module,*args]))
                state.update(status='running',stage=name,log=str(log),command=command,error=None,
                             started=time.time())
                save(path,state)
                print(i,len(STEPS),name,log,flush=True)
                try:
                    with log.open('wb') as f:
                        subprocess.run(command,stdout=f,stderr=subprocess.STDOUT,check=True)
                    files = index(out)
                    if not files:
                        raise RuntimeError('Không có kết quả')
                    steps[name] = dict(out=str(out),files=files,signature=signature,
                                       seconds=round(time.time()-state['started'],2))
                    state.update(status='checkpoint')
                    save(path,state)
                except BaseException as e:
                    state.update(status='interrupted' if isinstance(e,KeyboardInterrupt) else 'failed',
                                 error=str(e) or type(e).__name__)
                    save(path,state)
                    print(log.read_text(encoding='utf8',errors='replace')[-1200:])
                    raise
            outputs[name] = out/'stability.json' if name=='stability' else out
            if name==stop:
                state.update(status='paused',stage=name)
                save(path,state)
                return
        for p in outputs['score'].iterdir():
            if p.is_file():
                temp = folder/(p.name+'.tmp')
                shutil.copyfile(p,temp)
                os.replace(temp,folder/p.name)
        state.update(status='complete',stage='score',finished=time.time(),
                     elapsed_seconds=round(sum(step['seconds'] for step in steps.values()),2))
        save(path,state)
        print(outputs['score'],flush=True)
        print((outputs['score']/'summary.txt').read_text(encoding='utf8'))


def main():
    os.chdir(ROOT)
    os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',PYTHONUTF8='1')
    parser = argparse.ArgumentParser()
    parser.add_argument('images',nargs='*',type=Path)
    parser.add_argument('--benchmark',action='store_true')
    parser.add_argument('--fresh',action='store_true')
    parser.add_argument('--stop-after',choices=[s[0] for s in STEPS])
    args = parser.parse_args()
    if args.benchmark and args.images:
        parser.error('Benchmark dùng bộ ảnh cố định')
    if any(p.stem.casefold()=='report' for p in args.images):
        parser.error('Tên report được dành cho báo cáo, hãy đổi tên ảnh.')
    standard = not args.images or sorted(p.resolve() for p in args.images)==sorted(p.resolve() for p in FIXTURES)
    run(FIXTURES if standard else [p.resolve() for p in args.images],standard,args.fresh,args.stop_after)


if __name__=='__main__':
    main()
