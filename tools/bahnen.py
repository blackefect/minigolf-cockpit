"""Zeichnet die Bahngrafiken: python3 tools/bahnen.py. Hier stehen die 18 Betonbahnen, in miniaturgolf.py die 30 Miniaturgolfbahnen, in filz.py die 32 Filzbahnen, in grosscobigolf.py die 18 Großcobigolfbahnen.
Form und Maße nach den Normungsbestimmungen für Beton (DMV S 11, Stand 01/2026), eigene Zeichnung.
Ergebnis: app/static/bahnen/<System>/NN.svg, spiegelbildlich NNm.svg (nur wo die Norm es erlaubt), dazu Maße, Abschlag und Loch in app/pistenplaene/bahnen.json.
Einheit hier: Zentimeter, y nach unten, der Abschlag liegt links. Zeichenfläche in der App: 1000 breit."""
import json
import math
from pathlib import Path

ROOT = Path(__file__).parent.parent / "app"
FLOOR, WALL, MARK, DARK, SHADOW = "#E6E5DE", "#5F6C75", "#A3A49D", "#1D2226", "#1A2A3A"
STONE, STONE2, STEEL, GRASS, GRASS2, SAND = "#A79F92", "#8B8376", "#7F8B93", "#8CAD49", "#76913D", "#E2CF9C"
MIRROR = {4, 5, 9, 11, 12, 13, 14, 16}


def arc(c, r, a, b, step=3):
    """Bogen um c von Winkel a bis b (Grad, im Uhrzeigersinn auf dem Bild)."""
    n = max(2, round(abs(b - a) / step))
    return [(c[0] + r * math.cos(math.radians(a + (b - a) * i / n)), c[1] + r * math.sin(math.radians(a + (b - a) * i / n))) for i in range(n + 1)]


def ring(c, r):
    return arc(c, r, 0, 360, 4)[:-1]


