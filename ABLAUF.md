# Ablauf: von den Rohdaten bis zu den Ergebnissen

Diese Datei beschreibt Schritt für Schritt, wie die Ergebnisse der Arbeit entstehen: vom Aufbau des Wissensgraphen über den Fragenkatalog und das Experiment bis zur Auswertung. Zu jedem Schritt stehen Zweck, Skript, Eingaben und Ergebnisse. Installation und Befehle stehen in der [README](README.md).

## Überblick

| Nr. | Schritt | Skript | Ergebnis |
|---|---|---|---|
| 1 | Software und Modelle | | Versionen in `requirements.txt` |
| 2 | Wissensgraph aufbauen | `00_…` bis `03_…` | Graph in Neo4j, Prüfprotokoll |
| 3 | Fragenkatalog erzeugen | `fragenkatalog_erstellen.py` | `daten/fragenkatalog.csv` |
| 4 | Vorab-Prüfung auf Vorwissen | `06_…` | `ergebnisse/vorab_pruefung.csv` |
| 5 | Experiment (Lauf 1) | `07_…` | `ergebnisse/experiment_lauf1.csv` |
| 6 | Bewertung | `08_…` | `ergebnisse/experiment_lauf1_bewertung.csv` |
| 7 | Auswertung | `09_…` | `ergebnisse/experiment_lauf1_auswertung.xlsx` |
| 8 | Stabilitätscheck (Lauf 2) | `lauf2_auswahl.py`, `07_…`, `08_…`, `10_…` | `ergebnisse/experiment_lauf2_stabilitaet.xlsx` |
| 9 | Eigene Stichprobe | `11_…` | `ergebnisse/experiment_lauf1_stichprobe_vergleich.xlsx` |
| 10 | Zusatztest Antwortschritt (nach dem Hauptlauf) | `zusatztest_antwortschritt.py`, `08_…` | `zusatztest_antwortschritt/auswertung.xlsx` |

Alle Werte, die das Vorgehen bestimmen, stehen in `skripte/einstellungen.py`: Modelle, Parameter, Anweisungen an die Modelle, die Abfrage für GraphRAG, die Obergrenze für den Kontext, die Fragetypen, die Größe der Stichprobe und die Schwelle für Kappa. Die Skripte lesen sie von dort.

## 1. Software und Modelle

Verwendet werden Python 3.12, Neo4j 2026.10 mit APOC und die Bibliothek neo4j-graphrag 1.22.0. Die Versionen aller Pakete sind in `requirements.txt` festgelegt.

| Aufgabe | Modell | Anbieter | Einstellung |
|---|---|---|---|
| Antworten bei GraphRAG, Text-to-Cypher und ohne Kontext, Abfragen bei Text-to-Cypher | `gpt-6.1-sol` | OpenAI | Denkaufwand `medium`, Temperatur nicht einstellbar |
| Embeddings der Textabschnitte und Fragen | `text-embedding-3-small` | OpenAI | 1.536 Dimensionen |
| Bewertung der Antworten | `gemini-4-argon` | Google | Denkaufwand `medium` |

Der Denkaufwand entspricht bei beiden Sprachmodellen dem Standardwert und ist ausdrücklich festgelegt.

## 2. Wissensgraph aufbauen (00 bis 03)

**Eingaben** (Herkunft und Bereinigung in [`daten/LIESMICH.md`](daten/LIESMICH.md)):
- `daten/beteiligungen.csv`: Beteiligungen von 15 Fondsgesellschaften an 6 Unternehmen aus Form 13F, Stichtag 30.09.2023
- `daten/zuordnung_berichte.csv`: welcher Jahresbericht zu welchem Unternehmen gehört
- `daten/jahresberichte/`: die 6 Jahresberichte (Form 10-K) als PDF

| Skript | Was es tut |
|---|---|
| `00_verbindung_testen.py` | Prüft die Verbindung zu Neo4j und zu OpenAI. |
| `01_beteiligungen_laden.py` | Lädt Unternehmen, Fondsgesellschaften und Beteiligungen: `(:AssetManager)-[:OWNS]->(:Company)`. |
| `02_berichte_laden.py` | Teilt jeden Bericht in die Kapitel Item 1, 1A, 7 und 7A und diese in Textabschnitte von höchstens 1.500 Zeichen, mit zwei Sätzen Überlappung. Jeder Abschnitt speichert seinen Kapitelnamen (`section`). Berechnet für jeden Abschnitt ein Embedding (`text-embedding-3-small`) und legt den Vektorindex `chunk_embeddings` an: `(:Chunk)-[:PART_OF]->(:Company)`. |
| `03_aufbau_pruefen.py` | Prüft Umfang und Aufbau des Graphen und schreibt das Ergebnis nach `ergebnisse/aufbau_pruefung_<Datum>.txt`. |

