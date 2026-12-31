"""Extract five benchmark inputs from the source sheet before any inference."""
from PIL import Image, ImageDraw
from pathlib import Path

sheet = Image.open("fixtures/sheet.png").convert("RGB")
assert sheet.size == (1774,887)
cuts = [[(0,0),(0,887)],[(348,0),(348,887)],
        [(690,0),(690,680),(680,752),(669,800),(669,887)],
        [(1070,0),(1070,210),(1098,327),(1098,710),(1125,812),(1125,887)],
        [(1445,0),(1445,316),(1462,410),(1462,887)],[(1774,0),(1774,887)]]
for name,left,right in zip(['front','armor','cape','spear','crossed'],cuts,cuts[1:]):
    mask=Image.new('L',sheet.size)
    ImageDraw.Draw(mask).polygon(left+right[::-1],255)
    canvas=Image.new('RGB',sheet.size,'white')
    canvas.paste(sheet,mask=mask)
    canvas.crop(mask.getbbox()).save(Path('fixtures')/(name+'.png'))
