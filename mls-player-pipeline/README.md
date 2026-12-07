# Inter Miami: letzte zehn MLS-Einsätze je Spieler

Ausführbare Python-Pipeline für die öffentliche API von **American Soccer Analysis (ASA)**. Kein Account und kein API-Schlüssel erforderlich. Nur Python 3.9 oder neuer; keine externen Pakete. Dies ist der aktuelle MLS-Projektteil. Der bisherige Bayern-/StatsBomb-Prototyp bleibt separat erhalten.

## Start und Update

Im Terminal in diesen Ordner wechseln und starten:

```sh
python3 -m mls_pipeline
```

Innerhalb von 24 Stunden werden vorhandene Antworten verwendet. Danach aktualisiert die Pipeline Profile, Spielkatalog und die Spielergruppe. Für unveränderte Spielergruppen lädt sie bei den Spielstatistiken nur den Zeitraum seit dem letzten Abruf mit 30 Tagen Überlappung. Das Zehn-Einsätze-Fenster wird danach vollständig neu berechnet. Neue Spielergruppen erhalten zunächst ihre gesamte verfügbare MLS-Historie.

```sh
# Alle Quelldaten neu prüfen, auch ältere nachträgliche Korrekturen:
python3 -m mls_pipeline --refresh

# Bereits gespeicherte Daten ohne Internet erneut exportieren:
python3 -m mls_pipeline --offline

# Tests:
python3 -m unittest discover -s tests -v
```

Ein normaler Aufruf etwa einmal pro Woche reicht für Updates. Es wurde kein automatischer Zeitplan eingerichtet. `--refresh` empfiehlt sich gelegentlich für Korrekturen, die mehr als 30 Tage zurückliegen. In `config.json` stehen Team, Saison, Fenstergröße, Cache-Dauer und Abrufbudget. Beim Saisonwechsel `cohort_season` anpassen. ASA-Team-IDs sind nicht die IDs von FotMob oder API-Football. Inter Miami hat die ASA-ID `zeQZkL1MKw`.

## Welche Spieler und Spiele?

**Spielergruppe:** Alle Spieler mit positiven Einsatzminuten für Inter Miami in der konfigurierten MLS-Saison, einschließlich Torhüter. ASA bietet keinen offiziellen aktuellen Kader. Ungenutzte Kaderspieler fehlen; im Saisonverlauf abgegebene Spieler können enthalten sein. Diese Gruppe darf daher nicht als aktueller registrierter Kader bezeichnet werden.

**Auswahl je Spieler:** Die zehn jüngsten abgeschlossenen MLS-Spiele mit positiven ASA-Einsatzminuten, über alle verfügbaren Saisons und MLS-Vereine hinweg. Regular Season und Playoffs sind enthalten. Entscheidend ist der tatsächliche UTC-Spielzeitpunkt, nicht die Reihenfolge der API. Bankplätze mit null Minuten zählen nicht. Spieler mit weniger nachgewiesenen Einsätzen behalten ihre verfügbaren Einsätze. Fehlende Statistikfamilien führen nicht zum Ersatz durch ein älteres Spiel.

MLS ist der Wettbewerbsumfang: Nationalmannschaft, Leagues Cup, US Open Cup, CONCACAF und andere Ligen sind nicht abgedeckt. Es werden individuelle letzte Einsätze ausgewählt, nicht pauschal die letzten zehn Mannschaftsspiele.

## Dateien

Die Ergebnisse liegen **lokal** im Unterordner `data/exports/`:

| Datei | Inhalt und Schlüssel |
|---|---|
| `players.csv` | Profile, Alter zum Profilabruf, Größe, Position, Spielergruppe; Schlüssel `player_id` |
| `appearances.csv` | Spielzeitpunkt, Saison, Team, Gegner, Heim/Auswärts, Minuten, Rang, fehlende Statistikfamilien; Schlüssel `appearance_id` |
| `match_stats.csv` | Alle gelieferten skalaren Statistikfelder, eine Zeile je Feld; Verknüpfung über `appearance_id` und `player_id` |
| `run_report.json` | Tatsächliche Mengen, Abdeckung, Quellen, Abrufzeiten und Einschränkungen |

Die CSVs sind UTF-8 und kommagetrennt. In Excel gegebenenfalls über **Daten → Aus Text/CSV** importieren. Leere numerische Werte sind fehlend; echte Nullen bleiben null. `value_type` unterscheidet Zahlen, Text und fehlende Werte. Die Statistikdatei enthält auch Aktionsnamen und wiederholte Minutenfelder; ihre Zeilenzahl ist daher nicht die Anzahl unterschiedlicher Kennzahlen.

