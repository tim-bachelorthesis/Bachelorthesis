"""
Vorab-Prüfung: Jede Frage geht ohne Kontext an das Sprachmodell. Beantwortet das Modell eine
Frage richtig, kennt es die Antwort aus dem Training. Solche Fragen werden ersetzt oder
markiert. Entscheidend ist der Vergleich mit der Musterlösung nach denselben Regeln wie bei der
Bewertung, nicht die Selbsteinschätzung des Modells. Die Spalte `bekannt` (ja / nein) wird
nach dem Lauf ausgefüllt.

Aufruf im Projektordner:
  python skripte/06_vorab_pruefung.py           Fragenkatalog
  python skripte/06_vorab_pruefung.py --test    Testfragen
Ein abgebrochener Lauf wird beim erneuten Aufruf fortgesetzt.
"""
# Standardbibliothek: Befehlszeile und Zeitstempel
import argparse
from datetime import datetime

# Zusatzpakete: .env-Datei lesen (dotenv), Fehlermeldung des Sprachmodells (neo4j-graphrag)
from dotenv import load_dotenv
from neo4j_graphrag.exceptions import LLMGenerationError

# Eigene Module: Einstellungen und gemeinsame Hilfsfunktionen
import einstellungen as E
import experiment_hilfen as H

# Spalten der Ergebnisdatei. bekannt bleibt leer und wird nach dem Lauf von Hand ausgefüllt.
SPALTEN = ["zeitpunkt", "frage_id", "typ", "frage", "musterloesung", "antwort_ohne_kontext", "bekannt"]

# --- Schritt 1: Eingaben festlegen ----------------------------------------------------------

load_dotenv(E.PROJEKT / ".env")   # API-Schlüssel
parser = argparse.ArgumentParser(description="Vorab-Prüfung der Fragen ohne Kontext")
parser.add_argument("--test", action="store_true", help="Testfragen statt Fragenkatalog")
args = parser.parse_args()

# Testfragen landen mit Uhrzeit im Dateinamen in ergebnisse/tests, der Fragenkatalog in
# ergebnisse/vorab_pruefung.csv
if args.test:
    katalog = E.FRAGENKATALOG_TEST
    uhrzeit = datetime.now().strftime("%Y-%m-%d_%H%M")   # z. B. 2026-11-18_1430
    datei = E.ERGEBNISSE / "tests" / f"vorab_pruefung_test_{uhrzeit}.csv"
else:
    katalog = E.FRAGENKATALOG
    datei = E.ERGEBNISSE / "vorab_pruefung.csv"

# Fragen lesen und das Sprachmodell mit den Parametern aus einstellungen.py anlegen
fragen = H.lies_fragenkatalog(katalog)
llm = H.antwortmodell()

# --- Schritt 2: Einstellungen des Laufs speichern -------------------------------------------

# Modell, Parameter und Anweisung festhalten (Beleg für die Methodik). Weichen sie bei einem
# Neustart von den gespeicherten ab, bricht das Skript ab.
# Die Datei liegt neben der Ergebnisdatei und hat deren Namen mit der Endung _einstellungen.json
# (stem ist der Dateiname ohne Endung, with_name tauscht den Dateinamen im Pfad aus).
einstellungsdatei = datei.with_name(datei.stem + "_einstellungen.json")
einstellungen_lauf = {
    "skript": "06_vorab_pruefung.py",
    "fragenkatalog": katalog.name,
    "antwortmodell": E.ANTWORT_MODELL,
    "modell_parameter": E.MODELL_PARAMETER,
    "anweisung_ohne_kontext": E.ANWEISUNG_OHNE_KONTEXT,
    "pakete": H.paketversionen(["neo4j-graphrag", "neo4j", "openai"]),
}
H.speichere_einstellungen(einstellungsdatei, einstellungen_lauf)

# --- Schritt 3: Fragen stellen, jede Antwort sofort speichern -------------------------------

# Bei einem Neustart werden Fragen übersprungen, die schon in der Ergebnisdatei stehen
erledigt = H.erledigte(datei, ["frage_id"])
offen = []
for frage in fragen:
    if [frage["frage_id"]] not in erledigt:
        offen.append(frage)
print(f"{len(fragen)} Fragen, davon offen: {len(offen)}\n")

# Jede offene Frage stellen. nr zählt mit, für die Fortschrittsanzeige.
nr = 0
for frage in offen:
    nr = nr + 1
    try:
        # nur die Frage und die Anweisung ohne Kontext, keine Daten
        ergebnis = llm.invoke(frage["frage"], system_instruction=E.ANWEISUNG_OHNE_KONTEXT)
    # Fehler der API, z. B. aufgebrauchtes Guthaben: Skript beenden, Erledigtes bleibt gespeichert
    except LLMGenerationError as fehler:
        raise SystemExit(f"\nAPI-Fehler bei {frage['frage_id']}, Skript beendet:\n  {fehler}\n"
                         "Nach Prüfung von Guthaben und Verbindung neu starten. Erledigte Fragen bleiben gespeichert.")
    antwort = ergebnis.content   # Text der Antwort

    # Antwort sofort als neue Zeile speichern. get() liefert "", falls der Katalog keine
    # Musterlösung enthält.
    zeile = {
        "zeitpunkt": datetime.now().isoformat(timespec="seconds"),
        "frage_id": frage["frage_id"],
        "typ": frage["typ"],
        "frage": frage["frage"],
        "musterloesung": frage.get("musterloesung", ""),
        "antwort_ohne_kontext": antwort,
        "bekannt": "",
    }
    H.schreibe_zeile(datei, SPALTEN, zeile)

    # Fortschritt im Terminal anzeigen. Das ist nur eine Anzeige, die Zeile ist oben schon
    # gespeichert. Die Antwort steht auf einer Zeile: split() zerlegt sie an Leerzeichen und
    # Zeilenumbrüchen in Wörter, " ".join() setzt die Wörter mit je einem Leerzeichen wieder
    # zusammen. :6 füllt die frage_id auf 6 Zeichen auf, damit die Spalten untereinander stehen.
    einzeilig = " ".join(antwort.split())
    print(f"[{nr}/{len(offen)}] {frage['frage_id']:6} {einzeilig[:110]}")

print(f"\nFertig. Ergebnisse in {datei.relative_to(E.PROJEKT)}")
