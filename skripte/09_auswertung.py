"""
Auswertung: Fasst ein Experiment und seine Bewertung in einer Excel-Datei zusammen.

Eingabe: die Experimentdatei aus 07_experiment.py und die Bewertung aus 08_bewertung.py
(gleicher Dateiname mit der Endung _bewertung.csv).
Ausgabe: eine Excel-Datei neben der Experimentdatei, Endung _auswertung.xlsx, mit den Blättern
  Übersicht             Anteil richtiger Antworten in % je Fragetyp und Ansatz
  Urteile               Anzahl je Urteil (correct, partial, incorrect, no_answer, query_error)
  Kontext und Antwort   GraphRAG und Text-to-Cypher: War der Kontext ausreichend, und war die Antwort richtig?
  Antworten             eine Zeile je Antwort mit Frage, Musterlösung, Antwort und Urteil
Als richtig zählt nur das Urteil "correct".
Die Excel-Datei wird bei jedem Aufruf neu erstellt.

Aufruf im Projektordner:
  python skripte/09_auswertung.py <Experimentdatei.csv>
"""
import argparse
import json
from pathlib import Path

import pandas as pd

import einstellungen as E

URTEILE = ["correct", "partial", "incorrect", "no_answer", "query_error"]
VARIANTEN = ["graphrag", "text2cypher", "ohne_kontext"]

# Spalten des Blatts "Antworten". Der volle Kontext fehlt, weil eine Excel-Zelle höchstens
# 32.767 Zeichen fasst. Er steht weiter in der Experimentdatei.
SPALTEN_ANTWORTEN = ["lauf", "frage_id", "typ", "variante", "frage", "musterloesung", "antwort",
                     "correctness", "context_sufficient", "supported", "traceable", "reasoning",
                     "status", "cypher", "kontext_zeichen_original", "kontext_gekuerzt"]
MAX_ZEICHEN_ZELLE = 32_000


def lies(pfad):
    """Liest eine CSV-Datei des Projekts (Semikolon, UTF-8). Alle Werte als Text, leere Felder als ""."""
    return pd.read_csv(pfad, sep=";", encoding="utf-8-sig", dtype=str, keep_default_na=False)


def zaehle_urteile(auswahl):
    """Zählt für eine Auswahl von Antworten, wie oft jedes Urteil vorkommt."""
    return {urteil: int((auswahl["correctness"] == urteil).sum()) for urteil in URTEILE}


def passe_spaltenbreiten(blatt):
    """Stellt die Spaltenbreite eines Excel-Blatts nach dem längsten Eintrag ein (höchstens 60 Zeichen)."""
    for spalte in blatt.columns:
        laengste = max(len(str(zelle.value or "")) for zelle in spalte)
        blatt.column_dimensions[spalte[0].column_letter].width = min(max(laengste + 2, 10), 60)


# --- Aufruf ---------------------------------------------------------------------------------

parser = argparse.ArgumentParser(description="Auswertung eines Experiments als Excel-Datei")
parser.add_argument("experimentdatei", help="CSV-Datei aus 07_experiment.py")
args = parser.parse_args()

experiment_pfad = Path(args.experimentdatei).resolve()
bewertung_pfad = experiment_pfad.with_name(experiment_pfad.stem + "_bewertung.csv")
for pfad in (experiment_pfad, bewertung_pfad):
    if not pfad.exists():
        raise SystemExit(f"Abbruch: {pfad.name} gibt es nicht.")

# --- Schritt 1: Experiment, Bewertung und Fragenkatalog einlesen ----------------------------

experiment = lies(experiment_pfad)
bewertung = lies(bewertung_pfad)
# Welcher Fragenkatalog benutzt wurde, steht in den Einstellungen des Experiments
einstellungen = json.loads(
    experiment_pfad.with_name(experiment_pfad.stem + "_einstellungen.json").read_text(encoding="utf-8"))
katalog = lies(E.DATEN / einstellungen["fragenkatalog"])
# Reihenfolge der Fragetypen wie im Fragenkatalog
typen = list(dict.fromkeys(katalog["typ"]))

# --- Schritt 2: Antworten und Urteile zusammenführen -----------------------------------------

