# GraphRAG oder Text-to-Cypher?

Code und Daten zur Bachelorarbeit „GraphRAG oder Text-to-Cypher? Ein Vergleich KI-gestützter Ansätze zur Beantwortung von Fragen auf Wissensgraphen“ (Tim S., HWG Ludwigshafen, 2026).

Beide Ansätze beantworten dieselben Fragen auf demselben Wissensgraphen in Neo4j. Der Graph verbindet Auszüge aus Jahresberichten (Form 10-K) von sechs US-Unternehmen mit den Beteiligungen von 15 institutionellen Investoren (Form 13F, Stichtag 30.09.2023). Im Repository heißen sie kurz Fondsgesellschaften.

## Aufbau des Repositorys

| Ordner / Datei | Inhalt |
|---|---|
| `ABLAUF.md` | Methodik Schritt für Schritt, von den Rohdaten bis zu den Ergebnissen |
| `daten/` | bereinigter Datensatz, Bereinigung dokumentiert in `daten/LIESMICH.md` |
| `skripte/einstellungen.py` | alle Einstellungen an einer Stelle (Modelle, Parameter, Anweisungen, Abfragen) |
| `skripte/00_…` bis `03_…` | Aufbau des Wissensgraphen in fester Reihenfolge |
| `skripte/04_…` und `05_…` | Tests: Sprachmodell erreichbar, Abfrage für GraphRAG |
| `skripte/06_…` bis `09_…` | Vorab-Prüfung der Fragen, Experiment, Bewertung, Auswertung (Excel) |
| `skripte/10_…` und `11_…` | Stabilitätscheck (Urteile aus zwei Läufen vergleichen), eigene Stichprobe (Prüfliste und Vergleich mit dem Bewerter) |
| `skripte/lauf2_auswahl.py` | wählt die Fragen für den Stabilitätscheck (je Fragetyp 10, zufällig mit festem Startwert) |
| `skripte/experiment_hilfen.py` | gemeinsame Funktionen für die Skripte 05 bis 08 |
| `skripte/verbindung.py` | gemeinsame Verbindung zu Neo4j, Zugangsdaten aus der `.env` |
| `skripte/zerlegung.py` | teilt die Jahresberichte in Kapitel und Textabschnitte (genutzt von 01 und 02) |
| `skripte/fragenkatalog_erstellen.py` | erzeugt den Fragenkatalog: Fragen aus Vorlagen, Musterlösungen aus `daten/beteiligungen.csv`, Textfragen aus `daten/textfragen.csv` |
| `daten/fragenkatalog.csv` | Fragen mit Musterlösungen, erzeugt von `skripte/fragenkatalog_erstellen.py` (`fragenkatalog_test.csv`: fünf Testfragen, mit denen nur geprüft wird, ob die Skripte laufen. Nicht Teil des Experiments) |
| `ergebnisse/` | Prüfprotokoll des Graphen, Ausgabe des Selbsttests, Antworten und Bewertungen (CSV) mit den Einstellungen jedes Laufs (JSON), Auswertungen (Excel), eigene Stichprobe (Prüfliste, Kontexte, Vergleich) |
| `zusatztest_antwortschritt/` | Zusatztest nach dem Hauptlauf: Fälle, in denen Text-to-Cypher in Lauf 1 trotz ausreichendem Kontext keine Antwort gab, neu beantwortet in drei Varianten des Antwortschritts (Skript, Antworten, Bewertung, Auswertung). Nicht Teil des Hauptexperiments |
| `vorab_pruefung_erster_katalog/` | erste Vorab-Prüfung mit dem ursprünglichen Fragenkatalog vor dem Austausch einzelner Fragen (Abschnitt 3.5 der Arbeit), Beschreibung in `LIESMICH.md`. Nicht Teil des Hauptexperiments |

## Wissensgraph

Der Graph hat drei Arten von Knoten: Fondsgesellschaften, Unternehmen und Textabschnitte. An jedem Unternehmen hängen die Beteiligungen der Fondsgesellschaften und die Textabschnitte aus seinem Jahresbericht.