Quellen-URLs, Abrufzeitpunkte und SHA-256-Prüfsummen stehen in den Daten. `json_pointer` verweist auf das Originalfeld innerhalb des jeweiligen Statistikobjekts. `data/cache.sqlite3` enthält komprimierte, versionierte Originalantworten und zusammengeführte Historien. Die CSVs lassen sich offline daraus reproduzieren. Den Cache für eine vollständig reproduzierbare Seminarabgabe zusammen mit dem Code aufbewahren. Rohantworten können Namen und Herkunftsländer enthalten, aber keine Zugangsschlüssel.

## Statistikabdeckung

Die Pipeline liest alle Felder der folgenden sieben Endpoint-Varianten automatisch aus:

- Spieler: `xgoals` und `xpass`.
- Spieler: `goals-added` aufgeschlüsselt nach Aktionen und zusätzlich `above_replacement=true`.
- Torhüter: `xgoals`.
- Torhüter: `goals-added` aufgeschlüsselt nach Aktionen und zusätzlich `above_replacement=true`.

Dazu gehören Tore, Schüsse, Schüsse aufs Tor, xG, xPlace, Vorlagen, xAssists, Key Passes, Passversuche, Passquoten, erwartete Passquoten, Passdistanzen und Goals Added. Bei Torhütern kommen unter anderem Paraden, Gegentore, Schüsse aufs Tor gegen den Torwart und die Aktionskategorien Claiming, Fielding, Handling, Passing, Shotstopping und Sweeping hinzu.

„Alle verfügbaren Statistiken“ bedeutet hier **alle gelieferten Felder dieser ASA-Spielerstatistik-Endpunkte**, nicht sämtliche Kennzahlen anderer Anbieter. Insbesondere gibt es keine Garantie auf eine klassische Liste sämtlicher Tackles, Zweikämpfe oder eine allgemeine Spielerbewertung. Rohereignisse, Spielverläufe und Gehälter gehören nicht zu diesem Export.

Die Originalwerte werden nicht umgerechnet, mit Ausnahme der zusätzlich berechneten Körpergröße in Zentimetern und des Alters. Bekannte Minuten-, Zähl- und Yard-Einheiten sind markiert. Nicht sicher dokumentierte Einheiten bleiben leer. Prozentwerte können als Anteil wie `0.7917` vorliegen; die Pipeline multipliziert sie nicht mit 100. ASA-Minuten können Nachspielzeit enthalten und deshalb über 90 liegen. Die Position aus dem Profil ist keine garantierte Position im konkreten Spiel; die unveränderten Einzelspielantworten enthalten gegebenenfalls `general_position`.

## Belastbarkeit und Grenzen

Mindestens zwei Sekunden Abstand zwischen Anfragestarts, standardmäßig höchstens 40 Anfragen pro Lauf. Bei 401/403/429 oder anderen HTTP-Fehlern stoppt der Lauf; `Retry-After` wird protokolliert. Keine Proxies, keine Sperrumgehung und keine automatischen Wiederholungsschleifen. Nach einem Fehler bleiben bereits abgeschlossene Exporte bestehen, mit zusätzlichem `last_failure.json`. Dieser muss vor der Interpretation älterer CSVs geprüft werden.

Der Abruf deckt die von ASA gelieferten Daten ab. Eine Quelle kann einen Einsatz vollständig vermissen; ohne unabhängiges Einsatzregister lässt sich das nicht beweisen. „Keine fehlende Statistikfamilie“ bedeutet daher nicht „jede denkbare Fußballkennzahl vorhanden“. Bei fehlenden Spielzeitpunkten bricht die Auswahl ab, statt eine falsche Reihenfolge zu exportieren.

## Quelle und Nutzungsrechte

Quelle: [American Soccer Analysis](https://www.americansocceranalysis.com/), [öffentliche API-Dokumentation](https://app.americansocceranalysis.com/api/v1/__docs__/), [OpenAPI-Schema](https://app.americansocceranalysis.com/api/v1/openapi.json).

Das API-Schema gibt **CC BY-SA 4.0** für die gelieferten Daten an. ASA erläutert den öffentlichen API-Zugang auch im [Beitrag zu den interaktiven Tabellen](https://www.americansocceranalysis.com/home/2020/7/6/asas-new-interactive-tables). Abgeleitete Datenexporte dieses Projektteils stehen ebenfalls unter [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Bearbeitung: Auswahl der letzten Einsätze, Verknüpfung, Normalisierung und CSV-Export. Keine Verbindung oder Empfehlung durch ASA wird behauptet.

Für diesen Projektteil neu geschriebener Programmcode steht unter MIT; siehe `LICENSE`. Das gilt nicht rückwirkend für andere Projektteile oder fremde Daten.
