"""Die 18 Cobigolfbahnen im Großformat nach DMV S 15, Stand 01/2026, eigene Zeichnung. Gezeichnet wird mit tools/bahnen.py.
Einheit: Zentimeter, y nach unten, Abschlag links. Bahn 12,50 m lang, 1 m breit, Zielkreis 2,55 m, zwei Tore, drei Abschläge.
Die Norm zeichnet Bahnen verkürzt: Ihre Lage in Längsrichtung ist auf 12,50 m gestreckt, die Form der Hindernisse folgt der Bahnbreite."""
import math

from bahnen import DARK, FLOOR, GRASS, GRASS2, MARK, SHADOW, STEEL, WALL, Lane, arc, rect, ring
from miniaturgolf import EDGE, GREY, LIGHT, Mini

MIRROR = {3, 6, 13, 17, 18}                 # die übrigen sind symmetrisch
NAMES = ("Startbahn", "Käfig", "Doppelbalken", "Tunnel", "Brücke", "Winkelbalken", "Hochtunnel", "Kastenpass", "Waschbecken", "Hochkrone", "Doppelwelle", "Freischlag",
         "Mensch ärgere dich nicht", "Hochpassage", "Treppe", "Doppeldüse", "Germanenpott", "Hammerbahn")
R, MID = 127.5, 1122.5                      # Zielkreis
NEAR, FAR = 807, 902                        # Ende der kurzen und der langen Hindernisse
CORNER, DOWN = 750, 372.5                   # Winkelbahnen: Mitte des Schenkels, Abstand des Lochs von der Mittellinie


class Cobi(Mini):
    unit, spot, tee_ring = 1, 4, 0

    def __init__(self, floor=None, circle=(MID, 0), gates=(216, 434)):
        Lane.__init__(self, floor or [rect(0, -50, MID, 50)], (44, 0), circle, circle, R)
        self.tees = [(g + 40, 0) for g in gates]
        for g in gates:
            self.gate((g, -18), (g, 18))

    def gate(self, a, b, color=STEEL):
        """Tor: Linie zwischen zwei Pfosten."""
        return self.line([a, b], color, 3).fill(ring(a, 4), DARK).fill(ring(b, 4), DARK)

    def both(self, p, color=GREY):
        """Hindernisteil oben und unten."""
        return self.body(p, color, 3).body([(x, -y) for x, y in p], color, 3)

    def rails(self, x0, x1, y):
        return self.wall((x0, -y), (x1, -y), width=5).wall((x0, y), (x1, y), width=5)

    def posts(self, *xs):
        for x in xs:
            self.both(rect(x, -50, x + 17, -26))
        return self

    def up(self, x0, x1, y, deep=.24):
        """Steigung von x0 (unten) nach x1 (oben) auf heller Fläche."""
        return self.fill(rect(min(x0, x1), -y, max(x0, x1), y), FLOOR).slope(x0, x1, lambda x: y, deep)

    def relay(self, x0, turn=0, cross=True):
        """Ablegelinien: 20 cm von der Bande, vom Zielkreis zurück bis x0 Zentimeter vor seine Mitte."""
        a, c = math.radians(turn), self.circle
        t = 180 - math.degrees(math.asin(30 / (R - 20)))
        p = [(-x0, -30), *arc((0, 0), R - 20, -t, t), (-x0, 30)]
        p = [(c[0] + u * math.cos(a) - v * math.sin(a), c[1] + u * math.sin(a) + v * math.cos(a)) for u, v in p]
        return self.line(p + p[:1] if cross else p)

    def goal(self, r0, r1):
        """Ablegelinien um einen Kranz von Radius r0 bis r1: innen 7 cm, außen 30 cm entfernt, außen gestrichelt."""
        return self.line(ring((MID, 0), r0 - 7) + [(MID + r0 - 7, 0)]).line(ring((MID, 0), r1 + 30) + [(MID + r1 + 30, 0)], dash=True)


def at(end, px, half=0):
    """Umrechnung aus der Skizze: end ist das Ende des Hindernisses, px dessen Bildpunkt, half die Mittellinie."""
    return lambda *p: [(end + (x - px) * .885, (y - half) * .885) for x, y in p]


