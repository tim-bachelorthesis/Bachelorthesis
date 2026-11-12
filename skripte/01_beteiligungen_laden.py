"""
Schritt 1: Lädt Unternehmen, Fondsgesellschaften und Beteiligungen (Form 13F) in Neo4j.

Graph:  (:AssetManager)-[:OWNS]->(:Company)
Ausführen im Projektordner:  python skripte/01_beteiligungen_laden.py
"""
import csv
from datetime import datetime

import einstellungen as E
from verbindung import neo4j_treiber
from zerlegung import zuordnung

with open(E.BETEILIGUNGEN_CSV, newline="", encoding="utf-8") as f:
    zeilen = list(csv.DictReader(f))
unternehmen = zuordnung()

# Kontrolle vor dem Laden: nur die 6 Unternehmen aus der geprüften Zuordnung
fremde = {z["ticker"] for z in zeilen} - set(unternehmen)
if fremde:
    raise SystemExit(f"Abbruch: Beteiligungen an Unternehmen ohne Bericht gefunden: {fremde}")
# Stichtag: In der CSV-Datei steht er als Text im US-Format (z. B. "9/30/2023"). Er wird in
# die ISO-Form umgewandelt und in Neo4j als Datum gespeichert, damit Abfragen ihn als Datum
# vergleichen können.
for z in zeilen:
    z["stichtag"] = datetime.strptime(z["reportCalendarOrQuarter"], "%m/%d/%Y").date().isoformat()
print(f"{len(zeilen)} Beteiligungen gelesen")

treiber = neo4j_treiber()
treiber.execute_query("CREATE CONSTRAINT manager_cik IF NOT EXISTS FOR (m:AssetManager) REQUIRE m.cik IS UNIQUE")
treiber.execute_query("CREATE CONSTRAINT company_ticker IF NOT EXISTS FOR (c:Company) REQUIRE c.ticker IS UNIQUE")

treiber.execute_query(
    """
    UNWIND $unternehmen AS u
    MERGE (c:Company {ticker: u.ticker})
      SET c.name = u.unternehmen, c.filing = u.jahresbericht_pdf
    """,
    unternehmen=list(unternehmen.values()),
)

treiber.execute_query(
    """
    UNWIND $zeilen AS z
    MERGE (m:AssetManager {cik: z.managerCik})
      SET m.name = z.managerName
    WITH m, z
    MATCH (c:Company {ticker: z.ticker})
    MERGE (m)-[o:OWNS {cusip: z.cusip}]->(c)
      SET o.value = toFloat(z.Value),
          o.shares = toInteger(z.shares),
          o.status = z.position_status,
          o.reportDate = date(z.stichtag),
          o.source = z.source
    """,
    zeilen=zeilen,
)

ergebnis, _, _ = treiber.execute_query(
    """
    MATCH (m:AssetManager) WITH count(m) AS fonds
    MATCH (c:Company) WITH fonds, count(c) AS unternehmen
    MATCH ()-[o:OWNS]->()
    RETURN fonds, unternehmen, count(o) AS beteiligungen
    """
)
print(ergebnis[0].data())
treiber.close()