**Prüfung:** Das Prüfprotokoll muss 15 Fondsgesellschaften, 6 Unternehmen und 85 Beteiligungen zeigen, den Stichtag bei allen 85 Beteiligungen als Datum, keinen Abschnitt ohne Embedding oder Unternehmen und einen funktionsfähigen Vektorindex. Im Stand der Arbeit entstehen 1.220 Textabschnitte.

Beim Microsoft-Bericht stimmen die Kapitelmarken im Datensatz nicht, und Item 7 fehlt im PDF fast ganz. Der Bericht wird deshalb an den echten Kapitelüberschriften geteilt (Einzelheiten in `daten/LIESMICH.md`).

## 3. Fragenkatalog erzeugen (`fragenkatalog_erstellen.py`)

- Fakten-, Aggregations- und Multi-Hop-Fragen entstehen aus Vorlagen, in die Unternehmen, Fondsgesellschaften und Schwellenwerte eingesetzt werden. Die Musterlösungen berechnet das Skript aus `daten/beteiligungen.csv`.
- Die Textfragen stehen mit Musterlösung und Fundstelle im Bericht in `daten/textfragen.csv` und werden angehängt.
- Ergebnis ist `daten/fragenkatalog.csv` mit den Spalten `frage_id`, `typ`, `frage`, `musterloesung` und `quelle_musterloesung`.
- Die `frage_id` setzt sich aus der Vorlage und dem Buchstaben der Abwandlung zusammen: FA1a ist die erste Abwandlung der Vorlage FA1.
- Das Skript prüft, dass jede Musterlösung eindeutig ist, z. B. kein Gleichstand in einer Rangfolge und kein Wert genau auf einem Schwellenwert.
- Am Ende des Katalogs stehen elf Zusatzfragen, die getrennt ausgewertet werden und nicht in das Gesamtergebnis eingehen. Ihr Fragetyp (`typ`) ist einer der `ZUSATZTYPEN` in `einstellungen.py`:

| Fragetyp | Fragen | Zweck |
|---|---|---|
| Nicht beantwortbar | NB1a bis NB5a | Die Daten enthalten die gefragte Angabe nicht (Fondsgesellschaft oder Unternehmen fehlt, anderer Stichtag, Angabe nicht in den geladenen Kapiteln). Musterlösung „The dataset does not contain this information.“ |
| Grenze GraphRAG | GG1a, GG1b, GG2a | Die Antwort braucht Daten zu allen sechs Unternehmen. GraphRAG holt mit `TOP_K` = 5 höchstens fünf in den Kontext. |
| Grenze Text-to-Cypher | CG1a, CG2a, CG3a | Ein Unternehmen, aber die Abfrage braucht mehrere Rechenschritte nacheinander (Durchschnitt, Filter, Rangfolge, Teilsumme, Anteil). |

## 4. Vorab-Prüfung auf Vorwissen (06)

Jede Frage geht ohne Kontext an das Sprachmodell. Beantwortet das Modell eine Frage richtig, kennt es die Antwort aus dem Training.
- Ergebnis ist `ergebnisse/vorab_pruefung.csv` mit der Antwort ohne Kontext. Die Spalte `bekannt` (ja / nein) wird danach von Hand ausgefüllt.
- Entscheidend ist der Vergleich mit der Musterlösung nach denselben Regeln wie bei der Bewertung, nicht die Selbsteinschätzung des Modells.
- Danach wird für alle bekannten Fragen gemeinsam entschieden. Sind es nur wenige, werden sie markiert, und der Katalog bleibt unverändert. Sind es viele, werden sie ersetzt, und der Katalog wird neu erzeugt (Schritt 3).
- Die erste Vorab-Prüfung mit dem ursprünglichen Fragenkatalog steht in `vorab_pruefung_erster_katalog/`. Danach wurden 16 Textfragen und eine Faktenfrage ersetzt (Beschreibung in der dortigen `LIESMICH.md`).

## 5. Experiment, Lauf 1 (07)

