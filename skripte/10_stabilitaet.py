"""
Stabilitätscheck: Vergleicht die Urteile des Bewerters für dieselben Fragen aus zwei Läufen.

Lauf 2 stellt ausgewählte Fragen ein zweites Mal, mit denselben Einstellungen wie Lauf 1
(07_experiment.py --lauf 2 --fragen ...). Danach bewertet 08_bewertung.py auch Lauf 2.
Das Sprachmodell antwortet nicht bei jedem Aufruf gleich, deshalb kann sich das Urteil ändern.
Das Skript zählt je Ansatz, bei wie vielen Antworten das Urteil (correctness) in beiden Läufen
gleich ist, und listet die Antworten, deren Urteil gewechselt hat.

Eingabe: die Experimentdateien beider Läufe. Die Bewertungen liegen jeweils daneben (Endung
_bewertung.csv). Verglichen wird jede Antwort aus Lauf 2 mit der Antwort auf dieselbe Frage in
derselben Variante aus Lauf 1.
Ausgabe: eine Excel-Datei neben der Experimentdatei von Lauf 2, Endung _stabilitaet.xlsx, mit den Blättern
  Übersicht   Anteil und Anzahl gleicher Urteile je Fragetyp und Ansatz
  Antworten   eine Zeile je Antwort mit Urteil, Antwort und Begründung aus beiden Läufen
  Erklärung   Bedeutung der Blätter und Spalten
Die Excel-Datei wird bei jedem Aufruf neu erstellt.

Aufruf im Projektordner:
  python skripte/10_stabilitaet.py ergebnisse/experiment_lauf1.csv ergebnisse/experiment_lauf2.csv

Ablauf:
  Schritt 1  Beide Läufe mit ihren Bewertungen einlesen und prüfen, ob die Einstellungen gleich sind
  Schritt 2  Jede Antwort aus Lauf 2 der Antwort aus Lauf 1 zuordnen und die Urteile vergleichen
  Schritt 3  Excel-Datei mit den drei Blättern schreiben
Am Ende steht eine Kurzfassung im Terminal.
"""
# Aufbau dieser Datei, von oben nach unten:
#   Feste Angaben         Varianten, Spalten, Farben und Texte für die Excel-Datei
#   Einlesen und prüfen   beide Läufe mit ihren Bewertungen einlesen, Einstellungen vergleichen
#   Rechnen               Antworten auswählen, gleiche Urteile zählen, Spalten je Lauf benennen
#   Excel-Bausteine       kleine Funktionen, die Zeilen und Kopfzeilen schreiben
#   Blätter (Excel)       je Blatt der Excel-Datei eine Funktion
#   Aufruf                Hier startet das Skript: Schritt 1 bis 3, dann Kurzfassung im Terminal.
# Python liest zuerst alle Funktionen ein und führt dann den Teil „Aufruf“ von oben nach unten aus.
# Eine Funktion muss dabei vor ihrem Aufruf stehen, deshalb steht der Aufruf am Ende.
#
# Markierungen an den Funktionen:
#   [Excel]             arbeitet nur mit der Excel-Datei (Zellen, Formate)
#   [Excel + Rechnung]  schreibt ins Blatt und rechnet dabei, dahinter steht, wo gerechnet wird
# Funktionen ohne Markierung lesen, prüfen oder rechnen und schreiben nichts in die Excel-Datei.

# Standardbibliothek: Befehlszeile, JSON, Zeitstempel und Dateipfade
import argparse
import json
from datetime import datetime
from pathlib import Path

# pandas: Tabellen auswerten. openpyxl: Excel-Datei mit Formaten schreiben.
import pandas as pd
from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font, PatternFill

import einstellungen as E

# --- Feste Angaben --------------------------------------------------------------------------

# Die drei Varianten je Frage und ihre Namen in der Excel-Datei (wie in 09_auswertung.py)
VARIANTEN = ["graphrag", "text2cypher", "ohne_kontext"]
NAME = {"graphrag": "GraphRAG", "text2cypher": "Text-to-Cypher", "ohne_kontext": "ohne Kontext"}

# Diese Angaben werden aus beiden Läufen nebeneinandergestellt, mit der Endung _lauf1 bzw. _lauf2
JE_LAUF = ["correctness", "context_sufficient", "antwort", "reasoning", "cypher"]

