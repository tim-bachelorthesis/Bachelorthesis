"""
Schritt 2: Zerlegt die 6 Jahresberichte (Form 10-K) in Textabschnitte, erzeugt Embeddings
und speichert alles in Neo4j.

Ein Embedding ist eine lange Zahlenreihe (hier 1536 Zahlen), die den Inhalt eines Textes
beschreibt. Texte mit ähnlichem Inhalt haben ähnliche Zahlenreihen. Darauf beruht die
Vektorsuche von GraphRAG: Die Frage bekommt ebenfalls ein Embedding, und gesucht werden die
Abschnitte mit den ähnlichsten Zahlenreihen.

Graph:  (:Chunk)-[:PART_OF]->(:Company),  Vektorindex 'chunk_embeddings'
Voraussetzung: Schritt 1 ist gelaufen (die Company-Knoten existieren).
Kosten: ca. 1.200 Abschnitte mit text-embedding-3-small, deutlich unter 0,10 USD.
Ein erneuter Lauf löscht zuerst alle vorhandenen Abschnitte und legt sie mit neu erzeugten
Embeddings wieder an.
Ausführen im Projektordner:  python skripte/02_berichte_laden.py
"""
from openai import OpenAI
from neo4j_graphrag.indexes import create_vector_index

import einstellungen as E
from verbindung import neo4j_treiber
from zerlegung import alle_abschnitte

# --- Schritt 1: Voraussetzung prüfen und Berichte zerlegen ----------------------------------

treiber = neo4j_treiber()
# Die Abschnitte werden an die Unternehmen gehängt. Ohne die 6 Unternehmen aus Schritt 1 geht das nicht.
# records[0] ist die einzige Ergebniszeile, ["n"] ihre Spalte n
anzahl = treiber.execute_query("MATCH (c:Company) RETURN count(c) AS n").records[0]["n"]
if anzahl != E.ERWARTET_UNTERNEHMEN:
    raise SystemExit("Abbruch: Erst Schritt 1 (01_beteiligungen_laden.py) ausfuehren.")

# Liste aller Abschnitte, je Abschnitt ein Dictionary mit id, ticker, nr, section, source und text
# (Zerlegung in zerlegung.py)
abschnitte = alle_abschnitte()
print(f"{len(abschnitte)} Abschnitte aus den Jahresberichten erzeugt")

# --- Schritt 2: Datenbank vorbereiten -------------------------------------------------------

# Vorhandene Abschnitte entfernen, damit ein erneuter Lauf keine Dubletten erzeugt.
# DETACH DELETE löscht jeden Abschnitt zusammen mit seiner Beziehung PART_OF.
treiber.execute_query("MATCH (ch:Chunk) DETACH DELETE ch")
# Jede Abschnitts-ID (z. B. "PCG-0222") darf es nur einmal geben
treiber.execute_query("CREATE CONSTRAINT chunk_id IF NOT EXISTS FOR (ch:Chunk) REQUIRE ch.id IS UNIQUE")
# Der Vektorindex macht die Ähnlichkeitssuche über die Embeddings schnell. Er gilt für die
# Eigenschaft "embedding" aller Chunk-Knoten. Ähnlichkeit wird als Kosinus-Ähnlichkeit gemessen.
create_vector_index(treiber, E.VEKTORINDEX, label="Chunk", embedding_property="embedding",
                    dimensions=E.EMBEDDING_DIMENSIONEN, similarity_fn="cosine")

# --- Schritt 3: Embeddings erzeugen und Abschnitte speichern --------------------------------

client = OpenAI()
# Die Abschnitte werden in Stapeln von EMBEDDING_STAPEL (100) verarbeitet: ein API-Aufruf je
# Stapel statt je Abschnitt. start läuft 0, 100, 200, ...
for start in range(0, len(abschnitte), E.EMBEDDING_STAPEL):
    stapel = abschnitte[start:start + E.EMBEDDING_STAPEL]   # die nächsten bis zu 100 Abschnitte
    # Ein Aufruf liefert die Embeddings für alle Texte des Stapels, in derselben Reihenfolge
    texte = []
    for a in stapel:
        texte.append(a["text"])
    antwort = client.embeddings.create(model=E.EMBEDDING_MODELL, input=texte)
    # Das i-te Embedding der Antwort gehört zum i-ten Abschnitt des Stapels
    for i in range(len(stapel)):
        stapel[i]["embedding"] = antwort.data[i].embedding
    # Für jeden Abschnitt des Stapels: das zugehörige Unternehmen über den Ticker suchen (MATCH),
    # einen Chunk-Knoten mit Text, Kapitel, Quelle und Embedding anlegen (CREATE) und ihn mit der
    # Beziehung PART_OF an das Unternehmen hängen.
    treiber.execute_query(
        """
        UNWIND $stapel AS a
        MATCH (c:Company {ticker: a.ticker})
        CREATE (ch:Chunk {id: a.id, nr: a.nr, text: a.text, section: a.section,
                          source: a.source, embedding: a.embedding})
        CREATE (ch)-[:PART_OF]->(c)
        """,
        stapel=stapel,
    )
    # Fortschritt in derselben Terminalzeile (end="\r" springt an den Zeilenanfang zurück)
    # Zahl der bisher gespeicherten Abschnitte, beim letzten Stapel höchstens alle Abschnitte
    gespeichert = start + E.EMBEDDING_STAPEL
    if gespeichert > len(abschnitte):
        gespeichert = len(abschnitte)
    print(f"{gespeichert} von {len(abschnitte)} gespeichert", end="\r")

print(f"\nFertig: {len(abschnitte)} Abschnitte mit Embeddings ({E.EMBEDDING_MODELL}) gespeichert")
treiber.close()
