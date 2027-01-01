"""Ergebnisseiten von Bangolf Arena lesen (ba.minigolfsport.de, minigolf-live.com). Ohne Datenbank und Web.

Im Gesamtergebnis (turnierNNN/result.htm) führt jeder Name zur Einzelseite (turnierNNN/116.htm). Dort steht alles in einem Datenblock:
    var csv="1;<Turnier>;<von>;<bis>;<Spieler>\\nC;<Anlage>\\n1;Bahn 1;1211\\n…"
Je Bahn stehen die Schläge aller Runden als Ziffern, 0 heißt nicht gespielt. Kombi-Turniere haben je Anlage einen eigenen Abschnitt.
Ältere Seiten (etwa bis 2017) haben den Datenblock nicht.
"""
import html
import re
import urllib.request
from datetime import datetime

from app.accounts import Invalid

# Nur diese Server: Der Link kommt vom Nutzer und darf nicht ins eigene Netz führen
LINK = re.compile(r"(?:https?://)?(?:www\.)?(ba\.minigolfsport\.de|minigolf-live\.com)/(\w+)(?:/([\w-]+\.htm)?)?(?:[?#]\S*)?", re.IGNORECASE)
SYSTEMS = {"C": "beton", "E": "miniaturgolf", "F": "filz"}
WORDS = re.compile(r"\s+(beton|concrete|miniaturgolf|miniaturegolf|eternit|filz|felt)$", re.IGNORECASE)
MAX_BYTES = 3 * 1024 * 1024


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def fetch(url):
    try:
        with urllib.request.build_opener(NoRedirect).open(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible)"}), timeout=10) as r:
            raw = r.read(MAX_BYTES)
    except OSError:                                         # auch HTTP-Fehler und Zeitüberschreitung
        raise Invalid("Die Ergebnisseite ist gerade nicht erreichbar oder es gibt sie nicht mehr. Prüfe den Link.") from None
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1252", "replace")


def words(name):
    """Name als Menge von Wörtern: Reihenfolge, Groß- und Kleinschreibung, Komma und Umlaut-Schreibweise sind egal."""
    text = name.casefold().translate({ord("ä"): "ae", ord("ö"): "oe", ord("ü"): "ue"})
    return frozenset(re.findall(r"\w+", text))


def plain(text):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", text)).split())


def read(link):
    """Einzelseite: {source, url, name, start, end, player, parts: [{code, place, lanes, rounds: {Runde: Schläge}, open}]}, Gesamtergebnis: {players: [(Link, Name)]}."""
    m = LINK.fullmatch((link or "").strip())
    if not m:
        raise Invalid("Das ist kein Link zu einem Turnierergebnis. Er beginnt zum Beispiel mit https://ba.minigolfsport.de/turnier…")
    source = f"{m[1].lower()}/{m[2]}"
    single = bool(re.fullmatch(r"\d+\.htm", m[3] or ""))
    url = f"https://{source}/{m[3] if single else 'result.htm'}"
    text = fetch(url)
    if not single:
        found = {}
        for page, name in re.findall(r"<a\s+href=['\"]?(\d+\.htm)['\"]?\s*>(.*?)</a>", text, re.IGNORECASE | re.DOTALL):
            found.setdefault(f"https://{source}/{page}", plain(name))
        if not found:
            raise Invalid("Auf dieser Seite stehen noch keine Spieler.")
        return {"players": sorted(found.items(), key=lambda p: p[1].casefold())}
    return {"source": source, "url": url, **parse(text)}


def parse(text):
    block = re.search(r'var\s+csv\s*=\s*"((?:[^"\\]|\\.)*)"', text)
    if not block:
        raise Invalid("Diese Seite enthält keine lesbaren Schläge. Bei Turnieren bis etwa 2017 ist das so; trage die Runden bitte von Hand ein.")
    lines = html.unescape(re.sub(r"\\(.)", lambda m: "\n" if m[1] == "n" else m[1], block[1])).split("\n")
    try:
        _, *name, start, end, player = lines[0].split(";")
        start, end = (datetime.strptime(d.strip(), "%d.%m.%Y").date() for d in (start, end or start))
        parts = []
        for line in filter(str.strip, lines[1:]):
            lane = re.fullmatch(r"\d+;.*;(\d*)", line)
            if lane:
                parts[-1]["digits"].append([int(c) for c in lane[1]])
            else:
                code, place = line.split(";", 1)
                parts.append({"code": code, "place": " ".join(place.split())[:200], "digits": []})
    except (ValueError, IndexError):
        raise Invalid("Die Ergebnisseite ist anders aufgebaut als erwartet und lässt sich nicht lesen.") from None
    for p in parts:
        digits, p["rounds"], p["open"] = p.pop("digits"), {}, []
        p["lanes"] = len(digits)
        for i in range(max(map(len, digits), default=0)):
            strokes = [d[i] if i < len(d) else 0 for d in digits]
            if all(1 <= s <= 7 for s in strokes):
                p["rounds"][i + 1] = strokes
            elif any(strokes):
                p["open"].append(i + 1)                     # läuft noch oder abgebrochen
    return {"name": " ".join(";".join(name).split()), "start": start, "end": max(start, end), "player": " ".join(player.split()), "parts": [p for p in parts if p["rounds"]]}


def bare(place):
    """Anlage ohne das angehängte System: „Halver Helle Miniaturgolf“ → „Halver Helle“."""
    return WORDS.sub("", place)
