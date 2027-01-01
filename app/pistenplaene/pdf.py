"""Ganzer Pistenplan als PDF im Format A4. Zeichnungen bleiben Vektoren und damit beim Drucken scharf."""
import io
import threading
from functools import lru_cache
from pathlib import Path

from fontTools.ttLib import TTFont
from fpdf import FPDF
from fpdf.drawing import GraphicsContext, Transform
from fpdf.svg import SVGObject

from app.pistenplaene import lesen, plan

HERE = Path(__file__).parent
STATIC = HERE.parent / "static"
LEFT, RIGHT, TOP, BOTTOM = 14, 196, 14, 282
INK, GREY, GREEN, LINE = (23, 33, 28), (82, 98, 90), (20, 61, 44), (211, 220, 215)
CHARS = TTFont(HERE / "fonts/nunito-latin-400-normal.ttf").getBestCmap().keys()
BUSY = threading.Lock()                 # ein PDF zur Zeit: Der Lageplan rechnet einige Sekunden


def plain(text):
    """Zeichen, die der Schrift fehlen, werden zu „?“."""
    text = text.replace("\t", " ").replace("\r", "")
    return "".join(c if c == "\n" or ord(c) in CHARS else {"→": "->", "←": "<-", "≈": "~"}.get(c, "?") for c in text)


@lru_cache(maxsize=40)
def lane_art(file):
    return SVGObject.from_file(STATIC / file)


def draw_svg(pdf, svg, height, x, y, w):
    """SVG der Zeichenfläche 1000 × height an die Stelle x, y in Breite w."""
    k = w / 1000
    group = GraphicsContext()
    group.add_item(svg.base_group, clone=False)          # Kopieren dauert viermal so lange wie das Zeichnen
    group.transform = Transform.scaling(k, k) @ Transform.translation(x, y)
    with pdf.rect_clip(x, y, w, height * k), pdf.drawing_context() as ctx:
        ctx.add_item(group, clone=False)


def lines_svg(lines, width):
    g = 'fill="none" stroke-linecap="round" stroke-linejoin="round"'
    out = "".join(f'<path transform="translate({q["x"]} {q["y"]})" d="{q["zone"]}" fill="{q["color"]}" fill-opacity="0.22" stroke="{q["color"]}" stroke-width="{width * .5:.1f}"/>' for q in lines if q["zone"])
    out += "".join(f'<path {g} transform="translate({q["x"]} {q["y"]})" d="{q["d"]}" stroke="#FFFFFF" stroke-width="{width * 1.6:.1f}"/>' for q in lines)
    return out + "".join(f'<path {g} transform="translate({q["x"]} {q["y"]})" d="{q["d"]}" stroke="{q["color"]}" stroke-width="{width:.1f}"/>'
                         f'<circle cx="{q["start"][0] + q["x"]}" cy="{q["start"][1] + q["y"]}" r="{width * 1.5:.1f}" fill="{q["color"]}"/>' for q in lines)


def as_svg(inner, w, h):
    return SVGObject(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}">{inner}</svg>')


def draw_lane(pdf, b, runs, images, x, y, w, width=None):
    """Hintergrund, Skizze und Läufe einer Bahn."""
    h = b["height"]
    if b["image_id"]:
        pdf.image(io.BytesIO(images(b["image_id"])), x, y, w, w * h / 1000)
    elif b["file"]:
        draw_svg(pdf, lane_art(b["file"]), h, x, y, w)
    inner = "" if b["image_id"] or b["file"] else (
        '<path d="M250 1930V766A380 380 0 1 1 750 766V1930Z" fill="#FFFFFF" stroke="#55635B" stroke-width="12"/>'
        '<path d="M340 1690H660V1850H340Z" fill="none" stroke="#55635B" stroke-width="6"/><circle cx="500" cy="480" r="38" fill="#55635B"/>')
    for e in b["drawing"]:
        c = plan.INKS[e["c"]]
        inner += (f'<circle cx="{e["p"][0][0]}" cy="{e["p"][0][1]}" r="24" fill="{c}"/>' if e["t"] == "p" else
                  f'<path d="{plan.stroke_path(e["p"])}" fill="none" stroke="{c}" stroke-width="{plan.stroke(h)}" stroke-linecap="round" stroke-linejoin="round"/>')
    width = width or plan.stroke(h)
    inner += lines_svg(plan.lines(runs, width), width)
    if inner:
        draw_svg(pdf, as_svg(inner, 1000, h), h, x, y, w)


