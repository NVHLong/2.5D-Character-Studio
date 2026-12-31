"""Offline ASF-01/02: check a rectangular sheet, lock stance, package a timed cycle."""
import argparse,sys,subprocess,json
from pathlib import Path
from PIL import Image

TOOLS=Path(__file__).resolve().parents[1]/'third_party/asf'

def build(sheet,out,rows,cols,height,seq,ms):
    out.mkdir(parents=True,exist_ok=False)
    def run(tool,folder,*args):
        subprocess.run([sys.executable,'-B',TOOLS/(tool+'.py'),*map(str,args),'--output-dir',out/folder],check=True)
    grid=['--rows',rows,'--cols',cols]
    run('sheet_qc','spill','spill','--input',sheet,*grid)
    run('scale_frames','scaled','--sheet',sheet,*grid,'--root-lock','stance','--anchor','feet','--target-body-px',height)
    frames=sorted((out/'scaled/frames').glob('frame-*.png'),key=lambda f:int(f.stem.split('-')[-1]))
    run('sheet_qc','qc','frames','--frames',*frames,'--cycle','none','--no-loop')
    run('assemble_frames','sprites','--input',*frames,'--sequence',','.join(map(str,seq)),'--duration',ms)
    images=[Image.open(out/'sprites/frames'/f.name).convert("RGBA") for f in frames]
    timeline=[images[i] for i in seq]
    timeline[0].save(out/'motion.webp',save_all=True,append_images=timeline[1:],duration=ms,loop=0,lossless=True)
    (out/'timeline.json').write_text(json.dumps(dict(sequence=seq,ms=ms,anchor="stance",height=height)))
    return images

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("sheet",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("--rows",type=int,required=True)
    p.add_argument("--cols",type=int,required=True)
    p.add_argument("--height",type=int,default=470)
    p.add_argument("--sequence")
    p.add_argument("--ms",type=int,default=100)
    a=p.parse_args()
    build(a.sheet,a.out,a.rows,a.cols,a.height,list(map(int,a.sequence.split(','))) if a.sequence else list(range(a.rows*a.cols)),a.ms)