# Spalten des Blatts "Antworten"
SPALTEN_ANTWORTEN = ["frage_id", "typ", "variante", "frage", "musterloesung",
                     "correctness_lauf1", "correctness_lauf2", "gleich",
                     "context_sufficient_lauf1", "context_sufficient_lauf2",
                     "antwort_lauf1", "antwort_lauf2", "reasoning_lauf1", "reasoning_lauf2",
                     "cypher_lauf1", "cypher_lauf2"]
# Diese Spalten brechen in der Zelle um. Jede Zeile ist etwa drei Textzeilen hoch.
LANGE_TEXTE = ["frage", "musterloesung", "antwort_lauf1", "antwort_lauf2", "reasoning_lauf1",
               "reasoning_lauf2", "cypher_lauf1", "cypher_lauf2"]
ZEILENHOEHE = 45                 # Punkte
MAX_ZEICHEN_ZELLE = 32_000       # eine Excel-Zelle fasst höchstens 32.767 Zeichen

# Schriften, Farben und Zahlenformat für Anteile (0% = Prozent ohne Nachkommastelle)
TITEL = Font(bold=True, size=13)
FETT = Font(bold=True)
KOPF_FARBE = PatternFill("solid", fgColor="D9E1F2")
WECHSEL_FARBE = PatternFill("solid", fgColor="F8CBAD")   # Zeilen, deren Urteil gewechselt hat
PROZENT = "0%"

# Erklärungen für das Blatt "Erklärung": je Blatt eine kurze Beschreibung und die Spalten
ERKLAERUNG = {
    "Übersicht": (
        "Wie oft der Bewerter in Lauf 1 und Lauf 2 dasselbe Urteil (correctness) vergeben hat, je Fragetyp "
        "und Ansatz. Verglichen werden nur die Fragen aus Lauf 2.",
        [("Fragetyp", "Art der Frage, in der Reihenfolge des Fragenkatalogs."),
         ("Anzahl Fragen", "Zahl der Fragen dieses Typs in Lauf 2. Jede Frage wurde mit allen drei Ansätzen beantwortet."),
         ("GraphRAG gleich, Text-to-Cypher gleich, ohne Kontext gleich",
          "Zahl der Antworten mit gleichem Urteil in beiden Läufen, z. B. 4 bei 6 Fragen."),
         ("in %", "Anteil dieser Antworten an der Anzahl Fragen, z. B. 4 von 6 = 67%."),
         ("Gesamt (alle Fragetypen)", "Alle Fragen aus Lauf 2 zusammen.")]),
    "Antworten": (
        "Eine Zeile je Antwort aus Lauf 2, daneben dieselbe Frage und Variante aus Lauf 1. Zeilen, deren Urteil "
        "gewechselt hat, sind farbig hinterlegt. Mit den Pfeilen in der Kopfzeile lässt sich filtern, z. B. gleich = nein.",
        [("frage_id, typ, variante", "Frage, Fragetyp und Ansatz (graphrag, text2cypher oder ohne_kontext)."),
         ("frage, musterloesung", "Die Frage und die richtige Antwort laut Fragenkatalog."),
         ("correctness_lauf1, correctness_lauf2", "Urteil des Bewerters in Lauf 1 und Lauf 2: correct, partial, "
                                                   "incorrect, no_answer oder query_error (Abfrage gescheitert)."),
         ("gleich", "ja, wenn das Urteil in beiden Läufen gleich ist."),
         ("context_sufficient_lauf1, _lauf2", "Hält der Bewerter den Kontext für ausreichend? Ein Wechsel deutet auf einen "
                                              "anderen Abruf hin, z. B. eine andere Abfrage von Text-to-Cypher."),
         ("antwort_lauf1, antwort_lauf2", "Die Antworten des Sprachmodells in beiden Läufen."),
         ("reasoning_lauf1, reasoning_lauf2", "Begründung des Bewerters in beiden Läufen."),
         ("cypher_lauf1, cypher_lauf2", "Abfrage von Text-to-Cypher in beiden Läufen.")]),
}


# --- Einlesen und prüfen --------------------------------------------------------------------
# Diese Funktionen lesen beide Läufe ein und prüfen, ob sie sich vergleichen lassen.
# Schritt 1 ruft sie auf.

