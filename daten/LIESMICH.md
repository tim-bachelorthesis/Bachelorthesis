# Bereinigter Datensatz (Stand: 22.12.2026)

Grundlage: öffentliche SEC-Daten aus dem Neo4j-Repository
https://github.com/neo4j-product-examples/graphrag-ebook (Ordner `data`, Lizenz Apache-2.0).
Die Originaldateien liegen unverändert im Ordner `data` des Neo4j-Repositorys.

## Inhalt dieses Ordners

| Datei | Inhalt |
|---|---|
| `jahresberichte/` | 6 Jahresberichte (Form 10-K). In den Graphen geladen werden die Kapitel Item 1, 1A, 7 und 7A |
| `beteiligungen.csv` | 85 Beteiligungen (Form 13F, Stichtag 30.09.2023) von 15 Fondsgesellschaften an den 6 Unternehmen |
| `zuordnung_berichte.csv` | manuell geprüfte Zuordnung Unternehmen → Jahresbericht |
| `fragenkatalog.csv` | 83 Fragen mit Musterlösungen und Quellen |
| `textfragen.csv` | 20 Textfragen mit Musterlösungen und Fundstellen in den Jahresberichten |
| `fragenkatalog_test.csv` | fünf Testfragen, mit denen nur geprüft wird, ob die Skripte laufen. Nicht Teil des Experiments |
| `LICENSE-graphrag-ebook.txt` | Lizenztext (Apache-2.0) des Neo4j-Repositorys, aus dem die Daten stammen |

## Enthaltene Unternehmen

Apple (AAPL), Microsoft (MSFT), Amazon (AMZN), NVIDIA (NVDA), PayPal (PYPL), PG&E (PCG)

## Bereinigungsschritte

1. **Zuordnung manuell geprüft.** Die Originaldatei `Company_Filings.csv` ist fehlerhaft (Apples Bericht steht unter dem Ticker „INTC“, ein fremder Bericht ist Apple zugeordnet) und wird nicht verwendet.
2. **Aussortierte Berichte:**
   - `0001652044-16-000012.pdf` (Alphabet, Bericht von 2016, passt zeitlich nicht zu den Beteiligungen von 2023)
   - `0001096906-23-001489.pdf` (Verde Bio Holdings, kein Unternehmen des Datensatzes)
3. **Beschränkung auf 6 Unternehmen**, für die Jahresbericht und Beteiligungsdaten vorliegen. Entfernt wurden 35 von 120 Beteiligungen zu Alphabet, Intel, AIG und McDonald's (für Intel, AIG und McDonald's fehlen Berichte, der Alphabet-Bericht ist veraltet).

## Hinweise

- Werte in `beteiligungen.csv` (Spalte `Value`) ab etwa 100 Mio. USD sind im Originaldatensatz auf drei gültige Stellen gerundet. Kleinere Werte (4 von 85) und alle Aktienzahlen (Spalte `shares`) sind exakt. Die Spalte `share_value` ist `Value` geteilt durch `shares` und kein Börsenkurs.
- Stichprobe gegen die Original-Meldung (31.10.2026): Berkshire Hathaway → Apple, 13F-Meldung 0000950123-23-010898. Berkshire führt Apple dort in 12 Einzelposten. Summe Aktien 915.560.382 (identisch mit dem Datensatz), Summe Wert 156.753.093.002 USD gegenüber 157.000.000.000 USD im Datensatz (Abweichung 0,16 %).
- Maßstab (Ground Truth) ist dieser Datensatz, nicht die Original-13F-Meldung, weil beide Ansätze nur den Datensatz sehen. Die Spalte `source` enthält den Link zur Original-Meldung bei der SEC.

## Befund Microsoft-Bericht (geprüft am 31.10.2026)

Im PDF `0000950170-23-035122.pdf` sind die Kapitelmarken (`Section: Item… >`) des Originaldatensatzes verschoben:

- Die Marke „Item1“ umfasst Item 1 Business **und** den Großteil von Item 1A Risk Factors.
- Die Marke „Item7a“ umfasst Item 7A **und** Item 8 mit dem Jahresabschluss.
- Fast das ganze Item 7 (Management's Discussion and Analysis) **fehlt im PDF**. Auf die Seitenzahl 36 folgt direkt 56, erhalten ist nur die Erklärung des Managements zum Jahresabschluss.

Korrektur beim Laden (`skripte/einstellungen.py`, `KAPITEL_KORREKTUR`): Microsoft wird an den echten Kapitelüberschriften geteilt. Item 8 wird nicht geladen, damit alle Berichte dieselben Kapitel (Item 1, 1A, 7, 7A) enthalten. Die fehlenden MD&A-Seiten werden nicht nachgeladen. Fragen zur MD&A von Microsoft sind deshalb nicht beantwortbar und gehören nicht zu den vier Fragetypen. Die Zusatzfrage NB5a nutzt die Lücke bewusst als nicht beantwortbare Frage.

Die anderen fünf Berichte wurden ebenso geprüft. Dort stimmen Kapitelmarken und Überschriften überein.

## Stichtag beim Laden als Datum

In `beteiligungen.csv` steht der Stichtag (`reportCalendarOrQuarter`) als Text im US-Format, z. B. „9/30/2023“. `skripte/01_beteiligungen_laden.py` speichert ihn als Datum (`date('2023-09-30')`) an der Beteiligung (`OWNS.reportDate`). Würde der Stichtag als Text gespeichert, erschiene er im Graphschema nur als „STRING“. Text-to-Cypher könnte sein Format dann nicht erkennen, und Abfragen nach „2023-09-30“ fänden nichts. Die CSV-Datei selbst bleibt unverändert. Alle 85 Beteiligungen haben denselben Stichtag, den 30.09.2023.

## Warum wurden die Daten bereinigt? (einfach erklärt)

Im Originaldatensatz gab es drei Probleme:

- **Falsche Zuordnung:** Ein Jahresbericht war dem falschen Unternehmen zugeordnet, und ein Bericht gehörte zu einer Firma, die im Datensatz gar nicht vorkommt.
- **Veralteter Bericht:** Der Alphabet-Bericht stammt von 2016, die Beteiligungsdaten aber von 2023. Text und Zahlen passen dadurch nicht zusammen.
- **Fehlende Berichte:** Für Intel, AIG und McDonald's gab es nur Beteiligungsdaten, aber keinen Jahresbericht.

Deshalb wurde der Datensatz auf die 6 Unternehmen beschränkt, für die beides vollständig und zum selben Zeitraum vorliegt.

## Was ist der Vorteil?

- **Faire Bedingungen:** Jedes Unternehmen hat Text und Zahlen. Beide Ansätze (GraphRAG und Text-to-Cypher) können also grundsätzlich jede Frage beantworten, außer den bewusst nicht beantwortbaren Zusatzfragen.
- **Klare Ergebnisse:** Wenn ein Ansatz eine Frage falsch beantwortet, liegt das am Ansatz selbst und nicht an fehlenden oder falschen Daten.
- **Keine Sonderregeln:** Bei den Fragen muss nicht darauf geachtet werden, welches Unternehmen Lücken hat.
- **Nachvollziehbar:** Jeder Bereinigungsschritt ist hier dokumentiert. Die Originaldaten bleiben unverändert erhalten, sodass alles überprüft werden kann.

Der Nachteil ist, dass der Datensatz etwas kleiner wird (85 statt 120 Beteiligungen). Alle 15 Fondsgesellschaften bleiben aber enthalten, und für die geplanten Fragen reicht der Umfang gut aus.
