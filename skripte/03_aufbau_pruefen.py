"""
Schritt 3: Prüft, ob der Wissensgraph vollständig und korrekt aufgebaut ist.
Schreibt das Ergebnis zusätzlich nach ergebnisse/aufbau_pruefung_<datum>.txt (Beleg für die Methodik).

Geprüft werden:
  1.  Umfang: 15 Fondsgesellschaften, 6 Unternehmen, 85 Beteiligungen (Werte aus einstellungen.py)
  1b. Stichtag der Beteiligungen als Datum gespeichert
  2.  Abschnitte je Unternehmen und Kapitel (zur Kontrolle der Zerlegung)
  3.  Abschnitte ohne Embedding oder ohne Unternehmen
  4.  Vektorindex vorhanden und eine Beispielsuche
Ändert nichts in der Datenbank.
Ausführen im Projektordner:  python skripte/03_aufbau_pruefen.py
"""
# Standardbibliothek: Datum und installierte Paketversionen
from datetime import date
from importlib.metadata import version

# OpenAI: Embedding für die Beispielsuche in Prüfung 4
from openai import OpenAI

# Eigene Module: Einstellungen und Verbindung zu Neo4j
import einstellungen as E
from verbindung import neo4j_treiber

# --- Verbindung und Hilfsfunktionen ---------------------------------------------------------

treiber = neo4j_treiber()
zeilen = []   # alles für die Protokolldatei
fehler = []   # gefundene Abweichungen


def notiere(text):
    """Gibt eine Zeile im Terminal aus und merkt sie für die Protokolldatei vor."""
    print(text)
    zeilen.append(text)


def wert(abfrage, **p):
    """Führt eine Cypher-Abfrage aus und gibt die Ergebniszeilen (records) zurück.
    **p nimmt die Parameter der Abfrage an, z. B. n=E.VEKTORINDEX, und reicht sie weiter."""
    ergebnis = treiber.execute_query(abfrage, **p)
    return ergebnis.records


# --- Prüfungen 1 bis 4 ----------------------------------------------------------------------

# Kopf des Protokolls: Datum, Herkunft und Zweck der Datei, Paketversionen und Version von Neo4j
notiere(f"Prüfung des Wissensgraphen vom {date.today().strftime('%d.%m.%Y')}")
notiere("Erstellt von skripte/03_aufbau_pruefen.py. Das Skript liest den Graphen in Neo4j und ändert nichts.")
notiere("Zweck: Beleg, dass der Graph vollständig und korrekt aufgebaut ist (Umfang, Stichtag, "
        "Abschnitte je Kapitel, Embeddings, Vektorindex, Beispielsuche).")
# Je Paket Name und installierte Version, z. B. "neo4j 6.4.1", durch Kommas getrennt
pakete = []
for paket in ["neo4j-graphrag", "neo4j", "openai", "pypdf"]:
    pakete.append(f"{paket} {version(paket)}")
notiere("Pakete: " + ", ".join(pakete))
neo4j_version = wert("CALL dbms.components() YIELD versions RETURN versions[0] AS v")[0]["v"]
notiere(f"Neo4j-Version: {neo4j_version}")

# 1. Umfang
# Zählt nacheinander Fondsgesellschaften, Unternehmen, Beteiligungen und Abschnitte.
# WITH reicht die bisherigen Zählungen an den nächsten MATCH weiter.
umfang = wert("""
    MATCH (m:AssetManager) WITH count(m) AS fonds
    MATCH (c:Company) WITH fonds, count(c) AS unternehmen
    MATCH ()-[o:OWNS]->() WITH fonds, unternehmen, count(o) AS beteiligungen
    MATCH (ch:Chunk) RETURN fonds, unternehmen, beteiligungen, count(ch) AS abschnitte
""")[0]
notiere(f"\nUmfang: {umfang.data()}")
# Vergleich mit den erwarteten Werten aus einstellungen.py
for feld, soll in [("fonds", E.ERWARTET_FONDS), ("unternehmen", E.ERWARTET_UNTERNEHMEN),
                   ("beteiligungen", E.ERWARTET_BETEILIGUNGEN)]:
    if umfang[feld] != soll:
        fehler.append(f"{feld}: {umfang[feld]} statt {soll}")

# 1b. Stichtag der Beteiligungen als Datum gespeichert
# valueType() nennt den Datentyp einer Eigenschaft. Gezählt wird, wie viele Stichtage den Typ
# DATE haben. Dazu alle vorkommenden Stichtage als Text (erwartet: nur 2023-09-30).
stichtag = wert("""
    MATCH ()-[o:OWNS]->()
    RETURN count(o) AS n, count(CASE WHEN valueType(o.reportDate) STARTS WITH 'DATE' THEN 1 END) AS als_datum,
           collect(DISTINCT toString(o.reportDate)) AS werte
""")[0]
notiere(f"Stichtag: {stichtag['als_datum']} von {stichtag['n']} Beteiligungen als Datum, Werte: {stichtag['werte']}")
if stichtag["als_datum"] != stichtag["n"]:
    fehler.append("Stichtag nicht bei allen Beteiligungen als Datum gespeichert")