def draw_back(pdf, b, images, x, y, w):
    """Lochplan: der hintere Teil der Bahn in Breite w."""
    left, top, cw, ch = b["back"]
    k = w / cw
    with pdf.rect_clip(x, y, w, ch * k):
        draw_lane(pdf, b, b["target"], images, x - left * k, y - top * k, 1000 * k, plan.back_stroke(b))


class Column:
    """Schreibt Text untereinander. Mit draw=False misst sie nur; mit flow=True geht es auf der nächsten Seite weiter."""
    def __init__(self, pdf, x, y, w, draw, flow=False):
        self.pdf, self.x, self.y, self.w, self.draw, self.flow = pdf, x, y, w, draw, flow

    def room(self, h):
        if self.flow and self.y + h > BOTTOM:
            self.pdf.add_page()
            self.y = TOP

    def text(self, text, size=8.5, bold=False, color=INK, indent=0):
        text = plain(text).strip()
        if not text:
            return
        self.pdf.set_font("Nunito", "B" if bold else "", size)
        h = size * .45
        for line in self.pdf.multi_cell(self.w - indent, h, text, align="L", dry_run=True, output="LINES"):
            self.room(h)
            if self.draw:
                self.pdf.set_font("Nunito", "B" if bold else "", size)
                self.pdf.set_text_color(*color)
                self.pdf.set_xy(self.x + indent, self.y)
                self.pdf.cell(self.w - indent, h, line)
            self.y += h


def spots(pdf, run, field, x, y):
    """Abschlagfeld mit Ablegepunkten, Mittelpunkt x, y; 2,2 mm sind der Radius des Kreises."""
    f = plan.FIELDS[field]
    w, h = f["x"] * 2.2, f["y"] * 2.2
    pdf.set_draw_color(*INK)
    pdf.set_line_width(.35)
    if f.get("front"):
        pdf.set_fill_color(225)
        pdf.rect(x - w, y - f["front"] * 2.2, 2 * w, f["front"] * 2.2 + h, style="DF")
        pdf.line(x - w, y - h, x + w, y - h)
    elif field == "rechteck":
        pdf.rect(x - w, y - h, 2 * w, 2 * h)
    else:
        for r in (2.2, 3.1) if field == "ring" else (2.2,):
            pdf.circle(x, y, r)
    pdf.set_fill_color(*INK)
    for q in plan.spots(run["abl"], field):
        pdf.circle(x + q[0] * 2.2, y - q[1] * 2.2, .7, style="F")