def lies(pfad):
    """Liest eine CSV-Datei des Projekts (Semikolon, UTF-8). Alle Werte als Text, leere Felder als "".
    Wofür: lies_lauf und Schritt 1 lesen damit Experiment, Bewertung und Fragenkatalog ein.
    Alles als Text, damit pandas nichts umwandelt und die Dateien sauber zusammenpassen."""
    return pd.read_csv(pfad, sep=";", encoding="utf-8-sig", dtype=str, keep_default_na=False)


def lies_einstellungen(pfad):
    """Liest die Einstellungen, die neben einer CSV-Datei gespeichert sind (gleicher Name mit der
    Endung _einstellungen.json), z. B. experiment_lauf2_einstellungen.json. json.loads macht
    daraus ein Dictionary.
    Wofür: Liefert die Einstellungen beider Läufe für pruefe_gleiche_einstellungen."""
    json_pfad = pfad.with_name(pfad.stem + "_einstellungen.json")
    return json.loads(json_pfad.read_text(encoding="utf-8"))


def lies_lauf(experiment_pfad):
    """Liest Experiment und Bewertung eines Laufs und führt sie zusammen, eine Zeile je Antwort.
    Gibt außerdem die gespeicherten Einstellungen von Experiment und Bewertung zurück.
    Wofür: Schritt 1 ruft sie für Lauf 1 und Lauf 2 auf. Sie bricht ab, wenn eine Datei fehlt
    oder eine Antwort noch kein Urteil hat, damit nur vollständig bewertete Läufe verglichen
    werden."""
    # Die Bewertung liegt neben der Experimentdatei: gleicher Name mit der Endung _bewertung.csv
    # (stem = Dateiname ohne .csv, with_name = derselbe Ordner mit einem anderen Dateinamen)
    bewertung_pfad = experiment_pfad.with_name(experiment_pfad.stem + "_bewertung.csv")
    # Beide Dateien müssen vorhanden sein
    for pfad in [experiment_pfad, bewertung_pfad]:
        if not pfad.exists():
            raise SystemExit(f"Abbruch: {pfad.name} gibt es nicht.")
    experiment = lies(experiment_pfad)
    bewertung = lies(bewertung_pfad)
    # merge verbindet die Tabellen über Lauf, Frage und Variante, ähnlich wie SVERWEIS in Excel.
    # how="left": Alle Antworten bleiben erhalten. validate: höchstens ein Urteil je Antwort.
    # fillna(""): fehlende Werte nach dem Zusammenführen als leeren Text.
    urteilsspalten = ["lauf", "frage_id", "variante", "correctness", "context_sufficient", "reasoning"]
    lauf = experiment.merge(bewertung[urteilsspalten], on=["lauf", "frage_id", "variante"],
                            how="left", validate="one_to_one")
    lauf = lauf.fillna("")
    # Ohne Urteil für jede Antwort wäre der Vergleich unvollständig. lauf[Bedingung] behält nur die
    # Zeilen, für die die Bedingung zutrifft (wie ein Filter in Excel).
    ohne_urteil = lauf[lauf["correctness"] == ""]
    if not ohne_urteil.empty:
        # Kennungen der betroffenen Antworten, z. B. "V-FA1c/graphrag", durch Kommas getrennt
        liste = ", ".join(ohne_urteil["frage_id"] + "/" + ohne_urteil["variante"])
        raise SystemExit(f"Abbruch: In {bewertung_pfad.name} fehlt ein Urteil für: {liste}\n"
                         "Zuerst 08_bewertung.py vollständig ausführen.")
    # Die Einstellungen von Experiment und Bewertung, jeweils aus der JSON-Datei neben der CSV-Datei
    einstellungen = {}
    einstellungen["experiment"] = lies_einstellungen(experiment_pfad)
    einstellungen["bewertung"] = lies_einstellungen(bewertung_pfad)
    return lauf, einstellungen


