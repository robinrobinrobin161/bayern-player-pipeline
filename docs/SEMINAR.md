# Seminar: vom gesperrten Scraping zur reproduzierbaren Datenpipeline

## Aussage in einem Satz

„Wir haben eine funktionierende Forschungs-Pipeline gebaut, die freigegebene StatsBomb-Ereignisdaten für eine historische Bayern-Spielergruppe lädt, speichert, zu Spielerstatistiken aggregiert und pro Spieler die zehn jüngsten im Datenbestand beobachteten Einsätze exportiert.“

## Ablauf für etwa fünf Minuten

1. **Problem und Quellenentscheidung (45 Sekunden).** FotMob war wegen der Abrufbedingungen ungeeignet. StatsBomb stellt ausgewählte Wettbewerbe ausdrücklich für Forschung zur Verfügung. Einschränkung: historische Daten mit Lücken statt eines aktuellen Livefeeds.
2. **Datenmodell (45 Sekunden).** `players` → `appearances` → `match_stats`. Stabile StatsBomb-IDs und Quellenbelege verbinden die Tabellen. Die Kader-Auswahl bestimmt die Personen; deren Spiele dürfen für Nationalteams und andere Vereine sein.
3. **Live-Demo (90 Sekunden).** `python3 -m bayern_pipeline --offline --as-of 2026-12-07` ausführen. Dann `python3 -m bayern_pipeline.demo --player 'Harry Kane'`. An den tatsächlich ausgegebenen Zeilen die Wettbewerbe, Teams, Zeitfolge, Tore/xG und Minuten zeigen. Konkrete Zahlen stehen in `RESULTS.md`.
4. **Big-Data-Bausteine (60 Sekunden).** Verschachtelte JSON-Ereignisse werden normalisiert, Rohdaten dauerhaft komprimiert zwischengespeichert, Änderungen versioniert und Spieler-Spiel-Schlüssel dedupliziert. Wiederholte Läufe berechnen das Fenster neu; die CSV-Prüfsummen zeigen die Reproduzierbarkeit. Ein einzelner Vereinsprototyp ist noch kein Big-Data-System; diese Architektur ist die skalierbare Grundlage.
5. **Qualität und nächste Schritte (60 Sekunden).** Tests prüfen Bankplätze, fehlende Statistiken, Torwartwerte, Verlängerung und Nachspielzeit. Nicht behaupten, dass alle aktuellen Bayern-Spieler oder ihre zehn wirklich jüngsten Spiele enthalten sind. Für aktuelle flächendeckende Daten wird ein lizenzierter API-Zugang benötigt; danach folgen weitere Teams und die separat festzulegende Scoreformel.

## Bei Nachfragen

- **Warum teilweise weniger als zehn Einsätze?** Weil die Quelle nicht alle Wettbewerbe/Spiele veröffentlicht. Das ist keine Aussage darüber, wie oft der Spieler wirklich gespielt hat.
- **Warum mehr als 90 Minuten?** Die abgeleitete Einsatzzeit enthält Nachspielzeit. Das ist eine explizite Definition, kein mit einem anderen Anbieter austauschbarer Minutenwert.
- **Ist ein Nullwert ein fehlender Wert?** Nein. `0` bedeutet kein passendes Ereignis im vorhandenen Ereignisprotokoll; eine leere Zelle bedeutet fehlend oder nicht anwendbar.
- **Wird die Quelle wöchentlich aktualisiert?** Die Pipeline kann regelmäßig auf Änderungen prüfen. Neue Bayern-Daten erscheinen aber nur, wenn StatsBomb sie veröffentlicht; dafür gibt es keine wöchentliche Zusage.
- **Wieso keine Scoreformel?** Datenverfügbarkeit und Definitionen müssen vor der Gewichtung stabil sein. Unterschiedliche Wettbewerbe, Positionen, Minuten und historische Zeiträume sind später explizit zu behandeln.

Datenquelle: **StatsBomb**. Bei Präsentationen das StatsBomb-Logo aus dem README/Original-Medienpaket zeigen. Kein StatsBomb-Endorsement für unsere Berechnungen.
