"""朋友、情侶、家人三種 PNG 回饋圖。與 Streamlit 解耦，便於測試。"""
from io import BytesIO
from functools import lru_cache
from pathlib import Path
import os
from PIL import Image, ImageDraw, ImageFont, ImageOps, UnidentifiedImageError

W, H = 1080, 1440
STYLES = {
    '朋友': dict(bg='#F4EFDF', ink='#272A35', accent='#4A54C9', paper='#FFFFFF', soft='#E3DEFF', en='GOOD TIMES CLUB', title='今日友情存檔', note='今日最好笑的瞬間', closing='快樂日常，存檔成功！'),
    '情侶': dict(bg='#F5E8E4', ink='#59373C', accent='#9A4757', paper='#FFF8F2', soft='#EBC8CA', en='A LITTLE MEMORY', title='我們的約會日記', note='今天最想記住的時刻', closing='把今天收進回憶裡。'),
    '家人': dict(bg='#F2EDDE', ink='#34483E', accent='#56765B', paper='#FFFDF6', soft='#DCE6CD', en='FAMILY ALBUM', title='我們的家庭相簿', note='今日溫馨小事', closing='平凡日常，也是珍貴的回憶。'),
}


@lru_cache(maxsize=64)
def font(size, bold=False):
    # Streamlit Cloud：packages.txt 安裝 Noto CJK；Mac 則可使用 PingFang。
    # 不需在 GitHub 放入字型檔。
    name = 'Bold' if bold else 'Regular'
    candidates = [
        (os.environ.get('SUMMARY_FONT'), 0),
        (f'/usr/share/fonts/opentype/noto/NotoSansCJK-{name}.ttc', 3),
        ('/System/Library/Fonts/PingFang.ttc', 0),
        ('/System/Library/Fonts/STHeiti Medium.ttc', 0),
        ('C:/Windows/Fonts/msjh.ttc', 0),
    ]
    for path, index in candidates:
        if path and Path(path).is_file():
            try:
                return ImageFont.truetype(path, size, index=index)
            except OSError:
                pass
    raise RuntimeError('找不到繁體中文字型。Linux 請安裝 fonts-noto-cjk，或設定 SUMMARY_FONT。')


def fit(draw, text, width, size, bold=False, minimum=19):
    text = ' '.join(str(text).split())
    while size > minimum and draw.textlength(text, font=font(size, bold)) > width:
        size -= 1
    f = font(size, bold)
    if draw.textlength(text, font=f) > width:
        while text and draw.textlength(text + '…', font=f) > width:
            text = text[:-1]
        text += '…'
    return text, f


def label(d, xy, text, width, size, color, bold=False):
    text, f = fit(d, text, width, size, bold)
    d.text(xy, text, font=f, fill=color, anchor='lt')


def wrap(d, text, width, size, max_lines=3):
    f = font(size)
    lines, current = [], ''
    for char in str(text).replace('\r', ''):
        if char == '\n' or d.textlength(current + char, font=f) > width:
            lines.append(current)
            current = '' if char == '\n' else char
        else:
            current += char
    lines.append(current)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        while lines[-1] and d.textlength(lines[-1] + '…', font=f) > width:
            lines[-1] = lines[-1][:-1]
        lines[-1] += '…'
    return lines


def load_photo(value):
    try:
        raw = value.getvalue() if hasattr(value, 'getvalue') else value
        with Image.open(BytesIO(raw)) as source:
            return ImageOps.exif_transpose(source).convert('RGB')
    except (OSError, ValueError, TypeError, UnidentifiedImageError, Image.DecompressionBombError):
        return None


def photo_tile(im, box, photo, style, number=None, square=False):
    d = ImageDraw.Draw(im)
    x, y, w, h = box
    radius = 8 if square else 22
    d.rounded_rectangle((x, y, x+w, y+h), radius, fill=style['paper'])
    if photo is not None:
        thumb = ImageOps.fit(photo, (w-16, h-16), method=Image.Resampling.LANCZOS)
        mask = Image.new('L', thumb.size)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, thumb.width-1, thumb.height-1), radius, fill=255)
        im.paste(thumb, (x+8, y+8), mask)
    else:
        d.rounded_rectangle((x+8,y+8,x+w-8,y+h-8), radius, fill=style['soft'])
        d.text((x+w/2,y+h/2), '留給今日的回憶', font=font(25), fill=style['ink'], anchor='mm')
    if number is not None and photo is not None:
        d.rounded_rectangle((x+15,y+15,x+71,y+62), 8, fill=style['paper'])
        d.text((x+43,y+38), f'{number:02d}', font=font(23,True), fill=style['ink'], anchor='mm')