def pruefe_gleiche_einstellungen(art, lauf1, lauf2, ausnahmen):
    """Bricht ab, wenn sich die gespeicherten Einstellungen der beiden Läufe unterscheiden.
    Die Schlüssel in ausnahmen unterscheiden sich immer (z. B. der Zeitpunkt) und zählen nicht.
    Wofür: Stellt sicher, dass Unterschiede zwischen den Läufen nur daher kommen können, dass
    die Modelle nicht jedes Mal gleich antworten, und nicht von geänderten Einstellungen bei
    Experiment oder Bewertung."""
    # Jeder Schlüssel, der in einem der beiden Läufe vorkommt, wird verglichen, jeder nur einmal.
    # get liefert None, wenn es den Schlüssel in einem Lauf nicht gibt.
    unterschiede = []
    for schluessel in list(lauf1.keys()) + list(lauf2.keys()):
        if schluessel in ausnahmen or schluessel in unterschiede:
            continue
        if lauf1.get(schluessel) != lauf2.get(schluessel):
            unterschiede.append(schluessel)
    if unterschiede:
        raise SystemExit(f"Abbruch: Die Einstellungen {art} unterscheiden sich zwischen den Läufen "
                         f"({', '.join(sorted(unterschiede))}).\n"
                         "Der Stabilitätscheck setzt in beiden Läufen dieselben Einstellungen voraus.")


# --- Rechnen: Antworten auswählen und gleiche Urteile zählen --------------------------------
# Diese Funktionen wählen Antworten aus und zählen gleiche Urteile. Das Blatt Übersicht und die
# Kurzfassung im Terminal rufen sie auf. umbenennung braucht Schritt 2.

def auswahl(typ="Gesamt", variante=None):
    """Antworten eines Fragetyps ("Gesamt" = alle Typen), auf Wunsch nur eines Ansatzes.
    Wofür: Das Blatt Übersicht und die Kurzfassung im Terminal holen sich damit die Antworten,
    die sie gerade zählen, z. B. alle Multi-Hop-Fragen von Text-to-Cypher."""
    # vergleich[Bedingung] behält nur die Zeilen, für die die Bedingung zutrifft (wie ein Filter in Excel)
    if typ == "Gesamt":
        teil = vergleich
    else:
        teil = vergleich[vergleich["typ"] == typ]
    if variante is not None:
        teil = teil[teil["variante"] == variante]
    return teil


def anzahl_gleich(teil):
    """Zahl der Antworten mit gleichem Urteil in beiden Läufen.
    Wofür: Liefert die Anzahl wie „8 von 10“ im Blatt Übersicht und in der Kurzfassung. Gleich
    heißt derselbe Wert von correctness in beiden Läufen (Spalte gleich aus Schritt 2)."""
    # Der Vergleich ergibt je Antwort True (gleich) oder False, sum() zählt die True-Werte
    return int((teil["gleich"] == "ja").sum())


def anteil_gleich(teil):
    """Anteil der Antworten mit gleichem Urteil als Zahl zwischen 0 und 1. Excel zeigt ihn in Prozent.
    Wofür: Der Prozentwert neben der Anzahl im Blatt Übersicht und in der Kurzfassung. Das ist
    das Ergebnis des Stabilitätschecks."""
    # Ohne Antworten gibt es keinen Anteil, die Zelle bleibt dann leer
    if teil.empty:
        return None
    return anzahl_gleich(teil) / len(teil)


def umbenennung(endung):
    """Neue Spaltennamen für die Angaben aus JE_LAUF, z. B. {"correctness": "correctness_lauf1"}.
    Wofür: Schritt 2 stellt beide Läufe nebeneinander. Ohne die Endungen _lauf1 und _lauf2
    hätten beide Läufe dieselben Spaltennamen."""
    namen = {}
    for spalte in JE_LAUF:
        namen[spalte] = spalte + endung
    return namen


# --- Excel-Bausteine ------------------------------------------------------------------------
# Diese Funktionen rechnen nichts. Sie schreiben Werte in Zellen und formatieren sie.

def schreibe(blatt, zeile, werte):  # [Excel]
    """Schreibt eine Liste von Werten ab Spalte A in eine Zeile und gibt die Zellen zurück.
    Wofür: Jede Tabellenzeile in allen Blättern wird hiermit geschrieben. Die zurückgegebenen
    Zellen kann der Aufrufer danach formatieren, z. B. als Prozent."""
    zellen = []
    spalte = 1   # Spalte A
    for wert in werte:
        zellen.append(blatt.cell(row=zeile, column=spalte, value=wert))
        spalte = spalte + 1
    return zellen


