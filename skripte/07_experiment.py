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
  python skripte/07_experiment.py --test                       Testfragen
  python skripte/07_experiment.py                              Hauptlauf (Lauf 1)
  python skripte/07_experiment.py --lauf 2 --fragen FA1a,TX3e  zweiter Lauf ausgewählter Fragen
Ein abgebrochener Lauf wird beim erneuten Aufruf fortgesetzt. Testläufe bekommen bei jedem Start
eine neue Datei (Uhrzeit im Namen). Einen abgebrochenen Testlauf setzt --datei <Datei> fort.
"""
# Standardbibliothek: Befehlszeile (argparse), Textmuster (re), Zeitmessung (time), Zeitstempel
import argparse
import re
import time
from datetime import datetime

# neo4j: Fehler der Datenbank. neo4j-graphrag: Embedding-Modell, Fehlerarten, die Klasse GraphRAG
# mit ihrer Prompt-Vorlage, die beiden Retriever und der Typ eines Suchergebnisses.
from neo4j.exceptions import Neo4jError
from neo4j_graphrag.embeddings import OpenAIEmbeddings
from neo4j_graphrag.exceptions import LLMGenerationError, Text2CypherRetrievalError
from neo4j_graphrag.generation import GraphRAG, RagTemplate
from neo4j_graphrag.retrievers import Text2CypherRetriever, VectorCypherRetriever
from neo4j_graphrag.types import RetrieverResult

# Eigene Module: Einstellungen, gemeinsame Hilfsfunktionen und Verbindung zu Neo4j
import einstellungen as E
import experiment_hilfen as H
from verbindung import neo4j_treiber   # lädt auch die Zugangsdaten aus der .env

# Die drei Varianten je Frage und die Spalten der Ergebnisdatei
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
    # Länge des Kontexts so, wie GraphRAG ihn zusammensetzt: die Texte der Datensätze,
    # verbunden mit einem Zeilenumbruch
    texte = []
    for item in ergebnis.items:
        texte.append(item.content)
    laenge = len("\n".join(texte))
    gekuerzt = laenge > E.MAX_KONTEXT_ZEICHEN

    if gekuerzt:
        # Datensätze der Reihe nach übernehmen, solange sie ganz unter die Obergrenze passen.
        # rest zählt die noch freien Zeichen.
        items = []
        rest = E.MAX_KONTEXT_ZEICHEN
        for item in ergebnis.items:
            if len(item.content) <= rest:
                items.append(item)
                rest = rest - len(item.content) - 1   # -1 für den Zeilenumbruch
            else:
                # Der erste Datensatz, der nicht mehr ganz passt, wird abgeschnitten. model_copy()
                # erzeugt eine Kopie des Datensatzes mit dem gekürzten Text.
                if rest > 0:
                    gekuerzter_text = item.content[:rest]
                    items.append(item.model_copy(update={"content": gekuerzter_text}))
                break   # alle weiteren Datensätze entfallen
    else:
        items = ergebnis.items

    # Metadaten der Bibliothek übernehmen (bei Text-to-Cypher steht dort die Abfrage) und um
    # die Angaben für die Ergebniszeile ergänzen: Zahl der Datensätze, ursprüngliche Länge,
    # gekürzt ja/nein
    metadaten = {}
    if ergebnis.metadata:
        metadaten.update(ergebnis.metadata)
    metadaten["datensaetze"] = len(ergebnis.items)
    metadaten["kontext_zeichen_original"] = laenge
    metadaten["kontext_gekuerzt"] = gekuerzt
    return RetrieverResult(items=items, metadata=metadaten)


class GraphRAGRetriever(VectorCypherRetriever):
    """VectorCypherRetriever von neo4j-graphrag mit Obergrenze für den Kontext."""

    def search(self, *args, **kwargs):
        """Sucht wie die Bibliothek und kürzt das Ergebnis danach mit begrenze_kontext()."""
        # *args und **kwargs nehmen alle Angaben an, mit denen GraphRAG die Suche aufruft
        # (z. B. query_text und top_k), und reichen sie unverändert an die Suche der Bibliothek
        # weiter. super() ist die Klasse der Bibliothek, von der diese Klasse erbt.
        ergebnis = super().search(*args, **kwargs)
        return begrenze_kontext(ergebnis)


class TextToCypherRetriever(Text2CypherRetriever):
    """Text2CypherRetriever von neo4j-graphrag mit Obergrenze für den Kontext."""

    def search(self, *args, **kwargs):
        """Sucht wie die Bibliothek und kürzt das Ergebnis danach mit begrenze_kontext()."""
        # wie bei GraphRAGRetriever: alle Angaben unverändert an die Suche der Bibliothek weiterreichen
        ergebnis = super().search(*args, **kwargs)
        return begrenze_kontext(ergebnis)


# --- Schritt 1: Eingaben festlegen ----------------------------------------------------------

parser = argparse.ArgumentParser(description="Experiment: Antworten sammeln, ohne Bewertung")
parser.add_argument("--test", action="store_true", help="Testfragen statt Fragenkatalog")
parser.add_argument("--lauf", type=int, default=1, help="Nummer des Laufs (Standard 1)")
parser.add_argument("--fragen", default="", help="nur diese Fragen, z. B. FA1a,TX3e")
parser.add_argument("--datei", default="", help="Ergebnisdatei selbst festlegen, z. B. um einen Testlauf fortzusetzen")
args = parser.parse_args()

# Testfragen landen mit Uhrzeit im Dateinamen in ergebnisse/tests, Lauf 1 und 2 in ergebnisse/
if args.test:
    katalog = E.FRAGENKATALOG_TEST
    uhrzeit = datetime.now().strftime("%Y-%m-%d_%H%M")   # z. B. 2026-11-18_1430
    datei = E.ERGEBNISSE / "tests" / f"experiment_test_{uhrzeit}.csv"
else:
    katalog = E.FRAGENKATALOG
    datei = E.ERGEBNISSE / f"experiment_lauf{args.lauf}.csv"
if args.datei:   # Pfad relativ zum Projektordner, z. B. ergebnisse/tests/neustart_test.csv
    datei = E.PROJEKT / args.datei

fragen = H.lies_fragenkatalog(katalog, args.fragen)

# --- Schritt 2: Sprachmodell und beide Ansätze aufbauen -------------------------------------

treiber = neo4j_treiber()
llm = H.antwortmodell()   # ein Modell für Abfrage, Antworten und Kontrolllauf
# Prompt-Vorlage von neo4j-graphrag. Ersetzt wird nur der Systemsatz durch die eigene Anweisung.
anweisung = RagTemplate(system_instructions=E.ANWEISUNG_MIT_KONTEXT)

# GraphRAG: Die Frage wird mit demselben Embedding-Modell in einen Vektor umgewandelt wie die
# Textabschnitte. Die Vektorsuche findet die TOP_K ähnlichsten Abschnitte, RETRIEVAL_QUERY holt
# dazu die Beteiligungen der zugehörigen Unternehmen.
embedder = OpenAIEmbeddings(model=E.EMBEDDING_MODELL)
graphrag_retriever = GraphRAGRetriever(treiber, E.VEKTORINDEX, E.RETRIEVAL_QUERY, embedder)
graphrag = GraphRAG(retriever=graphrag_retriever, llm=llm, prompt_template=anweisung)

# Text-to-Cypher: Das Sprachmodell schreibt aus Frage und Graphschema eine Cypher-Abfrage.
# Das Schema liest die Bibliothek beim Erzeugen des Retrievers automatisch aus der Datenbank.
text2cypher_retriever = TextToCypherRetriever(treiber, llm)
text2cypher = GraphRAG(retriever=text2cypher_retriever, llm=llm, prompt_template=anweisung)

# Merkt sich die zuletzt erzeugte Cypher-Abfrage, auch wenn sie danach scheitert
abfrage_merker = H.AbfrageMerker("neo4j_graphrag.retrievers.text2cypher", "Text2CypherRetriever Cypher query: ")

# --- Schritt 3: Einstellungen des Laufs speichern -------------------------------------------
# Alles, was das Ergebnis beeinflusst, wird neben der Ergebnisdatei festgehalten (Beleg für die
# Methodik). Die Datei hat den Namen der Ergebnisdatei mit der Endung _einstellungen.json
# (stem ist der Dateiname ohne Endung, with_name tauscht den Dateinamen im Pfad aus).

einstellungsdatei = datei.with_name(datei.stem + "_einstellungen.json")
einstellungen_lauf = {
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
    "schema_text2cypher": text2cypher_retriever.neo4j_schema,
    "pakete": H.paketversionen(["neo4j-graphrag", "neo4j", "openai"]),
    "neo4j_version": H.neo4j_version(treiber),
}
H.speichere_einstellungen(einstellungsdatei, einstellungen_lauf)


# --- Schritt 4: Fragen beantworten, jede Antwort sofort speichern ---------------------------

def kontext_felder(ergebnis):
    """Felder für die Ergebniszeile aus dem Ergebnis von GraphRAG.search: Antwort, Kontext,
    Abfrage (nur bei Text-to-Cypher) und die Angaben aus begrenze_kontext()."""
    suchergebnis = ergebnis.retriever_result
    # Kontext genau so zusammensetzen wie GraphRAG.search: ein Datensatz pro Zeile
    texte = []
    for item in suchergebnis.items:
        texte.append(item.content)
    kontext = "\n".join(texte)
    # In den Metadaten stehen die Angaben aus begrenze_kontext() und bei Text-to-Cypher die
    # Abfrage. get() liefert "", wenn es keine Abfrage gibt (GraphRAG).
    metadaten = suchergebnis.metadata
    if metadaten["kontext_gekuerzt"]:
        gekuerzt = "ja"
    else:
        gekuerzt = "nein"
    return {
        "antwort": ergebnis.answer,
        "status": "ok",
        "kontext": kontext,
        "cypher": metadaten.get("cypher", ""),
        "datensaetze": metadaten["datensaetze"],
        "kontext_zeichen_original": metadaten["kontext_zeichen_original"],
        "kontext_gekuerzt": gekuerzt,
    }


def beantworte(variante, frage):
    """Beantwortet eine Frage in einer Variante. Gibt die Felder für die Ergebniszeile zurück."""
    if variante == "ohne_kontext":
        # Kontrolllauf: nur die Frage und die Anweisung, keine Daten
        ergebnis = llm.invoke(frage, system_instruction=E.ANWEISUNG_OHNE_KONTEXT)
        return {"antwort": ergebnis.content, "status": "ok"}

    if variante == "graphrag":
        # GraphRAG.search erledigt Suche und Antwort in einem Aufruf. return_context=True gibt
        # zusätzlich das Suchergebnis zurück, also den Kontext, den das Sprachmodell bekommen hat.
        ergebnis = graphrag.search(query_text=frage, retriever_config={"top_k": E.TOP_K}, return_context=True)
        felder = kontext_felder(ergebnis)
        kontext = felder["kontext"]
        # Festhalten, welche Unternehmen (ticker='PCG') und Textabschnitte ('chunk_id': 'PCG-0222')
        # im Kontext stehen. Daran lässt sich später prüfen, ob der Abruf vollständig war.
        # re.findall() sucht alle Stellen, die zum Muster passen, und liefert den Teil in Klammern.
        ticker_liste = []
        for ticker in re.findall(r"ticker='([A-Z]+)'", kontext):
            if ticker not in ticker_liste:   # jedes Unternehmen nur einmal, in der Reihenfolge des Kontexts
                ticker_liste.append(ticker)
        abschnitte = re.findall(r"'chunk_id': '([A-Z]+-\d+)'", kontext)
        felder["unternehmen_im_kontext"] = ",".join(ticker_liste)
        felder["abschnitte_im_kontext"] = ",".join(abschnitte)
        return felder

    # Text-to-Cypher. Den Merker vorher leeren, damit keine Abfrage einer früheren Frage
    # gespeichert wird.
    abfrage_merker.abfrage = ""
    try:
        # Die Bibliothek lässt die Abfrage schreiben, prüft und führt sie aus und lässt dann antworten
        ergebnis = text2cypher.search(query_text=frage, return_context=True)
    except (Text2CypherRetrievalError, Neo4jError) as fehler:
        # Ungültige oder schreibende Abfrage: kein Programmfehler, sondern ein Ergebnis von
        # Text-to-Cypher. Es wird mit der erzeugten Abfrage gespeichert. type(fehler).__name__
        # ist der Name der Fehlerart, z. B. CypherSyntaxError.
        fehlertext = f"{type(fehler).__name__}: {fehler}"
        return {"status": "abfragefehler", "fehler": fehlertext, "cypher": abfrage_merker.abfrage}
    return kontext_felder(ergebnis)


# Bei einem Neustart werden Antworten übersprungen, die schon in der Ergebnisdatei stehen.
# offen enthält die fehlenden Antworten als Paare (Frage, Variante).
erledigt = H.erledigte(datei, ["frage_id", "variante"])
offen = []
for frage in fragen:
    for variante in VARIANTEN:
        if [frage["frage_id"], variante] not in erledigt:
            offen.append((frage, variante))
print(f"{len(fragen)} Fragen x {len(VARIANTEN)} Varianten, davon offen: {len(offen)}\n")

# Jede offene Antwort erzeugen. nr zählt mit, für die Fortschrittsanzeige.
nr = 0
for frage, variante in offen:
    nr = nr + 1
    start = time.time()   # Startzeit, um die Dauer je Antwort anzuzeigen
    try:
        felder = beantworte(variante, frage["frage"])
    except LLMGenerationError as fehler:
        # API-Fehler (z. B. Guthaben aufgebraucht): beenden, ohne diese Antwort zu speichern.
        # Beim Neustart wird sie neu erzeugt.
        raise SystemExit(f"\nAPI-Fehler bei {frage['frage_id']} / {variante}, Skript beendet:\n  {fehler}\n"
                         "Nach Prüfung von Guthaben und Verbindung neu starten. Erledigte Antworten bleiben gespeichert.")

    # Ergebniszeile: zuerst alle Spalten leer, dann die Felder aus beantworte() und die Kennung
    # der Antwort eintragen
    zeile = {}
    for spalte in SPALTEN:
        zeile[spalte] = ""
    zeile.update(felder)
    zeile["zeitpunkt"] = datetime.now().isoformat(timespec="seconds")
    zeile["lauf"] = args.lauf
    zeile["frage_id"] = frage["frage_id"]
    zeile["typ"] = frage["typ"]
    zeile["variante"] = variante
    zeile["frage"] = frage["frage"]
    H.schreibe_zeile(datei, SPALTEN, zeile)   # sofort speichern

    # Fortschritt im Terminal anzeigen, mit Hinweis, falls der Kontext gekürzt wurde. Das ist nur
    # eine Anzeige, die Zeile ist oben schon gespeichert. :6, :13 und :14 füllen auf diese Breite
    # auf, :6.1f zeigt die Dauer mit einer Nachkommastelle.
    if zeile["kontext_gekuerzt"] == "ja":
        hinweis = " (Kontext gekürzt)"
    else:
        hinweis = ""
    dauer = time.time() - start
    print(f"[{nr}/{len(offen)}] {frage['frage_id']:6} {variante:13} {zeile['status']:14}"
          f"{dauer:6.1f} s{hinweis}")

treiber.close()
print(f"\nFertig. Ergebnisse in {datei.relative_to(E.PROJEKT)}")
