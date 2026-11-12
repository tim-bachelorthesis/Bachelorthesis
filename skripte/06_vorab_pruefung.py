"""
Vorab-Prüfung: Jede Frage geht ohne Kontext an das Sprachmodell. Beantwortet das Modell eine
Frage richtig oder fast richtig, kennt es die Antwort aus dem Training. Solche Fragen werden
ersetzt oder markiert. Entscheidend ist der Vergleich mit der Musterlösung, nicht die
Selbsteinschätzung des Modells. Die Spalte `bekannt` (ja / nah dran / nein) wird nach dem
Lauf ausgefüllt.

Aufruf im Projektordner:
  python skripte/06_vorab_pruefung.py           Fragenkatalog
  python skripte/06_vorab_pruefung.py --test    Testfragen
Ein abgebrochener Lauf wird beim erneuten Aufruf fortgesetzt.
"""
import argparse
from datetime import datetime

from dotenv import load_dotenv
from neo4j_graphrag.exceptions import LLMGenerationError

import einstellungen as E
import experiment_hilfen as H

SPALTEN = ["zeitpunkt", "frage_id", "typ", "frage", "musterloesung", "antwort_ohne_kontext", "bekannt"]

# --- Schritt 1: Eingaben festlegen ----------------------------------------------------------

load_dotenv(E.PROJEKT / ".env")   # API-Schlüssel
parser = argparse.ArgumentParser(description="Vorab-Prüfung der Fragen ohne Kontext")
parser.add_argument("--test", action="store_true", help="Testfragen statt Fragenkatalog")
args = parser.parse_args()

if args.test:
    katalog = E.FRAGENKATALOG_TEST
    datei = E.ERGEBNISSE / "tests" / f"vorab_pruefung_test_{datetime.now():%Y-%m-%d_%H%M}.csv"
else:
    katalog = E.FRAGENKATALOG
    datei = E.ERGEBNISSE / "vorab_pruefung.csv"

fragen = H.lies_fragenkatalog(katalog)
llm = H.antwortmodell()

# --- Schritt 2: Einstellungen des Laufs speichern -------------------------------------------

H.speichere_einstellungen(datei.with_name(datei.stem + "_einstellungen.json"), {
    "skript": "06_vorab_pruefung.py",
    "fragenkatalog": katalog.name,
    "antwortmodell": E.ANTWORT_MODELL,
    "modell_parameter": E.MODELL_PARAMETER,
    "anweisung_ohne_kontext": E.ANWEISUNG_OHNE_KONTEXT,
    "pakete": H.paketversionen("neo4j-graphrag", "neo4j", "openai"),
})

# --- Schritt 3: Fragen stellen, jede Antwort sofort speichern -------------------------------

# Bei einem Neustart werden Fragen übersprungen, die schon in der Ergebnisdatei stehen
erledigt = H.erledigte(datei, "frage_id")
offen = [f for f in fragen if (f["frage_id"],) not in erledigt]
print(f"{len(fragen)} Fragen, davon offen: {len(offen)}\n")

for nr, frage in enumerate(offen, 1):
    try:
        # nur die Frage und die Anweisung ohne Kontext, keine Daten
        antwort = llm.invoke(frage["frage"], system_instruction=E.ANWEISUNG_OHNE_KONTEXT).content
    except LLMGenerationError as fehler:
        raise SystemExit(f"\nAPI-Fehler bei {frage['frage_id']}, Skript beendet:\n  {fehler}\n"
                         "Nach Prüfung von Guthaben und Verbindung neu starten. Erledigte Fragen bleiben gespeichert.")
    H.schreibe_zeile(datei, SPALTEN, {
        "zeitpunkt": datetime.now().isoformat(timespec="seconds"),
        "frage_id": frage["frage_id"],
        "typ": frage["typ"],
        "frage": frage["frage"],
        "musterloesung": frage.get("musterloesung", ""),
        "antwort_ohne_kontext": antwort,
        "bekannt": "",
    })
    print(f"[{nr}/{len(offen)}] {frage['frage_id']:6} {' '.join(antwort.split())[:110]}")

print(f"\nFertig. Ergebnisse in {datei.relative_to(E.PROJEKT)}")
