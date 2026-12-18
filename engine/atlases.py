"""District lettering -> districts/<name>/textures/{signs,posters,icons}.jpg, from its signage.py.  Run after changing signage.py."""
import os
from PIL import Image, ImageDraw, ImageFont
import district; from district import DIR
from fonts import FONT
SG = district.part('signage'); OUT = f'{DIR}/textures'; os.makedirs(OUT, exist_ok=True); F = lambda s: ImageFont.truetype(FONT, s)
# shop signs: 2 x 8 cells of 1024 x 256
sg = Image.new('RGB', (2048, 2048))
for i, (t, b, c) in enumerate(getattr(SG, 'SIGNS', [])):
    im = Image.new('RGB', (1024, 256), b); dr = ImageDraw.Draw(im); s = 170
    while dr.textlength(t, font=F(s)) > 930: s -= 4
    dr.text((512, 128), t, fill=c, font=F(s), anchor='mm'); sg.paste(im, ((i % 2)*1024, (i//2)*256))
sg.save(f'{OUT}/signs.jpg', quality=92)
# icon atlas: 4 x 2 cells of 512 px.  0 crossing, 1 bus stop, 4 traffic light; 2 and 3 come from the district
IC = Image.new('RGB', (2048, 1024), '#888')
def icon(i, fn): im = Image.new('RGB', (512, 512), '#fff'); fn(ImageDraw.Draw(im)); IC.paste(im, ((i % 4)*512, (i//4)*512))
def ped(d):
    d.rectangle((0, 0, 512, 512), fill='#f2e21b'); d.rectangle((40, 40, 472, 472), fill='#1b55b5'); d.polygon([(256, 80), (446, 420), (66, 420)], fill='#fff'); d.ellipse((240, 170, 284, 214), fill='#111')
    for l in (((260, 215), (250, 300)), ((250, 300), (205, 385)), ((250, 300), (300, 385)), ((258, 235), (205, 275)), ((258, 235), (312, 270))): d.line(l, fill='#111', width=20)
    for k in range(4): d.rectangle((120+k*75, 392, 155+k*75, 416), fill='#111')
def bus(d): d.rectangle((0, 0, 512, 512), fill='#1b55b5'); d.rectangle((90, 50, 422, 462), fill='#fff'); d.rounded_rectangle((140, 120, 372, 380), 24, fill='#111'); d.rectangle((165, 150, 347, 260), fill='#fff'); [d.ellipse((x, 365, x+46, 411), fill='#111') for x in (160, 306)]
def light(d): d.rectangle((0, 0, 512, 512), fill='#141516'); [d.ellipse((186, 20+k*160, 326, 160+k*160), fill=c) for k, c in enumerate(('#e2261c', '#4a3a10', '#0f3a1c'))]
for i, f in sorted({0: ped, 1: bus, 4: light, **getattr(SG, 'icons', lambda F: {})(F)}.items()): icon(i, f)
IC.save(f'{OUT}/icons.jpg', quality=92)
PO = Image.new('RGB', (2048, 2048), '#ffffff'); dp = ImageDraw.Draw(PO)
def fit(d, box, t, c, s=400):
    x0, y0, x1, y1 = box
    while d.textlength(t, font=F(s)) > (x1-x0)*.92 or s > (y1-y0)*.8: s -= 4
    d.text(((x0+x1)/2, (y0+y1)/2), t, fill=c, font=F(s), anchor='mm')
hasattr(SG, 'posters') and SG.posters(dp, fit)
for i, (t, bg, c) in enumerate(getattr(SG, 'BANNERS', [])):              # cells 6+
    x, y = 1024*(i % 2), 1024+170*(i//2); dp.rectangle((x, y, x+1024, y+170), fill=bg); fit(dp, (x+14, y+8, x+1010, y+162), t, c)
PO.save(f'{OUT}/posters.jpg', quality=92)
print('signs', len(getattr(SG, 'SIGNS', [])), 'banners', len(getattr(SG, 'BANNERS', [])))