def rect(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def smooth(p, n=10):
    """Weiche Linie durch p (Catmull-Rom)."""
    out = []
    for i in range(len(p) - 1):
        a, b, c, d = p[max(i - 1, 0)], p[i], p[i + 1], p[min(i + 2, len(p) - 1)]
        out += [tuple(.5 * (2 * b[k] + (c[k] - a[k]) * t + (2 * a[k] - 5 * b[k] + 4 * c[k] - d[k]) * t * t + (3 * b[k] - a[k] - 3 * c[k] + d[k]) * t ** 3) for k in (0, 1)) for t in (j / n for j in range(n))]
    return out + [p[-1]]


def through(a, b, c):
    """Mittelpunkt und Radius des Kreises durch drei Punkte."""
    d = 2 * (a[0] * (b[1] - c[1]) + b[0] * (c[1] - a[1]) + c[0] * (a[1] - b[1]))
    s = [p[0] ** 2 + p[1] ** 2 for p in (a, b, c)]
    m = ((s[0] * (b[1] - c[1]) + s[1] * (c[1] - a[1]) + s[2] * (a[1] - b[1])) / d, (s[0] * (c[0] - b[0]) + s[1] * (a[0] - c[0]) + s[2] * (b[0] - a[0])) / d)
    return m, math.dist(m, a)


def angle(m, p):
    return math.degrees(math.atan2(p[1] - m[1], p[0] - m[0]))


class Lane:
    unit, box = 1, None        # Strichstärken im Verhältnis zu Beton; Abschlagfeld statt Abschlagkreis
    spot, turn = 15, 0         # Ablegepunkte: Zentimeter je Einheit im Abschlagfeld (siehe FIELDS in plan.py), Spielrichtung in Grad
    reach = 5                  # Lochplan: so viele Radien des Zielkreises weit zählen Grenzlinie und Hindernisse
    tees, tee_ring, ring = (), 15, False    # weitere Abschläge, Radius des Abschlagkreises (0: nur Punkt), zusätzlicher Ring um den Abschlag
    middle = None              # Mitte des Abschlagfelds, wenn sie nicht der Abschlag ist

    def __init__(self, floor, tee, hole, circle=None, r=125):
        """floor: Flächen der Bahn, circle: Mitte des Zielkreises (gehört dazu)."""
        self.floor = floor + ([ring(circle, r)] if circle else [])
        self.r = r
        self.tee, self.hole, self.circle, self.items, self.under, self.extra, self.way, self.outside = tee, hole, circle, [], [], [], [], []

    def fill(self, p, color, opacity=None, line=None, width=1.5, under=False):
        (self.under if under else self.items).append(("fill", p, color, opacity, line, width))
        return self

    def line(self, p, color=MARK, width=3, dash=False):
        self.items.append(("line", p, color, width, dash))
        return self

    def border(self, a, b):
        """Grenzlinie."""
        return self.line([a, b], "#B3261E", 4)

    def ramp(self, a, b, c, d, deep=.24):
        """Steigung: von der Kante a-d (unten) zur Kante b-c (oben) immer dunkler."""
        n = 8
        at = lambda p, q, t: (p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t)
        for i in range(n):
            self.fill([at(a, b, i / n), at(a, b, (i + 1) / n), at(d, c, (i + 1) / n), at(d, c, i / n)], SHADOW, round(.03 + (deep - .03) * i / (n - 1), 2))
        return self.line([a, d], "#8C8D86", 1.5)

    def pit(self, c, r=9):
        return self.fill(ring(c, r), DARK)

    def stone(self, c, rx=40, ry=26, turn=0):
        shape = ((-1, -.2), (-.62, -.72), (-.1, -1), (.5, -.86), (.95, -.35), (1, .25), (.6, .85), (-.05, 1), (-.7, .75))
        a = math.radians(turn)
        p = [(c[0] + x * rx * math.cos(a) - y * ry * math.sin(a), c[1] + x * rx * math.sin(a) + y * ry * math.cos(a)) for x, y in shape]
        self.extra.append(("fill", [(x + 6, y + 8) for x, y in p], SHADOW, .3, None, 0))
        self.extra.append(("fill", p, STONE2, None, "#6F685D", 2))
        self.extra.append(("fill", [(c[0] + (x - c[0]) * .62 - 4, c[1] + (y - c[1]) * .62 - 4) for x, y in p], STONE, None, None, 0))
        return self

    def rocks(self, x0, y0, x1, y1):
        """Aufbau aus Natursteinen über die ganze Fläche."""
        self.fill(rect(x0 + 7, y0, x1 + 7, y1), SHADOW, .25).fill(rect(x0, y0, x1, y1), "#6F685D")
        rows = max(2, round((y1 - y0) / 31))
        for j in range(rows):
            y, h = y0 + (y1 - y0) * j / rows, (y1 - y0) / rows
            cuts = [0, .38, .7, 1] if j % 2 else [0, .3, .64, 1]
            for i in range(3):
                a, b = x0 + (x1 - x0) * cuts[i], x0 + (x1 - x0) * cuts[i + 1]
                self.fill([(a + 4, y + 2), (b - 3, y + 2), (b - 2, y + h - 5), (b - 6, y + h - 2), (a + 2, y + h - 2), (a + 2, y + 6)], (STONE, "#B5AD9F", "#9A9285")[(i + 2 * j) % 3])
        return self

    def target(self, back, cross=True, turn=0):
        """Ablegelinien: 20 cm von der Bande, zurück bis back cm vor der Kreismitte; turn ist die Richtung der Bahn in den Kreis."""
        a, c = math.radians(turn), self.circle
        put = lambda u, v: (c[0] + u * math.cos(a) - v * math.sin(a), c[1] + u * math.sin(a) + v * math.cos(a))
        inner = [put(105 * math.cos(math.radians(t)), 105 * math.sin(math.radians(t))) for t in [-156.1 + 312.2 * i / 90 for i in range(91)]]
        p = [put(-back, -42.5), *inner, put(-back, 42.5)]
        self.line(p + [p[0]] if cross else p)
        for s in (-1, 1):
            self.line([put(-108.2, 62.5 * s), put(-96, 42.5 * s)])
        return self


def straight(length=1075):
    return Lane([rect(0, -62.5, length, 62.5)], (40, 0), (length, 0), (length, 0))


def px(scale, x, y):
    """Umrechnung aus einer Vorlage: Bildpunkte in Zentimeter."""
    return lambda *p: [((a - x) / scale, (b - y) / scale) for a, b in p]


def lanes():
    b = {}
    b[1] = straight().target(985, False).border((90, -62.5), (90, 62.5))

    b[2] = straight().target(985, False).border((90, -62.5), (90, 62.5))
    for sx, sy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):                          # vier Pyramiden rund um das Loch
        a = math.radians(45 if sx * sy < 0 else -45)
        q = lambda u, v: (1075 + sx * 27 + u * math.cos(a) - v * math.sin(a), sy * 27 + u * math.sin(a) + v * math.cos(a))
        o, t = [q(-21, -10), q(21, -10), q(21, 10), q(-21, 10)], [q(-10, 0), q(10, 0)]
        for face, c in (([o[0], o[1], t[1], t[0]], "#B9BEC1"), ([o[1], o[2], t[1]], "#8E979D"), ([o[2], o[3], t[0], t[1]], "#737E86"), ([o[3], o[0], t[0]], "#A5ACB1")):
            b[2].fill(face, c)
        b[2].line(t, DARK, 3)

    b[3] = straight().target(253).rocks(711, -62.5, 792, 62.5)
    b[3].fill([(708, -13), (745, -9), (745, 9), (708, 13)], FLOOR).ramp((708, -13), (745, -9), (745, 9), (708, 13)).pit((757, 0), 12).line([(768, 0), (792, 0)], DARK, 15).border((795, -14), (795, 14))

    b[4] = Lane([rect(0, -62.5, 821, 62.5), rect(696, -348, 821, 62.5)], (40, 0), (758.5, -348), (758.5, -348))
    b[4].target(256, turn=-90).ramp((378, -62.5), (696, -62.5), (696, 62.5), (378, 62.5)).rocks(696, -62.5, 821, 62.5)
    b[4].fill(rect(692, -11, 745, 11), FLOOR).fill(rect(692, -11, 745, 11), SHADOW, .2).pit((758.5, 0), 14).line([(758.5, -12), (758.5, -62.5)], DARK, 15).border((744, -65), (773, -65))

    q = px(1.08, 5, 1322)                                                      # Bogenbahn mit Schräge außen und zwei Steinen innen
    m, r = through(*q((5, 1322), (632, 989), (1038, 1102)))
    c = q((1108, 1220))[0]
    a0, a1 = angle(m, q((5, 1322))[0]), angle(m, c)
    b[5] = Lane([arc(m, r, a0, a1) + arc(m, r - 127, a1, a0)], q((81, 1332))[0], c, c)
    s0, s1, bl = angle(m, q((144, 1160))[0]), angle(m, q((978, 1067))[0]), angle(m, q((741, 1063))[0])
    edge = smooth(q((144, 1160), (400, 1067), (663, 1035), (978, 1067)))
    b[5].fill(arc(m, r, s0, s1) + edge[::-1], SHADOW, .16).line(edge, "#8C8D86", 1.5)
    e0, e1 = angle(m, q((772, 1085))[0]), angle(m, q((988, 1216))[0])
    b[5].line(q((772, 1052), (880, 1064), (978, 1082), (1040, 1115)) + arc(c, 105, -123, 178) + arc(m, r - 107, e1, e0) + q((772, 1052)))
    b[5].line(q((1040, 1102), (1040, 1116))).line(q((975, 1225), (988, 1216)))
    b[5].bow, b[5].turns = (m, r), [a0 + (a1 - a0) * f for f in (.3, .55, .8)]
    b[5].border(*(arc(m, k, bl, bl + .1)[0] for k in (r, r - 127))).stone(q((432, 1163))[0], 25, 28, 10).stone(q((702, 1136))[0], 25, 28, 30)

    b[6] = Lane([rect(0, -62.5, 547, 62.5), rect(649, -62.5, 1075, 62.5)], (40, 0), (1075, 0), (1075, 0)).target(396).ramp((410, -62.5), (547, -62.5), (547, 62.5), (410, 62.5))
    b[6].fill(rect(547, -72, 649, 72), SAND, line="#BFA96F", under=True).border((651, -62.5), (651, 62.5))

    q = px(1.046, 0, 508)                                                      # Weitschlag: Plateau, Hügel, Zielkreis im Gras
    field = q((500, 408), (1252, 35), (1310, 214)) + smooth(q((1310, 214), (1400, 350), (1450, 520), (1400, 680), (1318, 838))) + q((1189, 943), (500, 607))
    b[7] = Lane([rect(0, -109, 198, 109)], (97, 0), (1085, 0), (1085, 0), 225)
    b[7].fill(q((207, 440), (500, 408), (500, 607), (207, 575)), GRASS, under=True).fill(field, GRASS, None, GRASS2, 5, True)
    b[7].line(ring((1085, 0), 205) + [(1290, 0)]).fill(rect(429, -138, 514, 140), GRASS2)
    b[7].fill(rect(452, -138, 490, 140), "#9BB85D").border((472, -94), (472, 95)).fill(rect(467, -113, 478, -94), DARK).fill(rect(467, 95, 478, 114), DARK)
    b[7].line(q((177, 394), (189, 476)), STEEL, 7).line(q((189, 540), (175, 622)), STEEL, 7).line(q((1258, 35), (1310, 214)), STEEL, 10).line(smooth(q((1318, 838), (1270, 872), (1210, 890), (1189, 943))), STEEL, 10)

    b[8] = straight().target(398)
    b[8].ramp((523, -30), (649, -19), (649, 19), (523, 30)).line([(523, -62.5), (523, 62.5)], "#8C8D86", 1.5).fill([(523, -62.5), (649, -62.5), (649, -19), (523, -30)], STEEL).fill([(523, 62.5), (649, 62.5), (649, 19), (523, 30)], STEEL).border((651, -62.5), (651, 62.5))
    b[8].line(ring((1075, 0), 83) + [(1158, 0)])
    for k in range(9):                                                         # Vulkan
        b[8].fill(ring((1075, 0), 63 - k * 5), ("#6F7A82", "#7A858C", "#858F96", "#9099A0", "#9BA3A9", "#A6ADB2", "#B1B7BC", "#BCC1C5", "#C7CBCE")[k])
    b[8].fill(ring((1075, 0), 18), "#8E979D")

    h, d = (680, -339), (757.5, -63)                                           # abgeknickt um 105 Grad, zwei Mauersteine an der Bande
    b[9] = Lane([[(0, -62.5), (854, -62.5), (854, 62.5), (0, 62.5)], [(695, -62.5), (652, -218), h, (768, -256), (854, 62.5), (695, 62.5)]], (42, 0), h, h)
    b[9].floor[0] = [(0, -62.5), (820, -62.5), (854, 62.5), (0, 62.5)]
    b[9].target(math.dist(h, d) - 30, turn=math.degrees(math.atan2(h[1] - d[1], h[0] - d[0]))).rocks(695, -62.5, 818, 62.5)
    b[9].fill([(818, -62.5), (822, -62.5), (854, 62.5), (818, 62.5)], STONE).fill([(691, -13), (735, -13), (745, -22), (737, -66), (783, -66), (790, -10), (778, 10), (691, 13)], "#CFCDC4", line="#6F685D").border((736, -65), (784, -65))
    for x0, x1, y0, y1 in ((429, 586, -62.5, -33), (182, 342, 33, 62.5)):
        b[9].fill([(x + 5, y + 7) for x, y in rect(x0, y0, x1, y1)], SHADOW, .25).fill(rect(x0, y0, x1, y1), STONE, line="#6F685D")

    b[10] = straight().target(370)
    for foot0, top, foot1 in ((202, 262, 321), (435, 476, 516), (621, 652, 679)):  # drei Hügel
        b[10].ramp((foot0, -62.5), (top, -62.5), (top, 62.5), (foot0, 62.5)).ramp((foot1, 62.5), (top, 62.5), (top, -62.5), (foot1, -62.5)).line([(top, -62.5), (top, 62.5)], "#737E86", 5)
    b[10].border((664, -62.5), (664, 62.5))

    q = px(1.21, 5, 735)                                                       # leichter Bogen, eine Mauer teilt die Bahn
    m, r = through(*q((5, 803), (350, 825), (1270, 625)))
    c = q((1338, 491))[0]
    a0, a1, w = angle(m, q((5, 803))[0]), angle(m, c), angle(m, q((580, 700))[0])
    b[11] = Lane([arc(m, r, a0, a1) + arc(m, r - 125, a1, a0)], q((78, 735))[0], c, c)
    b[11].fill(arc(m, r, w, angle(m, q((1262, 630))[0])) + arc(m, r - 56, angle(m, q((1210, 575))[0]), w), "#B9B8AE").line([arc(m, r, w, w + 1)[0], arc(m, r - 56, w, w + 1)[0]], WALL, 5)
    b[11].line(arc(m, r - 56, w, angle(m, q((1213, 573))[0])), WALL, 9)
    b[11].bow, b[11].turns = (m, r), [w, w + (a1 - w) * .5]
    w1 = w + math.degrees(-30 / r)
    b[11].line(arc(m, r - 105, w1, angle(m, q((1212, 505))[0])) + arc(c, 105, 173, 512 - 360 + 360) + arc(m, r - 76, angle(m, q((1223, 548))[0]), w1) + arc(m, r - 105, w1, w1 + 1)[:1])
    b[11].border(arc(m, r - 125, w, w + 1)[0], arc(m, r - 58, w, w + 1)[0])

    q = px(1.2, 5, 1450)                                                       # Knick um 30 Grad, Stein an der Ecke
    c = q((1272, 1110))[0]
    b[12] = Lane([q((5, 1363), (647, 1363), (681, 1475), (597, 1504), (597, 1530), (5, 1530)), q((647, 1363), (1125, 1098), (1272, 1110), (1213, 1247), (757, 1497), (741, 1460), (681, 1475))], q((83, 1450))[0], c, c)
    b[12].line(q((683, 1368), (1145, 1111)) + arc(c, 105, 179, 478) + q((1212, 1223), (783, 1461), (766, 1432), (713, 1448), (683, 1368)))
    b[12].line(q((1125, 1098), (1145, 1111))).line(q((1213, 1247), (1212, 1223))).border(*q((647, 1363), (681, 1475))).stone(q((608, 1366))[0], 34, 27)

    q = px(1.11, 5, 306)                                                       # S-Kurve mit zwei Schrägen und zwei Steinen
    c = q((1182, 171))[0]
    top = q((5, 262), (222, 163)) + smooth(q((222, 163), (320, 118), (430, 101), (545, 122), (650, 185), (715, 228), (800, 248), (920, 228), (1045, 172)))
    low = q((62, 385), (300, 268)) + smooth(q((300, 268), (400, 245), (490, 260), (590, 307), (660, 343), (730, 370), (805, 381), (890, 372), (980, 341), (1107, 284)))
    b[13] = Lane([top + [c] + low[::-1]], q((76, 306))[0], c, c)
    up = lambda p, x0, x1: [v for v in p if q((x0, 0))[0][0] - .1 <= v[0] <= q((x1, 0))[0][0] + .1]
    for bank, edge in ((up(top, 222, 650), q((645, 196), (222, 165))), (up(low, 590, 978), q((975, 341), (590, 307)))):
        b[13].fill(bank + edge, SHADOW, .16).line(edge, "#8C8D86", 1.5)
    b[13].line(smooth(q((733, 254), (800, 266), (920, 245), (1065, 181))) + arc(c, 105, 175, 490) + q((1107, 261), (980, 322), (711, 298), (733, 254)))
    b[13].line(q((1045, 172), (1065, 181))).line(q((1107, 284), (1107, 261))).border(*q((715, 228), (660, 343))).stone(q((304, 251))[0], 42, 28, 5).stone(q((685, 210))[0], 42, 28, 10)

    q = px(1.19, 10, 724)                                                      # zwei leichte Knicke, zwei Steine
    c = q((1321, 723.5))[0]
    b[14] = Lane([q((15, 646), (563, 688), (820, 650), (1321, 650), (1321, 797), (820, 797), (560, 837), (5, 797))], q((98, 724))[0], c, c).target(c[0] - q((820, 0))[0][0] - 30)
    b[14].border(*q((820, 650), (820, 797))).stone(q((767, 657))[0], 42, 28).stone(q((560, 828))[0], 42, 28, 180)

    b[15] = straight().target(396)                                             # Rampe, Tunnel, Plateau, Ausgangstor
    b[15].fill(rect(391, -62.5, 523, 62.5), STONE, line="#6F685D", width=3).fill(rect(523, -62.5, 649, 62.5), "#CFCDC4", line=WALL, width=5)
    b[15].fill(rect(291, -11, 391, 11), FLOOR, line="#6F685D").ramp((291, -11), (391, -11), (391, 11), (291, 11)).fill(rect(391, -10, 523, 10), DARK, .35).line([(391, -10), (523, -10)], DARK, 2, True).line([(391, 10), (523, 10)], DARK, 2, True)
    b[15].ramp((649, 12), (609, 12), (609, -12), (649, -12)).line([(649, -12), (609, -12), (609, 12), (649, 12)], WALL, 5).line([(649, -12), (649, 12)], "#CFCDC4", 7).pit((553, 0), 4).border((526, -14), (526, 14))

    b[16] = Lane([rect(0, -487, 125, 0), rect(0, -487, 868, -362)], (66, -46), (868, -424.5), (868, -424.5))   # rechter Winkel, Steinaufbau in der Ecke
    c = b[16].circle
    b[16].line([(155, -467), (868 - 96, -467), *arc(c, 105, -156.1, 156.1), (868 - 96, -382), (178, -382), (155, -406), (155, -467)])
    b[16].line([(868 - 108.2, -487), (868 - 96, -467)]).line([(868 - 108.2, -362), (868 - 96, -382)]).rocks(0, -487, 125, -362)
    pipe = lambda r0: arc((127, -360), r0, 180, 270)
    b[16].fill(pipe(74) + pipe(50)[::-1], "#CFCDC4", line="#6F685D").border((127, -436), (127, -408))

    b[17] = straight().target(407)                                             # Rampe zwischen zwei Holmen, Ende an einer Kante
    b[17].ramp((531, -16), (638, -26), (638, 26), (531, 16)).line([(531, -17), (638, -27)], WALL, 7).line([(531, 17), (638, 27)], WALL, 7).line([(638, -62.5), (638, 62.5)], WALL, 7).border((643, -62.5), (643, 62.5))

    b[18] = Lane([rect(0, -62.5, 624, 62.5), rect(624, -24, 1080, 24), rect(1078, -67, 1133, 67)], (54, 0), (1105, 0))   # schmale Steigung in den Auffangkasten
    for lane in (b[5], b[11]):                                                                  # hier beginnt die Bahn schräg
        lane.turn = angle(lane.bow[0], lane.tee) + 90
    m, r = b[5].bow
    b[5].way = [(*arc(m, r - 63, t, t + 1)[0], 0) for t in b[5].turns[::2]]
    m, r = b[11].bow
    b[11].way = [(*arc(m, r - 90, t, t + 1)[0], 0) for t in b[11].turns]
    b[4].way = [(758.5, 0, 1)]
    b[9].way = [(760, 0, 1)]
    b[12].way = [(*px(1.2, 5, 1450)((672, 1425))[0], 0)]
    b[13].way = [(*v, 0) for v in px(1.11, 5, 306)((420, 180), (860, 310), (1000, 262))]
    b[14].way = [(*v, 0) for v in px(1.19, 10, 724)((560, 758), (820, 724))]
    b[16].way = [(66, -340, 0), (80, -398, 0), (130, -424, 0)]
    b[18].ramp((624, -24), (1078, -24), (1078, 24), (624, 24)).fill(rect(1078, -67, 1133, 67), "#6B7780").fill(rect(1086, -58, 1125, 58), "#4A555D")
    return b


