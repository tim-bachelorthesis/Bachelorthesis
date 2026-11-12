"""
Schritt 0: Prüft die Verbindung zu Neo4j und zu OpenAI, bevor etwas geladen wird.

Ausführen im Projektordner:  python skripte/00_verbindung_testen.py
"""
import os

from openai import OpenAI

import einstellungen as E
from verbindung import neo4j_treiber

treiber = neo4j_treiber()
apoc, _, _ = treiber.execute_query("RETURN apoc.version() AS v")
knoten, _, _ = treiber.execute_query("MATCH (n) RETURN count(n) AS n")
print(f"Neo4j: Verbindung steht, APOC {apoc[0]['v']}, {knoten[0]['n']} Knoten in der Datenbank")
treiber.close()

antwort = OpenAI().embeddings.create(model=E.EMBEDDING_MODELL, input="Test")
print(f"OpenAI: Verbindung steht, Embedding mit {len(antwort.data[0].embedding)} Dimensionen")

if not os.environ.get("GOOGLE_API_KEY"):
    print("Hinweis: GOOGLE_API_KEY (Gemini, Bewerter) ist noch nicht in der .env eingetragen.")
