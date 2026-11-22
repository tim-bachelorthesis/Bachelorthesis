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
# Standardbibliothek: Zeitstempel und installierte Paketversionen
from datetime import datetime
from importlib.metadata import version

# Aus neo4j-graphrag: Embedding der Frage, Retriever von GraphRAG und Abruf des Graphschemas
from neo4j_graphrag.embeddings import OpenAIEmbeddings
from neo4j_graphrag.retrievers import VectorCypherRetriever
from neo4j_graphrag.schema import get_schema

# Eigene Module: Einstellungen, Hilfsfunktionen und Verbindung zu Neo4j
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

# Verbindung zu Neo4j, Embedding-Modell und Retriever, aufgebaut wie in 07_experiment.py
treiber = neo4j_treiber()
embedder = OpenAIEmbeddings(model=E.EMBEDDING_MODELL)
retriever = VectorCypherRetriever(treiber, E.VEKTORINDEX, E.RETRIEVAL_QUERY, embedder)
# Merkt sich die vollständige Abfrage, die neo4j-graphrag an Neo4j schickt (Vektorsuche plus RETRIEVAL_QUERY)
abfrage_merker = H.AbfrageMerker("neo4j_graphrag.retrievers.vector", "VectorCypherRetriever Cypher query: ")

# Sollwert: Zahl der Beteiligungen je Unternehmen im Graphen
ergebnis = treiber.execute_query(
    "MATCH (:AssetManager)-[o:OWNS]->(c:Company) RETURN c.ticker AS ticker, count(o) AS n")
# Ergebnis als Dictionary, z. B. BETEILIGUNGEN["AAPL"] -> 15. records sind die Ergebniszeilen.
BETEILIGUNGEN = {}
for z in ergebnis.records:
    BETEILIGUNGEN[z["ticker"]] = z["n"]

# --- Schritt 2: Testfragen durchlaufen ------------------------------------------------------

# protokoll sammelt die Zeilen der Zusammenfassung, kontexte den vollen Kontext je Testfrage
protokoll = []
kontexte = []


def notiere(text):
    """Zeigt eine Zeile im Terminal und merkt sie für die Protokolldatei."""
    print(text)
    protokoll.append(text)


notiere(f"Test der retrieval_query vom {datetime.now().strftime('%d.%m.%Y %H:%M')}")
notiere(f"neo4j-graphrag {version('neo4j-graphrag')}, top_k = {E.TOP_K}, Embedding {E.EMBEDDING_MODELL}")

for frage in H.lies_fragenkatalog(E.FRAGENKATALOG_TEST):
    # Vektorsuche und RETRIEVAL_QUERY ausführen, ohne Sprachmodell. records sind die Datensätze aus Neo4j.
    datensaetze = retriever.get_search_results(query_text=frage["frage"], top_k=E.TOP_K).records
    # Kontext wie bei GraphRAG: jeder Datensatz als Text, ein Datensatz pro Zeile
    formatierer = retriever.get_result_formatter()
    texte = []
    for d in datensaetze:
        texte.append(formatierer(d).content)
    kontext = "\n".join(texte)

    # Je Datensatz ein Unternehmen: Zahl der gefundenen Abschnitte und der Beteiligungen,
    # z. B. gefunden["PCG"] -> (5, 15)
    gefunden = {}
    for d in datensaetze:
        gefunden[d["ticker"]] = (len(d["chunks"]), len(d["holdings"]))
    # Unternehmen, die für die Frage im Kontext stehen müssen. get() liefert [], wenn die Frage
    # nicht in NOETIGE_UNTERNEHMEN steht.
    noetig = NOETIGE_UNTERNEHMEN.get(frage["frage_id"], [])
    # Nötige Unternehmen, die im Kontext fehlen
    fehlt = []
    for ticker in noetig:
        if ticker not in gefunden:
            fehlt.append(ticker)

    notiere(f"\n{frage['frage_id']} ({frage['typ']}): {frage['frage']}")
    # Länge mit Punkt als Tausendertrenner, z. B. 9.251 ({:,} setzt Kommas, replace macht Punkte daraus)
    laenge = f"{len(kontext):,}".replace(",", ".")
    notiere(f"   {len(datensaetze)} Datensätze, {laenge} Zeichen")
    for ticker in gefunden:
        abschnitte = gefunden[ticker][0]
        beteiligungen = gefunden[ticker][1]
        notiere(f"   {ticker:5} {abschnitte} Abschnitte, {beteiligungen} von {BETEILIGUNGEN[ticker]} Beteiligungen")
    if fehlt:
        notiere("   alle nötigen Unternehmen im Kontext: nein, es fehlt " + ", ".join(fehlt))
    else:
        notiere("   alle nötigen Unternehmen im Kontext: ja")
    kontexte.append(f"\n===== {frage['frage_id']} =====\n{kontext}")

# --- Schritt 3: Protokoll schreiben ---------------------------------------------------------

schema = get_schema(treiber)   # dasselbe Schema, das Text2CypherRetriever automatisch abruft
treiber.close()

# Protokolldatei: Zusammenfassung, dann Abfrage, Graphschema und Kontexte, getrennt durch Linien
trenner = "\n\n" + "=" * 80 + "\n"
uhrzeit = datetime.now().strftime("%Y-%m-%d_%H%M")   # z. B. 2026-11-18_1430
datei = E.ERGEBNISSE / "tests" / f"abfrage_test_{uhrzeit}.txt"
datei.parent.mkdir(parents=True, exist_ok=True)
inhalt = "\n".join(protokoll)
inhalt = inhalt + trenner + "ABFRAGE, DIE NEO4J-GRAPHRAG AN NEO4J SCHICKT\n\n" + abfrage_merker.abfrage
inhalt = inhalt + trenner + "GRAPHSCHEMA FÜR TEXT-TO-CYPHER\n\n" + schema
inhalt = inhalt + trenner + "KONTEXT JE TESTFRAGE (so bekommt ihn das Sprachmodell)\n" + "\n".join(kontexte) + "\n"
datei.write_text(inhalt, encoding="utf-8")
print(f"\nGespeichert in {datei.relative_to(E.PROJEKT)}")