def lane_block(pdf, b, images, x, y, w, draw, flow=False):
    """Eine Bahn; liefert die Unterkante."""
    col = Column(pdf, x, y, w, draw, flow)
    if draw:
        pdf.set_fill_color(*GREEN)
        pdf.rect(x, y, w, .7, style="F")
    col.y += 2.4
    col.text(f"Bahn {b['nr']}" + (f"  {b['name']}" if b["name"] else ""), 13, True)
    col.y += 1.2
    portrait = b["height"] > 900
    pw = min(w * .42, 78 * 1000 / b["height"]) if portrait else w
    ph = pw * b["height"] / 1000
    if draw:
        draw_lane(pdf, b, b["runs"], images, x, col.y, pw)
    if portrait:
        body, page = Column(pdf, x + pw + 4, col.y, w - pw - 4, draw, flow), pdf.page
    else:
        body, page = Column(pdf, x, col.y + ph + 1.5, w, draw, flow), pdf.page
    def entry(r, target=False):
        body.room(9)
        if draw:
            pdf.set_fill_color(int(r["farbe"][1:3], 16), int(r["farbe"][3:5], 16), int(r["farbe"][5:], 16))
            pdf.rect(body.x, body.y + 1.3, 6, 1.3, style="F")
        body.text(r["name"] or "Ohne Namen", 9.5, True, indent=8)
        body.text(r["text"])
        if r["abl"] or r["ablegen"]:
            top = body.y
            if r["abl"]:
                body.room(7)
                top = body.y
                if draw:
                    spots(pdf, r, b["field"], body.x + body.w - 3.6, top + (4.4 if b["field"] == "blech" else 3.4))
            narrow = Column(pdf, body.x, top, body.w - (9 if r["abl"] else 0), draw, flow)
            narrow.text("Ablegen: " + (r["ablegen"] or "siehe Skizze"))
            narrow.text(r["richtung"] and f"Richtung: {r['richtung']}")
            body.y = max(narrow.y, top + 7) if r["abl"] and narrow.y >= top else narrow.y
        for label, value in (("Richtung", "" if r["abl"] or r["ablegen"] else r["richtung"]), ("Bälle", r["baelle"]), ("Balltemperatur", r.get("temperatur")), *((m["k"] or "Angabe", m["v"]) for m in r["mehr"])):
            if value:
                body.text(f"{label}: {value}")
        if not r["zeigen"] and not target:                             # in der großen Zeichnung ausgeblendet: eigene kleine
            sw = min(body.w, 50 if not portrait else 22)
            body.room(sw * b["height"] / 1000 + 2)
            if draw:
                draw_lane(pdf, {**b, "drawing": []}, [{**r, "zeigen": True}], images, body.x, body.y + 1, sw)
            body.y += sw * b["height"] / 1000 + 2
        body.y += 1.6
    for r in b["runs"]:
        entry(r)
    if b["target"]:
        cw, ch = b["back"][2:]
        sw = min(body.w, 55 * cw / ch)
        body.room(sw * ch / cw + 16)
        body.text("Lochplan", 11, True)
        if draw:
            draw_back(pdf, b, images, body.x, body.y + 1, sw)
        body.y += sw * ch / cw + 3
        for r in b["target"]:
            entry(r, True)
    body.text(b["notes"], color=GREY)
    return body.y if pdf.page != page else max(body.y, col.y + ph)


def draw_map(pdf, m, images, x, y, w, links):
    k = w / 1000
    pdf.image(io.BytesIO(images(m["image"])), x, y, w, m["h"] * k)
    pdf.set_font("Nunito", "B", 38 * k / .3528)
    pdf.set_text_color(255, 255, 255)
    with pdf.rect_clip(x, y, w, m["h"] * k):
        for s in m["signs"]:
            sx, sy, text = x + s["x"] * k, y + s["y"] * k, str(s["nr"])
            for color, r in (((255, 255, 255), 31), (GREEN, 28)):
                pdf.set_fill_color(*color)
                pdf.rect(sx - r * k, sy - r * k, 2 * r * k, 2 * r * k, style="F")
            pdf.text(sx - pdf.get_string_width(text) / 2, sy + 14 * k, text)
    for s in m["signs"]:
        pdf.link(x + (s["x"] - 28) * k, y + (s["y"] - 28) * k, 56 * k, 56 * k, links[s["nr"]])


class Book(FPDF):
    footer_text = ""

    def footer(self):
        self.set_font("Nunito", "", 8)
        self.set_text_color(*GREY)
        self.set_xy(LEFT, 287)
        self.cell(120, 4, self.footer_text)
        self.set_xy(RIGHT - 40, 287)
        self.cell(40, 4, f"Seite {self.page_no()} von {{nb}}", align="R")


