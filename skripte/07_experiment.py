"""
Experiment: Jede Frage wird in drei Varianten beantwortet. Bewertet wird hier noch nichts.
  graphrag      GraphRAG: Vektorsuche über die Textabschnitte, danach RETRIEVAL_QUERY
  text2cypher   Text-to-Cypher: Das Sprachmodell schreibt aus Frage und Graphschema eine Abfrage
  ohne_kontext  nur die Frage, ohne Daten (Kontrolllauf)
GraphRAG und Text-to-Cypher laufen über die Klasse GraphRAG von neo4j-graphrag, mit demselben
Sprachmodell, derselben Anweisung und derselben Obergrenze für den Kontext.

Je Antwort wird gespeichert: die Antwort, der Kontext, den das Sprachmodell bekommen hat,
bei Text-to-Cypher die erzeugte Abfrage und bei GraphRAG die Unternehmen und Textabschnitte
im Kontext. Scheitert die Abfrage von Text-to-Cypher, wird das als Ergebnis gespeichert
(status = abfragefehler). Ein Fehler der API beendet das Skript, ohne etwas zu speichern.

Aufruf im Projektordner:
  python skripte/07_experiment.py --test                      Testfragen
  python skripte/07_experiment.py                             Hauptlauf (Lauf 1)
  python skripte/07_experiment.py --lauf 2 --fragen F01,F07   zweiter Lauf ausgewählter Fragen
Ein abgebrochener Lauf wird beim erneuten Aufruf fortgesetzt.
"""
import argparse
import re
import time
from datetime import datetime

from neo4j.exceptions import Neo4jError
from neo4j_graphrag.embeddings import OpenAIEmbeddings
from neo4j_graphrag.exceptions import LLMGenerationError, Text2CypherRetrievalError
from neo4j_graphrag.generation import GraphRAG, RagTemplate
from neo4j_graphrag.retrievers import Text2CypherRetriever, VectorCypherRetriever
from neo4j_graphrag.types import RetrieverResult

import einstellungen as E
import experiment_hilfen as H
from verbindung import neo4j_treiber   # lädt auch die Zugangsdaten aus der .env

VARIANTEN = ["graphrag", "text2cypher", "ohne_kontext"]
SPALTEN = ["zeitpunkt", "lauf", "frage_id", "typ", "variante", "frage", "antwort", "status",
           "fehler", "cypher", "unternehmen_im_kontext", "abschnitte_im_kontext", "datensaetze",
           "kontext_zeichen_original", "kontext_gekuerzt", "kontext"]


# --- Obergrenze für den Kontext -------------------------------------------------------------
# neo4j-graphrag begrenzt den Kontext nicht. Die beiden Klassen unten übernehmen die Retriever
# der Bibliothek unverändert: super().search(...) führt die Suche der Bibliothek aus,
# begrenze_kontext() kürzt danach nur das Ergebnis, falls es länger ist als MAX_KONTEXT_ZEICHEN.

def begrenze_kontext(ergebnis):
    """Kürzt ein Suchergebnis auf MAX_KONTEXT_ZEICHEN. Die Datensätze bleiben in ihrer
    Reihenfolge. Der erste Datensatz, der nicht mehr ganz passt, wird abgeschnitten, alle
    weiteren entfallen. Länge und Kürzung werden in den Metadaten vermerkt."""
    laenge = len("\n".join(item.content for item in ergebnis.items))   # so setzt GraphRAG den Kontext zusammen
    gekuerzt = laenge > E.MAX_KONTEXT_ZEICHEN
    items = ergebnis.items
    if gekuerzt:
        # Datensätze der Reihe nach übernehmen, solange sie ganz unter die Obergrenze passen
        items, rest = [], E.MAX_KONTEXT_ZEICHEN
        for item in ergebnis.items:
            if len(item.content) <= rest:
                items.append(item)
                rest -= len(item.content) + 1   # +1 für den Zeilenumbruch
            else:
                if rest > 0:
                    items.append(item.model_copy(update={"content": item.content[:rest]}))
                break
    # Zusatzangaben für die Ergebniszeile: Zahl der Datensätze, ursprüngliche Länge, gekürzt ja/nein
    metadaten = dict(ergebnis.metadata or {})
    metadaten.update(datensaetze=len(ergebnis.items), kontext_zeichen_original=laenge,
                     kontext_gekuerzt=gekuerzt)
    return RetrieverResult(items=items, metadata=metadaten)