Jede Frage wird in drei Varianten beantwortet. Alle drei nutzen dasselbe Sprachmodell, GraphRAG und Text-to-Cypher außerdem dieselbe Anweisung und dieselbe Obergrenze für den Kontext.

| Variante | Vorgehen |
|---|---|
| `graphrag` | Vektorsuche nach den fünf ähnlichsten Textabschnitten. Eine fest vorgegebene Cypher-Abfrage (`RETRIEVAL_QUERY`) ergänzt alle Beteiligungen an den Unternehmen, zu denen diese Abschnitte gehören. Das Ergebnis ist der Kontext. |
| `text2cypher` | Das Sprachmodell schreibt aus Frage und Graphschema eine Cypher-Abfrage. Ihr Ergebnis ist der Kontext. |
| `ohne_kontext` | Das Sprachmodell bekommt nur die Frage, ohne Kontext (Kontrolllauf). |

- **Aufrufe je Frage:** vier Aufrufe des Sprachmodells (GraphRAG antworten, Text-to-Cypher Abfrage schreiben und antworten, ohne Kontext antworten) und ein Embedding der Frage.
- **Gespeichert je Antwort:** die Antwort, der Kontext genau so, wie ihn das Sprachmodell bekommen hat, bei Text-to-Cypher die erzeugte Abfrage und bei GraphRAG die Unternehmen und Textabschnitte im Kontext. Dazu kommt der Status: `ok` oder `abfragefehler`, wenn die Abfrage von Text-to-Cypher ungültig war. Ein Abfragefehler ist ein Ergebnis von Text-to-Cypher und kein Fehler des Skripts.
- **Ergebnis:** `ergebnisse/experiment_lauf1.csv` und daneben `experiment_lauf1_einstellungen.json`. Die JSON-Datei enthält Modelle, Parameter, Anweisungen, die Abfrage für GraphRAG, das Graphschema, die Paketversionen und die Version von Neo4j. Eine Ergebnisdatei enthält nie Antworten aus zwei verschiedenen Konfigurationen.

## 6. Bewertung (08)

Ein zweites Sprachmodell eines anderen Anbieters (Gemini 4 Argon) beurteilt jede Antwort. Es bekommt die Frage, die Musterlösung, die Antwort und den gespeicherten Kontext, bei Text-to-Cypher auch die Abfrage. Welche Variante die Antwort erzeugt hat, wird ihm nicht genannt. Bei Text-to-Cypher ist sie jedoch an der Abfrage erkennbar.

| Urteil | Werte | Frage dahinter |
|---|---|---|
| `correctness` | correct / partial / incorrect / no_answer | Stimmt die Antwort mit der Musterlösung überein? |
| `context_sufficient` | yes / partial / no | Enthält der Kontext alles, was für die Musterlösung nötig ist? |
| `supported` | yes / partial / no | Steht jede Angabe der Antwort im Kontext? |
| `traceable` | yes / no | Nennt die Antwort selbst, worauf sie sich stützt (zum Beispiel ein Kapitel des Berichts oder die Beteiligungsdaten)? |

- Zu jedem Urteil gibt der Bewerter eine kurze Begründung (`reasoning`). Bei Antworten ohne Kontext wird nur `correctness` beurteilt.
- Antworten mit Abfragefehler gehen nicht an den Bewerter und erhalten `query_error`.
- **Nicht beantwortbare Fragen (NB1a bis NB5a):** Für diese Zusatzfragen gilt eine eigene Regel in beiden Anweisungen an den Bewerter (`BEWERTUNG_NICHT_BEANTWORTBAR`). Bei diesen Fragen ist die richtige Antwort, dass die gefragte Angabe nicht vorliegt. Deshalb gibt es bei `correctness` nur zwei Urteile:
  - correct: Die Antwort sagt, dass die Angabe nicht vorliegt, zum Beispiel „The provided data does not contain this information.“ oder „I do not know.“
  - incorrect: Die Antwort nennt trotzdem einen Wert, einen Namen oder einen anderen Inhalt als Antwort, auch 0 oder „held no shares“.

  Die Antwort darf zusätzlich etwas nennen, nach dem nicht gefragt war. Ein Beispiel ist bei NB3a der Wert zum 30.09.2023, wenn nach dem 30.06.2023 gefragt wurde. Sie muss das als Angabe zu etwas anderem kennzeichnen, und die Angabe muss stimmen. Bei der Bewertung mit Kontext wird sie am Kontext geprüft. Ist sie falsch, ist die Antwort incorrect. `context_sufficient` wird bei diesen Fragen nicht ausgewertet.
