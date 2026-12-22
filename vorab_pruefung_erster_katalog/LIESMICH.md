# Erste Vorab-Prüfung (18.11.2026)

Vorab-Prüfung mit dem ersten Fragenkatalog, auf die sich Abschnitt 3.5 der Arbeit bezieht. Die Fragen wurden ohne Kontext gestellt, mit denselben Einstellungen wie in der endgültigen Vorab-Prüfung.

| Datei/Ordner | Inhalt |
|---|---|
| `fragenkatalog.csv` | erster Fragenkatalog (83 Fragen) |
| `ohne_jahr/` | alle 83 Fragen ohne Kontext |
| `mit_jahr_1/` | TX1a–e und TX5a–d ohne Kontext, mit Geschäftsjahr |
| `mit_jahr_2/` | TX3a–d und TX4b ohne Kontext, mit Geschäftsjahr |

Ohne Geschäftsjahr nannte das Antwortmodell bei einigen Textfragen Werte aus neueren Jahresberichten. Die Textfragen, die es ohne Geschäftsjahr nicht richtig beantwortete, wurden deshalb zusätzlich mit dem Geschäftsjahr des Jahresberichts im Datensatz gestellt. Im endgültigen Fragenkatalog stehen die Textfragen ohne Geschäftsjahr.

Bei TX1a–e, TX2a–d, TX4a–c und TX5a–d des ursprünglichen Fragenkatalogs stimmte die Antwort ganz oder teilweise. Diese Textfragen wurden ersetzt, ebenso FA3b, bei der das Antwortmodell den gesuchten Investor erraten hatte. TX3a–d blieben im Katalog. Die Spalte `bekannt` wurde in diesen Dateien nicht ausgefüllt.

Nach dem Austausch wurde die Vorab-Prüfung mit dem fertigen Katalog wiederholt (`ergebnisse/vorab_pruefung.csv`). Dort war keine der 83 Fragen mehr bekannt. Für das Experiment maßgeblich sind `daten/fragenkatalog.csv` und `ergebnisse/vorab_pruefung.csv`.