class GraphRAGRetriever(VectorCypherRetriever):
    """VectorCypherRetriever von neo4j-graphrag mit Obergrenze für den Kontext."""

    def search(self, *args, **kwargs):
        return begrenze_kontext(super().search(*args, **kwargs))


class TextToCypherRetriever(Text2CypherRetriever):
    """Text2CypherRetriever von neo4j-graphrag mit Obergrenze für den Kontext."""

    def search(self, *args, **kwargs):
        return begrenze_kontext(super().search(*args, **kwargs))


# --- Schritt 1: Eingaben festlegen ----------------------------------------------------------

parser = argparse.ArgumentParser(description="Experiment: Antworten sammeln, ohne Bewertung")
parser.add_argument("--test", action="store_true", help="Testfragen statt Fragenkatalog")
parser.add_argument("--lauf", type=int, default=1, help="Nummer des Laufs (Standard 1)")
parser.add_argument("--fragen", default="", help="nur diese Fragen, z. B. F01,F07")
args = parser.parse_args()

if args.test:
    katalog = E.FRAGENKATALOG_TEST
    datei = E.ERGEBNISSE / "tests" / f"experiment_test_{datetime.now():%Y-%m-%d_%H%M}.csv"
else:
    katalog = E.FRAGENKATALOG
    datei = E.ERGEBNISSE / f"experiment_lauf{args.lauf}.csv"

fragen = H.lies_fragenkatalog(katalog, args.fragen)

# --- Schritt 2: Sprachmodell und beide Ansätze aufbauen -------------------------------------

treiber = neo4j_treiber()
llm = H.antwortmodell()   # ein Modell für Abfrage, Antworten und Kontrolllauf
# Prompt-Vorlage von neo4j-graphrag. Ersetzt wird nur der Systemsatz durch die eigene Anweisung.
anweisung = RagTemplate(system_instructions=E.ANWEISUNG_MIT_KONTEXT)

# GraphRAG: Die Frage wird mit demselben Embedding-Modell in einen Vektor umgewandelt wie die
# Textabschnitte. Die Vektorsuche findet die TOP_K ähnlichsten Abschnitte, RETRIEVAL_QUERY holt
# dazu die Beteiligungen der zugehörigen Unternehmen.

graphrag = GraphRAG(
    retriever=GraphRAGRetriever(treiber, E.VEKTORINDEX, E.RETRIEVAL_QUERY,
                                OpenAIEmbeddings(model=E.EMBEDDING_MODELL)),
    llm=llm, prompt_template=anweisung)

# Text-to-Cypher: Das Sprachmodell schreibt aus Frage und Graphschema eine Cypher-Abfrage.
# Das Schema liest die Bibliothek beim Erzeugen des Retrievers automatisch aus der Datenbank.
text2cypher = GraphRAG(retriever=TextToCypherRetriever(treiber, llm), llm=llm, prompt_template=anweisung)

# Merkt sich die zuletzt erzeugte Cypher-Abfrage, auch wenn sie danach scheitert
abfrage_merker = H.AbfrageMerker("neo4j_graphrag.retrievers.text2cypher", "Text2CypherRetriever Cypher query: ")

# --- Schritt 3: Einstellungen des Laufs speichern -------------------------------------------
# Alles, was das Ergebnis beeinflusst, wird neben der Ergebnisdatei festgehalten (Beleg für die Methodik).

H.speichere_einstellungen(datei.with_name(datei.stem + "_einstellungen.json"), {
    "skript": "07_experiment.py",
    "fragenkatalog": katalog.name,
    "antwortmodell": E.ANTWORT_MODELL,
    "modell_parameter": E.MODELL_PARAMETER,
    "embedding_modell": E.EMBEDDING_MODELL,
    "vektorindex": E.VEKTORINDEX,
    "top_k": E.TOP_K,
    "max_kontext_zeichen": E.MAX_KONTEXT_ZEICHEN,
    "anweisung_mit_kontext": E.ANWEISUNG_MIT_KONTEXT,
    "anweisung_ohne_kontext": E.ANWEISUNG_OHNE_KONTEXT,
    "retrieval_query": E.RETRIEVAL_QUERY,
    "schema_text2cypher": text2cypher.retriever.neo4j_schema,
    "pakete": H.paketversionen("neo4j-graphrag", "neo4j", "openai"),
    "neo4j_version": H.neo4j_version(treiber),
})


# --- Schritt 4: Fragen beantworten, jede Antwort sofort speichern ---------------------------