def kopfzeile(blatt, zeile, werte):  # [Excel]
    """Schreibt eine fett gedruckte, farbig hinterlegte Kopfzeile.
    Wofür: Kopfzeilen aller Tabellen, damit sie in jedem Blatt gleich aussehen."""
    for zelle in schreibe(blatt, zeile, werte):
        zelle.font = FETT
        zelle.fill = KOPF_FARBE


def zellwert(wert):  # [Excel]
    """Bereitet einen Text für eine Excel-Zelle vor: ohne Steuerzeichen (Excel lehnt sie ab) und
    gekürzt auf MAX_ZEICHEN_ZELLE.
    Wofür: Nur im Blatt Antworten. Steuerzeichen würden das Schreiben abbrechen und zu lange
    Texte passen nicht in eine Excel-Zelle (höchstens 32.767 Zeichen)."""
    # ILLEGAL_CHARACTERS_RE findet die Steuerzeichen, sub("", ...) entfernt sie,
    # [:MAX_ZEICHEN_ZELLE] behält nur die ersten Zeichen
    return ILLEGAL_CHARACTERS_RE.sub("", wert)[:MAX_ZEICHEN_ZELLE]


# --- Blätter (Excel) ------------------------------------------------------------------------
# Je Blatt eine Funktion. Schritt 3 ruft sie in dieser Reihenfolge auf.
# auswahl und die Funktionen für die Blätter nutzen die Tabelle vergleich, die Liste typen und
# die Pfade pfad_lauf1 und pfad_lauf2. Sie entstehen weiter unten, bevor die Blätter
# geschrieben werden.

def blatt_uebersicht(mappe):  # [Excel + Rechnung] über anzahl_gleich und anteil_gleich
    """Blatt „Übersicht“: je Fragetyp und Ansatz die Zahl der Antworten mit gleichem Urteil,
    direkt daneben ihr Anteil in Prozent.
    Wofür: Das Ergebnis des Stabilitätschecks auf einen Blick. Zeigt je Fragetyp und Ansatz, wie
    oft das Urteil in beiden Läufen gleich blieb."""
    # Eine neue Excel-Datei hat schon ein leeres Blatt, das hier verwendet wird
    blatt = mappe.active
    blatt.title = "Übersicht"
    blatt.cell(row=1, column=1, value="Stabilitätscheck: gleiches Urteil (correctness) in Lauf 1 und Lauf 2").font = TITEL
    blatt.cell(row=2, column=1, value="Je Ansatz: Zahl der Antworten mit gleichem Urteil, daneben der Anteil in Prozent.")
    # Kopfzeile: Fragetyp, Anzahl Fragen, dann je Ansatz zwei Spalten (Anzahl gleich, Anteil in %)
    kopf = ["Fragetyp", "Anzahl Fragen"]
    for variante in VARIANTEN:
        kopf.append(f"{NAME[variante]} gleich")
        kopf.append("in %")
    kopfzeile(blatt, 4, kopf)
    # Je Fragetyp eine Zeile ab Zeile 5, nach einer Leerzeile die Gesamtzeile
    zeile = 5
    for typ in typen + ["Gesamt"]:
        if typ == "Gesamt":
            zeile = zeile + 1   # Leerzeile vor dem Gesamtblock
            name = "Gesamt (alle Fragetypen)"
        else:
            name = typ
        # Name und Zahl der verschiedenen Fragen (nunique), danach je Ansatz Anzahl und Anteil gleicher Urteile
        werte = [name, auswahl(typ)["frage_id"].nunique()]
        for variante in VARIANTEN:
            teil = auswahl(typ, variante)
            werte.append(anzahl_gleich(teil))
            werte.append(anteil_gleich(teil))
        zellen = schreibe(blatt, zeile, werte)
        # zellen[3::2] = vierte, sechste und achte Zelle (jede zweite ab der vierten), das sind die
        # Anteile. Sie werden als Prozent angezeigt.
        for zelle in zellen[3::2]:
            zelle.number_format = PROZENT
        # Die Gesamtzeile fett
        if typ == "Gesamt":
            for zelle in zellen:
                zelle.font = FETT
        zeile = zeile + 1
    # Spaltenbreiten in Zeichen
    breiten = {"A": 26, "B": 16, "C": 21, "D": 10, "E": 21, "F": 10, "G": 21, "H": 10}
    for buchstabe in breiten:
        blatt.column_dimensions[buchstabe].width = breiten[buchstabe]