# Jede Antwort ist eindeutig durch Lauf, Frage und Variante bestimmt. validate prüft, dass es
# zu jeder Antwort höchstens ein Urteil gibt.
urteilsspalten = ["lauf", "frage_id", "variante", "correctness", "context_sufficient",
                  "supported", "traceable", "reasoning"]
antworten = experiment.merge(bewertung[urteilsspalten], on=["lauf", "frage_id", "variante"],
                             how="left", validate="one_to_one")
antworten = antworten.merge(katalog[["frage_id", "musterloesung"]], on="frage_id", how="left")
antworten = antworten.fillna("")

# Ohne Urteil für jede Antwort wäre die Auswertung unvollständig
ohne_urteil = antworten[antworten["correctness"] == ""]
if not ohne_urteil.empty:
    liste = ", ".join(ohne_urteil["frage_id"] + "/" + ohne_urteil["variante"])
    raise SystemExit(f"Abbruch: Für diese Antworten fehlt ein Urteil: {liste}\n"
                     "Zuerst 08_bewertung.py vollständig ausführen.")

# --- Schritt 3: Tabellen berechnen ----------------------------------------------------------

# Urteile je Fragetyp und Ansatz, zusätzlich über alle Fragetypen
zeilen = []
for typ in typen + ["alle Typen"]:
    for variante in VARIANTEN:
        auswahl = antworten[antworten["variante"] == variante]
        if typ != "alle Typen":
            auswahl = auswahl[auswahl["typ"] == typ]
        if auswahl.empty:
            continue
        zeile = {"Fragetyp": typ, "Ansatz": variante, "Fragen": len(auswahl)}
        zeile.update(zaehle_urteile(auswahl))
        zeile["richtig in %"] = round(100 * zeile["correct"] / len(auswahl), 1)
        zeilen.append(zeile)
urteile = pd.DataFrame(zeilen)

# Übersicht: dieselben Prozentwerte als Tabelle mit einer Zeile je Fragetyp und einer Spalte je Ansatz
uebersicht = urteile.pivot(index="Fragetyp", columns="Ansatz", values="richtig in %")
uebersicht = uebersicht.reindex(index=typen + ["alle Typen"], columns=VARIANTEN)

# Kontext und Antwort: Ein Fehler kann im Abruf liegen (Kontext nicht ausreichend) oder in der
# Antwort (Kontext ausreichend, Antwort trotzdem nicht richtig). Gescheiterte Abfragen haben
# kein Urteil zum Kontext.
zeilen = []
for variante in ["graphrag", "text2cypher"]:
    for kontext in ["yes", "partial", "no", ""]:
        auswahl = antworten[(antworten["variante"] == variante) & (antworten["context_sufficient"] == kontext)]
        if auswahl.empty:
            continue
        zeile = {"Ansatz": variante, "Kontext ausreichend": kontext or "keine Bewertung",
                 "Antworten": len(auswahl)}
        zeile.update(zaehle_urteile(auswahl))
        zeilen.append(zeile)
kontext_und_antwort = pd.DataFrame(zeilen)

# Antworten: lange Texte kürzen, damit Excel die Datei ohne Fehlermeldung öffnet
einzeln = antworten[SPALTEN_ANTWORTEN].copy()
for spalte in ["frage", "musterloesung", "antwort", "reasoning", "cypher"]:
    einzeln[spalte] = einzeln[spalte].str.slice(0, MAX_ZEICHEN_ZELLE)

# --- Schritt 4: Excel-Datei schreiben -------------------------------------------------------

datei = experiment_pfad.with_name(experiment_pfad.stem + "_auswertung.xlsx")
with pd.ExcelWriter(datei, engine="openpyxl") as excel:
    uebersicht.to_excel(excel, sheet_name="Übersicht")
    urteile.to_excel(excel, sheet_name="Urteile", index=False)
    kontext_und_antwort.to_excel(excel, sheet_name="Kontext und Antwort", index=False)
    einzeln.to_excel(excel, sheet_name="Antworten", index=False)
    for blatt in excel.sheets.values():
        passe_spaltenbreiten(blatt)
        blatt.freeze_panes = "B2"   # Kopfzeile und erste Spalte bleiben beim Blättern sichtbar

print("Anteil richtiger Antworten in % (nur correct):\n")
print(uebersicht.to_string())
print(f"\nGespeichert in {datei.relative_to(E.PROJEKT)}")