```
// Beteiligungen (aus Form 13F): Eine Fondsgesellschaft hält Aktien eines Unternehmens.
(:AssetManager {cik, name})-[:OWNS {value, shares, status, reportDate (Datum), cusip, source}]->(:Company {ticker, name, filing})

// Textabschnitte (aus Form 10-K): Jeder Abschnitt eines Jahresberichts gehört zu einem Unternehmen.
(:Chunk {id, nr, text, section, source, embedding})-[:PART_OF]->(:Company)
```

## Ausführen

Voraussetzungen: Python 3.12, Neo4j 2026.10 mit APOC, API-Schlüssel für OpenAI und Google (Gemini).

```bash
conda create -n bachelorarbeit python=3.12 -y
conda activate bachelorarbeit
pip install -r requirements.txt        # genaue Versionen (requirements.in nennt nur die direkt genutzten Pakete)
cp .env.example .env                   # Zugangsdaten eintragen

python skripte/00_verbindung_testen.py
python skripte/01_beteiligungen_laden.py
python skripte/02_berichte_laden.py         # braucht den OpenAI-Schlüssel (Embeddings)
python skripte/03_aufbau_pruefen.py
```

Experiment (OpenAI-Schlüssel für die Antworten, Google-Schlüssel für den Bewerter):

```bash
python skripte/fragenkatalog_erstellen.py    # optional: erzeugt daten/fragenkatalog.csv neu (liegt bereits bei)
python skripte/06_vorab_pruefung.py          # Fragen ohne Kontext stellen (Vorwissen prüfen)
python skripte/07_experiment.py              # GraphRAG, Text-to-Cypher und Lauf ohne Kontext
python skripte/08_bewertung.py --selbsttest | tee ergebnisse/selbsttest.txt   # Bewerter an Fällen mit bekanntem Urteil prüfen
python skripte/08_bewertung.py ergebnisse/experiment_lauf1.csv   # Bewertung durch das Bewerter-Modell
python skripte/09_auswertung.py ergebnisse/experiment_lauf1.csv  # Auswertung als Excel-Datei
```

Stabilitätscheck und eigene Stichprobe:

```bash
python skripte/lauf2_auswahl.py                                  # Fragen für Lauf 2 auswählen, gibt den Befehl für 07 aus
python skripte/07_experiment.py --lauf 2 --fragen FA1a,AG2b      # Beispiel, den vollständigen Befehl gibt lauf2_auswahl.py aus
python skripte/08_bewertung.py ergebnisse/experiment_lauf2.csv
python skripte/10_stabilitaet.py ergebnisse/experiment_lauf1.csv ergebnisse/experiment_lauf2.csv
python skripte/11_stichprobe.py ergebnisse/experiment_lauf1.csv              # Prüfliste erstellen
python skripte/11_stichprobe.py ergebnisse/experiment_lauf1.csv --auswerten  # nach dem Ausfüllen vergleichen
```

Mit `--test` laufen die Skripte 06 und 07 mit den Testfragen, um zu prüfen, ob sie funktionieren. Die Testfragen gehören nicht zum Experiment. Ein abgebrochener Lauf wird beim erneuten Aufruf fortgesetzt.

Zusatztest zum Antwortschritt bei Text-to-Cypher (nach dem Hauptlauf, schreibt nur in den eigenen Ordner):

```bash
python zusatztest_antwortschritt/zusatztest_antwortschritt.py --vorschau     # Eingaben für einen Fall zeigen, ohne API
python zusatztest_antwortschritt/zusatztest_antwortschritt.py                # Fälle in drei Varianten beantworten
python skripte/08_bewertung.py zusatztest_antwortschritt/antworten.csv       # Bewertung mit dem unveränderten Skript 08
python zusatztest_antwortschritt/zusatztest_antwortschritt.py --auswertung   # Excel-Datei erstellen
```

## Datenquelle und Lizenz

Die Rohdaten stammen aus dem Repository [neo4j-product-examples/graphrag-ebook](https://github.com/neo4j-product-examples/graphrag-ebook) (Apache-2.0) und gehen auf öffentliche Meldungen bei der U.S. Securities and Exchange Commission (SEC EDGAR) zurück.