def blatt_antworten(mappe):  # [Excel]
    """Blatt „Antworten“: eine Zeile je Antwort mit beiden Läufen nebeneinander, Wechsel farbig.
    Wofür: Zum Nachsehen, warum ein Urteil gewechselt hat. Antwort, Begründung und Abfrage
    beider Läufe stehen nebeneinander, Wechsel sind farbig markiert."""
    blatt = mappe.create_sheet("Antworten")
    kopfzeile(blatt, 1, SPALTEN_ANTWORTEN)
    # Zeile 1 ist die Kopfzeile, die Daten beginnen in Zeile 2. to_dict(orient="records") liefert
    # die Zeilen der Tabelle als Liste von Dictionaries (Spaltenname -> Wert).
    zeile = 2
    for antwort in vergleich[SPALTEN_ANTWORTEN].to_dict(orient="records"):
        werte = []
        for spalte in SPALTEN_ANTWORTEN:
            werte.append(zellwert(antwort[spalte]))
        zellen = schreibe(blatt, zeile, werte)
        # Hat das Urteil gewechselt (Spalte gleich = nein), wird die ganze Zeile farbig hinterlegt
        gewechselt = antwort["gleich"] == "nein"
        # Text oben in der Zelle, lange Texte mit Zeilenumbruch. Den ganzen Text zeigt Excel beim Anklicken.
        for nr in range(len(SPALTEN_ANTWORTEN)):
            umbrechen = SPALTEN_ANTWORTEN[nr] in LANGE_TEXTE
            zellen[nr].alignment = Alignment(vertical="top", wrap_text=umbrechen)
            if gewechselt:
                zellen[nr].fill = WECHSEL_FARBE
        blatt.row_dimensions[zeile].height = ZEILENHOEHE
        zeile = zeile + 1
    blatt.auto_filter.ref = blatt.dimensions   # Filter-Pfeile in der Kopfzeile
    blatt.freeze_panes = "D2"                  # Kopfzeile und frage_id, typ, variante bleiben sichtbar
    # Spaltenbreite: lange Texte fest 45 Zeichen, sonst nach dem längsten Eintrag (mit Kopfzeile)
    # plus 2 Zeichen, mindestens 10 und höchstens 30 Zeichen.
    # blatt.columns liefert die Spalten des Blatts, jede als Folge ihrer Zellen.
    for spalte in blatt.columns:
        if spalte[0].value in LANGE_TEXTE:
            breite = 45
        else:
            laengste = 0
            for zelle in spalte:
                if zelle.value is None:
                    text = ""
                else:
                    text = str(zelle.value)
                if len(text) > laengste:
                    laengste = len(text)
            breite = laengste + 2
            if breite < 10:
                breite = 10
            if breite > 30:
                breite = 30
        blatt.column_dimensions[spalte[0].column_letter].width = breite