# 2. Abschnitte je Unternehmen und Kapitel
# Je Unternehmen und Kapitel: Anzahl der Abschnitte und Länge des längsten Abschnitts.
# Damit lässt sich prüfen, ob jedes Kapitel geladen wurde und die Obergrenze MAX_ZEICHEN gilt.
notiere("\nAbschnitte je Unternehmen und Kapitel:")
for z in wert("""
    MATCH (ch:Chunk)-[:PART_OF]->(c:Company)
    RETURN c.ticker AS ticker, ch.section AS kapitel, count(ch) AS n,
           max(size(ch.text)) AS max_zeichen
    ORDER BY ticker, kapitel
"""):
    notiere(f"  {z['ticker']:5} {z['kapitel']:70} {z['n']:4}  (max. {z['max_zeichen']} Zeichen)")

# 3. Fehlende Embeddings oder Verknüpfungen
# Ein Abschnitt ohne Embedding wird von der Vektorsuche nie gefunden. Ein Abschnitt ohne
# Unternehmen fehlt im Kontext von GraphRAG, weil RETRIEVAL_QUERY über PART_OF zum Unternehmen geht.
ohne_embedding = wert("MATCH (ch:Chunk) WHERE ch.embedding IS NULL RETURN count(ch) AS n")[0]["n"]
ohne_firma = wert("MATCH (ch:Chunk) WHERE NOT (ch)-[:PART_OF]->(:Company) RETURN count(ch) AS n")[0]["n"]
notiere(f"\nAbschnitte ohne Embedding: {ohne_embedding}, ohne Unternehmen: {ohne_firma}")
if ohne_embedding or ohne_firma:
    fehler.append("Abschnitte ohne Embedding oder ohne Unternehmen")

# 4. Vektorindex und Stichprobe einer Vektorsuche
# Der Index muss den Zustand ONLINE haben, sonst findet die Vektorsuche nichts.
index = wert("SHOW VECTOR INDEXES YIELD name, state WHERE name = $n RETURN state", n=E.VEKTORINDEX)
# Ohne Index ist die Ergebnisliste leer
if index:
    zustand = index[0]["state"]
else:
    zustand = "FEHLT"
notiere(f"Vektorindex '{E.VEKTORINDEX}': {zustand}")
if not index or index[0]["state"] != "ONLINE":
    fehler.append("Vektorindex fehlt oder ist nicht ONLINE")
else:
    # Beispielsuche: Embedding einer Frage erzeugen und die 3 ähnlichsten Abschnitte holen.
    # Erwartet werden Abschnitte von PG&E (Ticker PCG), meist aus Item 1A Risk Factors.
    frage = "What risks does PG&E describe related to wildfires?"
    antwort = OpenAI().embeddings.create(model=E.EMBEDDING_MODELL, input=frage)
    vektor = antwort.data[0].embedding   # Zahlenreihe der Frage
    # Die Suche ist so aufgebaut wie die Vektorsuche von neo4j-graphrag im Experiment.
    # CYPHER 25 wählt die Version der Abfragesprache, in der es SEARCH gibt. SEARCH sucht im
    # Vektorindex die 3 Abschnitte, deren Embedding dem der Frage am ähnlichsten ist, SCORE AS
    # score liefert die Ähnlichkeit. Wie bei neo4j-graphrag steht der Name des Index direkt in
    # der Abfrage (zwischen Backticks).
    treffer = wert(f"""CYPHER 25
        MATCH (node:Chunk)
        SEARCH node IN (VECTOR INDEX `{E.VEKTORINDEX}` FOR $vektor LIMIT 3) SCORE AS score
        WITH node, score ORDER BY score DESC
        MATCH (node)-[:PART_OF]->(c:Company)
        RETURN c.ticker AS ticker, node.section AS kapitel, round(score, 3) AS score
    """, vektor=vektor)
    notiere(f"\nStichprobe Vektorsuche: '{frage}'")
    for t in treffer:
        notiere(f"  {t['ticker']:5} {t['kapitel']:45} Score {t['score']}")

# --- Ergebnis und Protokolldatei ------------------------------------------------------------

if fehler:
    notiere("\nERGEBNIS: FEHLER: " + "; ".join(fehler))
else:
    notiere("\nERGEBNIS: alles in Ordnung")
treiber.close()

# Protokoll als Textdatei speichern, ein Protokoll je Tag
E.ERGEBNISSE.mkdir(exist_ok=True)
datei = E.ERGEBNISSE / f"aufbau_pruefung_{date.today().strftime('%Y-%m-%d')}.txt"
datei.write_text("\n".join(zeilen) + "\n", encoding="utf-8")
print(f"\nGespeichert in {datei.relative_to(E.PROJEKT)}")
