"""原圖模板：只替換照片和行程文字；沿用 app.py 的呼叫介面。"""
from io import BytesIO
from pathlib import Path
from functools import lru_cache
from datetime import date
import os
import calendar
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps, ImageFilter

ROOT = Path(__file__).resolve().parent
STYLES = {'朋友': {'note': '今日回憶'}, '情侶': {'note': '今日回憶'}, '家人': {'note': '今日回憶'}}

@lru_cache(maxsize=100)
def font(size, bold=False):
    name = 'Bold' if bold else 'Regular'
    for path, index in [(os.getenv('SUMMARY_FONT'), 0), (f'/usr/share/fonts/opentype/noto/NotoSansCJK-{name}.ttc',3), ('/System/Library/Fonts/PingFang.ttc',0), ('C:/Windows/Fonts/msjh.ttc',0)]:
        if path and Path(path).is_file():
            try: return ImageFont.truetype(path, size, index=index)
            except OSError: pass
    raise RuntimeError('找不到中文字型，請確認 packages.txt 包含 fonts-noto-cjk。')

@lru_cache(maxsize=3)
def base(name):
    path = ROOT / (name + '_template.png')
    if not path.is_file(): raise RuntimeError(f'找不到 {path.name}，請與 summary_templates.py 放在同一個資料夾。')
    with Image.open(path) as im: return im.convert('RGB')

def load_photo(raw):
    try:
        if isinstance(raw,Image.Image): return raw.convert('RGB')
        if hasattr(raw,'getvalue'): raw=raw.getvalue()
        with Image.open(BytesIO(raw)) as im:
            return ImageOps.exif_transpose(im).convert('RGB')
    except (OSError,ValueError,TypeError,Image.DecompressionBombError): return None

def poly_paste(im, photo, quad, exclude=(), blank='#f6f4ee'):
    """將等比裁切照片投影到原圖中的四個角，保留前景遮擋物。"""
    q=np.array(quad,dtype=float)
    x,y=np.floor(q.min(axis=0)).astype(int); r,b=np.ceil(q.max(axis=0)).astype(int)+1
    w,h=int(r-x),int(b-y)
    pw=max(2,round((np.linalg.norm(q[1]-q[0])+np.linalg.norm(q[2]-q[3]))/2))
    ph=max(2,round((np.linalg.norm(q[3]-q[0])+np.linalg.norm(q[2]-q[1]))/2))
    tile=ImageOps.fit(photo,(pw,ph),Image.Resampling.LANCZOS) if photo is not None else Image.new('RGB',(pw,ph),blank)
    dest=q-[x,y]; src=[(0,0),(pw-1,0),(pw-1,ph-1),(0,ph-1)]
    A=[]; B=[]
    for (u,v),(s,t) in zip(dest,src):
        A.extend([[u,v,1,0,0,0,-u*s,-v*s],[0,0,0,u,v,1,-u*t,-v*t]])
        B.extend([s,t])
    coeff=np.linalg.solve(np.asarray(A),np.asarray(B))
    warped=tile.transform((w,h),Image.Transform.PERSPECTIVE,coeff,Image.Resampling.BICUBIC)
    mask=Image.new('L',(w,h)); d=ImageDraw.Draw(mask)
    d.polygon([tuple(p) for p in dest],fill=255)
    for polygon in exclude: d.polygon([(a-x,b-y) for a,b in polygon],fill=0)
    im.paste(warped,(x,y),mask)

