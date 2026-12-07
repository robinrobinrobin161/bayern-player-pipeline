# Echter Inter-Miami-Testlauf am 7. Dezember 2026

Quelle: American Soccer Analysis, öffentliche MLS-API, CC BY-SA 4.0. Keine synthetischen Datensätze. Der Vollabruf benötigte 12 Anfragen; der erfolgreiche inkrementelle Test ebenfalls 12, mit deutlich kleineren Statistikantworten.

| Ergebnis | Anzahl |
|---|---:|
| Spieler mit Inter-Miami-Einsatz in der MLS-Saison 2026 | 29 |
| Darunter Torhüter | 2 |
| Spieler mit zehn verfügbaren Einsätzen | 22 |
| Ausgewählte tatsächliche Einsätze | 265 |
| Davon bei anderen MLS-Vereinen | 14 |
| Exportierte Statistikfelder einschließlich Aktionsnamen/Minuten | 14.205 |
| Davon numerische Werte | 12.615 |
| Unterschiedliche Kombinationen aus Familie, Kategorie und Feld | 90 |
| Einsätze mit fehlender erwarteter Statistikfamilie | 0 |
| Widersprüchliche Minutenwerte zwischen Familien | 0 |
| Explizite Nullwerte in den gelieferten Statistikfeldern | 0 |

Jüngster ausgewählter Spielzeitpunkt: **28.11.2026, 01:00 UTC**. Ältester ausgewählter Spielzeitpunkt: **03.03.2025, 00:00 UTC**. Der Abruf am 7. Dezember ist kein Nachweis, dass ASA jedes zwischenzeitlich gespielte Match bereits erfasst hat.

## Spieler mit weniger als zehn verfügbaren MLS-Einsätzen

| Spieler | Einsätze |
|---|---:|
| Alexander Shaw | 9 |
| Riquelme Filipe | 8 |
| Lovens Delinois | 2 |
| Fricio Caicedo | 8 |
| Preston Plambeck | 6 |
| Santiago Morales | 7 |
| Cesar Abadia-Reda | 5 |

Diese Zahlen sind verfügbare ASA-Einsätze, keine Aussage über Einsätze in anderen Wettbewerben. Die Spielergruppe ist ein Saison-Einsatzkader, kein bestätigter aktueller Kader. Ungenutzte Kaderspieler können nicht ermittelt werden.

Bei 11 Spielern fehlt eine berechenbare Körpergröße, bei 13 das Gewicht. Geburtsdatum, Nationalität und Profilposition sind für alle 29 vorhanden. Unbekannte Statistikeinheiten bleiben leer. Nicht angebotene Kennzahlen werden nicht als null ergänzt.

## Überprüfungen

- 9 automatisierte Tests bestanden: Chronologie über Saison-/Vereinswechsel, Null-/Bankminuten, kurze Historien, fehlende Statistikfamilien, fehlende Spielmetadaten, verschachtelte Torwartfelder, Cache, Offline-Modus, Fehlerantworten/Rate Limits und Überlappungsupdates.
- Echte inkrementelle Aktualisierung: 187 statt 5.863 Statistikobjekte abgerufen; Werte und ausgewählte Einsätze entsprechen dem Vollabruf. Profile, Spielkatalog und Kohorte werden separat aktualisiert.
- Zwei Offline-Exporte lieferten identische SHA-256-Prüfsummen aller drei CSVs.
- Eindeutige Schlüssel, Fremdschlüssel, positive Minuten, maximal zehn Einsätze und absteigende Zeitreihenfolge geprüft.
- Prüfsummen und technische Ergebnisse stehen in `VALIDATION.json`.

Ein erster Updateversuch erhielt HTTP 400, weil ASA bei Datumsfiltern sowohl Start- als auch Enddatum verlangt. Das wurde korrigiert und erfolgreich erneut getestet. Keine Quelle war im erfolgreichen Abschlusslauf durch Zugriffssperren blockiert. Der Fehler führte weder zu erfundenen Daten noch zur Überschreibung des vorherigen Exports.

## Weitergeben

Code, Anleitung und Ergebnisberichte sind im GitHub-Unterordner `mls-player-pipeline/`. Die laufenden CSVs und der Cache liegen lokal unter `mls-player-pipeline/data/`; ein gewöhnlicher Pipeline-Aufruf lädt nichts nach GitHub hoch.

Das lokal erzeugte Paket `inter-miami-komplett-2026-12-07.zip` enthält diesen Code, die drei CSVs, den Abrufbericht und den Cache für die Offline-Wiederholung. Nach dem Entpacken in den enthaltenen Projektordner wechseln und `python3 -m mls_pipeline --offline` ausführen. ASA und CC BY-SA 4.0 müssen bei Weitergabe der Daten genannt werden; siehe README.
