# Bayern-Spieler: reproduzierbare Open-Data-Pipeline

Eine lauffähige Python-Pipeline für **echte historische Spielerstatistiken** aus [StatsBomb Open Data](https://github.com/statsbomb/open-data). Keine API-Schlüssel, keine Python-Zusatzpakete, kein FotMob-Scraping.

**Abgrenzung:** Dies ist ein Forschungsprototyp mit den **zehn jüngsten im konfigurierten Datenbestand beobachteten Einsätzen**, nicht mit den zehn jüngsten tatsächlichen Einsätzen des heutigen Bayern-Kaders. Der kostenlose Bestand enthält Lücken und ist kein Bundesliga-Livefeed. Der Testkader ist die Vereinigung der Bayern-Spieler auf den zwei verfügbaren Spieltagsbögen der Bundesliga 2023/24; auch ungenutzte Ersatzspieler werden als Kaderspieler erfasst, Trainer nicht.

Datenquelle: **StatsBomb**. Die Analyse und Implementierung stammen aus diesem Projekt, nicht von StatsBomb.

![StatsBomb](https://raw.githubusercontent.com/statsbomb/open-data/master/img/SB%20-%20Icon%20Lockup%20-%20Colour%20positive.png)

## Start in zwei Befehlen

Python **3.9 oder neuer**, ausschließlich Standardbibliothek:

```sh
python3 -m unittest discover -s tests -v
python3 -m bayern_pipeline
```

Befehle im Repository-Hauptverzeichnis ausführen. Der erste Abruf benötigt einige Minuten; ungefähr eine Anfrage pro Sekunde, höchstens 400 Anfragen je Lauf. Bei einem abgebrochenen Erstlauf erneut starten: Bereits geladene Dateien werden wiederverwendet.

Danach liegen lokal unter `data/exports/`:

- `players.csv`: eine Zeile pro historischem Kaderspieler;
- `appearances.csv`: eine Zeile pro Spieler und beobachtetem Einsatz im Zehn-Spiele-Fenster;
- `match_stats.csv`: eine Zeile pro Spieler, Einsatz und Kennzahl;
- `metric_dictionary.csv`: Definitionen, Kategorien und Einheiten der 23 aggregierten Kennzahlen;
- `run_report.json`: Zahlen, Abdeckung, Lücken, Originalquellen, Abrufzeitpunkte und Prüfsummen.

Primärschlüssel sind `(source, player_id)`, `(source, player_id, match_id)` und `(source, player_id, match_id, stat_key)`. StatsBomb-IDs sind **keine FotMob-IDs**. Leere CSV-Zellen sind fehlend/nicht anwendbar; `0` ist ein berechneter Nullwert. Kader- und Einsatz-Auswahl sind getrennt.

## Seminar-Demo ohne Netz

Nach dem erfolgreichen Erstlauf:

```sh
python3 -m bayern_pipeline --offline --as-of 2026-12-07
python3 -m bayern_pipeline.demo --player 'Harry Kane'
```

Der Offline-Modus reproduziert die zwischengespeicherten Quellen ohne Netz. Original-Abrufzeiten bleiben erhalten. `--as-of` ist ein Kalender-Stichtag, kein Nachweis, dass die Quelle bis dahin vollständig ist. Die Einordnung und ein kurzer Vortragsablauf stehen in [docs/SEMINAR.md](docs/SEMINAR.md), die tatsächlichen Testzahlen in [docs/RESULTS.md](docs/RESULTS.md).

## Regelmäßige Aktualisierung

Denselben Online-Befehl erneut ausführen, zum Beispiel wöchentlich:

```sh
python3 -m bayern_pipeline
```

Der Lauf löst den aktuellen Quell-Commit auf, liest die konfigurierten Spielverzeichnisse und lädt neue oder anhand von `last_updated` geänderte Aufstellungen/Ereignisse. Unveränderte Spieldateien kommen aus SQLite. Das Fenster wird vollständig neu berechnet. Ältere Einsatzbeobachtungen und Rohdaten bleiben im Cache. Ein `--refresh`-Lauf prüft auch Dateien erneut, deren Änderungszeit der Anbieter nicht angepasst hat. Es gibt keine Garantie, dass wöchentlich neue Bayern-Spiele veröffentlicht werden.

Ein angehefteter Quellstand lässt sich mit `--ref <40-stelliger-Commit-SHA>` erneut beziehen. Der SHA steht in jedem Bericht. Alle ausgelesenen Dateien haben zusätzlich URL, Abrufzeit und SHA-256. Für eine bitgenaue Wiederholung bitte den lokalen SQLite-Cache sichern: Die Wiederverwendung einer unveränderten `last_updated`-Version setzt korrekte Änderungsmetadaten des Anbieters voraus. `--refresh` aktualisiert deren Cacheeintrag; ältere CSV-Snapshots bleiben erhalten.

Die GitHub-Action **Tests and optional source update** testet den Code und bietet einen manuell auslösbaren Datenlauf. Lokale CSVs/Rohdaten werden nicht ins Repository eingecheckt oder als GitHub-Artefakt veröffentlicht. Das Forschungsdatenabkommen erlaubt nicht pauschal die Weiterverteilung der Rohdaten. Ein automatischer Wochenplan wird nicht ohne separate Anforderung aktiviert.

## Konfiguration und Skalierung

`config.json` trennt den Kader-Anker von den untersuchten Wettbewerben:

```json
{
  "team_ids": [169],
  "roster_competition_id": 9,
  "roster_season_id": 281,
  "history_competitions": [[9, 281], [55, 282], [223, 282], [43, 106]],
  "window_size": 10
}
```

Dies ist ein **Ausschnitt**, nicht die vollständige Konfigurationsdatei. `169` ist Bayern bei StatsBomb. Enthalten sind Bundesliga 2023/24, EM 2024, Copa América 2024 und WM 2022. Alle Aufstellungen dieser Wettbewerbe werden untersucht, auch für Nationalteams und andere Vereine. Es gibt keinen Einsatzfilter auf Bayern. Neue Teams/Wettbewerbe werden mit den IDs aus dem [Quellkatalog](https://github.com/statsbomb/open-data/blob/master/data/competitions.json) ergänzt. Für einen anderen Kader-Anker die Saison passend ändern; eine neue Export-/Datenbankdatei ist für unabhängige Experimente sinnvoll.

Eine Skalierung auf die **aktuelle komplette Bundesliga** erfordert einen Anbieter mit entsprechender Abdeckung. [API-Football](https://www.api-football.com/documentation-v3) ist ein dafür vorgesehener API-Anbieter; ein Zugang und die tatsächlich im Tarif freigeschalteten Saisons müssten zuerst geprüft werden. Der freie Tarif bewirbt 100 Anfragen/Tag, schränkt aber Saisons ein. Ein solcher Adapter ist **nicht** Bestandteil dieses geprüften Open-Data-Laufs.

## Methodik und Grenzen

- Einsätze werden durch Positionsintervalle in den Originalaufstellungen nachgewiesen. Eine leere Positionsliste ist ein ungenutzter Bankplatz und zählt nicht. Ein bestätigter Einsatz wird auch bei sehr kurzer Spielzeit erhalten.
- Das Ranking erfolgt über alle konfigurierten Wettbewerbe gemeinsam, absteigend nach Quelldatum, Quellanstoßzeit und als stabilem Tie-Breaker Spiel-ID. Die Zeitzone fehlt im Quellformat; es wird keine UTC-Genauigkeit vorgetäuscht.
- Fehlende Detaildateien entfernen einen nachgewiesenen Einsatz nicht aus dem Fenster. `stats_status=missing` und der Fehlerbericht zeigen die Lücke.
- Kennzahlen werden aus Ereignissen berechnet. Originale StatsBomb-Ereignisnamen bleiben als Labels erhalten; Kategorien sind **unsere** Gruppierung. Es gibt keine Gleichsetzung mit FotMob-Metriken.
- Minuten werden aus Positionsintervallen und Halbzeit-Enden einschließlich Nachspielzeit berechnet; taktische Positionswechsel werden vereinigt. Verlängerung wird berücksichtigt, Elfmeterschießen ausgeschlossen.
- Torwart-Aktionen und Paraden werden separat erfasst. Torwartwerte sind bei Feldspielern leer statt künstlich null.
- Größe, Geburtsdatum/Alter, Marktwert und bevorzugter Fuß fehlen in dieser Quelle. Sie bleiben leer und sind als fehlend dokumentiert. Keine Namens-Fuzzy-Joins mit fremden Anbietern.
- Originaldateien werden komprimiert in SQLite gespeichert. HTTP 401/403/429 aktivieren eine persistente Abrufsperre; `Retry-After` wird respektiert. Keine Umgehung, kein sofortiger Wiederholungsversuch.
- Jeder Export hat einen vollständigen unveränderlichen Laufordner unter `data/exports/runs/`. Für konsistente Weiterverarbeitung diesen Ordner oder die CSV-Prüfsummen im zuletzt geschriebenen Bericht verwenden. Nicht zwei Pipeline-Prozesse auf demselben Cache gleichzeitig starten.

Exit-Codes: `0` = technischer Lauf erfolgreich (Quellenabdeckung weiterhin eingeschränkt), `2` = verwertbarer Lauf mit Abruffehlern, `1` = Lauf fehlgeschlagen; vorhandene Exporte bleiben bestehen.

## Lizenz und Attribution

Dieses Projekt dient nichtkommerzieller Forschung und Lehre. Es gilt für die Quelldaten das [StatsBomb Public Data User Agreement](https://github.com/statsbomb/open-data/blob/master/LICENSE.pdf), insbesondere die Beschränkungen zur kommerziellen Nutzung und Weiterverteilung sowie die Quellen-/Logo-Angabe bei Analysen. Das Repository enthält Code und aggregierte Ergebnisse zur Pipeline-Abdeckung; die eigentlichen CSVs werden lokal erzeugt. Bitte die Datenlizenz nicht mit einer uneingeschränkten Open-Source-Lizenz verwechseln.
