"""Die 30 genormten Miniaturgolfbahnen (Eternit) nach DMV S 12, Stand 01/2026, eigene Zeichnung. Gezeichnet wird mit tools/bahnen.py.
Einheit: Zentimeter, y nach unten, Abschlag links. Bahn 6,25 m lang, 90 cm breit, Zielkreis 1,40 m. b, zum Beispiel 20b, ist eine Bauvariante derselben Bahn."""
import math

from bahnen import DARK, FLOOR, MARK, SAND, SHADOW, STEEL, WALL, Lane, arc, px, rect, ring, smooth

MIRROR = {1, 2, 3, 5, 11, 12, 18, 19, 29}
NAMES = {"01": "Pyramiden", "02": "Salto", "03": "Schräger Kreis mit Niere", "04": "Doppelwellen", "05": "Liegende Schleife", "06": "Brücke", "07": "Sprungschanze mit Netz",
         "07b": "Sprungschanze mit Netz, breite Schanze", "08": "Gerade Bahn mit Zielkreisfenster", "09": "Rohr", "10": "Stäbe", "11": "Labyrinth", "12": "Stumpfe Kegel", "13": "Doppelkeile",
         "14": "Passagen", "15": "Mittelhügel", "16": "Vulkan", "16b": "Vulkan, Rampe mit Schlitz", "17": "V-Hindernis", "18": "Winkel", "19": "Blitz", "20": "Gerade Bahn ohne Hindernisse",
         "20b": "Gerade Bahn ohne Hindernisse, Pfeil", "21": "Schräger Kreis ohne Hindernisse", "22": "Plateau", "23": "Auflaufkeil mit Fenster", "23b": "Auflaufkeil ohne Fenster",
         "24": "Steilschräge ohne Hindernisse", "25": "Schräger Kreis mit V-Hindernis", "26": "Gerade Bahn mit Rampe", "27": "Raute", "28": "Gerade Bahn mit Zielhügel", "29": "Halbwinkel", "30": "Celler Stäbe"}
JOIN, MID = 501.4, 555                      # Beginn und Mitte des Zielkreises
LIGHT, GREY, EDGE, GOAL = "#C3C8CB", "#A5ACB1", "#8C8D86", "#9CC3A5"


