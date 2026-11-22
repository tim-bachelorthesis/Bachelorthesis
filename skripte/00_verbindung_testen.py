"""
Schritt 0: Prüft die Verbindung zu Neo4j und zu OpenAI, bevor etwas geladen wird.

Kostet praktisch nichts (ein Embedding für das Wort "Test") und ändert nichts in der Datenbank.
Ausführen im Projektordner:  python skripte/00_verbindung_testen.py
"""
import os

from openai import OpenAI

import einstellungen as E
from verbindung import neo4j_treiber

# --- Neo4j ----------------------------------------------------------------------------------

treiber = neo4j_treiber()
# APOC ist eine Erweiterung von Neo4j, die neo4j-graphrag z. B. zum Auslesen des Graphschemas braucht.
# Fehlt sie, scheitert diese Abfrage.
# records sind die Ergebniszeilen einer Abfrage, [0] ist die erste Zeile, ["v"] ihre Spalte v.
apoc = treiber.execute_query("RETURN apoc.version() AS v").records[0]["v"]
# Anzahl aller Knoten: 0 vor dem ersten Laden, danach Fondsgesellschaften, Unternehmen und Abschnitte
knoten = treiber.execute_query("MATCH (n) RETURN count(n) AS n").records[0]["n"]
print(f"Neo4j: Verbindung steht, APOC {apoc}, {knoten} Knoten in der Datenbank")
treiber.close()

# --- OpenAI ---------------------------------------------------------------------------------

# Ein Embedding für ein einzelnes Wort prüft Schlüssel und Modellname. Die Zahl der Dimensionen
# muss zu EMBEDDING_DIMENSIONEN in einstellungen.py passen (1536 bei text-embedding-3-small).
client = OpenAI()   # Verbindung zur OpenAI-API, der Schlüssel kommt aus der .env
antwort = client.embeddings.create(model=E.EMBEDDING_MODELL, input="Test")
# data[0].embedding ist die Zahlenreihe des ersten (hier einzigen) Texts
dimensionen = len(antwort.data[0].embedding)
print(f"OpenAI: Verbindung steht, Embedding mit {dimensionen} Dimensionen")

# --- Google (Bewerter) ----------------------------------------------------------------------

# Nur ein Hinweis: Der Schlüssel wird erst für 08_bewertung.py gebraucht
if not os.environ.get("GOOGLE_API_KEY"):
    print("Hinweis: GOOGLE_API_KEY (Gemini, Bewerter) ist noch nicht in der .env eingetragen.")
