"""Bounded page cache and Discord journal renderer. No network or database I/O."""
from functools import lru_cache
from io import BytesIO
from threading import Lock

from PIL import Image, ImageDraw, ImageFont

from database import ROOT, MONTHS, TIERS, medal

LAYERS = ROOT / "layers"
INK, SEPIA, COPPER = "#321b0e", "#663812", "#99602c"
ROMAN = ("", "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII")
# Keep one active draw on low-memory boards, even with concurrent Discord interactions.
_render_lock = Lock()


def art(month, slot, level):
    number = (month-1)*10 + slot
    return ROOT / "web" / "badges" / f"{number:03}-{level or 'bronze'}.png"


@lru_cache(maxsize=18)
def font(size, family="Cinzel"):
    face = ImageFont.truetype(str(ROOT / "web/fonts" / f"{family}.ttf"), size,
                              layout_engine=ImageFont.Layout.BASIC)
    face.set_variation_by_axes([600])
    return face


@lru_cache(maxsize=2)
def background(overview):
    with Image.open(LAYERS / "annual.jpg" if overview else ROOT / "web/parchment.jpg") as source:
        return source.copy()


def diamond(pen, x, y, radius, color, filled=True):
    pen.polygon([(x-radius,y),(x,y-radius),(x+radius,y),(x,y+radius)],
                fill=color if filled else None, outline=color, width=2)


def ornament(pen, x, y, half, color):
    for d in (-1,1):
        pen.line((x+d*8,y,x+d*half,y),fill=color)
        diamond(pen,x+d*half,y,2,color)
    diamond(pen,x,y,4,color)


def tile(sheet, index, row, size):
    x, y = index * size, row * size
    return sheet.crop((x,y,x+size,y+size))