def lanes():
    b = {}
    b[1] = Cobi().relay(MID - 524, cross=False).border((524, -50), (524, 50))

    b[2] = m = Cobi().relay(MID - 524, cross=False).border((524, -50), (524, 50)).goal(53, 59)
    for i in range(8):
        a, e = (arc((MID, 0), 56, 22.5 + 45 * i + s, 23.5 + 45 * i + s)[0] for s in (-12, 12))
        m.wall(a, e, width=6)

    q = at(NEAR, 566, 823)
    b[3] = Cobi().relay(MID - NEAR - 40).body(q((506, 766.5), (540, 766.5), (566, 795), (550, 810))).body(q((448, 879.5), (482, 879.5), (507, 852), (491, 836))).border(*q((550, 810), (507, 852)))

    q = at(NEAR, 565)
    b[4] = Cobi().relay(MID - NEAR - 40).both(q((477, -56.5), (565, -56.5), (565, -15.5), (477, -21.5))).border((NEAR + 2, -14), (NEAR + 2, 14))

    x0, x1, top = NEAR - 78, NEAR, NEAR - 39
    b[5] = Cobi().relay(MID - NEAR - 40).posts(x0, x1 - 17).up(x0, top, 23).up(x1, top, 23).line([(top, -23), (top, 23)], "#737E86", 3).rails(x0, x1, 23).border((top + 5, -21), (top + 5, 21))

    leg = lambda y: Cobi([rect(0, -50, CORNER + 50, 50), rect(CORNER - 50, min(y, 0), CORNER + 50, max(y, 0))], (CORNER, y), (198, 403))
    b[6] = leg(-DOWN).relay(DOWN - 90, -90).body([(672, -50), (700, -50), (724, -26), (710, -11)]).body([(722, 50), (800, -28), (800, 50)]).border((724, -26), (760, 12))
    b[6].way = [(768, 0, 1)]

    q = at(NEAR, 565)
    b[7] = Cobi().relay(MID - NEAR - 40).up(NEAR - 78, NEAR - 51, 20).rails(NEAR - 78, NEAR - 51, 21).both(q((507, -56.5), (565, -56.5), (565, -13), (507, -18))).border((NEAR + 2, -11), (NEAR + 2, 11))

    b[8] = Cobi().relay(MID - NEAR - 40).both(q((477, -56.5), (565, -56.5), (510, -18), (477, -34))).border(*q((510, -16), (510, 16)))

    q = at(FAR, 622)
    b[9] = m = Cobi().relay(MID - FAR - 40).up(FAR - 126, FAR - 99, 20).rails(FAR - 126, FAR - 99, 21)
    m.body(rect(FAR - 99, -50, FAR, 50)).fill(rect(FAR - 99, -16, FAR - 85, 16), FLOOR)
    x0, x1, c = FAR - 87, FAR - 12, (FAR - 49.5, 0)
    m.fill(rect(x0, -38, x1, 38), FLOOR)
    for i in range(6):                                                         # Becken fällt zum Abfluss hin ab
        f = 1 - i / 7
        m.fill(rect(c[0] - 37.5 * f, -38 * f, c[0] + 37.5 * f, 38 * f), SHADOW, .06)
    m.line([(c[0], -7), (FAR, -7)], DARK, 1.5, True).line([(c[0], 7), (FAR, 7)], DARK, 1.5, True).pit(c, 8).pit((c[0], -23), 2.5).pit((c[0], 23), 2.5).border((FAR + 2, -7), (FAR + 2, 7))

    b[10] = m = Cobi().slope(662, 1005, lambda x: 50).goal(48, 64).line(ring((MID, 0), R - 20) + [(MID + R - 20, 0)])
    m.items = [i for i in m.items if i != ("line", [(434, -18), (434, 18)], STEEL, 3, False)]
    m.border((434, -18), (434, 18))
    for i in range(8):                                                         # Krone: Zinnen, dazwischen Auffahrten
        a = 45 * i
        m.fill(arc((MID, 0), 64, a - 10, a + 10) + arc((MID, 0), 48, a + 10, a - 10), SHADOW, .14)
        m.body(arc((MID, 0), 64, a + 11, a + 34) + arc((MID, 0), 48, a + 34, a + 11))
    for t in (135, 225):
        m.pit(arc((MID, 0), R - 20, t, t + 1)[0], 6)

    x0, x1 = FAR - 129, FAR
    crest, dip = (FAR - 97, FAR - 31), FAR - 64
    b[11] = m = Cobi().relay(MID - FAR - 40).posts(x0, x1 - 17)
    for foot, top in ((x0, crest[0]), (dip, crest[0]), (dip, crest[1]), (x1, crest[1])):
        m.up(foot, top, 23)
    for x in crest:
        m.line([(x, -23), (x, 23)], "#737E86", 3)
    m.rails(x0, x1, 23).border((crest[1] + 5, -21), (crest[1] + 5, 21))

    s = 3.4                                                                    # etwa doppelte Länge: 25 m
    q = lambda *p: [((x - 87) * s, (y - 619) * s) for x, y in p]
    c = q((645, 619))[0]
    b[12] = m = Lane([], q((112, 619))[0], c, c, 143 * s)
    m.unit, m.spot, m.box = 2, 46, q((87, 573), (138, 573), (138, 665), (87, 665))
    m.floor.insert(0, m.box)
    m.fill(q((181, 594), (645, 442)) + arc(c, 177 * s, -90, 90) + q((181, 645)), GRASS, None, GRASS2, 5, True)
    half = lambda x: (26 + (x / s + 87 - 181) * 151 / 464) * s
    for a, e in ((285, 334), (383, 334)):
        a, e = (a - 87) * s, (e - 87) * s
        for i in range(8):
            u, v = a + (e - a) * i / 8, a + (e - a) * (i + 1) / 8
            m.fill([(u, -half(u)), (v, -half(v)), (v, half(v)), (u, half(u))], SHADOW, round(.03 + .03 * i, 2))
    x = (334 - 87) * s
    m.line([(x, -half(x)), (x, half(x))], GRASS2, 3, True)
    m.line(q((142, 553), (181, 594)), STEEL, 7).line(q((142, 685), (181, 645)), STEEL, 7).line(q((181, 594), (181, 645)), STEEL, 2)
    x = (502 - 87) * s - 12
    m.border((x, -half(x)), (x, half(x))).line(ring(c, 143 * s - 20) + [(c[0] + 143 * s - 20, 0)])
    m.tees = [((181 - 87) * s + 150, 0), ((383 - 87) * s + 150, 0)]             # je 1,50 m hinter Netz und Hügel

    b[13] = m = Cobi(gates=())
    m.tees, m.ring, m.tee_ring, m.spot = [(256, 0), (474, 0)], True, 8, 5.6
    m.gate((154, 31), (166, -3)).gate((428, -17), (440, 17)).body([(178, 50), (178, 34), (237, 29), (237, 50)]).body([(808, -50), (867, -50), (867, -31), (808, -34)])
    t = 180 - math.degrees(math.asin(30 / (R - 20)))
    m.line([(480, -30), (788, -30), (788, -15), (887, -10), (887, -30), *arc((MID, 0), R - 20, -t, t), (480, 30)])
    m.line([(237, -50), (237, 29)], MARK, 2, True).line([(867, -31), (867, 50)], MARK, 2, True).border((480, -50), (480, 50))
    m.way = [(212, 30, 1), (434, 0, 1), (838, -31, 1)]

    q = at(FAR, 622)
    def nozzle(m, *top):
        """Drei Ausgänge unter der Höhenbegrenzung, dazwischen zwei Keile."""
        m.up(FAR - 99, FAR, 50, .2).both(q((510, -56.5), (622, -56.5), (622, -47), (567, -28), *top)).both(q((594, -10.5), (622, -10.5), (622, -28), (594, -13)))
        for y0, y1 in ((-46, -28), (-10, 10), (28, 46)):
            m.fill(q((612, y0), (622, y0), (622, y1), (612, y1)), "#8E979D").border(*q((624, y0), (624, y1)))
        return m
    b[14] = nozzle(Cobi().relay(MID - FAR - 40), (510, -28))

    x0 = NEAR - 78
    b[15] = m = Cobi().relay(MID - NEAR - 40).posts(x0, NEAR - 17).fill(rect(x0, -23, NEAR, 23), FLOOR)
    for i in range(3):
        m.fill(rect(x0 + 26 * i, -23, x0 + 26 * i + 26, 23), SHADOW, .06 + .08 * i).line([(x0 + 26 * i, -23), (x0 + 26 * i, 23)], "#737E86", 3)
    m.rails(x0, NEAR, 23).border((NEAR + 2, -21), (NEAR + 2, 21))

    b[16] = m = nozzle(Cobi().relay(MID - FAR - 40), (510, -47)).body(q((510, -3), (565, -10), (565, 10), (510, 3)))
    m.ring, m.tee_ring, m.spot = True, 8, 5.6
    m.way = [(FAR - 99, -20, 1), (FAR - 46, -17, 1), (FAR - 18, 0, 1)]

    b[17] = m = leg(DOWN).relay(DOWN - 90, 90).up(667, 700, 20).rails(667, 700, 21).body(rect(700, -50, 800, 50))
    c = (CORNER, 0)
    m.fill([(700, -11), (718, -9), (718, 9), (700, 11)], FLOOR).fill(rect(741, 20, 759, 50), FLOOR).fill(ring(c, 36), FLOOR)
    for i in range(6):                                                         # Topf: zur Mittellinie hin am tiefsten, vorn fällt er zum Ausgang ab
        y = 36 - 6 * i
        w = math.sqrt(36 ** 2 - y ** 2)
        m.fill([(CORNER - w, -y), *arc(c, 36, 180 + math.degrees(math.asin(y / 36)), 360 - math.degrees(math.asin(y / 36))), (CORNER + w, -y)], SHADOW, .05)
    m.line([(714, 0), (786, 0)], EDGE, 2, True).border((741, 52), (759, 52))
    m.way = [(CORNER, 0, 1)]

    q = at(FAR, 622)
    b[18] = m = Cobi().relay(MID - FAR - 40).up(FAR - 101, FAR - 38, 25).fill(rect(FAR - 38, -25, FAR, 25), SHADOW, .24)
    m.fill(rect(FAR - 20, -50, FAR, -25), SHADOW, .12).fill(rect(FAR - 22, 25, FAR - 3, 50), SHADOW, .12)
    m.rails(FAR - 101, FAR, 25).rails(FAR - 41, FAR, 8.5).wall((FAR, -50), (FAR, -8.5), width=5).wall((FAR, 8.5), (FAR, 25), width=5).wall((FAR - 22, 25), (FAR - 22, 50), width=5)
    m.pit((FAR - 10, -17), 4.5).pit((FAR - 10, 17), 4.5).border((FAR, -6), (FAR, 6)).border((FAR - 3, 28), (FAR - 3, 50))
    return {f"{nr:02}": (f"{NAMES[nr - 1]} (Normbahn {nr})", lane) for nr, lane in b.items()}
