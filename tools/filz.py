"""Die 32 genormten Filzbahnen nach DMV S 13, Stand 01/2026, eigene Zeichnung. Gezeichnet wird mit tools/bahnen.py.
Einheit: Zentimeter, y nach unten, Abschlag links. Die Norm gibt für Längen und Abstände nur Bereiche vor; gezeichnet ist eine übliche Bahn von 10 bis 12 m.
Schlüssel: b ist die zweite Form aus der Norm, o dieselbe Bahn ohne Zielfeld."""
import math

from bahnen import DARK, FLOOR, SHADOW, STEEL, WALL, Lane, arc, rect, ring
from miniaturgolf import EDGE, GOAL, GREY, LIGHT, Mini

MIRROR = {3, 5, 10, 11, 15, 17, 20, 22}
NAMES = ("Einfachtor", "Doppeltor", "Kästen", "Deutscher Absatz", "Optische Täuschung", "Steigung mit Mittelloch", "Briefkasten", "Gentleman", "Örkelljunga", "Winkel", "Besonderer Winkel",
         "Mittelhügel", "Seitentore", "Mulde", "Fischgräte", "Rinne", "Steigung mit Seitenloch", "Brücke", "Hügel mit Tor", "Blitz", "Graben", "Schräger Hügel mit Tor", "Ass-Box",
         "Schwedischer Absatz", "Kreuz", "Möllberg-Mulde", "Steigung mit Vertikalloch", "Hufeisen", "Zwillingstore", "Stationäre Waage", "Mittelzielfeld", "Passage")
FORMS = {"01b": "mit Steigung", "02b": "mit Steigung", "04b": "mit Plateau", "06b": "Geldkasten", "07b": "mit Ass-Box und Seitentoren", "10b": "gebogener Durchgang", "11b": "mit Umgehung",
         "13b": "mit Steigung", "16b": "mit Steigung", "21b": "Tor auf der Steigung", "24b": "mit Plateau"}
LINE = 190                                 # Grenzlinie flacher Bahnen: 50 cm hinter der Abschlagplatte


class Filz(Mini):
    unit, spot, middle, reach = .87, 15.5, (15.5, 0), 3

    def __init__(self, start=None, end=None, floor=None, at=None, turn=0, hole=None):
        """start: hier beginnt das Zielfeld; end: Bahn ohne Zielfeld, Länge; at und turn: Zielfeld an anderer Stelle und Richtung."""
        a, (x, y) = math.radians(turn), at or (start or 0, 0)
        self.put = lambda u, v: (x + u * math.cos(a) - v * math.sin(a), y + u * math.sin(a) + v * math.cos(a))
        lane = [rect(0, -90, 90, 90)] + (floor or [rect(0, -45, start or end, 45)])
        if not end:
            lane.append([self.put(*p) for p in ((0, -45), (75, -120), (165, -120), (240, -45), (240, 45), (165, 120), (75, 120), (0, 45))])
        Lane.__init__(self, lane, (22, 0), hole or self.put(120, 0))
        self.r = 120
        self.circle, self.box = self.hole, rect(0, -10, 45, 10)
        self.fill(rect(0, -90, 90, 90), SHADOW, .06).fill(rect(0, -10, 140, 10), "#F4F3EF", line=EDGE, width=2)

    def slope(self, x0, x1, half=None, deep=.24):
        return super().slope(x0, x1, half or (lambda x: 45), deep)

    def edge(self, x):
        """Ende einer Steigung, dahinter geht es hinunter."""
        return self.wall((x, -45), (x, 45), width=5)

    def limit(self, x, half=45):
        return self.border((x, -half), (x, half))

    def relay(self, u):
        """Ablegelinien: 20 cm von der Bande, vom Zielfeld zurück bis u (gemessen ab Beginn des Zielfelds)."""
        p = [(u, -25), (8.3, -25)] if u < 8 else [(20, -36.7)]
        p += [(83.3, -100), (156.7, -100), (220, -36.7)]
        p += [(x, -y) for x, y in p[::-1]]
        return self.line([self.put(*q) for q in p + p[:1]])

    def gate(self, x, half, wedge=False):
        """Tor in der Mitte: gerade Balken oder nach hinten schräge Keile."""
        for s in (-1, 1):
            self.body([(x, 45 * s), (x, half * s), (x + 40, 45 * s)] if wedge else [(x, 45 * s), (x, half * s), (x + 8, half * s), (x + 8, 45 * s)], GREY if wedge else STEEL)
        return self

    def dash(self, *p):
        """Hilfslinie."""
        return self.line(list(p), WALL, 2.5, True)

    def pocket(self, *p):
        return self.fill(rect(*p), DARK)

    def bow(self, x, rx=45, ry=45, back=1):
        """Bogen quer über die Bahn, back = -1 öffnet ihn nach hinten."""
        return self.wall(*((x + back * rx * math.cos(math.radians(t)), ry * math.sin(math.radians(t))) for t in range(-90, 91, 6)), width=6)


