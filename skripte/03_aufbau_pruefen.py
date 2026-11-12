"""
Schritt 3: Prüft, ob der Wissensgraph vollständig und korrekt aufgebaut ist.
Schreibt das Ergebnis zusätzlich nach ergebnisse/aufbau_pruefung_<datum>.txt (Beleg für die Methodik).

Ausführen im Projektordner:  python skripte/03_aufbau_pruefen.py
"""
from datetime import date
from importlib.metadata import version

from openai import OpenAI

import einstellungen as E
from verbindung import neo4j_treiber

treiber = neo4j_treiber()
zeilen, fehler = [], []


def notiere(text):
    print(text)
    zeilen.append(text)


def wert(abfrage, **p):
    ergebnis, _, _ = treiber.execute_query(abfrage, **p)
    return ergebnis


notiere(f"Pruefung des Wissensgraphen vom {date.today():%d.%m.%Y}")
notiere("Pakete: " + ", ".join(f"{p} {version(p)}" for p in ["neo4j-graphrag", "neo4j", "openai", "pypdf"]))
notiere(f"Neo4j-Version: {wert('CALL dbms.components() YIELD versions RETURN versions[0] AS v')[0]['v']}")

# 1. Umfang
umfang = wert("""
    MATCH (m:AssetManager) WITH count(m) AS fonds
    MATCH (c:Company) WITH fonds, count(c) AS unternehmen
    MATCH ()-[o:OWNS]->() WITH fonds, unternehmen, count(o) AS beteiligungen
    MATCH (ch:Chunk) RETURN fonds, unternehmen, beteiligungen, count(ch) AS abschnitte
""")[0]
notiere(f"\nUmfang: {umfang.data()}")
for feld, soll in [("fonds", E.ERWARTET_FONDS), ("unternehmen", E.ERWARTET_UNTERNEHMEN),
                   ("beteiligungen", E.ERWARTET_BETEILIGUNGEN)]:
    if umfang[feld] != soll:
        fehler.append(f"{feld}: {umfang[feld]} statt {soll}")

# 1b. Stichtag der Beteiligungen als Datum gespeichert
stichtag = wert("""
    MATCH ()-[o:OWNS]->()
    RETURN count(o) AS n, count(CASE WHEN valueType(o.reportDate) STARTS WITH 'DATE' THEN 1 END) AS als_datum,
           collect(DISTINCT toString(o.reportDate)) AS werte
""")[0]
notiere(f"Stichtag: {stichtag['als_datum']} von {stichtag['n']} Beteiligungen als Datum, Werte: {stichtag['werte']}")
if stichtag["als_datum"] != stichtag["n"]:
    fehler.append("Stichtag nicht bei allen Beteiligungen als Datum gespeichert")

# 2. Abschnitte je Unternehmen und Kapitel
notiere("\nAbschnitte je Unternehmen und Kapitel:")
for z in wert("""
    MATCH (ch:Chunk)-[:PART_OF]->(c:Company)
    RETURN c.ticker AS ticker, ch.section AS kapitel, count(ch) AS n,
           max(size(ch.text)) AS max_zeichen
    ORDER BY ticker, kapitel
"""):
    notiere(f"  {z['ticker']:5} {z['kapitel']:70} {z['n']:4}  (max. {z['max_zeichen']} Zeichen)")

# 3. Fehlende Embeddings oder Verknüpfungen
ohne_embedding = wert("MATCH (ch:Chunk) WHERE ch.embedding IS NULL RETURN count(ch) AS n")[0]["n"]
ohne_firma = wert("MATCH (ch:Chunk) WHERE NOT (ch)-[:PART_OF]->(:Company) RETURN count(ch) AS n")[0]["n"]
notiere(f"\nAbschnitte ohne Embedding: {ohne_embedding}, ohne Unternehmen: {ohne_firma}")
if ohne_embedding or ohne_firma:
    fehler.append("Abschnitte ohne Embedding oder ohne Unternehmen")

# 4. Vektorindex und Stichprobe einer Vektorsuche
index = wert("SHOW VECTOR INDEXES YIELD name, state WHERE name = $n RETURN state", n=E.VEKTORINDEX)
notiere(f"Vektorindex '{E.VEKTORINDEX}': {index[0]['state'] if index else 'FEHLT'}")
if not index or index[0]["state"] != "ONLINE":
    fehler.append("Vektorindex fehlt oder ist nicht ONLINE")
else:
    frage = "What risks does PG&E describe related to wildfires?"
    vektor = OpenAI().embeddings.create(model=E.EMBEDDING_MODELL, input=frage).data[0].embedding
    treffer = wert("""
        CALL db.index.vector.queryNodes($index, 3, $vektor) YIELD node, score
        MATCH (node)-[:PART_OF]->(c:Company)
        RETURN c.ticker AS ticker, node.section AS kapitel, round(score, 3) AS score
    """, index=E.VEKTORINDEX, vektor=vektor)
    notiere(f"\nStichprobe Vektorsuche: '{frage}'")
    for t in treffer:
        notiere(f"  {t['ticker']:5} {t['kapitel']:45} Score {t['score']}")

notiere("\nERGEBNIS: " + ("alles in Ordnung" if not fehler else "FEHLER: " + "; ".join(fehler)))
treiber.close()

E.ERGEBNISSE.mkdir(exist_ok=True)
datei = E.ERGEBNISSE / f"aufbau_pruefung_{date.today():%Y-%m-%d}.txt"
datei.write_text("\n".join(zeilen) + "\n", encoding="utf-8")
print(f"\nGespeichert in {datei.relative_to(E.PROJEKT)}")