class Mini(Lane):
    unit, spot = .58, 20

    def __init__(self, floor=None, circle=(MID, 0), tee=(20, 0), hole=None, box=None):
        super().__init__([rect(0, -45, MID, 45)] if floor is None else floor, tee, hole or circle, circle, 70)
        self.box = box or rect(0, -25, 40, 25)

    def body(self, p, color=GREY, width=4):
        """Hindernis mit Kante und Schatten."""
        return self.fill([(x + 3, y + 4) for x, y in p], SHADOW, .22).fill(p, color, line=WALL, width=width)

    def wall(self, *p, width=6):
        return self.line(list(p), WALL, width)

    def slope(self, x0, x1, half=None, deep=.24):
        """Steigung über die ganze Breite von x0 (unten) nach x1 (oben)."""
        half = half or (lambda x: 45 if x < JOIN else math.sqrt(max(0, 70 ** 2 - (x - MID) ** 2)))
        for i in range(10):
            xs = [x0 + (x1 - x0) * (i + j / 20) / 10 for j in range(21)]
            self.fill([(x, -half(x)) for x in xs] + [(x, half(x)) for x in xs[::-1]], SHADOW, round(.03 + (deep - .03) * i / 9, 2))
        return self.line([(x0, -half(x0)), (x0, half(x0))], EDGE, 2)

    def relay(self, x0):
        """Ablegelinien: 20 cm von der Bande, vom Zielkreis zurück bis x0."""
        if x0 > MID - 43.3:                 # nur im Zielkreis
            t = 180 - math.degrees(math.acos((MID - x0) / 50))
            p = arc((MID, 0), 50, -t, t)
        else:
            p = [(x0, -25), *arc((MID, 0), 50, -150, 150), (x0, 25)]
        return self.line(p + [p[0]])

    def frame(self, *p):
        """Ablegelinien als Rechteck."""
        q = rect(*p)
        return self.line(q + [q[0]])

    def hill(self, r, c=(MID, 0)):
        for i in range(7):
            self.fill(ring(c, r * (1 - i / 8)), SHADOW, .045)
        return self.line(ring(c, r) + [(c[0] + r, c[1])], EDGE, 1.5)

    def funnel(self, x0, x1, y):
        """Leitbanden, die zu einem mittigen Eingang führen."""
        return self.wall((x0, -45), (x1, -y), width=4).wall((x0, 45), (x1, y), width=4)

    def vee(self):
        """V-Hindernis, hinten offen: das Ziel liegt zwischen den Dreiecken."""
        x = MID
        self.fill([(x, -6.5), (x + 41, -16.5), (x + 41, 16.5), (x, 6.5)], GOAL)
        for s in (-1, 1):
            self.body([(x, 6.5 * s), (x + 31, 34.5 * s), (x + 41, 16.5 * s)])
        self.hole = (x + 5, 0)
        self.way = [(x - 100, -27, 0), (x + 10, -46, 0), (x + 48, -36, 0), (x + 63, -9, 1)]
        return self

    def net(self):
        """Fangnetz: Gitter rund um den Zielkreis, darin der Netzring."""
        fence = arc((MID, 0), 104, -130, 130) + arc((MID, 0), 75, 130, -130)
        self.fill(fence, "#CBD3D0", None, WALL, 4, True)
        for t in range(-125, 126, 10):
            a, b = (arc((MID, 0), r, t, t + 1)[0] for r in (75, 104))
            self.under.append(("line", [a, b], EDGE, 1.5, False))
        self.under.append(("line", arc((MID, 0), 89, -130, 130), EDGE, 1.5, False))
        bag = smooth([(505, -25), (518, -13), (545, -3), (560, 0)])
        bag += [(x, -y) for x, y in bag[::-1]]
        self.fill(bag, "#F4F6F4", .9, WALL, 4).line([(560, 0), (625, 0)], WALL, 4)
        for x, y in ((512, 18), (520, 11), (530, 7)):
            self.line([(x, -y), (x, y)], EDGE, 1.5)
        for y in (-12, 0, 12):
            self.line([(505, y), (545, y * .15)], EDGE, 1.5)
        self.circle = None                  # kein Loch, das Netz ist das Ziel
        self.hole = (515, 0)
        return self.wall((505, -25), (505, 25), width=7)