def annual(year, counts):
    page = background(True).copy()
    pen = ImageDraw.Draw(page)
    pen.text((648,172),str(year),font=font(30),fill="#e8bf83",anchor="mm")
    with Image.open(LAYERS / "0.jpg") as sheet:
        for i, n in enumerate(counts):
            x = (197,505,804,1103)[i%4]
            y = (316,516,716)[i//4]
            level = TIERS.index(medal(n))
            page.paste(tile(sheet,i,level,120), (x-99,y-60))
            color = ("#b69870","#eeac78","#e1e8ef","#ffdc85")[level]
            x += 64
            ornament(pen,x,y+5,37,color)
            if n < 0:
                pen.rounded_rectangle((x-10,y-19,x+10,y-4),radius=2,outline=color,width=2)
                pen.arc((x-7,y-29,x+7,y-11),180,360,fill=color,width=2)
                caption = "Sealed"
            else:
                pen.text((x,y-16),str(n),font=font(32),fill=color,anchor="mm")
                caption = "Hunt" if n==1 else "Hunts"
            pen.text((x,y+20),caption.upper(),font=font(15),fill=color,anchor="mm")
    return page


@lru_cache(maxsize=256)
def title_lines(title, width):
    # Fit long titles in two lines. The full name is always available in the embed.
    title = " ".join(title.split())
    for size in (28,25,22):
        face = font(size,"EBGaramond")
        if face.getlength(title) <= width:
            return size,(title,)
    for size in (27,24,21,19):
        face = font(size,"EBGaramond")
        words = title.split()
        splits = [(" ".join(words[:k])," ".join(words[k:])) for k in range(1,len(words))]
        if splits:
            pair = min(splits,key=lambda lines:max(map(face.getlength,lines)))
            if max(map(face.getlength,pair)) <= width:
                return size,pair
    while face.getlength(title+"…") > width:
        title = title[:-1]
    return size,(title+"…",)


def monthly(year, month, hunts):
    page = background(False).copy()
    pen = ImageDraw.Draw(page)
    pen.text((606,82),MONTHS[month].upper(),font=font(57),fill=INK,anchor="mm")
    for x, text in [(288,"Chapter "+ROMAN[month]),(924,str(year))]:
        pen.text((x,83),text,font=font(23),fill=SEPIA,anchor="mm")
        ornament(pen,x,107,66,COPPER)
    if not hunts:
        pen.text((606,368),"Come back soon, hunter.",font=font(49,"EBGaramond"),fill=INK,anchor="mm")
        ornament(pen,606,420,150,COPPER)
        pen.text((606,466),"This chapter is sealed.",font=font(29),fill=SEPIA,anchor="mm")
        return page

    n = sum(h[3] for h in hunts)
    level = medal(n)
    row = TIERS.index(level or "bronze")
    pen.text((606,135),(level or "Hunts").upper(),font=font(23),fill=SEPIA,anchor="mm")
    for i in range(10):
        x = 424 + (i%5)*26 + (260 if i>=5 else 0)
        diamond(pen,x,135,7,SEPIA,i<n)
    ornament(pen,606,408,427,COPPER)
    with Image.open(LAYERS / f"{month}.jpg") as sheet:
        for slot, hid, title, earned in hunts:
            col = slot-1
            x, y = 218 + 194*(col%5), 235 + 266*(col//5)
            page.paste(tile(sheet,col,row if earned else 0,160), (x-80,y-80))
            pen.text((x,y+94),f"Hunt {hid:02}",font=font(17),fill=SEPIA,anchor="mm")
            size, lines = title_lines(title, 146 if slot in (6,10) else 184)
            for j,line in enumerate(lines):
                pen.text((x,y+123+j*26),line,font=font(size,"EBGaramond"),fill=INK,anchor="mm")
    pen.text((606,694),"A Hunter’s Haven",font=font(24),fill=SEPIA,anchor="mm")
    return page


def page_state(months, month):
    # Keys cover every visible input, including release state and exactly which
    # hunts earned a badge. Names and private proof never enter the cache.
    if month:
        state = tuple((h["slot"],h["id"],h["name"],bool(h["earned"])) for h in months[month])
    else:
        state = tuple(sum(h["earned"] for h in months[m]) if months[m] else -1 for m in range(1,13))
    return state


def draw_page(year, month, state):
    return monthly(year,month,state) if month else annual(year,state)


@lru_cache(maxsize=32)
def _encoded(year, month, state):
    page = draw_page(year,month,state)
    with BytesIO() as out:
        page.save(out,"JPEG",quality=80)
        return out.getvalue()


def card(year, months, month=0):
    state = page_state(months, month)
    with _render_lock:
        return BytesIO(_encoded(year,month,state))


@lru_cache(maxsize=1)
def archive_background():
    with Image.open(ROOT / "web/prologue.png") as source:
        return source.convert("RGB")


def prologue_card(name, counts):
    """Render private record details only for this request, sharing the static layer."""
    with _render_lock:
        page = archive_background().copy()
        pen = ImageDraw.Draw(page)

        def centered(x, y, text, size, width, family="EBGaramond"):
            face = font(size, family)
            if face.getlength(text) > width:
                face = font(max(12, int(size * width / face.getlength(text))), family)
            left, top, right, bottom = pen.textbbox((0, 0), text, font=face)
            pen.text((x - (right+left)/2, y - (bottom+top)/2), text, font=face, fill=INK)

        for i, count in enumerate(counts):
            centered(489 if i < 5 else 1414, 303 + (i % 5)*92,
                     "—" if count is None else str(count), 44, 70)
        centered(768, 717, " ".join(name.split()), 76, 850)
        total = sum(n or 0 for n in counts)
        active = sum(bool(n) for n in counts)
        caption = (f"{total} Hunt{'s' if total != 1 else ''} "
                   f"{'Recorded' if None in counts else 'Completed'}")
        centered(768, 834, caption + f"    •    {active} Month{'s' if active != 1 else ''} Active",
                 31, 870, "Cinzel")
        output = BytesIO()
        page.save(output, "JPEG", quality=84)
        output.seek(0)
        return output