def blatt_erklaerung(mappe):  # [Excel]
    """Blatt „Erklärung“: Quelldateien und Datum, danach je Blatt Beschreibung und Spalten.
    Wofür: Damit die Excel-Datei auch ohne diesen Code verständlich ist. Quelldateien und Datum
    zeigen, aus welchen Läufen sie stammt."""
    blatt = mappe.create_sheet("Erklärung")
    blatt.cell(row=1, column=1, value="Erklärung der Blätter und Spalten").font = TITEL
    # Aus welchen Dateien und wann die Auswertung erstellt wurde
    schreibe(blatt, 2, ["Lauf 1", f"{pfad_lauf1.name} mit {pfad_lauf1.stem}_bewertung.csv"])
    schreibe(blatt, 3, ["Lauf 2", f"{pfad_lauf2.name} mit {pfad_lauf2.stem}_bewertung.csv"])
    schreibe(blatt, 4, ["Erstellt", datetime.now().strftime("%d.%m.%Y %H:%M")])
    schreibe(blatt, 5, ["Einstellungen", "In beiden Läufen gleich (geprüft anhand der gespeicherten Einstellungen "
                                         "von Experiment und Bewertung)."])
    # Je Blatt: Name und Beschreibung, darunter eine Tabelle mit den Spalten
    zeile = 7
    for name in ERKLAERUNG:
        beschreibung = ERKLAERUNG[name][0]
        spalten = ERKLAERUNG[name][1]
        blatt.cell(row=zeile, column=1, value=f"Blatt „{name}“").font = TITEL
        blatt.cell(row=zeile + 1, column=1, value=beschreibung)
        kopfzeile(blatt, zeile + 2, ["Spalte", "Bedeutung"])
        zeile = zeile + 3
        # Je Spalte eine Zeile: Name der Spalte und ihre Bedeutung
        for spalte, bedeutung in spalten:
            zellen = schreibe(blatt, zeile, [spalte, bedeutung])
            zellen[0].alignment = Alignment(vertical="top")
            zellen[1].alignment = Alignment(wrap_text=True, vertical="top")
            zeile = zeile + 1
        zeile = zeile + 1   # Leerzeile vor dem nächsten Blatt
    # Spaltenbreiten in Zeichen
    blatt.column_dimensions["A"].width = 38
    blatt.column_dimensions["B"].width = 100


# --- Aufruf ---------------------------------------------------------------------------------

# Befehlszeile: die Experimentdateien beider Läufe. Die Bewertungen liegen jeweils daneben.
parser = argparse.ArgumentParser(description="Stabilitätscheck: Urteile aus zwei Läufen vergleichen")
parser.add_argument("lauf1", help="Experimentdatei von Lauf 1, z. B. ergebnisse/experiment_lauf1.csv")
parser.add_argument("lauf2", help="Experimentdatei von Lauf 2, z. B. ergebnisse/experiment_lauf2.csv")
args = parser.parse_args()

# resolve macht aus der Angabe auf der Befehlszeile einen vollständigen Pfad
pfad_lauf1 = Path(args.lauf1).resolve()
pfad_lauf2 = Path(args.lauf2).resolve()
if pfad_lauf1 == pfad_lauf2:
    raise SystemExit("Abbruch: Lauf 1 und Lauf 2 sind dieselbe Datei.")

# --- Schritt 1: Beide Läufe einlesen und die Einstellungen vergleichen ----------------------

lauf1, einstellungen1 = lies_lauf(pfad_lauf1)
lauf2, einstellungen2 = lies_lauf(pfad_lauf2)
# Experiment: alles muss gleich sein, außer dem Zeitpunkt. Bewertung: außerdem der Dateiname.
pruefe_gleiche_einstellungen("des Experiments", einstellungen1["experiment"], einstellungen2["experiment"],
                             ["erstellt_am"])
pruefe_gleiche_einstellungen("der Bewertung", einstellungen1["bewertung"], einstellungen2["bewertung"],
                             ["erstellt_am", "experimentdatei"])
# Fragenkatalog für die Musterlösungen und die Reihenfolge der Fragen. Welcher Katalog benutzt
# wurde, steht in den Einstellungen des Experiments.
katalog = lies(E.DATEN / einstellungen1["experiment"]["fragenkatalog"])

# --- Schritt 2: Antworten aus Lauf 2 denen aus Lauf 1 zuordnen -------------------------------

# Aus jedem Lauf die Angaben aus JE_LAUF. rename benennt die Spalten um, z. B. correctness ->
# correctness_lauf1. So können beide Läufe nebeneinanderstehen, ohne dass ein Spaltenname doppelt ist.
eins = lauf1[["frage_id", "variante"] + JE_LAUF].rename(columns=umbenennung("_lauf1"))
zwei = lauf2[["frage_id", "typ", "variante", "frage"] + JE_LAUF].rename(columns=umbenennung("_lauf2"))
# Jede Antwort aus Lauf 2 bekommt die Antwort auf dieselbe Frage in derselben Variante aus Lauf 1
# (merge wie SVERWEIS, how="left": alle Antworten aus Lauf 2 bleiben erhalten)
vergleich = zwei.merge(eins, on=["frage_id", "variante"], how="left", validate="one_to_one")
# isna() ist wahr, wenn es zu einer Antwort aus Lauf 2 keine passende Antwort in Lauf 1 gibt
fehlt = vergleich[vergleich["correctness_lauf1"].isna()]
if not fehlt.empty:
    liste = ", ".join(fehlt["frage_id"] + "/" + fehlt["variante"])
    raise SystemExit(f"Abbruch: Diese Antworten aus Lauf 2 fehlen in Lauf 1: {liste}")