def draw_photos(im, photos, style, who):
    # 上傳照片依照行程順序排版，保留站號；沒有照片時仍能生成。
    n = len(photos)
    if not n:
        photo_tile(im, (70, 270, 940, 360), None, style)
        return
    if who == '情侶':
        # 紀念明信片：橫向膠卷，主照較大。
        if n == 1:
            boxes = [(230,270,620,360)]
        elif n == 2:
            boxes = [(70,270,465,360),(545,270,465,360)]
        elif n == 3:
            boxes = [(70,270,490,360),(574,270,436,176),(574,452,436,176)]
        elif n == 4:
            boxes = [(70,270,490,360),(574,270,436,176),(574,452,216,176),(794,452,216,176)]
        else:
            boxes = [(70,270,490,360)] + [(574+(i%2)*220,270+(i//2)*182,216,176) for i in range(n-1)]
    elif who == '家人':
        # 家庭相簿：一張寬幅照片，上下排列其餘小照片。
        if n == 1:
            boxes = [(70,270,940,360)]
        else:
            small = (940-12*(n-2))//(n-1)
            boxes = [(70,270,940,218)] + [(70+i*(small+12),500,small,130) for i in range(n-1)]
    else:
        # 朋友拍貼：錯落的雙排照片網格。
        if n == 1:
            boxes = [(250,270,580,360)]
        elif n == 2:
            boxes = [(70,270,465,340),(545,290,465,340)]
        elif n == 3:
            boxes = [(70+i*317,270+(i%2)*20,306,340) for i in range(3)]
        else:
            cols = 2 if n == 4 else 3
            cell = (940-12*(cols-1))//cols
            boxes = [(70+(i%cols)*(cell+12),270+(i//cols)*182,cell,176) for i in range(n)]
    for box, (number, photo) in zip(boxes, photos):
        photo_tile(im, box, photo, style, number, square=who=='朋友')


def make_summary_image(conditions, stops, photos, done, note=''):
    """stops: [{'id','name','time'}]；photos/done: 地點 ID 對應資料。回傳 PNG bytes。"""
    who = conditions.get('who', '朋友')
    if who not in STYLES:
        who = '朋友'
    s = STYLES[who]
    im = Image.new('RGB', (W,H), s['bg'])
    d = ImageDraw.Draw(im)
    if who == '朋友':
        for x in range(20, W, 52):
            for y in range(20,H,52):
                d.ellipse((x,y,x+4,y+4), fill='#D8D1BB')
        d.rounded_rectangle((40,35,1040,225), 20, fill=s['accent'])
        label(d,(70,56),s['en'],900,30,'#FFFFFF',True)
        label(d,(70,100),s['title'],900,65,'#FFFFFF',True)
        label(d,(70,177),str(conditions['date']).replace('-','.')+'  /  '+conditions['theme'],900,27,'#FFFFFF')
    elif who == '情侶':
        d.rounded_rectangle((24,24,1056,1416), 32, outline=s['accent'], width=3)
        d.text((540,65),s['en'],font=font(28),fill=s['accent'],anchor='mt')
        d.text((540,113),s['title'],font=font(63,True),fill=s['ink'],anchor='mt')
        d.text((540,199),str(conditions['date']).replace('-','.')+'  ·  '+conditions['theme'],font=font(28),fill=s['accent'],anchor='mt')
    else:
        d.rectangle((0,0,W,20),fill=s['accent'])
        d.rectangle((70,55,80,224),fill=s['accent'])
        label(d,(104,55),s['en'],900,30,s['accent'],True)
        label(d,(104,105),s['title'],900,65,s['ink'],True)
        label(d,(104,190),str(conditions['date']).replace('-','.')+'  /  '+conditions['theme'],900,27,s['accent'])
    photo_list=[]
    for i, stop in enumerate(stops, 1):
        if stop['id'] in photos:
            p=load_photo(photos[stop['id']])
            if p is not None:
                photo_list.append((i,p))
    draw_photos(im, photo_list[:5], s, who)
    d = ImageDraw.Draw(im)
    completed = sum(bool(done.get(stop['id'],False)) for stop in stops)
    # 不把規劃地點或預計時間當成實際造訪紀錄。
    for x, value, title in [(70,str(len(stops)),'規劃站數'),(390,f'{completed}/{len(stops)}','任務完成'),(710,str(len(photo_list)),'回憶照片')]:
        d.rounded_rectangle((x,660,x+300,780),18,fill=s['paper'])
        label(d,(x+22,676),value,256,47,s['accent'],True)
        label(d,(x+22,733),title,256,27,s['ink'])
    d.rounded_rectangle((70,805,1010,1160),22,fill=s['paper'])
    label(d,(95,825),'今日行程  /  預計抵達時間',880,31,s['accent'],True)
    for i, stop in enumerate(stops[:5]):
        y=881+i*51
        d.text((98,y),f'{i+1:02d}',font=font(24,True),fill=s['accent'],anchor='lt')
        label(d,(161,y),stop.get('time','') or '—',124,25,s['ink'])
        label(d,(290,y),stop['name'],560,29,s['ink'],True)
        if done.get(stop['id']):
            d.rounded_rectangle((871,y-3,980,y+33),12,fill=s['soft'])
            d.text((925,y+15),'已完成',font=font(23),fill=s['ink'],anchor='mm')
    label(d,(95,1188),s['note'],880,30,s['accent'],True)
    for i, line in enumerate(wrap(d,note.strip() or s['closing'],880,28,4)):
        d.text((95,1235+i*32),line,font=font(28),fill=s['ink'],anchor='lt')
    d.line((95,1372,985,1372),fill=s['accent'],width=2)
    label(d,(95,1388),'ONE DAY OUT  /  '+who,880,24,s['accent'],True)
    out=BytesIO()
    im.save(out,format='PNG')
    return out.getvalue()
