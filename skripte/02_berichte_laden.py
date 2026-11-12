"""
Schritt 2: Zerlegt die 6 Jahresberichte (Form 10-K) in Textabschnitte, erzeugt Embeddings
und speichert alles in Neo4j.

Graph:  (:Chunk)-[:PART_OF]->(:Company),  Vektorindex 'chunk_embeddings'
Voraussetzung: Schritt 1 ist gelaufen (die Company-Knoten existieren).
Kosten: ca. 1.200 Abschnitte mit text-embedding-3-small, deutlich unter 0,10 USD.
Ausführen im Projektordner:  python skripte/02_berichte_laden.py
"""
from openai import OpenAI
from neo4j_graphrag.indexes import create_vector_index

import einstellungen as E
from verbindung import neo4j_treiber
from zerlegung import alle_abschnitte

treiber = neo4j_treiber()
anzahl, _, _ = treiber.execute_query("MATCH (c:Company) RETURN count(c) AS n")
if anzahl[0]["n"] != E.ERWARTET_UNTERNEHMEN:
    raise SystemExit("Abbruch: Erst Schritt 1 (01_beteiligungen_laden.py) ausfuehren.")

abschnitte = alle_abschnitte()
print(f"{len(abschnitte)} Abschnitte aus den Jahresberichten erzeugt")

# Vorhandene Abschnitte entfernen, damit ein erneuter Lauf keine Dubletten erzeugt
treiber.execute_query("MATCH (ch:Chunk) DETACH DELETE ch")
treiber.execute_query("CREATE CONSTRAINT chunk_id IF NOT EXISTS FOR (ch:Chunk) REQUIRE ch.id IS UNIQUE")
create_vector_index(treiber, E.VEKTORINDEX, label="Chunk", embedding_property="embedding",
                    dimensions=E.EMBEDDING_DIMENSIONEN, similarity_fn="cosine")

client = OpenAI()
for start in range(0, len(abschnitte), E.EMBEDDING_STAPEL):
    stapel = abschnitte[start:start + E.EMBEDDING_STAPEL]
    antwort = client.embeddings.create(model=E.EMBEDDING_MODELL, input=[a["text"] for a in stapel])
    for a, e in zip(stapel, antwort.data):
        a["embedding"] = e.embedding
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
    print(f"{min(start + E.EMBEDDING_STAPEL, len(abschnitte))} von {len(abschnitte)} gespeichert", end="\r")

print(f"\nFertig: {len(abschnitte)} Abschnitte mit Embeddings ({E.EMBEDDING_MODELL}) gespeichert")
treiber.close()
