"""Controlled wrist occlusion on the original four marked development images."""
import argparse
from pathlib import Path
from PIL import Image, ImageDraw
import numpy as np
from scripts.evaluate import MARKS


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('out',type=Path)
    parser.add_argument('--second', action='store_true', help='Larger oval occlusions with a different offset')
    args = parser.parse_args()
    args.out.mkdir(parents=True,exist_ok=False)
    rng = np.random.default_rng(137 if args.second else 42)
    for name,(offset,marks) in MARKS.items():
        if None in marks[2:]:
            continue
        with Image.open(Path('fixtures')/(name+'.png')) as src:
            image = src.convert('RGB')
        for x,y in marks[2:]:
            dx,dy = rng.integers(-10,11,size=2).tolist()
            u,v = x-offset+dx,y+dy
            if args.second:
                ImageDraw.Draw(image).ellipse((u-24,v-22,u+24,v+22),(123,71,50))
            else:
                ImageDraw.Draw(image).rectangle((u-20,v-16,u+20,v+16),(95,99,110))
        image.save(args.out/(name+'.png'))


if __name__ == '__main__':
    main()