# Dazu die Musterlösung aus dem Fragenkatalog, fehlende Werte als leerer Text
vergleich = vergleich.merge(katalog[["frage_id", "musterloesung"]], on="frage_id", how="left")
vergleich = vergleich.fillna("")

# Gleiches Urteil heißt: derselbe Wert von correctness in beiden Läufen. Zuerst bekommen alle
# Zeilen "nein". loc[Bedingung, Spalte] schreibt danach "ja" nur in die Zeilen mit gleichem Urteil.
vergleich["gleich"] = "nein"
vergleich.loc[vergleich["correctness_lauf1"] == vergleich["correctness_lauf2"], "gleich"] = "ja"

# Reihenfolge wie im Fragenkatalog, je Frage die Varianten wie in VARIANTEN. Dafür bekommt jede
# frage_id ihre Position im Katalog und jede Variante ihre Position in VARIANTEN (0, 1, 2 ...).
# map ersetzt jeden Wert der Spalte durch den Wert aus dem Dictionary. Nach diesen beiden
# Hilfsspalten wird sortiert, danach werden sie wieder entfernt (drop).
position_frage = {}
nr = 0
for frage_id in katalog["frage_id"]:
    position_frage[frage_id] = nr
    nr = nr + 1
position_variante = {}
for nr in range(len(VARIANTEN)):
    position_variante[VARIANTEN[nr]] = nr
vergleich["_frage"] = vergleich["frage_id"].map(position_frage)
vergleich["_variante"] = vergleich["variante"].map(position_variante)
vergleich = vergleich.sort_values(["_frage", "_variante"])
vergleich = vergleich.drop(columns=["_frage", "_variante"])

# Fragetypen in der Reihenfolge des Fragenkatalogs, jeder einmal und nur die in Lauf 2 vorkommenden
typen_in_lauf2 = list(vergleich["typ"])
typen = []
for typ in katalog["typ"]:
    if typ in typen_in_lauf2 and typ not in typen:
        typen.append(typ)

# --- Schritt 3: Excel-Datei schreiben -------------------------------------------------------

# Neue Excel-Datei mit den drei Blättern, gespeichert neben der Experimentdatei von Lauf 2
mappe = Workbook()
blatt_uebersicht(mappe)
blatt_antworten(mappe)
blatt_erklaerung(mappe)
datei = pfad_lauf2.with_name(pfad_lauf2.stem + "_stabilitaet.xlsx")
mappe.save(datei)

# --- Kurzfassung im Terminal ----------------------------------------------------------------

print(f"Stabilitätscheck: {vergleich['frage_id'].nunique()} Fragen aus Lauf 2, "
      "gleiches Urteil (correctness) wie in Lauf 1:\n")
# Je Ansatz eine Zeile: Anzahl und Anteil gleicher Urteile über alle Fragen.
# Die Angaben nach dem Doppelpunkt ({...:16}, {...:5.0%}) legen Breite und Prozentformat fest.
for variante in VARIANTEN:
    teil = auswahl("Gesamt", variante)
    if not teil.empty:
        print(f"  {NAME[variante]:16}{anzahl_gleich(teil):3} von {len(teil):3}   {anteil_gleich(teil):5.0%}")
# Danach jede Antwort, deren Urteil gewechselt hat, mit dem Urteil aus Lauf 1 und Lauf 2
gewechselt = vergleich[vergleich["gleich"] == "nein"]
if gewechselt.empty:
    print("\nKein Urteil hat gewechselt.")
else:
    print(f"\nGewechselt ({len(gewechselt)}):")
    for antwort in gewechselt.to_dict(orient="records"):
        print(f"  {antwort['frage_id']:8}{NAME[antwort['variante']]:16}"
              f"{antwort['correctness_lauf1']} -> {antwort['correctness_lauf2']}")
print(f"\nGespeichert in {datei.relative_to(E.PROJEKT)}")