def behind(b):
    """Hinterer Teil der Bahn als Rechteck: von der Grenzlinie vor dem Zielkreis (sonst vom letzten Hindernis) bis zum Ende, ohne beides ein Stück der Geraden."""
    def near(shapes):
        gaps = [min(math.dist((a[0] + (c[0] - a[0]) * t / 8, a[1] + (c[1] - a[1]) * t / 8), b.hole) for a, c in zip(p, p[1:] + p[:1]) for t in range(8)) for p in shapes]
        return min((g for g in gaps if b.r * 1.05 < g < b.r * b.reach), default=None)
    limit = near([i[1] for i in b.items if i[0] == "line" and i[2] == "#B3261E"])
    solid = near([i[1] for i in b.items + b.extra if i[0] == "fill"] + [i[1] for i in b.items if i[0] == "line" and i[2] == WALL and not i[4]])
    gap = limit or solid
    d = max(b.r * 1.45, gap + b.r * .4) if gap else b.r * 2.4
    every = [p for s in b.floor for p in s] + [p for i in b.under for p in i[1]] + b.outside
    x, y = [p[0] for p in every], [p[1] for p in every]
    return [max(min(x), b.hole[0] - d), max(min(y), b.hole[1] - d), min(max(x), b.hole[0] + d), min(max(y), b.hole[1] + d)]