def lanes():
    b = {}
    # Tore und Kästen
    b["01"] = Filz(800).gate(640, 7).limit(LINE).frame(LINE, -25, 590, 25).relay(-102)
    b["01b"] = Filz(800).slope(160, 760).gate(640, 7, True).limit(760).relay(-20)
    b["02"] = Filz(840).gate(440, 8).gate(680, 7.5).limit(LINE).frame(LINE, -25, 390, 25).frame(498, -25, 630, 25).relay(-102)
    b["02b"] = Filz(840).slope(160, 800).gate(440, 8, True).gate(680, 7.5, True).limit(800).relay(-20)
    b["03"] = m = Filz(1000)
    for i, x in enumerate((350, 535, 720, 905)):
        s = 1 if i % 2 == 0 else -1                                              # abwechselnd an beiden Banden
        m.body([(x, 45 * s), (x, 9 * s), (x + 36, 9 * s), (x + 36, 45 * s)])
        m.border((x + 38, 9 * s), (x + 38, -45 * s)) if i == 0 else m.dash((x + 37, 9 * s), (x + 37, -45 * s))
        if i < 3:
            m.frame(x + 86, -25, x + 135, 25)
    m.relay(-9)

    for key in ("04", "04b"):                                                      # Loch in der Steigung am Ende
        b[key] = m = Filz(end=1000, hole=(905, 0)).slope(800, 1000).limit(LINE)
        if key == "04b":
            m.slope(380, 520).fill(rect(520, -45, 800, 45), SHADOW, .1).line([(520, -45), (520, 45)], EDGE, 2).frame(LINE, -25, 360, 25).frame(540, -25, 780, 25)
        else:
            m.frame(LINE, -25, 780, 25)

    b["05"] = m = Filz(985)
    for i, x in enumerate((350, 540, 730, 920)):
        m.fill(rect(x, -45, x + 8, 45), "#CFD3D5")                                 # Querbalken über der ganzen Breite
        if i == 0:
            m.gate(x, 9).limit(x + 11)
        else:
            s = 1 if i % 2 == 0 else -1
            m.body([(x, 45 * s), (x, 8 * s), (x + 8, 8 * s), (x + 8, 45 * s)], STEEL).dash((x + 10, 8 * s), (x + 10, -45 * s))
        if i < 3:
            m.frame(x + 58, -25, x + 140, 25)
    m.relay(-7)

    # Steigungen mit Loch: dahinter läuft der Ball ins Zielfeld, oder das Loch selbst ist das Ziel
    def climb(nr, foot, catch, draw, way=(), top=800, start=870, form=""):
        for key, field in ((nr + form, True), (nr + "o", False)):
            if form and not field:
                continue
            b[key] = m = Filz(start) if field else Filz(end=top, hole=catch)
            m.slope(foot, top)
            draw(m)
            m.way = [*way, (*catch, 1)] if field else list(way)
            if field:
                m.edge(top).limit(top + 5).relay(top + 25 - start)
            else:
                m.circle = None

    def middle(size, length, x):
        def draw(m):
            m.pocket(x - length, -size, x, size).body([(x + 2, 0), (x + 2 + size, -size - 1), (800, -size - 1), (800, size + 1), (x + 2 + size, size + 1)])
        return draw
    climb("06", 480, (734, 0), middle(5.5, 11, 740))
    climb("06", 330, (742, 0), middle(11, 8, 746), form="b")
    outer = lambda m: m.bow(755)
    climb("08", 480, (737, 0), lambda m: (outer(m), m.bow(750, 22, 33, -1), m.pocket(731, -9, 741, 9)), [(735, -39, 0), (774, -34, 0), (793, -7, 1)])
    climb("09", 480, (742, 0), lambda m: m.fill(rect(690, -9, 770, 9), FLOOR).ramp((690, -9), (737, -9), (737, 9), (690, 9)).line(rect(690, -9, 770, 9) + [(690, -9)], WALL, 4).pocket(737, -8, 747, 8), top=820, start=890)
    climb("17", 200, (748, 38), lambda m: (outer(m), m.body([(712, -45), (712, -13), (760, -45)]), m.pocket(742, 32, 754, 44)), [(795, -5, 1), (782, 26, 0)])
    climb("27", 480, (784, 0), lambda m: (outer(m), m.body([(692, -27), (692, 27), (712, 0)]), m.pocket(774, -6, 794, 6)), [(698, -36, 0), (768, -36, 0), (796, -9, 1)])
    climb("28", 480, (787, 0), lambda m: (outer(m), m.bow(745, 31, 31), m.pocket(779, -5, 796, 5)), [(735, -38, 0), (768, -35, 0)])

    def bowl(m):                                                                    # Mulde: oben ein Tor, dahinter hinunter zum Schlitz
        m.fill(rect(720, -45, 800, 45), FLOOR).ramp((790, -45), (720, -45), (720, 45), (790, 45)).line([(720, -45), (720, 45)], "#737E86", 3)
        m.gate(580, 8, True).fill(rect(784, -45, 797, 45), GREY).pocket(784, -10, 797, 10)
    climb("14", 330, (790, 0), bowl)

    for key in ("07", "07b"):                                                      # Schlitz über die ganze Breite
        b[key] = m = Filz(870).slope(480, 800).pocket(800, -45, 808, 45).edge(811).limit(816).relay(-34)
        if key == "07b":
            m.fill(rect(800, -6.5, 808, 6.5), GOAL).body(rect(786, -27, 794, -6.5), STEEL).body(rect(786, 6.5, 794, 27), STEEL)
            m.way = [(850, -42, 1)]

    # Winkel: das Zielfeld liegt quer
    knee = [(640, -45), (640, -6), (664, 18), (700, 18), (700, -45)]
    for key in ("10", "10b"):
        b[key] = m = Filz(floor=[rect(0, -45, 700, 45), rect(610, -45, 700, 200)], at=(655, 200), turn=90).limit(LINE)
        if key == "10":
            m.body(knee).frame(LINE, -25, 590, 25).relay(-132)
            m.way = [(651, 5, 1)]
        else:
            c = (610, 45)
            m.fill(rect(610, -45, 700, 45), GREY).fill(arc(c, 55, -90, 0) + arc(c, 37, 0, -90), FLOOR).fill([c, *arc(c, 37, -90, 0)], GREY)
            m.wall(*arc(c, 55, -90, 0), width=4).wall(*arc(c, 37, -90, 0), width=4).wall((610, -45), (610, -10), width=4).wall((610, 8), (610, 45), width=4).wall((610, 45), (647, 45), width=4).wall((665, 45), (700, 45), width=4)
            m.dash((647, 49), (665, 49)).frame(LINE, -25, 560, 25).relay(-105)
            m.way = [(612, -1, 0), (642.5, 12.5, 0), (656, 45, 0)]

    def hang(m, x0, x1, tip):                                                      # Keil, der an zwei Stützen von der Bande hängt
        m.wall((x0, -45), (x0, -16), width=4).wall((x1, -45), (x1, -16), width=4).body([(x0, -16), (x1, -16), (tip, 10)])
        m.dash((640, -45), (640, 45)).dash((730, -45), (730, 45)).limit(LINE).frame(LINE, -25, 590, 25)
        m.way = [((x0 + tip) / 2 - 3, -4, 1)]
    b["11"] = m = Filz(floor=[rect(0, -45, 940, 45), rect(640, -45, 730, 190)], at=(685, 190), turn=90).frame(780, -25, 890, 25).relay(-95)
    hang(m, 661, 709, 685)
    b["11b"] = m = Filz(floor=[rect(0, -45, 1030, 45), rect(640, -45, 730, 170), rect(940, -45, 1030, 335), rect(795, 245, 1030, 335)], at=(685, 170), turn=90).relay(-75)
    hang(m, 671, 699, 699)
    m.body([(x + 330, y) for x, y in knee]).body([(x + 330, 290 - y) for x, y in knee]).frame(780, -25, 920, 25).frame(960, 68, 1010, 222).frame(825, 265, 920, 315)

    # Hügel
    b["12"] = Filz(end=1000, hole=(520, 0)).slope(420, 520).slope(620, 520).pocket(514, -6, 526, 6).limit(LINE).frame(LINE, -25, 400, 25).frame(640, -25, 950, 25)
    b["12"].circle = None
    b["18"] = m = Filz(850).slope(400, 590).slope(780, 590)
    m.body(rect(566, -45, 598, -14)).body(rect(566, 14, 598, 45)).fill(rect(470, -14, 710, 14), FLOOR).ramp((470, -14), (590, -14), (590, 14), (470, 14), .16).ramp((710, 14), (590, 14), (590, -14), (710, -14), .16)
    m.line(rect(470, -14, 710, 14) + [(470, -14)], WALL, 4).limit(601, 14).relay(-20)
    b["19"] = Filz(800).slope(560, 630).slope(700, 630).gate(626, 8).limit(637).relay(-50)
    b["32"] = m = Filz(800)
    for s in (-1, 1):
        for foot in (500, 660):
            m.ramp((foot, 9 * s), (580, 9 * s), (580, 45 * s), (foot, 45 * s))
        m.wall((500, 9 * s), (660, 9 * s), width=3).line([(660, 9 * s), (660, 45 * s)], EDGE, 2).border((587, 9 * s), (587, 45 * s))
    m.wall((580, -45), (580, 45), width=7).limit(662, 9).relay(-88)

    fall, at = 28, (600 + 330 * math.cos(math.radians(28)), 330 * math.sin(math.radians(28)))
    up, low = (600 + 45 * math.tan(math.radians(fall / 2)), -45), (600 - 45 * math.tan(math.radians(fall / 2)), 45)
    m = Filz(at=at, turn=fall, floor=[[(0, -45), up, *(Filz(at=at, turn=fall).put(0, v) for v in (-45, 45)), low, (0, 45)]])
    b["22"] = m                                                                    # Knick mit schrägem Hügel, das Tor steht im Knick
    m.ramp((400, -45), up, low, (520, 45)).ramp(m.put(-115, -45), up, low, m.put(-250, 45))
    on = lambda t, dx=0: (up[0] + (low[0] - up[0]) * t + dx, -45 + 90 * t)
    m.wall(on(0), on(.41), width=10).wall(on(.59), on(1), width=10).border(on(.41, 5), on(.59, 5)).relay(-65)
    m.way = [(600, 0, 0)]

    # Seitentore, Zwillingstore, Fischgräte, Rinne
    b["13"] = Filz(800).body(rect(640, -34, 648, 34), STEEL).limit(LINE).frame(LINE, -25, 590, 25).relay(-102)
    b["13b"] = Filz(800).slope(160, 760).body([(620, -34), (620, 34), (660, 0)]).limit(760).relay(-20)
    b["13"].way, b["13b"].way = [(690, -42, 1)], [(680, -42, 1)]
    b["29"] = Filz(800).gate(640, 33).body(rect(640, -17, 648, 17), STEEL).limit(LINE).frame(LINE, -25, 590, 25).relay(-102)
    b["29"].way = [(644, -25, 0)]
    b["15"] = m = Filz(1020).slope(160, 990).limit(990).relay(-10)
    for i, x in enumerate((350, 535, 720, 905)):
        s = 1 if i % 2 == 0 else -1
        m.body([(x, 45 * s), (x, 9 * s), (x + 50, 45 * s)])
    b["16"] = Filz(800).body(rect(560, -45, 700, -8)).body(rect(560, 8, 700, 45)).dash((700, -8), (700, 8)).limit(LINE).frame(LINE, -25, 510, 25).relay(-50)
    b["16b"] = m = Filz(800).slope(160, 780).limit(780).relay(0)
    for s in (-1, 1):
        m.body([(540, 45 * s), (540, 8 * s), (690, 8 * s), (712, 45 * s)])

    b["20"] = m = Filz(930, floor=[[(0, -45), (356, -45), (405, -9), (626, -114), (778, -9), (841, -45), (930, -45), (930, 45), (863, 45), (776, 105), (620, 6), (400, 105), (334, 45), (0, 45)]])
    m.limit(LINE).relay(-40)
    m.way = [(620, -2, 0)]

    for key in ("21", "21b"):                                                      # Graben, dahinter ein Tor so breit wie die Bahn
        b[key] = m = Filz(800).slope(300, 520).fill(rect(520, -45, 600, 45), "#4A555D").fill(rect(524, -45, 600, 45), DARK, .25).edge(520)
        m.fill(rect(600, -45, 608, 45), LIGHT, None, WALL, 3).limit(612).relay(-138)
        if key == "21b":
            m.gate(508, 15)

    # Ziel am Ende der Steigung
    b["23"] = Filz(end=970, hole=(954, 0)).slope(300, 930).fill(rect(938, -45, 970, 45), GOAL).gate(930, 7.5)
    b["26"] = Filz(end=985, hole=(966, 0)).slope(300, 950).body(rect(950, -45, 985, -9), STEEL).body(rect(950, 9, 985, 45), STEEL).fill(rect(950, -9, 976, 9), GOAL, line=WALL, width=2).pocket(977, -9, 985, 9)
    b["23"].circle = b["26"].circle = None

    for key in ("24", "24b"):                                                      # Keil mit Loch mitten im Zielfeld
        b[key] = m = Filz(800).limit(LINE)
        if key == "24b":
            m.slope(380, 520).fill(rect(520, -45, 800, 45), SHADOW, .1).line([(520, -45), (520, 45)], EDGE, 2).frame(LINE, -25, 360, 25).relay(-260)
        else:
            m.relay(LINE - 800)
        m.body(rect(897, -18, 943, 18), FLOOR).ramp((897, -18), (943, -18), (943, 18), (897, 18), .3).line(rect(897, -18, 943, 18) + [(897, -18)], WALL, 3).frame(877, -38, 963, 38)

    b["25"] = m = Filz(760, floor=[rect(0, -45, 760, 45), rect(560, -200, 650, 200)]).limit(LINE).frame(LINE, -25, 508, 25).relay(-58)
    for s in (-1, 1):
        m.body([(565, 8 * s), (645, 8 * s), (605, 44 * s)]).frame(580, 95 * s, 630, 180 * s).dash((560, 45 * s), (650, 45 * s))
    m.dash((560, -45), (560, 45)).dash((650, -45), (650, 45))

    def scales(m):                                                                 # kleine Rampe, oben durch den Schlitz
        m.fill(rect(636, -9, 713, 9), FLOOR).ramp((636, -9), (708, -9), (708, 9), (636, 9), .34).line(rect(636, -9, 713, 9) + [(636, -9)], WALL, 4)
    b["30"] = m = Filz(850).slope(480, 720).slope(780, 720).edge(717).relay(-20)
    scales(m)
    m.fill(rect(713, -9, 720, 9), DARK).limit(723, 9)
    b["30o"] = m = Filz(end=722, hole=(716, 0)).slope(480, 722)
    scales(m)
    m.pocket(713, -9, 720, 9).circle = None

    b["31"] = m = Filz(500, floor=[rect(0, -45, 1000, 45)]).limit(LINE)
    half = [(LINE, -25), (508.3, -25), (583.3, -100), (656.7, -100), (731.7, -25), (950, -25)]
    m.line(half + [(x, -y) for x, y in half[::-1]] + half[:1])

    def name(key):
        nr = int(key[:2])
        form = "ohne Zielfeld" if key.endswith("o") else FORMS.get(key, "")
        return NAMES[nr - 1] + (f", {form}" if form else "") + f" (Normbahn {nr})"
    return {k: (name(k), v) for k, v in sorted(b.items())}
