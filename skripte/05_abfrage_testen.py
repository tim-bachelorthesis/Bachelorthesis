"""
Prüft die Abfrage, die GraphRAG nach der Vektorsuche ausführt (RETRIEVAL_QUERY), mit den
Testfragen. Für jede Frage zeigt das Skript, welche Unternehmen im Kontext ankommen und ob
alle Beteiligungen dieser Unternehmen dabei sind. Ein Sprachmodell wird nicht aufgerufen,
nur das Embedding der Frage wird berechnet.

Das Protokoll enthält außerdem:
  - die vollständige Abfrage, die neo4j-graphrag an Neo4j schickt
  - das Graphschema, das Text-to-Cypher automatisch abruft
  - den Kontext jeder Testfrage, so wie ihn das Sprachmodell bekommt

Aufruf im Projektordner:  python skripte/05_abfrage_testen.py
Ergebnis: ergebnisse/tests/abfrage_test_<Datum>.txt
"""
from datetime import datetime
from importlib.metadata import version

from neo4j_graphrag.embeddings import OpenAIEmbeddings
from neo4j_graphrag.retrievers import VectorCypherRetriever
from neo4j_graphrag.schema import get_schema

import einstellungen as E
import experiment_hilfen as H
from verbindung import neo4j_treiber   # lädt auch die Zugangsdaten aus der .env

# Unternehmen, die für eine vollständige Antwort auf die Testfragen im Kontext stehen müssen
NOETIGE_UNTERNEHMEN = {
    "T1": ["PYPL"],
    "T2": ["NVDA"],
    "T3": ["AAPL", "AMZN", "MSFT", "NVDA", "PCG", "PYPL"],
    "T4": ["AAPL", "PCG"],
    "T5": ["PCG"],
}

# --- Schritt 1: Verbindung und Retriever aufbauen ------------------------------------------

treiber = neo4j_treiber()
embedder = OpenAIEmbeddings(model=E.EMBEDDING_MODELL)
retriever = VectorCypherRetriever(treiber, E.VEKTORINDEX, E.RETRIEVAL_QUERY, embedder)
# Merkt sich die vollständige Abfrage, die neo4j-graphrag an Neo4j schickt (Vektorsuche plus RETRIEVAL_QUERY)
abfrage_merker = H.AbfrageMerker("neo4j_graphrag.retrievers.vector", "VectorCypherRetriever Cypher query: ")

# Sollwert: Zahl der Beteiligungen je Unternehmen im Graphen
zeilen, _, _ = treiber.execute_query(
    "MATCH (:AssetManager)-[o:OWNS]->(c:Company) RETURN c.ticker AS ticker, count(o) AS n")
BETEILIGUNGEN = {z["ticker"]: z["n"] for z in zeilen}

# --- Schritt 2: Testfragen durchlaufen ------------------------------------------------------

protokoll, kontexte = [], []


def notiere(text):
    print(text)
    protokoll.append(text)


notiere(f"Test der retrieval_query vom {datetime.now():%d.%m.%Y %H:%M}")
notiere(f"neo4j-graphrag {version('neo4j-graphrag')}, top_k = {E.TOP_K}, Embedding {E.EMBEDDING_MODELL}")

for frage in H.lies_fragenkatalog(E.FRAGENKATALOG_TEST):
    datensaetze = retriever.get_search_results(query_text=frage["frage"], top_k=E.TOP_K).records
    # Kontext wie bei GraphRAG: jeder Datensatz als Text, ein Datensatz pro Zeile
    formatierer = retriever.get_result_formatter()
    kontext = "\n".join(formatierer(d).content for d in datensaetze)

    # Je Datensatz ein Unternehmen: Zahl der gefundenen Abschnitte und der Beteiligungen
    gefunden = {d["ticker"]: (len(d["chunks"]), len(d["holdings"])) for d in datensaetze}
    noetig = NOETIGE_UNTERNEHMEN.get(frage["frage_id"], [])
    fehlt = [t for t in noetig if t not in gefunden]

    notiere(f"\n{frage['frage_id']} ({frage['typ']}): {frage['frage']}")
    notiere(f"   {len(datensaetze)} Datensätze, {len(kontext):,} Zeichen".replace(",", "."))
    for ticker, (abschnitte, beteiligungen) in gefunden.items():
        notiere(f"   {ticker:5} {abschnitte} Abschnitte, {beteiligungen} von {BETEILIGUNGEN[ticker]} Beteiligungen")
    notiere("   alle nötigen Unternehmen im Kontext: " + ("ja" if not fehlt else "nein, es fehlt " + ", ".join(fehlt)))
    kontexte.append(f"\n===== {frage['frage_id']} =====\n{kontext}")

# --- Schritt 3: Protokoll schreiben ---------------------------------------------------------

schema = get_schema(treiber)   # dasselbe Schema, das Text2CypherRetriever automatisch abruft
treiber.close()

trenner = "\n\n" + "=" * 80 + "\n"
datei = E.ERGEBNISSE / "tests" / f"abfrage_test_{datetime.now():%Y-%m-%d_%H%M}.txt"
datei.parent.mkdir(parents=True, exist_ok=True)
datei.write_text(
    "\n".join(protokoll)
    + trenner + "ABFRAGE, DIE NEO4J-GRAPHRAG AN NEO4J SCHICKT\n\n" + abfrage_merker.abfrage
    + trenner + "GRAPHSCHEMA FÜR TEXT-TO-CYPHER\n\n" + schema
    + trenner + "KONTEXT JE TESTFRAGE (so bekommt ihn das Sprachmodell)\n" + "\n".join(kontexte) + "\n",
    encoding="utf-8")
print(f"\nGespeichert in {datei.relative_to(E.PROJEKT)}")