def render(b, flip):
    """(SVG, Höhe und die übrigen Maße für bahnen.json)"""
    f = -1 if flip else 1
    under = [p for i in b.under for p in i[1]]
    every = [(x, y * f) for x, y in [p for s in b.floor for p in s] + under + b.outside]
    x0, x1, y0, y1 = min(p[0] for p in every) - 14 * b.unit, max(p[0] for p in every) + 24 * b.unit, min(p[1] for p in every) - 14 * b.unit, max(p[1] for p in every) + 26 * b.unit
    k = 1000 / (x1 - x0)
    u = k * b.unit
    at = lambda p: (round((p[0] - x0) * k, 1), round((p[1] * f - y0) * k, 1))
    n = lambda v: f"{v:g}"
    path = lambda p, close: "M" + "L".join(f"{n(x)} {n(y)}" for x, y in map(at, p)) + ("Z" if close else "")

    def turned(p):                                  # gleicher Umlaufsinn, damit sich Flächen vereinigen
        return p if sum(p[i - 1][0] * p[i][1] - p[i][0] * p[i - 1][1] for i in range(len(p))) > 0 else p[::-1]
    floor = "".join(path(turned(s), True) for s in b.floor)

    def item(i):
        if i[0] == "fill":
            _, p, color, opacity, line, width = i
            return f'<path d="{path(p, True)}" fill="{color}"' + (f' fill-opacity="{opacity}"' if opacity else "") + (f' stroke="{line}" stroke-width="{n(round(width * u, 1))}" stroke-linejoin="round"' if line else "") + "/>"
        _, p, color, width, dash = i
        return f'<path d="{path(p, False)}" fill="none" stroke="{color}" stroke-width="{n(round(width * u, 1))}" stroke-linejoin="round"' + (f' stroke-dasharray="{n(round(9 * u, 1))} {n(round(6 * u, 1))}"' if dash else "") + "/>"
    h, w = round((y1 - y0) * k), n(round(18 * u, 1))
    s = n(round(9 * u, 1)), n(round(11 * u, 1))
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 {h}" width="1000" height="{h}">', *map(item, b.under),
           f'<path transform="translate({s[0]} {s[1]})" d="{floor}" fill="{SHADOW}" fill-opacity="0.25"/>',
           f'<path d="{floor}" fill="{WALL}" stroke="{WALL}" stroke-width="{w}" stroke-linejoin="round"/>', f'<path d="{floor}" fill="{FLOOR}"/>', *map(item, b.items)]
    tee, hole = at(b.tee), at(b.hole)
    dot = lambda c, r, more: f'<circle cx="{n(c[0])}" cy="{n(c[1])}" r="{n(round(r * u, 1))}" {more}/>'
    out += [f'<path d="{path(b.box, True)}" fill="{SHADOW}" fill-opacity="0.08" stroke="{WALL}" stroke-width="{n(round(2 * u, 1))}"/>'] if b.box else [dot(tee, b.tee_ring, f'fill="none" stroke="{DARK}" stroke-width="{n(round(1.5 * u, 1))}"')][:b.tee_ring] + [dot(tee, 4, f'fill="{DARK}"')]
    out += [dot(at(t), 4, f'fill="{DARK}"') for t in b.tees]
    t = math.radians(b.turn * f)
    spot = [*at(b.middle or b.tee), round(math.cos(t), 3), round(math.sin(t), 3), round(b.spot * k, 1)]
    ax, ay, bx, by = behind(b)
    (ax, ay), (bx, by), m = at((ax, by if flip else ay)), at((bx, ay if flip else by)), 14 * u
    ax, ay, bx, by = max(0, ax - m), max(0, ay - m), min(1000, bx + 2 * m), min(h, by + 2 * m)
    back = [round(v) for v in (ax, ay, bx - ax, by - ay)]
    if b.circle:
        out.append(dot(hole, 6, f'fill="{DARK}"'))
    return "".join(out + [item(i) for i in b.extra]) + "</svg>\n", {"height": h, "tee": tee, "hole": hole, "way": [[*at(w), w[2]] for w in b.way], "ring": b.ring, "spot": spot, "back": back}