def beantworte(variante, frage):
    """Beantwortet eine Frage in einer Variante. Gibt die Felder für die Ergebniszeile zurück."""
    if variante == "ohne_kontext":
        # Kontrolllauf: nur die Frage und die Anweisung, keine Daten
        antwort = llm.invoke(frage, system_instruction=E.ANWEISUNG_OHNE_KONTEXT)
        return {"antwort": antwort.content, "status": "ok"}

    # GraphRAG.search erledigt Suche und Antwort in einem Aufruf. return_context=True gibt
    # zusätzlich das Suchergebnis zurück, also den Kontext, den das Sprachmodell bekommen hat.
    if variante == "graphrag":
        ergebnis = graphrag.search(query_text=frage, retriever_config={"top_k": E.TOP_K}, return_context=True)
    else:
        abfrage_merker.abfrage = ""   # leeren, damit keine Abfrage einer früheren Frage gespeichert wird
        try:
            # Die Bibliothek lässt die Abfrage schreiben, prüft und führt sie aus und lässt dann antworten
            ergebnis = text2cypher.search(query_text=frage, return_context=True)
        except (Text2CypherRetrievalError, Neo4jError) as fehler:
            # Ungültige oder schreibende Abfrage: kein Programmfehler, sondern ein Ergebnis von
            # Text-to-Cypher. Es wird mit der erzeugten Abfrage gespeichert.
            return {"status": "abfragefehler", "fehler": f"{type(fehler).__name__}: {fehler}",
                    "cypher": abfrage_merker.abfrage}

    # Kontext genau so zusammensetzen wie GraphRAG.search: ein Datensatz pro Zeile
    suchergebnis = ergebnis.retriever_result
    kontext = "\n".join(item.content for item in suchergebnis.items)
    felder = {
        "antwort": ergebnis.answer,
        "status": "ok",
        "kontext": kontext,
        "cypher": suchergebnis.metadata.get("cypher", ""),
        "datensaetze": suchergebnis.metadata["datensaetze"],
        "kontext_zeichen_original": suchergebnis.metadata["kontext_zeichen_original"],
        "kontext_gekuerzt": "ja" if suchergebnis.metadata["kontext_gekuerzt"] else "nein",
    }
    # Bei GraphRAG festhalten, welche Unternehmen (ticker='PCG') und Textabschnitte
    # ('chunk_id': 'PCG-0222') im Kontext stehen. Daran lässt sich später prüfen, ob der Abruf
    # vollständig war. dict.fromkeys entfernt doppelte Ticker und behält die Reihenfolge.
    if variante == "graphrag":
        felder["unternehmen_im_kontext"] = ",".join(dict.fromkeys(re.findall(r"ticker='([A-Z]+)'", kontext)))
        felder["abschnitte_im_kontext"] = ",".join(re.findall(r"'chunk_id': '([A-Z]+-\d+)'", kontext))
    return felder


# Bei einem Neustart werden Antworten übersprungen, die schon in der Ergebnisdatei stehen
erledigt = H.erledigte(datei, "frage_id", "variante")
offen = [(f, v) for f in fragen for v in VARIANTEN if (f["frage_id"], v) not in erledigt]
print(f"{len(fragen)} Fragen x {len(VARIANTEN)} Varianten, davon offen: {len(offen)}\n")

for nr, (frage, variante) in enumerate(offen, 1):
    start = time.time()
    try:
        felder = beantworte(variante, frage["frage"])
    except LLMGenerationError as fehler:
        # API-Fehler (z. B. Guthaben aufgebraucht): beenden, ohne diese Antwort zu speichern.
        # Beim Neustart wird sie neu erzeugt.
        raise SystemExit(f"\nAPI-Fehler bei {frage['frage_id']} / {variante}, Skript beendet:\n  {fehler}\n"
                         "Nach Prüfung von Guthaben und Verbindung neu starten. Erledigte Antworten bleiben gespeichert.")
    zeile = dict.fromkeys(SPALTEN, "")   # leere Zeile mit allen Spalten, dann mit Werten füllen
    zeile.update(felder, zeitpunkt=datetime.now().isoformat(timespec="seconds"), lauf=args.lauf,
                 frage_id=frage["frage_id"], typ=frage["typ"], variante=variante, frage=frage["frage"])
    H.schreibe_zeile(datei, SPALTEN, zeile)   # sofort speichern
    hinweis = " (Kontext gekürzt)" if zeile["kontext_gekuerzt"] == "ja" else ""
    print(f"[{nr}/{len(offen)}] {frage['frage_id']:6} {variante:13} {zeile['status']:14}"
          f"{time.time() - start:6.1f} s{hinweis}")

treiber.close()
print(f"\nFertig. Ergebnisse in {datei.relative_to(E.PROJEKT)}")