def lanes():
    b = {}
    straight = Mini

    q = px(2.46, 3, 969)
    b["01"] = m = straight()
    for base, top, dark in ((((250, 967), (302, 883), (331, 875), (360, 997)), (311, 936), (1, 3)), (((614, 1014), (703, 935), (721, 1055)), (683, 997), (2,)), (((1160, 994), (1196, 881), (1273, 976)), (1209, 946), (2,))):
        m.body(q(*base), LIGHT)
        for i in range(len(base)):
            m.fill(q(base[i], base[(i + 1) % len(base)], top), "#8E979D" if i in dark else (LIGHT, "#B1B7BC")[i % 2], line=WALL, width=1.5)
    m.border(*q((703, 859), (703, 935))).border(*q((721, 1055), (721, 1079)))
    m.line(q((763, 908), (1143, 908)) + smooth(q((1120, 979), (1116, 992), (1117, 1006), (1126, 1022), (1146, 1031))) + q((780, 1031), (763, 908)))
    m.line(arc((MID, 0), 50, -142, 150) + q((1211, 1031)) + smooth(q((1240, 1026), (1275, 1021), (1308, 1000), (1317, 975), (1311, 950))) + arc((MID, 0), 50, -142, -141)[:1])
    m.way = [(*v, 0) for v in q((330, 1035), (668, 900), (1160, 1040))]

    q = px(2.46, 3, 1471.5)
    b["02"] = m = straight().relay(359)
    m.wall(*q((540, 1361), (575, 1474)), width=4).wall(*q((540, 1582), (575, 1516)), width=4)
    m.body(q((575, 1474), (620, 1474), (620, 1432), (805, 1432), (805, 1474), (758, 1474), (758, 1516), (575, 1516)), "#F1F0EB")
    m.fill(q((620, 1432), (758, 1474), (758, 1516), (620, 1474)), GREY, .75, WALL, 4).border(*q((809, 1432), (809, 1474)))
    m.way = [(*v, 0) for v in q((580, 1495), (800, 1453))]

    q = px(2.46, 3, 255.5)
    b["03"] = m = straight().slope(JOIN, 624.9).frame(278.5, -27.5, 483.7, 27)
    m.body(smooth(q((530, 243), (527, 226), (512, 202), (505, 182), (515, 162), (540, 149), (570, 150), (600, 164), (620, 190), (624, 215), (620, 243))), LIGHT)
    m.body(q((529, 275)) + smooth(q((612, 275), (597, 305), (575, 335), (550, 346), (530, 338), (523, 318), (529, 275))), LIGHT)
    for x, y, r in ((537, 184, 6.5), (588, 208, 11), (552, 311, 7.3)):
        m.fill(ring(q((x, y))[0], r), FLOOR, line=WALL, width=2)
    m.border(*q((624, 243), (616, 275))).border(*q((550, 346), (550, 366)))

    x = lambda v: (v - 3) / 2.48
    b["04"] = straight().relay(520).slope(x(311), x(543)).slope(x(783), x(543)).slope(x(783), x(1021)).slope(x(1246), x(1021)).border((x(1032), -45), (x(1032), 45))
    for v in (543, 1021):
        b["04"].line([(x(v), -45), (x(v), 45)], "#737E86", 3)

    q = px(2.48, 3, 1358)
    b["05"] = m = straight().relay(352)
    m.body(smooth(q((630, 1247), (560, 1262), (523, 1310), (530, 1360), (550, 1400), (575, 1418), (625, 1425), (655, 1410), (666, 1389))) + smooth(q((620, 1387), (590, 1370), (562, 1335), (557, 1300), (570, 1265), (600, 1250), (630, 1247))), LIGHT)
    m.body(smooth(q((630, 1247), (665, 1250), (700, 1268), (725, 1295), (742, 1335), (770, 1350), (815, 1355))) + smooth(q((718, 1353), (712, 1320), (695, 1285), (665, 1258), (630, 1247))), LIGHT)
    m.body(smooth(q((815, 1386), (770, 1391), (740, 1405), (728, 1430), (700, 1455), (640, 1469))) + smooth(q((660, 1462), (690, 1440), (712, 1410), (718, 1388))), LIGHT)
    m.body(smooth(q((669, 1352), (655, 1318), (630, 1295), (611, 1310), (610, 1335), (630, 1352))), LIGHT)
    m.wall(*q((630, 1352), (815, 1355)), width=4).wall(*q((620, 1387), (815, 1386)), width=4).wall(*q((523, 1403), (575, 1418)), width=5).line(q((523, 1403), (523, 1469)), EDGE, 2).border(*q((720, 1355), (720, 1386)))
    m.way = [(*v, 0) for v in q((570, 1446), (655, 1435), (693, 1365), (612, 1273), (582, 1312), (625, 1367), (760, 1370))]

    neck = lambda v: 45 - 10.5 * max(0, 1 - ((v - 299) / (221.5 if v < 299 else 186)) ** 2)                       # zur Mitte schmaler
    xs = [77.5 + (484 - 77.5) * i / 40 for i in range(41)]
    b["06"] = m = Mini([[(0, -45), *((v, -neck(v)) for v in xs), (MID, -45), (MID, 45), *((v, neck(v)) for v in xs[::-1]), (0, 45)]]).relay(520)
    m.slope(77.5, 296, neck).slope(484, 296, neck).line([(296, -neck(296)), (296, neck(296))], "#737E86", 3).border((300.5, -neck(300)), (300.5, neck(300)))

    q = px(2.3, 7, 778.5)
    b["07"] = m = straight().net()
    m.body(q((268, 747), (581, 700), (581, 862), (268, 809)))
    m.fill(q((520, 752), (581, 700), (581, 862), (520, 804), (535, 778)), "#8E979D")
    track = q((268, 750), (520, 752), (532, 763), (535, 778), (532, 793), (520, 804), (268, 806))
    m.fill(track, FLOOR).ramp(track[0], track[1], track[5], track[6]).line(track + track[:1], WALL, 4).line(q((530, 752), (581, 700)), WALL, 3).line(q((530, 804), (581, 862)), WALL, 3)
    b["07b"] = Mini([rect(0, -45, 250, 45)], circle=None, hole=(515, 0)).net().slope(117, 247, deep=.3)
    b["07b"].wall((249, -45), (249, 45))

    b["08"] = straight().relay(520).wall((JOIN, -45), (JOIN, -6.3), width=9).wall((JOIN, 6.3), (JOIN, 45), width=9).border((JOIN + 4, -6.3), (JOIN + 4, 6.3))

    q = px(2.48, 3, 265)
    b["09"] = m = straight().relay(520).fill(rect(372.6, -45, JOIN, 45), SHADOW, .05).line([(372.6, -45), (372.6, 45)], WALL, 4).line([(JOIN, -45), (JOIN, 45)], EDGE, 2)
    bank = smooth(q((927, 154), (970, 165), (1000, 182), (1037, 195), (1070, 187), (1103, 177), (1135, 185), (1172, 197), (1205, 185), (1246, 154)))
    guide = smooth(q((937, 213), (965, 236), (1000, 249), (1047, 255)))
    for s in (1, -1):
        m.fill([(u, v * s) for u, v in bank], GREY, line=WALL, width=4).line([(u, v * s) for u, v in guide], WALL, 3)
    m.body(rect(421, -4, 476.6, 4), STEEL).border((479, -5), (479, 5))

    bars = lambda m, s, x0, y0, *more: [m.body(rect((u0 - x0) / s, (v0 - y0) / s, (u1 - x0) / s, (v1 - y0) / s), STEEL) for u0, v0, u1, v1 in more]
    q = px(2.48, 3, 880)
    b["10"] = m = straight().relay(499).frame(228, -24, 266, 26).frame(322.5, -24, 441.5, 26)
    bars(m, 2.48, 3, 880, (477, 769, 493, 868), (713, 885, 730, 991), (1148, 769, 1166, 874))
    m.border(*q((495, 870), (495, 991))).line(q((731, 769), (731, 883)), WALL, 2.5, True).line(q((1167, 876), (1167, 991)), WALL, 2.5, True)
    m.way = [(*v, 0) for v in q((485, 912), (722, 842), (1157, 915))]

    q = px(2.47, 3, 1396)
    b["11"] = m = straight().slope(82, 624.9, deep=.16).fill(q((1187, 1287), (1204, 1313), (1204, 1481), (1187, 1506)), SHADOW, .05)
    top = [(1204, 1313), (1235, 1311), (1262, 1297), (1300, 1262), (1340, 1249), (1378, 1246), (1440, 1262), (1490, 1300), (1520, 1350), (1527, 1396)]
    mid = [(1204, 1351), (1235, 1350), (1270, 1340), (1300, 1322), (1340, 1298), (1378, 1291), (1420, 1300), (1455, 1325), (1478, 1365), (1482, 1396)]
    core = [(1200, 1397), (1240, 1396), (1280, 1384), (1320, 1360), (1350, 1345), (1378, 1341), (1410, 1352), (1428, 1372), (1433, 1386)]
    down = lambda p: [(u, 2792 - v) for u, v in p]
    m.fill(q((1375, 1387), (1433, 1387), (1433, 1407), (1375, 1407), (1366, 1402), (1364, 1396), (1366, 1391)), GOAL, line=WALL, width=1.5)
    for p in (top + down(top[:-1])[::-1], mid + down(mid[:-1])[::-1], core, down(core)):
        m.wall(*smooth(q(*p)), width=5)
    bars(m, 2.47, 3, 1396, (1207, 1313, 1228, 1396), (1207, 1442, 1228, 1480))
    m.wall(*q((1187, 1285), (1204, 1313)), width=4).wall(*q((1187, 1507), (1204, 1481)), width=4).wall(*q((1457, 1388), (1482, 1380)), width=4)
    m.hole = q((1388, 1397))[0]
    m.way = [(*v, 0) for v in q((1216, 1420), (1300, 1445), (1378, 1477), (1457, 1412))]

    q = px(2.48, 3, 284)
    b["12"] = m = straight()
    for w0, w1 in ((((523, 395), (557, 241)), ((680, 395), (648, 241))), (((823, 173), (856, 325)), ((980, 173), (946, 325)))):
        (a, c), (e, f) = q(*w0), q(*w1)
        m.body([a, c, f, e], LIGHT)
        at = lambda s, t, k: (s[0] + (t[0] - s[0]) * k, s[1] + (t[1] - s[1]) * k)
        for i in range(10):
            m.fill([at(a, e, i / 10), at(c, f, i / 10), at(c, f, (i + 1) / 10), at(a, e, (i + 1) / 10)], SHADOW, round(.04 + abs(i - 4.5) * .06, 2))
        m.line([a, c, f, e, a], WALL, 4)
    m.line(q((898, 173), (898, 325)), "#737E86", 2).border(*q((907, 173), (907, 395)))
    m.line(q((1043, 222)) + arc((MID, 0), 50, -150, 150) + q((1010, 346), (1043, 222)))
    m.way = [(*v, 0) for v in q((602, 212), (900, 355))]

    q = px(2.42, 3, 776.5)
    b["13"] = m = Mini([rect(0, -45, 543, 45)], (543, 0))                          # zwei Keile, dahinter die Schüssel
    for foot, drop in ((64, 206.6), (277.7, 410.7)):
        m.slope(foot, drop).wall((drop, -45), (drop, 45), width=5)
    shell = smooth(q((1286, 777), (1288, 715), (1303, 670), (1330, 656), (1360, 665), (1378, 685))) + smooth(q((1378, 685), (1388, 663), (1418, 642), (1440, 630), (1459, 610))) + smooth(q((1459, 610), (1482, 655), (1512, 705), (1539, 777)))
    shell += [(u, -v) for u, v in shell[::-1]]
    m.outside = shell
    m.body(shell, LIGHT).fill(q((1123, 737), (1286, 731), (1286, 826), (1123, 822)), FLOOR).ramp(*q((1123, 737), (1286, 731), (1286, 826), (1123, 822))).wall(*q((1123, 737), (1290, 731)), width=4).wall(*q((1123, 822), (1290, 826)), width=4)
    m.fill([(u * 1 + 568.2, v * 1.13) for u, v in ring((0, 0), 31)], SAND, line=DARK, width=5)
    m.circle, m.hole = None, (568, 0)

    b["14"] = m = straight().relay(520)
    q = px(2.48, 3, 1649)
    for y0, y1, tops, line, deep in ((1538, 1585, (1045, 1155), 1163, .3), (1585, 1631, (1090,), 1098, .42), (1631, 1668, (1050, 1163), 1171, .14), (1668, 1713, (1090,), 1098, .42), (1713, 1760, (1045, 1155), 1163, .3)):
        cuts = [950, *([tops[0], 1110, tops[1]] if len(tops) == 2 else tops), 1246]
        for i in range(len(cuts) - 1):
            lo, hi = (cuts[i], cuts[i + 1]) if i % 2 == 0 else (cuts[i + 1], cuts[i])
            m.ramp(*q((lo, y0), (hi, y0), (hi, y1), (lo, y1)), deep)
        m.border(*q((line, y0), (line, y1)))
    for y in (1585, 1631, 1668, 1713):
        m.wall(*q((950, y), (1246, y)), width=5)
    for v in (950, 1246):
        m.line(q((v, 1538), (v, 1760)), WALL, 3)

    b["15"] = m = Mini([rect(0, -45, 625, 45)], (318, 0)).frame(90, -25, 247, 25).frame(391, -25, 600, 25).hill(52, (318, 0))
    m.line([(264.6, -45), (264.6, 45)], EDGE, 2).line([(371.6, -45), (371.6, 45)], EDGE, 2).border((90, -45), (90, 45))

    q = px(2.46, 3, 723)
    b["16"] = m = straight().funnel(450, 467.5, 8)
    m.body(q((1153, 703), (1293, 653)) + arc((MID, 0), 42, -137, 137) + q((1293, 793), (1153, 743)), GREY)
    for i in range(8):
        m.fill(ring((MID, 0), 41 - i * 4.4), ("#7A858C", "#858F96", "#9099A0", "#9BA3A9", "#A6ADB2", "#B1B7BC", "#BCC1C5", "#C7CBCE")[i])
    m.fill(q((1153, 703), (1293, 653), (1355, 711)), GREY, line=WALL, width=3).fill(q((1153, 743), (1293, 793), (1355, 735)), GREY, line=WALL, width=3)
    m.fill(q((1153, 703), (1355, 711), (1355, 735), (1153, 743)), FLOOR).ramp(*q((1153, 703), (1355, 711), (1355, 735), (1153, 743))).fill(ring((MID, 0), 6.2), "#F1F0EB", line=WALL, width=3)
    b["16b"] = straight().body(rect(461, -8.75, 560, 8.75), FLOOR).ramp((461, -8.75), (551, -8.75), (551, 8.75), (461, 8.75), .4).fill(rect(551, -7, 558.5, 7), DARK)
    b["16b"].line(rect(461, -8.75, 560, 8.75) + [(461, -8.75)], WALL, 4)

    b["17"] = straight().slope(75, 624.9, deep=.16).vee()

    c = (403, 240)
    b["18"] = m = Mini([rect(0, -45, 448, 45), rect(358, -45, 448, 240)], c)
    m.fill([(391, -45), (448, -45), (448, 12)], GREY).wall((391, -45), (448, 12), width=7).border((90, -45), (90, 45))
    m.line([(90, -25), (380, -25), (428, 23), *arc(c, 50, -60, 240), *smooth([(378, 45), (376, 35), (370, 28), (358, 25)]), (90, 25)])
    m.way = [(403, -32, 1)]

    q = px(2.45, 5, 2030)
    b["19"] = m = Mini([q((5, 2088), (536, 2093), (768, 1995), (869, 2320), (75, 2316)), q((425, 1734), (1225, 1734), (1311, 2008), (768, 1995), (536, 2093))], None, *q((95, 2205), (1173, 1871)), q((20, 2141), (130, 2143), (169, 2270), (59, 2268)))
    m.line(q((590, 2069), (505, 1791), (1191, 1799), (1238, 1951)) + smooth(q((768, 1935), (725, 1945), (702, 1975), (704, 2021)))).border(*q((540, 2091), (764, 1997)))
    m.circle = m.hole
    m.way = [(*v, 1) for v in q((829, 2205), (486, 1915))]

    b["20"] = straight().relay(90).border((90, -45), (90, 45))
    b["20b"] = m = Mini([rect(0, -45, 502, 45), [(501, -71), (625, 0), (501, 71)]], None, hole=(552, 0)).border((90, -45), (90, 45))
    m.circle = m.hole
    m.line([(90, -25), (520, -25), (520, -36.5), (587, 0), (520, 36.5), (520, 25), (90, 25)])

    b["21"] = straight().slope(JOIN, 624.9)

    q = px(2.46, 3, 200)
    b["22"] = m = straight().wall((349, -45), (349, -16), width=5).wall((349, 45), (349, 16), width=5)
    m.body(q((862, 162), (1270, 130)) + arc((551, 0), 46, -142, 142) + q((1270, 270), (862, 238)), GREY)
    m.fill([(551, 0), *arc((551, 0), 45, -142, 142)], STEEL).fill(q((862, 162), (1310, 163), (1310, 237), (862, 238)), FLOOR).ramp(*q((862, 162), (1310, 163), (1310, 237), (862, 238))).wall(*q((862, 162), (1310, 163)), width=4).wall(*q((862, 238), (1310, 237)), width=4)
    m.fill(ring((551, 0), 25.6), GOAL, line=WALL, width=3)
    m.circle, m.hole = None, (551, 0)

    for key in ("23", "23b"):
        b[key] = m = straight().relay(373).slope(109, 344)
        gap = 8.75 if key == "23" else 45
        m.wall((344, -45), (344, 45), width=4).border((347, -gap), (347, gap))
        if key == "23":
            m.wall((344, -45), (344, -gap), width=9).wall((344, gap), (344, 45), width=9)

    b["24"] = straight().slope(75, 624.9, deep=.3)
    b["25"] = straight().slope(JOIN, 624.9).vee()

    q = px(2.48, 3, 810.5)
    b["26"] = m = straight().relay(375).funnel(259, 275.4, 20)
    slab = q((686, 761), (848, 776), (848, 845), (686, 860))
    m.body(slab, FLOOR).ramp(*slab, .34).line(slab + slab[:1], WALL, 4).border((343.5, -14), (343.5, 14))

    b["27"] = m = straight().relay(427).body([(290.7, 0), (333.9, -28.4), (391, 0), (333.9, 28.4)], LIGHT).border((334, -45), (334, -30)).border((334, 30), (334, 45))
    m.fill([(290.7, 0), (333.9, 28.4), (391, 0)], SHADOW, .15)
    m.way = [(334, -37, 0)]

    b["28"] = m = straight().hill(30).border((90, -45), (90, 45)).line(ring((MID, 0), 50) + [(MID + 50, 0)])
    for y in (-25, 25):
        m.line([(90, y), (MID - 43.3, y)])

    q = px(2.3, 10, 897)
    c = q((1291, 897))[0]
    b["29"] = m = Mini([q((95, 486), (757, 795), (714, 999), (10, 671)), q((757, 795), (1291, 795), (1291, 999), (714, 999))], c, q((95, 597))[0], box=q((77, 526), (161, 564), (114, 666), (30, 628)))
    m.fill(q((650, 969), (793, 999), (714, 999)), GREY).wall(*q((650, 969), (793, 999)), width=6).border(*q((741, 882), (727, 985))).wall(*q((757, 795), (741, 882)), width=10)
    m.line(q((807, 839)) + arc(c, 50, -150, 150) + q((793, 955), (807, 839)))
    m.way = [(*q((731, 980))[0], 1)]
    m.turn = math.degrees(math.atan2(564 - 526, 161 - 77))

    q = px(2.32, 3, 1390)
    b["30"] = m = straight().relay(468).frame(293.5, -25, 426, 25)
    m.border((271.5, -45), (271.5, 45)).line(q((1038, 1286), (1038, 1335)), WALL, 2.5, True).line(q((1038, 1445), (1038, 1494)), WALL, 2.5, True)
    bars(m, 2.32, 3, 1390, (617, 1311, 629, 1379), (617, 1401, 629, 1469), (1023, 1335, 1035, 1445))
    m.way = [(267, 0, 0), (442, -34, 0)]
    return {k: (f"{NAMES[k]} (Normbahn {int(k[:2])})", v) for k, v in b.items()}