if __name__ == "__main__":
    import filz
    import grosscobigolf
    import miniaturgolf
    file = ROOT / "pistenplaene/bahnen.json"
    known = {k: v for k, v in json.loads(file.read_text(encoding="utf-8")).items() if k.startswith("cobigolf/")}
    beton = {f"{nr:02}": (f"Beton Bahn {nr}", b) for nr, b in lanes().items()}
    for system, drawn, mirror in (("beton", beton, MIRROR), ("miniaturgolf", miniaturgolf.lanes(), miniaturgolf.MIRROR), ("filz", filz.lanes(), filz.MIRROR), ("grosscobigolf", grosscobigolf.lanes(), grosscobigolf.MIRROR)):
        (ROOT / f"static/bahnen/{system}").mkdir(exist_ok=True)
        for nr, (name, b) in drawn.items():
            for flip in (False, True)[:2 if int(nr[:2]) in mirror else 1]:
                key = f"{system}/{nr}{'m' if flip else ''}"
                svg, size = render(b, flip)
                (ROOT / f"static/bahnen/{key}.svg").write_text(svg, encoding="utf-8")
                known[key] = {"name": name + (", spiegelverkehrt" if flip else ""), **size}
    file.write_text("{\n" + ",\n".join(f"{json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}" for k, v in sorted(known.items())) + "\n}\n", encoding="utf-8")