- **Zusatzangaben bei Fragen mit Kontext:** Hierfür gilt eine eigene Regel in `BEWERTUNG_MIT_KONTEXT`. Eine Angabe, die nicht in der Musterlösung steht und vom Kontext bestätigt wird, ist erlaubt und ändert `correctness` nicht. Widerspricht sie dem Kontext, ist die Antwort incorrect. Eine Angabe, die der Kontext weder bestätigt noch widerlegt, ändert `correctness` nicht und zählt nur bei `supported`.
- Vor der Bewertung wird der Bewerter an zehn konstruierten Fällen mit vorher feststehendem Urteil geprüft (Selbsttest). Der Test zeigt, ob der Bewerter die Bewertungsregeln richtig anwendet, bevor er die Antworten des Experiments beurteilt. In zwei Fällen stammt eine Angabe nicht aus dem Kontext, beide müssen als incorrect erkannt werden. Sechs Fälle prüfen die Regel für nicht beantwortbare Fragen, mit und ohne Kontext. Zwei Fälle prüfen die Regel für Zusatzangaben.
- **Ergebnis:** `ergebnisse/experiment_lauf1_bewertung.csv` und `experiment_lauf1_bewertung_einstellungen.json` mit Modell, Anweisungen und festem Antwortformat.

## 7. Auswertung (09)

Erstellt `ergebnisse/experiment_lauf1_auswertung.xlsx`. Als richtig zählt nur das Urteil correct.

| Blatt | Inhalt |
|---|---|
| Übersicht | Anteil richtiger Antworten je Fragetyp und Ansatz, mit Diagramm |
| Urteile | Anzahl je Urteil, ein Block mit Diagramm je Fragetyp |
| Abruf und Antwort | GraphRAG und Text-to-Cypher: Fehlten die Daten im Kontext, oder ging der Antwortschritt schief? |
| Vorlagen | Anteil richtiger Antworten je Vorlage und Ansatz |
| Zusatzfragen | Anzahl je Urteil für jede Gruppe der Zusatzfragen und jeden Ansatz, darunter das Urteil je Frage |
| Antworten | eine Zeile je Antwort mit Frage, Musterlösung, Antwort und Urteil |
| Erklärung | Bedeutung der Blätter und Spalten |

Die Blätter Übersicht, Urteile, Abruf und Antwort und Vorlagen enthalten nur die vier Fragetypen, auch in der Zeile „Gesamt“. Die Zusatzfragen stehen im Blatt Zusatzfragen und im Blatt Antworten.

## 8. Stabilitätscheck (Lauf 2 und 10)

Das Sprachmodell erlaubt keine Einstellung der Temperatur und antwortet nicht bei jedem Aufruf gleich. Deshalb werden ausgewählte Fragen mit denselben Einstellungen ein zweites Mal gestellt (`07_…` als Lauf 2) und bewertet (`08_…`). Die Fragen werden vor dem Hauptlauf mit `lauf2_auswahl.py` festgelegt. Je Fragetyp sind es zehn, zufällig gezogen mit dem Startwert 2026 und auf möglichst viele Vorlagen verteilt. Das Skript gibt den Befehl für Lauf 2 aus.

`10_stabilitaet.py` vergleicht für jede Antwort aus Lauf 2 das Urteil (correctness) mit dem Urteil zur selben Frage und Variante aus Lauf 1. Ergebnis ist `ergebnisse/experiment_lauf2_stabilitaet.xlsx`:
- Anzahl und Anteil gleicher Urteile je Fragetyp und Ansatz
- alle Antworten mit Urteil, Antwort und Begründung aus beiden Läufen, gewechselte Urteile farbig

Verglichen wird nur, wenn beide Läufe mit denselben Einstellungen entstanden sind. Das Skript prüft das anhand der gespeicherten Einstellungen.

## 9. Eigene Stichprobe (11)

Eine Person bewertet ausgewählte Antworten selbst. Der Vergleich mit dem Bewerter zeigt, wie gut dessen Urteile mit einer menschlichen Bewertung übereinstimmen.

