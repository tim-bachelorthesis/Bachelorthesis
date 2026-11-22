"""
Schritt 1: Lädt Unternehmen, Fondsgesellschaften und Beteiligungen (Form 13F) in Neo4j.

Quelle: daten/beteiligungen.csv (eine Zeile je Beteiligung einer Fondsgesellschaft an einem
Unternehmen) und daten/zuordnung_berichte.csv (die 6 Unternehmen mit ihrem Jahresbericht).
Graph:  (:AssetManager)-[:OWNS]->(:Company)
Das Skript kann mehrfach laufen. MERGE legt dabei nichts doppelt an.
Ausführen im Projektordner:  python skripte/01_beteiligungen_laden.py
"""
import csv
from datetime import datetime

import einstellungen as E
from verbindung import neo4j_treiber
from zerlegung import zuordnung

# --- Schritt 1: Daten einlesen und prüfen ---------------------------------------------------

# Jede Zeile der CSV wird ein Dictionary mit den Spaltennamen als Schlüssel,
# z. B. {"managerName": "ALLIANCEBERNSTEIN L.P.", "ticker": "AMZN", "Value": "6360000000.0", ...}
with open(E.BETEILIGUNGEN_CSV, newline="", encoding="utf-8") as f:
    zeilen = list(csv.DictReader(f))
unternehmen = zuordnung()   # {"AAPL": {...}, "MSFT": {...}, ...}

# Kontrolle vor dem Laden: nur die 6 Unternehmen aus der geprüften Zuordnung.
# fremde ist eine Menge (set): Jeder Ticker steht darin nur einmal.
fremde = set()
for z in zeilen:
    if z["ticker"] not in unternehmen:
        fremde.add(z["ticker"])
if fremde:
    raise SystemExit(f"Abbruch: Beteiligungen an Unternehmen ohne Bericht gefunden: {fremde}")
# Stichtag: In der CSV-Datei steht er als Text im US-Format (z. B. "9/30/2023"). Er wird in
# die ISO-Form umgewandelt und in Neo4j als Datum gespeichert, damit Abfragen ihn als Datum
# vergleichen können.
for z in zeilen:
    # strptime liest den Text nach dem Muster Monat/Tag/Jahr, isoformat schreibt das Datum als
    # Jahr-Monat-Tag, z. B. "9/30/2023" -> "2023-09-30"
    datum = datetime.strptime(z["reportCalendarOrQuarter"], "%m/%d/%Y")
    z["stichtag"] = datum.date().isoformat()
print(f"{len(zeilen)} Beteiligungen gelesen")

# --- Schritt 2: Eindeutigkeit festlegen -----------------------------------------------------

treiber = neo4j_treiber()
# Ein CONSTRAINT verhindert Dubletten: Jede Fondsgesellschaft gibt es nur einmal je CIK-Nummer
# (Kennung der SEC), jedes Unternehmen nur einmal je Ticker. IF NOT EXISTS: bei einem zweiten
# Lauf passiert nichts.
treiber.execute_query("CREATE CONSTRAINT manager_cik IF NOT EXISTS FOR (m:AssetManager) REQUIRE m.cik IS UNIQUE")
treiber.execute_query("CREATE CONSTRAINT company_ticker IF NOT EXISTS FOR (c:Company) REQUIRE c.ticker IS UNIQUE")

# --- Schritt 3: Unternehmen anlegen ---------------------------------------------------------

# UNWIND geht die übergebene Liste Eintrag für Eintrag durch (wie eine Schleife).
# MERGE sucht ein Unternehmen mit diesem Ticker und legt es nur an, wenn es noch fehlt.
# SET schreibt Name und Dateiname des Jahresberichts als Eigenschaften dazu.
treiber.execute_query(
    """
    UNWIND $unternehmen AS u
    MERGE (c:Company {ticker: u.ticker})
      SET c.name = u.unternehmen, c.filing = u.jahresbericht_pdf
    """,
    unternehmen=list(unternehmen.values()),   # die 6 Dictionaries aus der Zuordnung als Liste
)

# --- Schritt 4: Fondsgesellschaften und Beteiligungen anlegen -------------------------------

# Für jede Zeile der CSV:
#   1. die Fondsgesellschaft suchen oder anlegen (MERGE über die CIK-Nummer) und den Namen setzen
#   2. das Unternehmen über den Ticker suchen (MATCH, angelegt in Schritt 3)
#   3. die Beziehung OWNS von der Fondsgesellschaft zum Unternehmen suchen oder anlegen. Die
#      CUSIP-Nummer (Kennung des Wertpapiers) macht sie eindeutig.
#   4. Wert in USD, Anzahl der Aktien, Status, Stichtag (als Datum) und Quelle als Eigenschaften
#      der Beziehung speichern. toFloat und toInteger wandeln den Text aus der CSV in Zahlen um.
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

# --- Schritt 5: Ergebnis zählen -------------------------------------------------------------

# Zählt Fondsgesellschaften, Unternehmen und Beteiligungen. Erwartet: 15, 6 und 85
# (genaue Prüfung in 03_aufbau_pruefen.py).
ergebnis = treiber.execute_query(
    """
    MATCH (m:AssetManager) WITH count(m) AS fonds
    MATCH (c:Company) WITH fonds, count(c) AS unternehmen
    MATCH ()-[o:OWNS]->()
    RETURN fonds, unternehmen, count(o) AS beteiligungen
    """
)
# records[0] ist die einzige Ergebniszeile, data() macht daraus ein Dictionary
print(ergebnis.records[0].data())
treiber.close()