def build(course, lanes, images, now):
    """course und lanes wie auf der Seite (mit height, file, ...), images(id) liefert ein Foto."""
    with BUSY:
        pdf = Book(format="A4")
        pdf.set_auto_page_break(False)
        pdf.set_margin(0)
        pdf.c_margin = 0
        for style, weight in (("", 400), ("B", 700)):
            pdf.add_font("Nunito", style, HERE / f"fonts/nunito-latin-{weight}-normal.ttf")
        title = plain(course["title"])
        pdf.set_title(title)
        pdf.footer_text = f"{title}, Stand {now:%d.%m.%Y}"
        links = {b["nr"]: pdf.add_link() for b in lanes}
        pages = {}

        pdf.add_page()
        pdf.set_fill_color(*GREEN)
        pdf.rect(0, 0, 210, 30, style="F")
        pdf.set_font("Nunito", "B", 24)
        while pdf.get_string_width(title) > 180 and pdf.font_size_pt > 10:
            pdf.set_font_size(pdf.font_size_pt - 1)
        pdf.set_text_color(255, 255, 255)
        pdf.text(LEFT, 15, title)
        pdf.set_font("Nunito", "", 10.5)
        pdf.text(LEFT, 23, plain(" · ".join(t for t in (course["details"], f"{len(lanes)} Bahnen", f"Stand {now:%d.%m.%Y}") if t)))
        m = plan.course_map(course, lanes)
        if m:
            pdf.add_page()              # Seite 1 mit dem Verzeichnis entsteht zuletzt
        page, y = pdf.page, TOP if m else 38
        head = Column(pdf, LEFT, y, RIGHT - LEFT, True, True)
        head.text(course["notes"], 10)
        y = head.y + (5 if course["notes"] else 0)

        def place(b, x, y, w, flow=False):
            pages[b["nr"]] = pdf.page
            pdf.set_link(links[b["nr"]], y=max(0, y - 4), page=pdf.page)
            return lane_block(pdf, b, images, x, y, w, True, flow)
        half, gap, i = 87.5, 7, 0
        while i < len(lanes):
            pair = lanes[i:i + 2]
            heights = [lane_block(pdf, b, images, 0, 0, half, False) for b in pair]
            if max(heights) > BOTTOM - TOP:     # sehr lange Texte: volle Breite, notfalls über mehrere Seiten
                b = lanes[i]
                if y > TOP:
                    pdf.add_page()
                y = place(b, LEFT, TOP, RIGHT - LEFT, True) + 6
                i += 1
                continue
            if y + max(heights) > BOTTOM:
                pdf.add_page()
                y = TOP
            for j, b in enumerate(pair):
                place(b, LEFT + j * (half + gap), y, half)
            y += max(heights) + 6
            i += 2
        end = Column(pdf, LEFT, y, RIGHT - LEFT, True, True)
        sources = [course["source"], *dict.fromkeys(r["quelle"] for b in lanes for r in b["runs"] if r["quelle"])]
        for t in sources:
            end.text(t, 7.5, color=GREY)
        if m:
            last = pdf.page
            pdf.page = 1
            w = min(118, 240 * 1000 / m["h"])
            draw_map(pdf, m, images, LEFT, 38, w, links)
            col = Column(pdf, LEFT + w + 7, 38, RIGHT - LEFT - w - 7, True)
            step = min(13, 240 / len(lanes))
            for b in lanes:
                top = col.y
                text = plain(f"{b['nr']}  {b['name']}" if b["name"] else f"Bahn {b['nr']}")
                pdf.set_font("Nunito", "B", 10)
                while pdf.get_string_width(text) > col.w and len(text) > 4:
                    text = text[:-2].rstrip("…") + "…"
                col.text(text, 10, True)
                if step > 9:
                    col.text(f"Seite {pages[b['nr']]}", 8, color=GREY)
                pdf.link(col.x, top, col.w, step - 1, links[b["nr"]])
                col.y = top + step
            pdf.page = last
        for name, data in lesen.pack(course, lanes, images).items():            # damit sich das PDF wieder importieren lässt
            pdf.embed_file(bytes=data, basename=name, compress=name == lesen.PLAN)
        return bytes(pdf.output())