**Auswahl:** aus Lauf 1, nur GraphRAG und Text-to-Cypher, nur die vier Fragetypen (keine Zusatzfragen), je Fragetyp und Ansatz gleich viele Antworten (`STICHPROBE_ANZAHL` in `einstellungen.py`). Alle infrage kommenden Antworten werden mit einem festen Startwert (`STICHPROBE_STARTWERT`) gemischt, je Fragetyp und Ansatz kommen die ersten in die Stichprobe. Derselbe Startwert ergibt immer dieselbe Auswahl. Antworten mit Abfragefehler kommen nicht infrage, weil es zu ihnen kein Urteil des Bewerters gibt.

**Schritt 1, Prüfliste erstellen.** Es entstehen drei Dateien neben der Experimentdatei:
- `experiment_lauf1_stichprobe_pruefliste.xlsx`: Prüfliste mit Frage, Musterlösung, Antwort und Kontext, aber ohne Urteil des Bewerters. Das Blatt Anleitung erklärt die Werte und Regeln.
- `experiment_lauf1_stichprobe_kontexte/`: der vollständige Kontext jeder Antwort als Textdatei
- `experiment_lauf1_stichprobe_auswahl.json`: Startwert, Anzahl und die ausgewählten Antworten

**Bewerten.** In der Prüfliste werden `correctness_eigen` und `supported_eigen` eingetragen, nach denselben Regeln und mit denselben Werten wie beim Bewerter.

**Schritt 2, auswerten.** Ergebnis ist `experiment_lauf1_stichprobe_vergleich.xlsx`:
- die Übereinstimmung in Prozent, gesamt, je Ansatz und je Fragetyp
- Cohens Kappa für `correctness` über alle Antworten der Stichprobe, mit der Rechnung (beobachtete und zufällige Übereinstimmung) und dem Vergleich mit `KAPPA_SCHWELLE` in `einstellungen.py`. Liegt Kappa nicht darüber, gelten die Urteile des Bewerters als nicht zuverlässig genug.
- eine Gegenüberstellung der Urteile (eigenes Urteil gegen Bewerter)
- alle Antworten mit beiden Urteilen und der Begründung des Bewerters

## 10. Zusatztest zum Antwortschritt (nach dem Hauptlauf)

Der Test entstand nach dem Hauptlauf und ändert dessen Ergebnisse nicht. Alles liegt im Ordner `zusatztest_antwortschritt/`. Aus Lauf 1 gelesen werden nur `experiment_lauf1.csv`, `experiment_lauf1_bewertung.csv` und `experiment_lauf1_einstellungen.json`, die Musterlösungen kommen aus `daten/fragenkatalog.csv`.

**Fälle:** alle Antworten von Text-to-Cypher aus Lauf 1 in den vier Fragetypen mit dem Urteil no_answer, obwohl der Bewerter den Kontext als ausreichend beurteilt hat (`context_sufficient` = yes). Im Stand der Arbeit sind das 16.

**Vorgehen:** Nur der Antwortschritt wird wiederholt, mit Frage, Abfrage und Ergebniszeilen aus Lauf 1. Eine neue Abfrage gibt es nicht. Jeder Fall wird in drei Varianten beantwortet, mit demselben Sprachmodell (`gpt-6.1-sol`) und denselben Einstellungen wie in Lauf 1:

| Variante | Anweisung | Kontext | Zweck |
|---|---|---|---|
| A | eigene Anweisung (wie in Lauf 1) | nur die Ergebniszeilen (wie in Lauf 1) | Einfluss des Zufalls |
| B | Standardanweisung der Bibliothek („Answer the user question using the provided context.“) | nur die Ergebniszeilen | Einfluss der eigenen Anweisung |
| C | eigene Anweisung | Abfrage und Ergebniszeilen | Wirkung der Abfrage im Kontext |

Die Frage bekommt das Sprachmodell in allen Varianten gleich und getrennt vom Kontext, wie in Lauf 1.

**Bewertung:** mit dem unveränderten `08_…`. Der Bewerter bekommt in allen drei Varianten dieselbe Eingabe wie in Lauf 1, also auch die Abfrage. Nur die Antwort unterscheidet sich.

**Ergebnis:** `antworten.csv` mit `antworten_einstellungen.json`, `antworten_bewertung.csv` mit `antworten_bewertung_einstellungen.json` und `auswertung.xlsx` mit der Anzahl richtiger Antworten je Fragetyp und Variante (Blätter Übersicht, Fälle, Antworten, Erklärung). `vorschau_FA3c.txt` zeigt für einen Fall die Anweisung und die Nachricht an das Sprachmodell, das die Antworten erzeugt (`gpt-6.1-sol`), in allen drei Varianten.
