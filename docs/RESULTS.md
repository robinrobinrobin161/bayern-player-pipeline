# Tatsächlicher Testlauf: StatsBomb Bayern-Prototyp

Ausgeführt am 7. Dezember 2026. **Historische Quelle, keine aktuelle Saisonabdeckung.**

| Prüfung | Ergebnis |
|---|---:|
| Historische Kaderspieler | 27 |
| Bayern-Spieltagsbögen als Kaderanker | 2 |
| Untersuchte Spielaufstellungen | 181 |
| Nachgewiesene Einsätze vor Fensterbegrenzung | 129 |
| Exportierte Einsätze | 122 |
| Statistikzeilen, einschließlich NULL | 2806 |
| Verarbeitete Ereignisse | 202376 |
| Spieler mit zehn beobachteten Einsätzen | 5 |
| Spieler ohne nachgewiesenen Einsatz im Bestand | 6 |
| Torwarteinsätze | 10 |
| Exportierte Einsätze ohne Detailstatistiken | 0 |
| Exportierte Einsätze ohne berechenbare Minuten | 0 |

Von 2806 Statistikzeilen enthalten 2581 einen Wert und 225 NULL (beispielsweise nicht anwendbare Torwartwerte).

Exportierter Zeitraum: **2022-11-21 bis 2024-07-14**. 55 verschiedene Spiele liefern Detailereignisse. Keine Abruffehler im abgeschlossenen Lauf.

**Reproduzierbarkeit:** 15 Tests bestanden. Ein erneuter Offline-Lauf hatte 0 Netzabrufe, 242 Cachetreffer und identische SHA-256-Prüfsummen für alle vier CSV-Dateien. Auch der anschließende inkrementelle Online-Lauf erzeugte dieselben CSVs: nur eine Anfrage zur Prüfung des Quell-Commits, 241 Cachetreffer. Der persistente Bestand blieb bei 129 eindeutigen Spieler-Spiel-Beobachtungen. Kein Trainername aus den Quell-Spielverzeichnissen steht in der Spielerliste.

Quell-Commit: `4b73468fc5b0f1950f9f66fada70ad3a4f9327cb`. Prüfwerte: [validation.json](validation.json). Auch die [GitHub-Tests](https://github.com/robinrobinrobin161/bayern-player-pipeline/actions/runs/47721740445) sind erfolgreich durchgelaufen.

## Konkrete Beispiele

- Harry Kane: zehn beobachtete Einsätze, darunter sieben EM-Spiele 2024 für England, zwei Bayern-Bundesligaspiele und ein WM-Spiel 2022. Die große Zeitlücke illustriert die Quellenlücke.
- Alphonso Davies: Einsätze für Bayern und Kanada; die Auswahl enthält Copa América und WM.
- Manuel Neuer: neun beobachtete Einsätze; Torwartstatistiken werden aus Goal-Keeper-Ereignissen abgeleitet.
- Sven Ulreich: ein beobachteter Einsatz. Ein Bankplatz wird nicht als zusätzlicher Einsatz gezählt.

## Abdeckung je Spieler

| Spieler | Einsätze im Fenster | Jüngster beobachteter Einsatz |
|---|---:|---|
| Leroy Sané | 9 | 2024-07-05 |
| Jean-Eric Maxim Choupo-Moting | 5 | 2024-02-10 |
| Bouna Sarr | 0 | kein Einsatz im Bestand |
| Raphaël Adelino José Guerreiro | 5 | 2024-02-10 |
| Thomas Müller | 7 | 2024-07-05 |
| Manuel Neuer | 9 | 2024-07-05 |
| Joshua Kimmich | 10 | 2024-07-05 |
| Leon Goretzka | 5 | 2024-02-10 |
| Matthijs de Ligt | 3 | 2023-09-15 |
| Sven Ulreich | 1 | 2023-09-15 |
| Serge Gnabry | 4 | 2023-09-15 |
| Konrad Laimer | 5 | 2024-07-02 |
| Dayotchanculle Upamecano | 10 | 2024-07-09 |
| Harry Kane | 10 | 2024-07-14 |
| Eric Dier | 3 | 2024-02-10 |
| Alphonso Davies | 10 | 2024-07-14 |
| Noussair Mazraoui | 7 | 2024-02-10 |
| Sacha Boey | 1 | 2024-02-10 |
| Jamal Musiala | 10 | 2024-07-05 |
| Min Jae Kim | 5 | 2024-02-10 |
| Mathys Tel | 2 | 2024-02-10 |
| Daniel Peretz | 0 | kein Einsatz im Bestand |
| Lovro Zvonarek | 0 | kein Einsatz im Bestand |
| Taichi Fukui | 0 | kein Einsatz im Bestand |
| Frans Krätzig | 0 | kein Einsatz im Bestand |
| Aleksandar Pavlović | 1 | 2024-02-10 |
| Adam Aznou Ben Cheikh | 0 | kein Einsatz im Bestand |

## Fehlende Angaben

Bei allen 27 Spielern fehlen in dieser Quelle Geburtsdatum/Alter, Größe, Marktwert/Währung und bevorzugter Fuß. Diese Spalten sind leer. Bei den sechs Spielern ohne beobachteten Einsatz fehlt zusätzlich eine aus den Spieltagsbögen belegbare Position. NULL wird nicht durch null Euro oder null Zentimeter ersetzt.

## Was dieser Lauf nicht nachweist

Keine vollständige aktuelle Bayern-Kaderabdeckung; keine zehn weltweit jüngsten tatsächlichen Einsätze; kein DFB-Pokal im gewählten Quellbestand; keine wöchentliche Veröffentlichung neuer Spiele zugesichert. Fehlende Wettbewerbe bleiben explizite Grenzen. Die Pipeline selbst kann wiederholt ausgeführt und um weitere verfügbare Wettbewerbe erweitert werden.

Datenquelle: [StatsBomb Open Data](https://github.com/statsbomb/open-data). Analysen und Abdeckungszählungen: dieses Projekt.

![StatsBomb](https://raw.githubusercontent.com/statsbomb/open-data/master/img/SB%20-%20Icon%20Lockup%20-%20Colour%20positive.png)
