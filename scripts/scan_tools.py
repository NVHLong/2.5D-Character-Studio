"""Windows launch, validation and local recovery utilities."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import zipfile
from scripts.scan import ROOT,AUTO,STEPS,index,lock,read,save,sha


def backup(full=False):
    root = Path('backups')
    root.mkdir(exist_ok=True)
    stamp = time.strftime('%Y%m%d-%H%M%S')+'-'+str(os.getpid())
    dest = root/(('full-' if full else 'scan-')+stamp+'.zip')
    tmp = dest.with_suffix('.tmp')
    paths = ['processing','scripts','tests','godot','docs','fixtures']
    if full:
        paths.extend(['runs','models','.venv'])
    else:
        paths.extend(['runs/auto','runs/trial-02','runs/geometry-04','runs/stability-01.json'])
    files = [p for p in Path('.').iterdir() if p.is_file() and
             (p.suffix in ('.md','.txt','.bat','.log') or p.name=='.gitignore')]
    for folder in map(Path,paths):
        files.extend([folder] if folder.is_file() else folder.rglob('*'))
    with zipfile.ZipFile(tmp,'x',compression=zipfile.ZIP_STORED) as z:
        for p in files:
            if (p.is_file() and not set(p.parts)&{'__pycache__','.godot','.git'}
                and p.suffix not in ('.tmp','.lock','.pyc')):
                z.write(p)
    with zipfile.ZipFile(tmp) as z:
        bad = z.testzip()
        if bad:
            raise IOError(bad)
        print(len(z.namelist()),'files',dest)
    tmp.rename(dest)
    dest.with_suffix('.sha256').write_text(sha(dest)+'  '+dest.name+'\n',encoding='utf8')


def viewer(geometry,trial,name,check):
    exe = os.getenv('GODOT_EXE') or shutil.which('godot') or r'D:\Godot_v4.7.2-stable_win64_console.exe'
    sample = geometry/name/'analysis.json'
    if not sample.is_file() or not (trial/name/'trial.json').is_file():
        raise ValueError(name)
    log = geometry.parent/('godot-'+name+'.log')
    cmd = [exe,'--path','godot','--log-file',str(log.resolve())]
    if check:
        cmd.append('--headless')
    cmd.extend(['--',sample.resolve().as_posix(),'--trial-root='+trial.resolve().as_posix()])
    if check:
        proc = subprocess.run(cmd+['--check'],capture_output=True,encoding='utf8',errors='replace',timeout=120)
        text = proc.stdout+proc.stderr
        print(name,text)
        if proc.returncode or 'ERROR:' in text or 'Checked unified sections: 11' not in text:
            raise RuntimeError('Godot '+name)
    else:
        subprocess.run(cmd,check=True)


def main():
    os.chdir(ROOT)
    parser = argparse.ArgumentParser()
    parser.add_argument('action',choices=['godot','validate','backup','resume'])
    parser.add_argument('--full',action='store_true')
    parser.add_argument('--name')
    parser.add_argument('--benchmark',action='store_true')
    args = parser.parse_args()
    if args.action=='backup':
        backup(args.full)
        return
    key = 'benchmark' if args.benchmark else read(AUTO/'latest.json')
    folder = AUTO/key
    if args.action=='resume':
        state = read(folder/'state.json')
        images = list(state['environment']['inputs'])
        subprocess.run([sys.executable,'-X','utf8','-m','scripts.scan',
                        *(['--benchmark'] if state['benchmark'] else images)],check=True)
        return
    with lock(folder):
        state = read(folder/'state.json')
        if state['status']!='complete':
            raise RuntimeError('Cần chạy RUN_RESUME.bat trước')
        steps = state['steps']
        geometry,trial = [Path(steps[k]['out']) for k in ('geometry','trial')]
        names = sorted(p.parent.name for p in geometry.glob('*/analysis.json'))
        if args.action=='godot':
            viewer(geometry,trial,args.name or ('front' if 'front' in names else names[0]),False)
            return
        from scripts.scan_score import validate_run
        for name,_,_ in STEPS:
            step = steps[name]
            if index(Path(step['out']))!=step['files']:
                raise ValueError('Tệp thay đổi, chạy RUN_RESUME.bat ngay tại bước '+name)
        result = validate_run(geometry,trial)
        if result!=read(Path(steps['score']['out'])/'validation.json'):
            raise ValueError('Validation changed')
        subprocess.run([sys.executable,'-X','utf8','-m','unittest','discover','-s','tests'],
                       env=dict(os.environ,ANALYSIS_DIR=str(geometry)),check=True)
        for name in names:
            viewer(geometry,trial,name,True)
        save(folder/'validated.json',dict(time=time.time(),cases=result,score=steps['score']['out']))
        print('OK',folder)


if __name__=='__main__':
    main()