def text(im, box, value, size=24, color='#222222', bold=True, pixel=False, center=False, lines=1):
    """Fit long strings and line-wrap in the fixed text area."""
    x,y,r,b=box; w,h=r-x,b-y
    d=ImageDraw.Draw(im); value=str(value)
    def wrap(f):
        out=[]; row=''
        for ch in value:
            if ch=='\n' or (row and d.textlength(row+ch,font=f)>w-3):
                out.append(row); row='' if ch=='\n' else ch
            else: row+=ch
        if row: out.append(row)
        return out or ['']
    for n in range(size,8,-1):
        f=font(n,bold); rows=wrap(f); step=int(n*1.20)
        if len(rows)<=lines and step*len(rows)<=h: break
    else: n=9; f=font(n,bold); rows=wrap(f); step=11
    if len(rows)>lines:
        rows=rows[:lines]; row=rows[-1]
        while row and d.textlength(row+'…',font=f)>w-3: row=row[:-1]
        rows[-1]=row+'…'
    layer=Image.new('RGBA',(w,h)); ld=ImageDraw.Draw(layer)
    for i,row in enumerate(rows):
        xx=(w-ld.textlength(row,font=f))/2 if center else 0
        ld.text((xx,i*step),row,font=f,fill=color,anchor='lt')
    if pixel:
        factor=2 if n<30 else 3
        layer=layer.resize((max(1,w//factor),max(1,h//factor)),Image.Resampling.BOX).resize((w,h),Image.Resampling.NEAREST)
    im.paste(layer,(x,y),layer)

def copy_patch(im, box, src_y):
    x,y,r,b=box
    im.paste(im.crop((x,src_y,r,src_y+b-y)),(x,y))

def texture_patch(im, box, source, blend=5):
    x,y,r,b=box
    patch=im.crop(source).resize((r-x,b-y),Image.Resampling.BICUBIC)
    # Soft edges avoid an abrupt rectangular boundary.
    mask=Image.new('L',patch.size); md=ImageDraw.Draw(mask)
    md.rectangle((blend,blend,patch.width-blend-1,patch.height-blend-1),fill=255)
    mask=mask.filter(ImageFilter.GaussianBlur(max(1,blend/2)))
    im.paste(patch,(x,y),mask)

def card(im, box, color, lines, size=18, ink='#242424'):
    # Replace only the text area inside an existing note; keep the card border and decorations.
    x,y,r,b=box; d=ImageDraw.Draw(im); d.rectangle(box,fill=color)
    text(im,(x+4,y+3,r-4,b-3),lines,size,ink,True,False,False,7)

def friend(c, photos, route, count, note, date_str, month):
    im=base('friends').copy()
    # Three visible photo areas: main Polaroid and two small pocket photos.
    slots=[[(542,909),(714,938),(676,1146),(504,1118)],[(187,936),(264,914),(279,948),(198,970)],[(235,941),(323,939),(325,971),(237,981)]]
    exclusions=[[], [[(150,945),(220,934),(244,982),(190,1000),(145,986)]], [[(150,945),(221,936),(252,991),(190,1001),(145,987)],[(160,987),(350,968),(350,1100),(160,1100)]]]
    for i,q in enumerate(slots[:len(photos)]): poly_paste(im,photos[i],q,exclusions[i])
    # For >3 photos, use all remaining as a compact contact strip in the main photo area.
    if len(photos)>3:
        tile=Image.new('RGB',(500,620),'white'); n=len(photos)-2; hh=(620-5*(n-1))//n
        for i,p in enumerate([photos[0]]+photos[3:]):
            tile.paste(ImageOps.fit(p,(500,hh),Image.Resampling.LANCZOS),(0,i*(hh+5)))
        poly_paste(im,tile,slots[0])
    # Original grid paper copied from nearby empty parts at matching grid phase.
    copy_patch(im,(610,501,900,557),51)
    copy_patch(im,(609,637,905,737),7)
    copy_patch(im,(555,1354,902,1480),1489)
    text(im,(615,505,902,553),c.get('start_time','')+'–'+c.get('end_time',''),38,'#76112d',pixel=True)
    text(im,(615,640,903,708),route,30,'#76112d',pixel=True,lines=3)
    text(im,(615,711,900,739),'任務 '+count,20,'#76112d',pixel=True)
    text(im,(558,1364,900,1433),date_str,55,'#2200ef',pixel=True,center=True)
    text(im,(558,1435,900,1472),month,28,'#2200ef',pixel=True,center=True)
    if note: text(im,(561,1490,900,1560),note,18,'#76112d',pixel=True,center=True,lines=3)
    return im

def couple(c,photos,route,count,note,date_str):
    im=base('couple').copy()
    # Remove screenshot controls, not the artwork (clone neighboring metal texture).
    im.paste(im.crop((739,10,826,70)),(650,10))
    texture_patch(im,(806,1137,931,1260),(837,1030,930,1143),6)
    # White browser-like windows remain fixed, including magnets and numbering.
    slots=[(115,249,336,469),(358,99,578,319),(600,249,820,469),(115,860,336,1083),(600,854,820,1075),(358,973,579,1193)]
    for i,(x,y,r,b) in enumerate(slots[:len(photos)]):
        tile=Image.new('RGB',(r-x,b-y),'white')
        if i<len(photos):
            p=ImageOps.contain(photos[i],(r-x-16,b-y-16),Image.Resampling.LANCZOS)
            tile.paste(p,((tile.width-p.width)//2,(tile.height-p.height)//2))
        im.paste(tile,(x,y))
    # The white title stays unchanged; replace original caption only.
    copy_patch(im,(221,678,721,749),483)
    when=f'{date_str}  /  {c.get("start_time","")}–{c.get("end_time","")}'
    text(im,(224,680,718,702),when,18,'white',center=True)
    text(im,(224,703,718,738),route,16,'white',center=True,lines=2)
    text(im,(224,740,718,779),'任務 '+count+('  /  '+note if note else ''),15,'white',center=True,lines=2)
    return im.crop((0,10,942,1270))

def family(c,photos,route,count,note,date_str):
    im=base('family').copy()
    # All five original photo positions. Exclusion polygons preserve overlapping cards.
    slots=[[(254,316),(430,287),(470,520),(295,554)],[(587,332),(760,369),(712,601),(544,563)],[(276,743),(450,765),(419,1009),(242,978)],[(621,752),(800,752),(800,992),(621,992)],[(399,565),(575,537),(608,774),(434,798)]]
    excluded=[ [[(130,524),(358,540),(346,669),(129,651)],[(374,546),(589,515),(635,828),(419,858)]], [[(374,546),(589,515),(635,828),(419,858)]], [[(374,546),(589,515),(635,828),(419,858)]], [[(729,949),(950,923),(970,1075),(743,1086)],[(374,546),(589,515),(635,828),(419,858)],[(462,834),(525,829),(590,845),(593,883),(526,938),(468,888)]], []]
    # Restore from original wherever a green magnet crosses the photograph.
    original=im.copy(); m=Image.new('L',im.size); md=ImageDraw.Draw(m)
    for x,y,r in [(335,266,39),(683,333,39),(330,724,39),(706,719,39),(499,522,40)]: md.ellipse((x-r,y-r,x+r,y+r),fill=255)
    for i,q in enumerate(slots[:len(photos)]): poly_paste(im,photos[i],q,excluded[i])
    im.paste(original,(0,0),m)
    # Replace only existing printed text on the colored notes, leaving the notes and icons in place.
    card(im,(151,566,337,646),'#9ecfd8',date_str+'\n'+c.get('start_time','')+'–'+c.get('end_time','')+'\n任務 '+count,18,'#304449')
    card(im,(755,965,944,1044),'#efbdd1',route+('\n'+note if note else ''),18,'#64364d')
    # The source is a screenshot. Remove bottom-right search UI with matching nearby texture;
    # original text hidden by the UI cannot be recovered exactly.
    texture_patch(im,(850,1154,969,1270),(69,1064,188,1180),6)
    return im.crop((37,22,983,1282))

PHOTO_TARGETS = {'朋友': 3, '情侶': 6, '家人': 5}

def make_summary_image(conditions, stops, photos, done, note='', extra_photos=None):
    who=conditions.get('who','朋友')
    images=[]
    for stop in stops:
        p=load_photo(photos.get(stop['id']))
        if p is not None: images.append(p)
    for raw in (extra_photos or []):
        p=load_photo(raw)
        if p is not None: images.append(p)
    route=' → '.join(str(s.get('name','')) for s in stops)
    count=f"{sum(bool(done.get(s['id'])) for s in stops)}/{len(stops)}"
    date_str=str(conditions.get('date','')).replace('-','.')
    try: month=calendar.month_name[date.fromisoformat(str(conditions.get('date'))).month].lower()
    except (ValueError,TypeError): month=''
    note=str(note or '').strip()
    if who=='家人': im=family(conditions,images[:5],route,count,note,date_str)
    elif who=='情侶': im=couple(conditions,images[:6],route,count,note,date_str)
    else: im=friend(conditions,images[:5],route,count,note,date_str,month)
    out=BytesIO(); im.save(out,format='PNG'); return out.getvalue()
