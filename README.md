# GraphRAG oder Text-to-Cypher?

Code und Daten zur Bachelorarbeit „GraphRAG oder Text-to-Cypher? Ein Vergleich KI-gestützter Ansätze zur Beantwortung von Fragen auf Wissensgraphen“ (Tim S., HWG Ludwigshafen, 2026).

Beide Ansätze beantworten dieselben Fragen auf demselben Wissensgraphen in Neo4j. Der Graph verbindet Auszüge aus Jahresberichten (Form 10-K) von sechs US-Unternehmen mit den Beteiligungen von 15 Fondsgesellschaften (Form 13F, Stichtag 30.09.2023).

## Aufbau des Repositorys

| Ordner / Datei | Inhalt |
|---|---|
| `daten/` | bereinigter Datensatz, Bereinigung dokumentiert in `daten/LIESMICH.md` |
| `skripte/einstellungen.py` | alle Einstellungen an einer Stelle (Modelle, Parameter, Anweisungen, Abfragen) |
| `skripte/00_…` bis `03_…` | Aufbau des Wissensgraphen in fester Reihenfolge |
| `skripte/04_…` und `05_…` | Tests: Sprachmodell erreichbar, Abfrage für GraphRAG |
| `skripte/06_…` bis `09_…` | Vorab-Prüfung der Fragen, Experiment, Bewertung, Auswertung (Excel) |
| `skripte/experiment_hilfen.py` | gemeinsame Funktionen für die Skripte 05 bis 08 |
| `daten/fragenkatalog.csv` | Fragen mit Musterlösungen (`fragenkatalog_test.csv`: Testfragen) |
| `ergebnisse/` | Prüfprotokolle, Antworten und Bewertungen (CSV) mit den Einstellungen jedes Laufs (JSON), Auswertungen (Excel) |

## Wissensgraph

```
(:AssetManager)-[:OWNS {value, shares, status, reportDate (Datum), cusip, source}]->(:Company {ticker, name, filing})
(:Chunk {id, text, section, source, embedding})-[:PART_OF]->(:Company)
```

## Ausführen

Voraussetzungen: Python 3.12, Neo4j 2026.10 mit APOC, API-Schlüssel für OpenAI und Google (Gemini).

```bash
conda create -n bachelorarbeit python=3.12 -y
conda activate bachelorarbeit
pip install -r requirements.txt        # beim ersten Mal: pip install -r requirements.in
cp .env.example .env                   # Zugangsdaten eintragen

python skripte/00_verbindung_testen.py
python skripte/01_beteiligungen_laden.py
python skripte/02_berichte_laden.py
python skripte/03_aufbau_pruefen.py
```

Experiment (Schlüssel für OpenAI und Google in der `.env`):

```bash
python skripte/06_vorab_pruefung.py          # Fragen ohne Kontext stellen (Vorwissen prüfen)
python skripte/07_experiment.py              # GraphRAG, Text-to-Cypher und Lauf ohne Kontext
python skripte/08_bewertung.py ergebnisse/experiment_lauf1.csv   # Bewertung durch das Bewerter-Modell
python skripte/09_auswertung.py ergebnisse/experiment_lauf1.csv  # Auswertung als Excel-Datei
```

Mit `--test` laufen die Skripte 06 und 07 mit den Testfragen. Ein abgebrochener Lauf wird beim erneuten Aufruf fortgesetzt.

## Datenquelle und Lizenz

Die Rohdaten stammen aus dem Repository [neo4j-product-examples/graphrag-ebook](https://github.com/neo4j-product-examples/graphrag-ebook) (Apache-2.0) und gehen auf öffentliche Meldungen bei der U.S. Securities and Exchange Commission (SEC EDGAR) zurück.
