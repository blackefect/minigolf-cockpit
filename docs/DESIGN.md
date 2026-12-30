# Design

Alle Bausteine zeigt die App unter Verwaltung → Design.

- **Werte** (Farben, Abstände, Größen) stehen nur am Anfang von `app/static/app.css`. Farben immer als Paar für hell und dunkel.
- **Bausteine** stehen in `app/templates/ui.html`: `head`, `crumbs`, `field`, `select`, `choice`, `dot`, `check`, `score`, `button`, `link`, `badge`, `status`, `confirm`. Seiten schreiben keine eigenen Felder oder Knöpfe und kein `style=`.
- **Fehlt ein Baustein**, kommt er in `ui.html`, `app.css` und auf die Design-Seite.
- **Listen statt Tabellen** für Übersichten, damit am Handy nichts abgeschnitten wird.
- **Je Bereich eine grüne Hauptaktion.** Löschen immer mit `confirm`.
- **Knöpfe sagen, was passiert** („Gruppe speichern“), Meldungen sagen, wie es weitergeht.
- **Kein JavaScript**, solange es ohne geht. Ausnahmen bisher: Summe und Entwurf im Spielzettel (`ergebnisse.js`) sowie Zeichnen, Lageplan, rollender Ball und Vorschau der Bahngrafiken in den Pistenplänen (`plan-*.js`). So funktionieren Zurück, Neuladen und Lesezeichen von selbst.
