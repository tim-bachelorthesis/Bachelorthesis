"""
Eigene Stichprobe: Ausgewählte Antworten selbst bewerten und mit dem Urteil des Bewerters vergleichen.

Schritt 1, Prüfliste erstellen (Aufruf ohne --auswerten):
  Aus Lauf 1 kommen je Fragetyp und Ansatz gleich viele Antworten in die Stichprobe, nur von
  GraphRAG und Text-to-Cypher und nur aus den vier Fragetypen (FRAGETYPEN in einstellungen.py),
  also keine Zusatzfragen. Dafür werden alle infrage kommenden Antworten mit einem festen
  Startwert zufällig gemischt. Je Fragetyp und Ansatz kommen die ersten in die Stichprobe.
  Derselbe Startwert ergibt immer dieselbe Auswahl. Anzahl und Startwert stehen in
  einstellungen.py (STICHPROBE_ANZAHL, STICHPROBE_STARTWERT). Antworten mit
  gescheiterter Abfrage kommen nicht infrage, weil es zu ihnen kein Urteil des Bewerters gibt.
  Die Prüfliste (Excel) zeigt Frage, Musterlösung, Antwort und Kontext, aber kein Urteil des
  Bewerters. Leer sind die Spalten für das eigene Urteil (correctness_eigen, supported_eigen) und
  für eine Bemerkung. Lange Kontexte sind in der Zelle gekürzt. Vollständig steht jeder Kontext
  in einer eigenen Textdatei.
Schritt 2, auswerten (Aufruf mit --auswerten, nach dem Ausfüllen):
  Jedes eigene Urteil wird dem Urteil des Bewerters gegenübergestellt. Ergebnis ist eine zweite
  Excel-Datei mit der Übereinstimmung in Prozent, Cohens Kappa für correctness (mit dem
  Schwellenwert KAPPA_SCHWELLE aus einstellungen.py) und allen Angaben je Antwort. Für supported
  steht die Übereinstimmung zusätzlich ohne die Antworten, die beide Seiten mit no_answer
  bewertet haben (bei no_answer ist supported per Festlegung immer yes).

Dateien neben der Experimentdatei, z. B. für ergebnisse/experiment_lauf1.csv:
  experiment_lauf1_stichprobe_pruefliste.xlsx   Prüfliste zum Ausfüllen
  experiment_lauf1_stichprobe_kontexte/         vollständiger Kontext je Antwort als Textdatei
  experiment_lauf1_stichprobe_auswahl.json      Startwert, Anzahl und ausgewählte Antworten
  experiment_lauf1_stichprobe_vergleich.xlsx    Ergebnis von Schritt 2
Eine vorhandene Prüfliste wird nie überschrieben, damit keine Eintragungen verloren gehen.

Aufruf im Projektordner:
  python skripte/11_stichprobe.py ergebnisse/experiment_lauf1.csv               Prüfliste erstellen
  python skripte/11_stichprobe.py ergebnisse/experiment_lauf1.csv --anzahl 2    Test mit 2 je Fragetyp und Ansatz
  python skripte/11_stichprobe.py ergebnisse/experiment_lauf1.csv --auswerten   ausgefüllte Prüfliste auswerten

Ablauf von erstelle_pruefliste() (Schritt 1 der Stichprobe):
  Schritt 1  Antworten, Urteile und Fragenkatalog einlesen         lies_antworten()
  Schritt 2  Stichprobe ziehen                                     ziehe_stichprobe()
  Schritt 3  Kontextdateien, Auswahl (JSON) und Prüfliste (Excel)  schreibe_kontextdatei(),
             mit den Blättern Prüfliste und Anleitung schreiben    blatt_pruefliste(), blatt_anleitung()
  Kurzfassung im Terminal                                          zeige_ziehung()
Ablauf von werte_aus() (Schritt 2 der Stichprobe):
  Schritt 1  Auswahl und ausgefüllte Prüfliste einlesen und prüfen lies_pruefliste(), pruefe_eintragungen()
  Schritt 2  Eigene Urteile und Urteile des Bewerters              fuehre_zusammen()
             zusammenführen und vergleichen
  Schritt 3  Vergleichsdatei (Excel) mit den Blättern Übersicht,   blatt_uebersicht(), kappa(),
             Vergleich und Erklärung schreiben                     gegenueberstellung(), blatt_vergleich(),
                                                                   blatt_erklaerung(),
                                                                   ohne_beidseitige_ablehnung()
  Kurzfassung im Terminal                                          zeige_uebereinstimmung()
"""
# Aufbau dieser Datei, von oben nach unten:
#   Feste Angaben              Ansätze, erlaubte Werte, Spalten, Farben und Texte
#   Hilfsfunktionen: Daten     einlesen, Kontextdateien schreiben, zählen (für beide Schritte)
#   Hilfsfunktionen: Excel     Zellen, Links und Spaltenbreiten (für beide Schritte)
#   Schritt 1 der Stichprobe   Prüfliste erstellen, Ablauf in erstelle_pruefliste
#   Schritt 2 der Stichprobe   ausgefüllte Prüfliste auswerten, Ablauf in werte_aus
#   Aufruf                     Hier startet das Skript: ohne --auswerten Schritt 1, mit Schritt 2.
# Python liest zuerst alle Funktionen ein und führt dann den Teil „Aufruf“ aus. Eine Funktion muss
# dabei vor ihrem Aufruf stehen, deshalb steht der Aufruf am Ende.
#
# Markierungen an den Funktionen:
#   [Excel]                arbeitet nur mit einer Excel-Datei (Zellen, Formate, Links, Lesen)
#   [Excel + Rechnung]     schreibt ins Blatt und rechnet dabei, dahinter steht, wo gerechnet wird
#   [Terminal + Rechnung]  schreibt die Kurzfassung ins Terminal und rechnet dafür selbst
#   [Ablauf + Excel]       steuert einen Schritt der Stichprobe, schreibt am Ende eine Excel-Datei
# Funktionen ohne Markierung lesen, prüfen oder rechnen und schreiben nichts in eine Excel-Datei.

# Standardbibliothek: Befehlszeile, JSON, Zeitstempel und Dateipfade
import argparse
import json
from datetime import datetime
from pathlib import Path

# pandas: Tabellen auswerten. openpyxl: Excel-Dateien schreiben und lesen.
import pandas as pd
from openpyxl import Workbook, load_workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

import einstellungen as E

# --- Feste Angaben zur Stichprobe -----------------------------------------------------------
# Anzahl je Fragetyp und Ansatz und Startwert für den Zufall stehen in einstellungen.py.

LAUF = "1"             # die Stichprobe stammt aus dem Hauptlauf
ANSAETZE = ["graphrag", "text2cypher"]
NAME = {"graphrag": "GraphRAG", "text2cypher": "Text-to-Cypher"}

# Erlaubte Werte für das eigene Urteil, dieselben wie beim Bewerter (08_bewertung.py)
ERLAUBTE_WERTE = {
    "correctness": ["correct", "partial", "incorrect", "no_answer"],
    "supported": ["yes", "partial", "no"],
}

# Spalten der Prüfliste. Die drei Spalten in EINGABE bleiben leer und werden selbst ausgefüllt.
SPALTEN_PRUEFLISTE = ["nr", "frage_id", "typ", "frage", "musterloesung", "antwort",
                      "correctness_eigen", "supported_eigen", "bemerkung",
                      "quelle_musterloesung", "cypher", "kontext", "kontextdatei"]
EINGABE = ["correctness_eigen", "supported_eigen", "bemerkung"]

# Spalten des Blatts "Vergleich" in der zweiten Datei
SPALTEN_VERGLEICH = ["nr", "frage_id", "typ", "variante", "frage", "musterloesung", "antwort",
                     "correctness_bewerter", "correctness_eigen", "correctness_gleich",
                     "supported_bewerter", "supported_eigen", "supported_gleich",
                     "reasoning", "bemerkung", "context_sufficient", "traceable",
                     "quelle_musterloesung", "cypher", "kontext", "kontextdatei"]

# Diese Spalten brechen in der Zelle um. Der Kontext nicht, er ist dafür zu lang.
LANGE_TEXTE = ["frage", "musterloesung", "antwort", "bemerkung", "quelle_musterloesung", "cypher", "reasoning"]
ZEILENHOEHE = 75                 # Punkte, etwa fünf Textzeilen
MAX_ZEICHEN_ZELLE = 32_000       # eine Excel-Zelle fasst höchstens 32.767 Zeichen

# Schriften, Farben und Zahlenformat für Anteile (0% = Prozent ohne Nachkommastelle)
TITEL = Font(bold=True, size=13)
FETT = Font(bold=True)
KOPF_FARBE = PatternFill("solid", fgColor="D9E1F2")
EINGABE_FARBE = PatternFill("solid", fgColor="FFF2CC")       # Spalten zum Ausfüllen
ABWEICHUNG_FARBE = PatternFill("solid", fgColor="F8CBAD")    # Zeilen mit abweichendem Urteil
GLEICH_FARBE = PatternFill("solid", fgColor="C6EFCE")        # Diagonale der Gegenüberstellung
PROZENT = "0%"

# Anleitung in der Prüfliste. Die Bedeutung der Werte entspricht der Anweisung an den Bewerter
# (BEWERTUNG_MIT_KONTEXT in einstellungen.py), übersetzt ins Deutsche.
ANLEITUNG = [
    "Jede Zeile ist eine Antwort von GraphRAG oder Text-to-Cypher aus Lauf 1, zufällig ausgewählt, je Fragetyp "
    "und Ansatz gleich viele, nur aus den vier Fragetypen (keine Zusatzfragen). Das Urteil des Bewerters steht "
    "bewusst nicht in dieser Datei.",
    "Es gelten dieselben Regeln wie für den Bewerter (Werte und Zahlenregel unten). Die Länge einer Antwort soll "
    "das Urteil nicht beeinflussen.",
    "",
    "1. correctness_eigen: Die Antwort mit der Musterlösung vergleichen und einen Wert aus der Liste in der Zelle wählen.",
    "2. supported_eigen: Prüfen, ob jede Zahl und jede Kernaussage der Antwort im Kontext steht. Der Kontext steht "
    "in der Spalte kontext, vollständig in der Textdatei aus der Spalte kontextdatei (Link). Vor „no“ oder "
    "„partial“ immer im vollständigen Kontext suchen (Cmd+F).",
    "3. Bei Text-to-Cypher besteht der Kontext aus den Ergebniszeilen der Abfrage in der Spalte cypher. "
    "Der Bewerter bekommt die Abfrage ebenfalls.",
    "4. bemerkung (freiwillig): z. B. eine kurze Begründung bei Zweifelsfällen.",
    "5. Als Excel-Datei (.xlsx) speichern, Name und Ort nicht ändern, keine Zeilen löschen. Sortieren und Filtern "
    "geht, die Zuordnung läuft über die Spalte nr.",
    "6. Danach auswerten: python skripte/11_stichprobe.py <Experimentdatei> --auswerten",
]
WERTE = [
    ("correctness_eigen", "correct", "Alle Punkte der Musterlösung sind enthalten und richtig, und nichts "
                                     "widerspricht der Musterlösung."),
    ("correctness_eigen", "partial", "Einige Punkte sind enthalten und richtig, andere fehlen, und nichts "
                                     "widerspricht der Musterlösung."),
    ("correctness_eigen", "incorrect", "Die Hauptaussage ist falsch, oder eine Angabe widerspricht der Musterlösung."),
    ("correctness_eigen", "no_answer", "Die Antwort sagt, dass die Information nicht vorliegt oder nicht bekannt ist."),
    ("supported_eigen", "yes / partial / no", "Steht jede Zahl und jede Kernaussage der Antwort im Kontext? Eine "
                                              "Angabe, die stimmt, aber nicht im Kontext steht, gilt als nicht belegt. "
                                              "Bei no_answer immer yes."),
    ("Zahlenregel", "", "Maßstab ist allein die Musterlösung aus dem Datensatz. Eine Zahl ist richtig, wenn sie dem "
                        "Wert der Musterlösung entspricht oder ihn mit weniger Stellen angibt, gerundet auf mindestens "
                        "drei gültige Stellen (z. B. 266.3 billion oder 266 billion für 266,330,000,000). Eine Zahl, "
                        "die genauer ist als die Musterlösung und davon abweicht, ist falsch (z. B. 156,753,093,002 für "
                        "157,000,000,000). Derselbe Wert in einer anderen Einheit oder Größenordnung (z. B. Milliarden "
                        "statt Millionen) ist richtig. Aktienzahlen müssen genau stimmen."),
    ("Zahlenregel (Wortlaut)", "", E.BEWERTUNG_ZAHLENREGEL),
]

# Erklärung der zweiten Datei: je Blatt eine kurze Beschreibung und die Spalten
ERKLAERUNG = {
    "Übersicht": (
        "Oben: Anteil der Antworten, bei denen eigenes Urteil und Urteil des Bewerters gleich sind, gesamt, je Ansatz "
        "und je Fragetyp. Direkt darunter zusätzlich die Übereinstimmung bei supported ohne die Antworten, die beide "
        "Seiten mit no_answer bewertet haben. Darunter Cohens Kappa für correctness über alle Antworten. Danach die "
        "Gegenüberstellung: "
        "Zeilen = eigenes Urteil, Spalten = Bewerter. Auf der grünen Diagonalen stimmen beide überein, alle anderen "
        "Felder sind Abweichungen.",
        [("Anzahl Antworten", "Zahl der Antworten in der Gruppe."),
         ("correctness gleich, supported gleich", "Zahl der Antworten mit gleichem Urteil."),
         ("in %", "Anteil der Antworten mit gleichem Urteil."),
         ("p_o", "Beobachtete Übereinstimmung bei correctness: Anteil der Antworten mit gleichem Urteil, derselbe "
                 "Wert wie „correctness gleich in %“ in der Zeile Gesamt."),
         ("p_e", "Zufällige Übereinstimmung: für jeden Wert (correct, partial, incorrect, no_answer) der Anteil beim "
                 "eigenen Urteil mal der Anteil beim Bewerter, addiert über alle Werte. Die Anzahlen dafür stehen "
                 "in der Gegenüberstellung correctness in der Spalte und der Zeile Summe."),
         ("Cohens Kappa", "(p_o - p_e) / (1 - p_e). 1 heißt volle Übereinstimmung, 0 heißt nicht mehr Übereinstimmung, "
                          "als durch Zufall zu erwarten wäre. Nicht berechenbar, wenn beide Seiten nur einen "
                          "einzigen Wert vergeben haben (p_e = 1)."),
         ("Kappa über Schwelle", "ja, wenn Kappa über KAPPA_SCHWELLE aus einstellungen.py liegt. Dann gelten die "
                                 "Urteile des Bewerters als zuverlässig."),
         ("supported ohne beidseitig no_answer", "Übereinstimmung bei supported ohne die Antworten, bei denen "
                                                "eigenes Urteil und Bewerter beide no_answer sind. Dort ist "
                                                "supported per Festlegung immer yes und stimmt ohne Prüfung "
                                                "überein.")]),
    "Vergleich": (
        "Eine Zeile je Antwort der Stichprobe. Zeilen mit mindestens einer Abweichung sind farbig hinterlegt. Mit den "
        "Pfeilen in der Kopfzeile lässt sich filtern, z. B. correctness_gleich = nein.",
        [("nr", "Nummer der Antwort in der Prüfliste."),
         ("frage_id, typ, variante", "Frage, Fragetyp und Ansatz (graphrag oder text2cypher)."),
         ("frage, musterloesung, antwort", "Die Frage, die richtige Antwort laut Fragenkatalog und die Antwort des Sprachmodells."),
         ("correctness_bewerter, correctness_eigen", "Urteil zur Korrektheit vom Bewerter und aus der Prüfliste."),
         ("supported_bewerter, supported_eigen", "Urteil „durch den Kontext belegt“ vom Bewerter und aus der Prüfliste."),
         ("correctness_gleich, supported_gleich", "ja, wenn beide Urteile gleich sind."),
         ("reasoning", "Begründung des Bewerters."),
         ("bemerkung", "Eigene Bemerkung aus der Prüfliste."),
         ("context_sufficient, traceable", "Weitere Urteile des Bewerters: Kontext ausreichend, Grundlage genannt."),
         ("quelle_musterloesung", "Herkunft der Musterlösung laut Fragenkatalog."),
         ("cypher", "Abfrage von Text-to-Cypher."),
         ("kontext", "Kontext, den das Sprachmodell bekommen hat, bei mehr als 32.000 Zeichen gekürzt."),
         ("kontextdatei", "Textdatei mit dem vollständigen Kontext.")]),
}


# --- Hilfsfunktionen: Daten -----------------------------------------------------------------
# Einlesen, Kontextdateien schreiben und zählen. Beide Schritte der Stichprobe nutzen sie.

def lies(pfad):
    """Liest eine CSV-Datei des Projekts (Semikolon, UTF-8). Alle Werte als Text, leere Felder als "".
    Wofür: lies_antworten liest damit Experiment, Bewertung und Fragenkatalog ein. Alles als
    Text, damit pandas nichts umwandelt und die Dateien sauber zusammenpassen."""
    return pd.read_csv(pfad, sep=";", encoding="utf-8-sig", dtype=str, keep_default_na=False)


def dateien(experiment_pfad):
    """Pfade aller Dateien der Stichprobe. Sie liegen neben der Experimentdatei.
    Wofür: Beide Schritte der Stichprobe finden ihre Dateien über diese eine Stelle. So stimmen
    die Namen in Schritt 1 und Schritt 2 immer überein."""
    # stem = Dateiname ohne Endung, z. B. experiment_lauf1. with_name ergibt denselben Ordner mit
    # einem anderen Dateinamen, z. B. ergebnisse/experiment_lauf1_stichprobe_pruefliste.xlsx.
    basis = experiment_pfad.stem + "_stichprobe"
    return {"pruefliste": experiment_pfad.with_name(basis + "_pruefliste.xlsx"),
            "kontexte": experiment_pfad.with_name(basis + "_kontexte"),
            "auswahl": experiment_pfad.with_name(basis + "_auswahl.json"),
            "vergleich": experiment_pfad.with_name(basis + "_vergleich.xlsx")}


def lies_antworten(experiment_pfad):
    """Liest Experiment, Bewertung und Fragenkatalog und führt sie zusammen, eine Zeile je Antwort.
    Gibt außerdem den Fragenkatalog, die Bewertungsdatei und den Namen des Katalogs zurück.
    Wofür: Beide Schritte brauchen jede Antwort mit Musterlösung und Urteil des Bewerters. Sie
    bricht ab, wenn ein Urteil fehlt, weil sich eine Antwort ohne Urteil nicht vergleichen
    lässt."""
    # Die Bewertung liegt neben der Experimentdatei: gleicher Name mit der Endung _bewertung.csv
    bewertung_pfad = experiment_pfad.with_name(experiment_pfad.stem + "_bewertung.csv")
    # Beide Dateien müssen vorhanden sein
    for pfad in [experiment_pfad, bewertung_pfad]:
        if not pfad.exists():
            raise SystemExit(f"Abbruch: {pfad.name} gibt es nicht.")
    experiment = lies(experiment_pfad)
    bewertung = lies(bewertung_pfad)
    # Welcher Fragenkatalog benutzt wurde, steht in den Einstellungen des Experiments
    # (JSON-Datei neben der Experimentdatei, json.loads macht daraus ein Dictionary)
    einstellungsdatei = experiment_pfad.with_name(experiment_pfad.stem + "_einstellungen.json")
    einstellungen = json.loads(einstellungsdatei.read_text(encoding="utf-8"))
    katalog = lies(E.DATEN / einstellungen["fragenkatalog"])
    # Hat ein Katalog keine Spalte quelle_musterloesung, bleibt sie in der Prüfliste leer
    if "quelle_musterloesung" not in katalog.columns:
        katalog["quelle_musterloesung"] = ""
    # merge verbindet die Tabellen über gemeinsame Spalten, ähnlich wie SVERWEIS in Excel.
    # how="left": Alle Antworten bleiben erhalten. validate: höchstens ein Urteil je Antwort.
    urteilsspalten = ["lauf", "frage_id", "variante", "correctness", "context_sufficient", "supported",
                      "traceable", "reasoning"]
    antworten = experiment.merge(bewertung[urteilsspalten], on=["lauf", "frage_id", "variante"],
                                 how="left", validate="one_to_one")
    antworten = antworten.merge(katalog[["frage_id", "musterloesung", "quelle_musterloesung"]],
                                on="frage_id", how="left")
    antworten = antworten.fillna("")   # fehlende Werte nach dem Zusammenführen als leeren Text
    # Ohne Urteil des Bewerters lässt sich eine Antwort später nicht vergleichen.
    # antworten[Bedingung] behält nur die Zeilen, für die die Bedingung zutrifft (wie ein Filter in Excel).
    ohne_urteil = antworten[antworten["correctness"] == ""]
    if not ohne_urteil.empty:
        # Kennungen der betroffenen Antworten, z. B. "FA1a/graphrag", durch Kommas getrennt
        liste = ", ".join(ohne_urteil["frage_id"] + "/" + ohne_urteil["variante"])
        raise SystemExit(f"Abbruch: Für diese Antworten fehlt ein Urteil: {liste}\n"
                         "Zuerst 08_bewertung.py vollständig ausführen.")
    return antworten, katalog, bewertung_pfad, einstellungen["fragenkatalog"]


def typen_in_reihenfolge(katalog, tabelle):
    """Fragetypen in der Reihenfolge des Fragenkatalogs, jeder einmal und nur die in der Tabelle
    vorkommenden.
    Wofür: Die Fragetypen erscheinen in der Auswahl, im Terminal und in der Übersicht in
    derselben Reihenfolge wie im Fragenkatalog."""
    typen_in_tabelle = list(tabelle["typ"])
    typen = []
    for typ in katalog["typ"]:
        if typ in typen_in_tabelle and typ not in typen:
            typen.append(typ)
    return typen


def schreibe_kontextdatei(ordner, zeile, stellen):
    """Schreibt Frage, Antwort, Abfrage und den vollständigen Kontext einer Antwort in eine
    Textdatei und gibt den Dateinamen zurück, z. B. 07_FA1a.txt.
    Wofür: Der Kontext ist oft länger, als eine Excel-Zelle fasst. In der Textdatei steht er
    vollständig, damit sich supported_eigen am ganzen Kontext prüfen lässt."""
    # Dateiname: Nummer mit führenden Nullen, damit die Dateien im Ordner richtig sortiert sind,
    # dazu die frage_id. zfill füllt links mit Nullen auf, z. B. "7".zfill(2) -> "07".
    nummer = str(zeile["nr"]).zfill(stellen)
    name = f"{nummer}_{zeile['frage_id']}.txt"
    # Die Teile der Datei: Überschrift, Frage, Antwort, bei Text-to-Cypher die Abfrage, dann der Kontext
    teile = []
    teile.append(f"Nr. {zeile['nr']}, Frage {zeile['frage_id']}")
    teile.append(f"Frage:\n{zeile['frage']}")
    teile.append(f"Antwort:\n{zeile['antwort']}")
    if zeile["cypher"]:
        teile.append(f"Abfrage, deren Ergebnis der Kontext ist:\n{zeile['cypher']}")
    laenge = f"{len(zeile['kontext']):,}".replace(",", ".")   # Länge mit Tausenderpunkt, z. B. 9.197
    teile.append(f"Kontext ({laenge} Zeichen), so wie ihn das Sprachmodell bekommen hat:\n{zeile['kontext']}")
    # Die Teile mit einer Leerzeile dazwischen als Textdatei speichern
    (ordner / name).write_text("\n\n".join(teile) + "\n", encoding="utf-8")
    return name


def anzahl_in_gruppe(tabelle, typ, variante):
    """Zahl der Zeilen einer Tabelle mit diesem Fragetyp und Ansatz.
    Wofür: Zählt für die Auswahl (JSON) und die Kurzfassung im Terminal, wie viele Antworten je
    Fragetyp und Ansatz infrage kamen und wie viele gezogen wurden."""
    # Beide Bedingungen ergeben je Zeile True oder False, & verbindet sie mit "und", sum() zählt die True-Werte
    return int(((tabelle["typ"] == typ) & (tabelle["variante"] == variante)).sum())


# --- Hilfsfunktionen: Excel -----------------------------------------------------------------
# Diese Funktionen rechnen nichts. Sie schreiben Zellen, Links und Spaltenbreiten.
# Beide Schritte der Stichprobe nutzen sie.

def schreibe(blatt, zeile, werte):  # [Excel]
    """Schreibt eine Liste von Werten ab Spalte A in eine Zeile und gibt die Zellen zurück.
    Wofür: Jede Tabellenzeile in beiden Excel-Dateien wird hiermit geschrieben. Die
    zurückgegebenen Zellen kann der Aufrufer danach formatieren."""
    zellen = []
    spalte = 1   # Spalte A
    for wert in werte:
        zellen.append(blatt.cell(row=zeile, column=spalte, value=wert))
        spalte = spalte + 1
    return zellen


def kopfzeile(blatt, zeile, werte):  # [Excel]
    """Schreibt eine fett gedruckte, farbig hinterlegte Kopfzeile und gibt die Zellen zurück.
    Wofür: Kopfzeilen aller Tabellen, damit sie in beiden Excel-Dateien gleich aussehen. Die
    zurückgegebenen Zellen braucht die Prüfliste, um die Spalten zum Ausfüllen gelb zu färben."""
    zellen = schreibe(blatt, zeile, werte)
    for zelle in zellen:
        zelle.font = FETT
        zelle.fill = KOPF_FARBE
    return zellen


def zellwert(wert):  # [Excel]
    """Bereitet einen Wert für eine Excel-Zelle vor. Texte ohne Steuerzeichen (Excel lehnt sie ab)
    und gekürzt auf MAX_ZEICHEN_ZELLE, Zahlen unverändert.
    Wofür: Prüfliste und Blatt Vergleich. Steuerzeichen würden das Schreiben abbrechen und zu
    lange Texte passen nicht in eine Excel-Zelle (höchstens 32.767 Zeichen). Zahlen wie nr
    bleiben Zahlen, damit Excel nach ihnen sortieren kann."""
    # Zahlen (z. B. die Spalte nr) bleiben, wie sie sind
    if not isinstance(wert, str):
        return wert
    # ILLEGAL_CHARACTERS_RE findet die Steuerzeichen, sub("", ...) entfernt sie,
    # [:MAX_ZEICHEN_ZELLE] behält nur die ersten Zeichen
    return ILLEGAL_CHARACTERS_RE.sub("", wert)[:MAX_ZEICHEN_ZELLE]


def kontext_fuer_zelle(kontext, dateiname):  # [Excel]
    """Kontext für die Zelle. Ist er zu lang, wird er gekürzt und am Ende auf die Textdatei verwiesen.
    Wofür: Zeigt den Kontext direkt in der Prüfliste und im Blatt Vergleich. Der Hinweis am Ende
    macht klar, dass ein Teil fehlt und wo der vollständige Kontext steht."""
    kontext = ILLEGAL_CHARACTERS_RE.sub("", kontext)
    if len(kontext) <= MAX_ZEICHEN_ZELLE:
        return kontext
    # {:,} schreibt die Zahl mit Komma als Tausendertrenner (51,894), replace macht daraus 51.894
    laenge = f"{len(kontext):,}".replace(",", ".")
    hinweis = f"\n[gekürzt, {laenge} Zeichen, vollständig in {dateiname}]"
    # Vom Kontext nur so viel, dass er zusammen mit dem Hinweis genau in die Zelle passt
    return kontext[:MAX_ZEICHEN_ZELLE - len(hinweis)] + hinweis


def als_link(zelle, ziel):  # [Excel]
    """Macht aus einer Zelle einen Link auf eine Datei (Pfad relativ zur Excel-Datei).
    Wofür: Die Spalte kontextdatei öffnet die Textdatei mit dem vollständigen Kontext per Klick."""
    zelle.hyperlink = ziel
    zelle.font = Font(color="0563C1", underline="single")   # blau und unterstrichen wie ein Link


def spaltenbuchstabe(spalten, name):  # [Excel]
    """Buchstabe einer Spalte in der Excel-Datei, z. B. G für correctness_eigen. index() zählt ab 0,
    Excel-Spalten ab 1, deshalb + 1. get_column_letter macht aus der Nummer den Buchstaben.
    Wofür: Auswahllisten und Spaltenbreiten brauchen den Buchstaben einer Spalte. So stimmt er
    auch, wenn sich die Reihenfolge der Spalten ändert."""
    return get_column_letter(spalten.index(name) + 1)


def spaltenbreiten(blatt, lange_texte, breite_lang=50):  # [Excel]
    """Lange Texte fest breite_lang Zeichen, sonst nach dem längsten Eintrag (10 bis 30 Zeichen).
    Wofür: Prüfliste und Blatt Vergleich bekommen lesbare Spaltenbreiten, lange Texte eine feste
    Breite mit Zeilenumbruch."""
    # Je Spalte: längster Eintrag plus 2 Zeichen, mindestens 10 und höchstens 30 Zeichen.
    # Gezählt werden höchstens die ersten 100 Zeichen eines Eintrags ([:100]).
    # blatt.columns liefert die Spalten des Blatts, jede als Folge ihrer Zellen.
    for spalte in blatt.columns:
        if spalte[0].value in lange_texte:
            breite = breite_lang
        else:
            laengste = 0
            for zelle in spalte:
                if zelle.value is None:
                    text = ""
                else:
                    text = str(zelle.value)
                if len(text[:100]) > laengste:
                    laengste = len(text[:100])
            breite = laengste + 2
            if breite < 10:
                breite = 10
            if breite > 30:
                breite = 30
        blatt.column_dimensions[spalte[0].column_letter].width = breite


# --- Schritt 1 der Stichprobe: Prüfliste erstellen ------------------------------------------

def ziehe_stichprobe(antworten, anzahl, experiment_name):
    """Wählt je Fragetyp und Ansatz zufällig `anzahl` Antworten aus. Gibt alle infrage kommenden
    Antworten (kandidaten) und die Stichprobe mit laufender Nummer nr zurück.
    Wofür: Legt fest, welche Antworten selbst bewertet werden (mit den Einstellungen 6 je
    Fragetyp und Ansatz, also 48). Der feste Startwert macht die Auswahl wiederholbar, und die
    Urteile des Bewerters spielen bei der Auswahl keine Rolle."""
    # Infrage kommen Antworten aus Lauf 1 von GraphRAG und Text-to-Cypher mit status ok (eine
    # gescheiterte Abfrage hat kein Urteil des Bewerters), nur aus den vier Fragetypen.
    # & verbindet die Bedingungen mit "und", isin prüft, ob der Wert in der Liste steht.
    kandidaten = antworten[(antworten["lauf"] == LAUF) & antworten["variante"].isin(ANSAETZE)
                           & (antworten["status"] == "ok") & antworten["typ"].isin(E.FRAGETYPEN)]
    if kandidaten.empty:
        raise SystemExit(f"Abbruch: {experiment_name} enthält keine Antworten von GraphRAG oder "
                         f"Text-to-Cypher aus Lauf {LAUF} zu den vier Fragetypen.")
    # sample(frac=1) mischt alle Zeilen in eine zufällige Reihenfolge, random_state ist der feste
    # Startwert. groupby(...).head(anzahl) nimmt danach je Fragetyp und Ansatz die ersten Zeilen
    # und behält dabei die gemischte Reihenfolge. Das ist zugleich die Reihenfolge der Prüfliste.
    # reset_index(drop=True) nummeriert die Zeilen danach neu ab 0.
    gemischt = kandidaten.sample(frac=1, random_state=E.STICHPROBE_STARTWERT)
    stichprobe = gemischt.groupby(["typ", "variante"], sort=False).head(anzahl)
    stichprobe = stichprobe.reset_index(drop=True)
    # laufende Nummer 1, 2, 3 ... als erste Spalte (range endet vor dem zweiten Wert)
    stichprobe.insert(0, "nr", range(1, len(stichprobe) + 1))
    return kandidaten, stichprobe


def blatt_pruefliste(mappe, stichprobe, ordnername):  # [Excel]
    """Blatt „Prüfliste“: eine Zeile je Antwort der Stichprobe. Die Spalten für das eigene Urteil
    sind leer und gelb und haben eine Auswahlliste. Die Spalte kontextdatei verweist mit einem
    Link auf die Textdatei im Ordner `ordnername`.
    Wofür: Die Liste zum Ausfüllen der eigenen Urteile. Das Urteil des Bewerters fehlt bewusst,
    damit es die eigene Bewertung nicht beeinflusst."""
    # Eine neue Excel-Datei hat schon ein leeres Blatt, das hier verwendet wird
    blatt = mappe.active
    blatt.title = "Prüfliste"
    # Kopfzeile. Die Spalten zum Ausfüllen werden gelb hinterlegt.
    kopf = kopfzeile(blatt, 1, SPALTEN_PRUEFLISTE)
    for nr in range(len(SPALTEN_PRUEFLISTE)):
        if SPALTEN_PRUEFLISTE[nr] in EINGABE:
            kopf[nr].fill = EINGABE_FARBE
    # Je Antwort eine Zeile ab Zeile 2, in der gemischten Reihenfolge der Stichprobe.
    # to_dict("records") liefert je Zeile der Tabelle ein Dictionary.
    zeile_nr = 2
    for zeile in stichprobe.to_dict("records"):
        werte = []
        for spalte in SPALTEN_PRUEFLISTE:
            if spalte in EINGABE:
                werte.append(None)   # zum Ausfüllen, bleibt leer
            elif spalte == "kontext":
                werte.append(kontext_fuer_zelle(zeile["kontext"], zeile["kontextdatei"]))
            else:
                werte.append(zellwert(zeile[spalte]))
        zellen = schreibe(blatt, zeile_nr, werte)
        # Text oben in der Zelle, lange Texte mit Zeilenumbruch, die Spalten zum Ausfüllen gelb
        for nr in range(len(SPALTEN_PRUEFLISTE)):
            spalte = SPALTEN_PRUEFLISTE[nr]
            zellen[nr].alignment = Alignment(vertical="top", wrap_text=spalte in LANGE_TEXTE)
            if spalte in EINGABE:
                zellen[nr].fill = EINGABE_FARBE
        # Link auf die Textdatei, relativ zum Ordner der Prüfliste
        link_zelle = zellen[SPALTEN_PRUEFLISTE.index("kontextdatei")]
        als_link(link_zelle, f"{ordnername}/{zeile['kontextdatei']}")
        blatt.row_dimensions[zeile_nr].height = ZEILENHOEHE
        zeile_nr = zeile_nr + 1
    # Auswahlliste in den Spalten für das eigene Urteil, nur die erlaubten Werte. Das entspricht
    # in Excel „Daten > Datenüberprüfung > Liste“: Die Zelle zeigt einen Pfeil mit den Werten, ein
    # anderer Wert wird mit einer Fehlermeldung abgelehnt.
    for feld in ERLAUBTE_WERTE:
        werte = ERLAUBTE_WERTE[feld]
        buchstabe = spaltenbuchstabe(SPALTEN_PRUEFLISTE, f"{feld}_eigen")
        liste = DataValidation(type="list", formula1='"' + ",".join(werte) + '"', allow_blank=True,
                               showErrorMessage=True, errorTitle="Ungültiger Wert",
                               error="Bitte einen Wert aus der Liste wählen: " + ", ".join(werte))
        blatt.add_data_validation(liste)
        liste.add(f"{buchstabe}2:{buchstabe}{len(stichprobe) + 1}")   # alle Zeilen mit Antworten
    blatt.auto_filter.ref = blatt.dimensions   # Filter-Pfeile in der Kopfzeile
    blatt.freeze_panes = "C2"                  # Kopfzeile, nr und frage_id bleiben sichtbar
    # Spaltenbreiten: allgemein nach dem Inhalt, die Spalten zum Ausfüllen und der Kontext fest
    spaltenbreiten(blatt, LANGE_TEXTE)
    for spalte in EINGABE[:2]:   # [:2] = die ersten beiden, also correctness_eigen und supported_eigen
        blatt.column_dimensions[spaltenbuchstabe(SPALTEN_PRUEFLISTE, spalte)].width = 18
    blatt.column_dimensions[spaltenbuchstabe(SPALTEN_PRUEFLISTE, "kontext")].width = 60


def blatt_anleitung(mappe, angaben):  # [Excel]
    """Blatt „Anleitung“: Vorgehen (ANLEITUNG), Bedeutung der Werte und Zahlenregel (WERTE),
    darunter die Angaben zur Auswahl als Paare aus Beschriftung und Wert.
    Wofür: Erklärt beim Ausfüllen, welche Werte erlaubt sind und dass dieselben Regeln gelten
    wie für den Bewerter. Die Angaben zur Auswahl zeigen, woher die Stichprobe stammt."""
    anleitung = mappe.create_sheet("Anleitung")
    anleitung.cell(row=1, column=1, value="Anleitung zur Prüfliste").font = TITEL
    # Excel passt die Zeilenhöhe bei umbrochenem Text nicht immer selbst an. Deshalb wird sie
    # geschätzt: 15 Punkte je Textzeile, etwa 140 bzw. 95 Zeichen je Zeile.
    # Je Textzeile der Anleitung eine Zeile. merge_cells verbindet die Spalten A bis C zu einer
    # breiten Zelle, damit der Text Platz hat. // teilt ohne Rest (300 // 140 = 2).
    zeile_nr = 3
    for text in ANLEITUNG:
        anleitung.cell(row=zeile_nr, column=1, value=text).alignment = Alignment(wrap_text=True, vertical="top")
        anleitung.merge_cells(start_row=zeile_nr, start_column=1, end_row=zeile_nr, end_column=3)
        anleitung.row_dimensions[zeile_nr].height = 15 * (len(text) // 140 + 1)
        zeile_nr = zeile_nr + 1
    # Tabelle mit der Bedeutung der Werte und der Zahlenregel (aus WERTE)
    zeile_nr = zeile_nr + 1
    anleitung.cell(row=zeile_nr, column=1, value="Werte und Regeln").font = TITEL
    kopfzeile(anleitung, zeile_nr + 1, ["Spalte", "Wert", "Bedeutung"])
    zeile_nr = zeile_nr + 2
    for werte in WERTE:
        # werte ist ein Tupel aus Spalte, Wert und Bedeutung, list() macht daraus eine Liste
        for zelle in schreibe(anleitung, zeile_nr, list(werte)):
            zelle.alignment = Alignment(wrap_text=True, vertical="top")
        anleitung.row_dimensions[zeile_nr].height = 15 * (len(werte[2]) // 95 + 1)
        zeile_nr = zeile_nr + 1
    # Angaben zur Auswahl: Startwert, Anzahl, Quelldateien und Datum
    zeile_nr = zeile_nr + 1
    anleitung.cell(row=zeile_nr, column=1, value="Angaben zur Auswahl").font = TITEL
    for beschriftung, wert in angaben:
        zeile_nr = zeile_nr + 1
        schreibe(anleitung, zeile_nr, [beschriftung, wert])
    # Spaltenbreiten in Zeichen
    anleitung.column_dimensions["A"].width = 34
    anleitung.column_dimensions["B"].width = 20
    anleitung.column_dimensions["C"].width = 110


def zeige_ziehung(kandidaten, stichprobe, typen, anzahl, pfade):  # [Terminal + Rechnung]
    """Kurzfassung im Terminal: je Fragetyp und Ansatz, wie viele der infrage kommenden Antworten
    in der Stichprobe sind, und wo die Dateien liegen.
    Wofür: Zeigt nach dem Ziehen sofort, ob jede Gruppe voll besetzt ist und wo die Dateien
    liegen."""
    # Die Angaben nach dem Doppelpunkt ({...:14}, {...:>9}) legen die Breite fest
    # (> rechtsbündig, < linksbündig), damit die Spalten untereinander stehen.
    print(f"Kandidaten: {len(kandidaten)} Antworten aus Lauf {LAUF} "
          "(GraphRAG und Text-to-Cypher, ohne gescheiterte Abfragen)")
    print(f"Stichprobe: je Fragetyp und Ansatz {anzahl}, Startwert {E.STICHPROBE_STARTWERT}\n")
    kopf = f"  {'Fragetyp':14}"
    for variante in ANSAETZE:
        kopf = kopf + f"{NAME[variante]:>18}"
    print(kopf)
    for typ in typen:
        ausgabe = f"  {typ:14}"
        for variante in ANSAETZE:
            in_stichprobe = anzahl_in_gruppe(stichprobe, typ, variante)
            infrage = anzahl_in_gruppe(kandidaten, typ, variante)
            ausgabe = ausgabe + f"{in_stichprobe:>9} von {infrage:<4}"
        print(ausgabe)
    # Hinweis auf Gruppen mit weniger Antworten als gewünscht (dort sind alle in der Stichprobe)
    zu_klein = []
    for typ in typen:
        for variante in ANSAETZE:
            if anzahl_in_gruppe(kandidaten, typ, variante) < anzahl:
                zu_klein.append(f"{typ} / {NAME[variante]}")
    if zu_klein:
        print(f"\nHinweis: Weniger als {anzahl} Antworten in {', '.join(zu_klein)}. Dort sind alle in der Stichprobe.")
    print(f"\nPrüfliste mit {len(stichprobe)} Antworten gespeichert:")
    print(f"  {pfade['pruefliste'].relative_to(E.PROJEKT)}")
    print(f"  {pfade['kontexte'].relative_to(E.PROJEKT)}/ ({len(stichprobe)} Textdateien)")
    print(f"  {pfade['auswahl'].relative_to(E.PROJEKT)}")


def erstelle_pruefliste(experiment_pfad, anzahl):  # [Ablauf + Excel] schreibt am Ende die Prüfliste
    """Schritt 1 der Stichprobe: zieht die Stichprobe und schreibt Kontextdateien, Auswahl und Prüfliste.
    Wofür: Schritt 1 der Stichprobe, aufgerufen ohne --auswerten. Bricht ab, wenn es die
    Stichprobe schon gibt, damit keine Eintragungen überschrieben werden."""
    pfade = dateien(experiment_pfad)
    # Eine vorhandene Prüfliste nie überschreiben, sonst gehen Eintragungen verloren.
    # vorhanden: Namen der Dateien und Ordner der Stichprobe, die es schon gibt.
    vorhanden = []
    for art in ["pruefliste", "kontexte", "auswahl"]:
        if pfade[art].exists():
            vorhanden.append(pfade[art].name)
    if vorhanden:
        raise SystemExit(f"Abbruch: Die Stichprobe gibt es schon ({', '.join(vorhanden)}).\n"
                         "Sie wird nicht überschrieben, damit keine Eintragungen verloren gehen. Für eine neue "
                         "Stichprobe die alten Dateien vorher umbenennen oder verschieben.")

    # Schritt 1: Antworten, Urteile und Fragenkatalog einlesen
    antworten, katalog, bewertung_pfad, katalogname = lies_antworten(experiment_pfad)

    # Schritt 2: Stichprobe ziehen
    kandidaten, stichprobe = ziehe_stichprobe(antworten, anzahl, experiment_pfad.name)

    # Schritt 3a: vollständigen Kontext jeder Antwort in eine eigene Textdatei schreiben.
    # mkdir legt den Ordner an. Die neue Spalte kontextdatei enthält den Namen der Datei, z. B. 07_FA1a.txt.
    pfade["kontexte"].mkdir(parents=True)
    stellen = len(str(len(stichprobe)))   # 48 Antworten -> zweistellige Nummern im Dateinamen
    dateinamen = []
    for zeile in stichprobe.to_dict("records"):
        dateinamen.append(schreibe_kontextdatei(pfade["kontexte"], zeile, stellen))
    stichprobe["kontextdatei"] = dateinamen

    # Schritt 3b: Auswahl mit Startwert und Anzahl speichern. Daraus ordnet Schritt 2 jede Zeile
    # der Prüfliste wieder ihrer Antwort zu. Urteile des Bewerters stehen hier nicht.
    typen = typen_in_reihenfolge(katalog, kandidaten)
    # Zahl der infrage kommenden Antworten je Fragetyp und Ansatz, z. B. {"Fakt / GraphRAG": 12, ...}
    kandidaten_je_gruppe = {}
    for typ in typen:
        for variante in ANSAETZE:
            kandidaten_je_gruppe[f"{typ} / {NAME[variante]}"] = anzahl_in_gruppe(kandidaten, typ, variante)
    # Je ausgewählte Antwort Nummer, Frage, Fragetyp, Ansatz und Name der Kontextdatei
    ausgewaehlt = []
    for zeile in stichprobe.to_dict("records"):
        ausgewaehlt.append({"nr": int(zeile["nr"]), "frage_id": zeile["frage_id"], "typ": zeile["typ"],
                            "variante": zeile["variante"], "kontextdatei": zeile["kontextdatei"]})
    auswahl = {
        "erstellt_am": datetime.now().isoformat(timespec="seconds"),
        "skript": "11_stichprobe.py",
        "experimentdatei": experiment_pfad.name,
        "bewertungsdatei": bewertung_pfad.name,
        "fragenkatalog": katalogname,
        "lauf": int(LAUF),
        "ansaetze": ANSAETZE,
        "anzahl_je_gruppe": anzahl,
        "startwert": E.STICHPROBE_STARTWERT,
        "kandidaten_je_gruppe": kandidaten_je_gruppe,
        "antworten": ausgewaehlt,
    }
    # Als JSON-Datei speichern. ensure_ascii=False behält die Umlaute, indent=2 rückt die Datei lesbar ein.
    pfade["auswahl"].write_text(json.dumps(auswahl, ensure_ascii=False, indent=2), encoding="utf-8")

    # Schritt 3c: Prüfliste als Excel-Datei mit den Blättern Prüfliste und Anleitung
    mappe = Workbook()
    blatt_pruefliste(mappe, stichprobe, pfade["kontexte"].name)
    blatt_anleitung(mappe, [("Startwert", E.STICHPROBE_STARTWERT),
                            ("Antworten je Fragetyp und Ansatz", anzahl),
                            ("Antworten in der Stichprobe", len(stichprobe)),
                            ("Experiment", experiment_pfad.name),
                            ("Fragenkatalog", katalogname),
                            ("Kontextdateien", pfade["kontexte"].name),
                            ("Erstellt", datetime.now().strftime("%d.%m.%Y %H:%M"))])
    mappe.save(pfade["pruefliste"])

    zeige_ziehung(kandidaten, stichprobe, typen, anzahl, pfade)


# --- Schritt 2 der Stichprobe: ausgefüllte Prüfliste auswerten ------------------------------

def lies_pruefliste(pfad):  # [Excel] liest die ausgefüllte Prüfliste
    """Liest aus der ausgefüllten Prüfliste je Zeile nr, frage_id und die eigenen Eintragungen,
    jeweils als Text ohne Leerzeichen am Rand.
    Wofür: Holt die eigenen Urteile aus der ausgefüllten Excel-Datei. Leerzeichen am Rand werden
    entfernt, damit z. B. „correct “ trotzdem als correct zählt."""
    # Excel-Datei öffnen. data_only=True liefert die angezeigten Werte, nicht etwaige Formeln.
    mappe = load_workbook(pfad, data_only=True)
    if "Prüfliste" not in mappe.sheetnames:
        raise SystemExit(f"Abbruch: In {pfad.name} fehlt das Blatt „Prüfliste“.")
    # Alle Zeilen des Blatts als Listen von Werten. Die erste Zeile ist die Kopfzeile.
    # Eine leere Zelle liefert None, daraus wird ein leerer Text. strip() entfernt Leerzeichen am Rand.
    zeilen = list(mappe["Prüfliste"].iter_rows(values_only=True))
    kopf = []
    for wert in zeilen[0]:
        if wert is None:
            kopf.append("")
        else:
            kopf.append(str(wert).strip())
    # Die Spalten, die für die Auswertung gebraucht werden, müssen noch da sein
    benoetigt = ["nr", "frage_id"] + EINGABE
    fehlende_spalten = []
    for spalte in benoetigt:
        if spalte not in kopf:
            fehlende_spalten.append(spalte)
    if fehlende_spalten:
        raise SystemExit(f"Abbruch: In der Prüfliste fehlen die Spalten {', '.join(fehlende_spalten)}.")
    eintragungen = []
    for werte in zeilen[1:]:
        # Spaltennamen und Werte verbinden, z. B. {"nr": 3, "frage_id": "FA1a", ...}
        zeile = {}
        for nr in range(len(kopf)):
            zeile[kopf[nr]] = werte[nr]
        if zeile["nr"] is None and zeile["frage_id"] is None:
            continue   # leere Zeile unter der Liste
        # Nur die benötigten Spalten, jeweils als Text
        eintrag = {}
        for spalte in benoetigt:
            if zeile[spalte] is None:
                eintrag[spalte] = ""
            else:
                eintrag[spalte] = str(zeile[spalte]).strip()
        eintragungen.append(eintrag)
    return eintragungen


def pruefe_eintragungen(eintragungen, auswahl):
    """Prüft, ob jede Nummer der Auswahl genau einmal vorkommt, mit derselben Frage wie bei der
    Auswahl, und ob beide eigenen Urteile einen erlaubten Wert haben. Alle Probleme werden
    gesammelt und zusammen gemeldet, damit nicht nach jedem einzelnen neu gestartet werden muss.
    Gibt die Eintragungen als Tabelle zurück.
    Wofür: Verhindert, dass Tippfehler, leere Zellen oder verschobene Zeilen unbemerkt in die
    Übereinstimmung und in Kappa eingehen."""
    # Nummer -> frage_id laut Auswahl, z. B. erwartet[3] -> "FA1a"
    erwartet = {}
    for antwort in auswahl["antworten"]:
        erwartet[antwort["nr"]] = antwort["frage_id"]
    probleme = []
    gesehen = []   # Nummern, die schon vorkamen
    for e in eintragungen:
        try:
            e["nr"] = int(float(e["nr"]))   # Excel speichert Zahlen manchmal als 3.0
        except ValueError:
            probleme.append(f"Zeile mit frage_id {e['frage_id']}: nr „{e['nr']}“ ist keine Zahl")
            continue
        if e["nr"] not in erwartet:
            probleme.append(f"Nr. {e['nr']} gibt es in der Auswahl nicht")
        elif e["nr"] in gesehen:
            probleme.append(f"Nr. {e['nr']} steht doppelt in der Prüfliste")
        elif erwartet[e["nr"]] != e["frage_id"]:
            probleme.append(f"Nr. {e['nr']}: frage_id {e['frage_id']} statt {erwartet[e['nr']]}")
        if e["nr"] not in gesehen:
            gesehen.append(e["nr"])
        for feld in ERLAUBTE_WERTE:
            erlaubt = ERLAUBTE_WERTE[feld]
            wert = e[f"{feld}_eigen"].lower()   # Groß- und Kleinschreibung spielt keine Rolle
            e[f"{feld}_eigen"] = wert
            if wert == "":
                probleme.append(f"Nr. {e['nr']}: {feld}_eigen ist leer")
            elif wert not in erlaubt:
                probleme.append(f"Nr. {e['nr']}: {feld}_eigen „{wert}“ ist nicht erlaubt ({', '.join(erlaubt)})")
    # Nummern der Auswahl, die in der Prüfliste nicht vorkamen (z. B. gelöschte Zeilen), aufsteigend sortiert
    fehlende_nr = []
    for nr in erwartet:
        if nr not in gesehen:
            fehlende_nr.append(nr)
    fehlende_nr.sort()
    if fehlende_nr:
        texte = []
        for nr in fehlende_nr:
            texte.append(str(nr))
        probleme.append(f"Diese Nummern fehlen in der Prüfliste: {', '.join(texte)}")
    if probleme:
        raise SystemExit("Abbruch: Die Prüfliste ist noch nicht vollständig oder enthält ungültige Werte:\n  "
                         + "\n  ".join(probleme))
    # Alles in Ordnung: die Eintragungen als Tabelle zurückgeben
    return pd.DataFrame(eintragungen)


def fuehre_zusammen(auswahl, eintragungen, antworten, experiment_name):
    """Stellt zu jeder ausgewählten Antwort Frage, Antwort, Kontext, die Urteile des Bewerters und
    die eigenen Urteile zusammen und vermerkt je Feld, ob beide Urteile gleich sind.
    Wofür: Stellt je Antwort eigenes Urteil und Urteil des Bewerters nebeneinander. Die Spalten
    correctness_gleich und supported_gleich sind die Grundlage für die Übereinstimmung in
    Prozent."""
    # Die Urteile des Bewerters bekommen die Endung _bewerter, damit sie neben den eigenen stehen können
    antworten = antworten.rename(columns={"correctness": "correctness_bewerter", "supported": "supported_bewerter"})
    # Die ausgewählten Antworten aus der JSON-Datei als Tabelle (nr, frage_id, variante, kontextdatei).
    # typ kommt aus der Experimentdatei, lauf steht in der JSON-Datei als Zahl und wird zu Text wie in der CSV.
    gewaehlt = pd.DataFrame(auswahl["antworten"]).drop(columns=["typ"])
    gewaehlt["lauf"] = str(auswahl["lauf"])
    # Zu jeder ausgewählten Antwort Frage, Antwort, Kontext und Urteile des Bewerters holen (merge wie SVERWEIS)
    vergleich = gewaehlt.merge(antworten, on=["lauf", "frage_id", "variante"], how="left", validate="one_to_one")
    # isna() ist wahr, wenn eine ausgewählte Antwort in der Experimentdatei nicht mehr zu finden ist.
    # any() der Spalte ist wahr, wenn das bei mindestens einer Antwort zutrifft.
    if vergleich["antwort"].isna().any():
        raise SystemExit(f"Abbruch: Antworten aus der Auswahl fehlen in {experiment_name}.")
    # Dazu die eigenen Urteile aus der Prüfliste, verbunden über die Nummer nr
    eigene = eintragungen.drop(columns=["frage_id"])
    vergleich = vergleich.merge(eigene, on="nr", how="left", validate="one_to_one")
    vergleich = vergleich.fillna("")
    vergleich = vergleich.sort_values("nr")
    # Übereinstimmung je Antwort: ja, wenn eigenes Urteil und Urteil des Bewerters gleich sind.
    # Zuerst bekommen alle Zeilen "nein", loc[Bedingung, Spalte] schreibt "ja" nur in die gleichen.
    for feld in ERLAUBTE_WERTE:
        vergleich[f"{feld}_gleich"] = "nein"
        vergleich.loc[vergleich[f"{feld}_eigen"] == vergleich[f"{feld}_bewerter"], f"{feld}_gleich"] = "ja"
    return vergleich


def ohne_beidseitige_ablehnung(vergleich):
    """Die Antworten ohne die, bei denen eigenes Urteil und Urteil des Bewerters beide no_answer sind.
    Wofür: Bei no_answer ist supported für beide Seiten per Festlegung yes. Diese Antworten stimmen
    bei supported deshalb ohne Prüfung überein. Ohne sie zeigt die Übereinstimmung bei supported,
    wie gut beide Seiten übereinstimmen, wenn wirklich etwas zu prüfen war."""
    # Beide Vergleiche ergeben je Antwort True oder False, & verbindet sie mit "und".
    # ~ kehrt das Ergebnis um: Behalten werden alle Antworten, bei denen nicht beide no_answer sind.
    beide_no_answer = ((vergleich["correctness_eigen"] == "no_answer")
                       & (vergleich["correctness_bewerter"] == "no_answer"))
    return vergleich[~beide_no_answer]


def kappa(vergleich):
    """Cohens Kappa für correctness: Übereinstimmung zwischen eigenem Urteil und Bewerter,
    bereinigt um die Übereinstimmung, die schon durch Zufall zu erwarten wäre.
      p_o    beobachtete Übereinstimmung: Anteil der Antworten mit gleichem Urteil
      p_e    zufällige Übereinstimmung: für jeden Wert (correct, partial, ...) der Anteil dieses Werts
             beim eigenen Urteil mal sein Anteil beim Bewerter, addiert über alle Werte
      Kappa  (p_o - p_e) / (1 - p_e)
    Gibt (Kappa, p_o, p_e) zurück. Haben beide Seiten nur denselben einen Wert vergeben, ist
    p_e = 1 und Kappa nicht berechenbar. Dann ist Kappa None.
    Wofür: Zeigt, ob der Bewerter zuverlässig urteilt. Liegt Kappa über KAPPA_SCHWELLE aus
    einstellungen.py, gilt er als zuverlässig."""
    n = len(vergleich)
    eigen = vergleich["correctness_eigen"]
    bewerter = vergleich["correctness_bewerter"]
    # sum() einer Spalte mit True/False zählt die True-Werte, z. B. wie viele Antworten selbst mit
    # correct bewertet wurden
    p_o = int((eigen == bewerter).sum()) / n
    # Je Wert das Produkt der beiden Anteile, danach addiert sum() die Produkte der Liste
    produkte = []
    for wert in ERLAUBTE_WERTE["correctness"]:
        anteil_eigen = int((eigen == wert).sum()) / n
        anteil_bewerter = int((bewerter == wert).sum()) / n
        produkte.append(anteil_eigen * anteil_bewerter)
    p_e = sum(produkte)
    if p_e == 1:
        return None, p_o, p_e
    return (p_o - p_e) / (1 - p_e), p_o, p_e


def blatt_kappa(blatt, zeile, vergleich):  # [Excel + Rechnung] über kappa
    """Schreibt ab `zeile` die Berechnung von Cohens Kappa (correctness, alle Antworten) und gibt
    die nächste freie Zeile zurück.
    Wofür: Zeigt neben Kappa auch p_o und p_e, damit sich die Rechnung in der Excel-Datei
    nachvollziehen lässt, und ob Kappa über KAPPA_SCHWELLE liegt."""
    k, p_o, p_e = kappa(vergleich)
    zeile = zeile + 1
    blatt.cell(row=zeile, column=1, value="Cohens Kappa für correctness (alle Antworten)").font = FETT
    schwelle = f"{E.KAPPA_SCHWELLE}".replace(".", ",")   # 0.6 -> 0,6 wie im Text der Arbeit
    if k is None:
        kappa_wert = "nicht berechenbar (beide Seiten nur ein Wert)"
        ueber = "nein"
    else:
        kappa_wert = k
        if k > E.KAPPA_SCHWELLE:
            ueber = "ja"
        else:
            ueber = "nein"
    # Je Zeile: Beschriftung, Wert und Zahlenformat (0.0% = Prozent mit einer Nachkommastelle,
    # 0.00 = Zahl mit zwei Nachkommastellen, None = ohne Format)
    zeilen = [("p_o (beobachtete Übereinstimmung)", p_o, "0.0%"),
              ("p_e (zufällige Übereinstimmung)", p_e, "0.0%"),
              ("Kappa = (p_o - p_e) / (1 - p_e)", kappa_wert, "0.00"),
              (f"Kappa über {schwelle}", ueber, None)]
    for beschriftung, wert, zahlenformat in zeilen:
        zeile = zeile + 1
        zellen = schreibe(blatt, zeile, [beschriftung, wert])
        # Das Zahlenformat nur für Zahlen, nicht für Texte wie „nicht berechenbar“
        if zahlenformat and not isinstance(wert, str):
            zellen[1].number_format = zahlenformat
    return zeile + 2


def gegenueberstellung(blatt, zeile, vergleich, feld):  # [Excel + Rechnung] zählt die Paare selbst
    """Schreibt ab `zeile` die Gegenüberstellung für ein Feld (correctness oder supported) und gibt
    die nächste freie Zeile zurück. Zeilen = eigenes Urteil, Spalten = Bewerter, Zellen = Anzahl
    Antworten. Beispiel: Die Zelle in Zeile partial und Spalte correct zählt die Antworten, die
    selbst mit partial und vom Bewerter mit correct bewertet wurden.
    Wofür: Zeigt, in welche Richtung eigenes Urteil und Bewerter abweichen, z. B. ob der
    Bewerter öfter correct vergibt, wo selbst partial gewählt wurde."""
    werte = ERLAUBTE_WERTE[feld]
    zeile = zeile + 1
    blatt.cell(row=zeile, column=1, value=f"Gegenüberstellung {feld} (Anzahl Antworten)").font = FETT
    kopfzeile(blatt, zeile + 1, ["eigenes Urteil \\ Bewerter"] + werte + ["Summe"])
    zeile = zeile + 2
    for eigen in werte:
        # Je Urteil des Bewerters: Antworten mit diesem eigenen Urteil UND diesem Urteil des Bewerters
        anzahlen = []
        for bewerter in werte:
            beide = (vergleich[f"{feld}_eigen"] == eigen) & (vergleich[f"{feld}_bewerter"] == bewerter)
            anzahlen.append(int(beide.sum()))
        # Name des eigenen Urteils, die Anzahlen und ihre Summe (sum() addiert die Zahlen der Liste)
        zellen = schreibe(blatt, zeile, [eigen] + anzahlen + [sum(anzahlen)])
        zellen[0].font = FETT
        zellen[1 + werte.index(eigen)].fill = GLEICH_FARBE   # Diagonale: beide Urteile gleich
        zeile = zeile + 1
    # Letzte Zeile: Summe je Urteil des Bewerters und Gesamtzahl der Antworten
    summen = []
    for bewerter in werte:
        summen.append(int((vergleich[f"{feld}_bewerter"] == bewerter).sum()))
    for zelle in schreibe(blatt, zeile, ["Summe"] + summen + [len(vergleich)]):
        zelle.font = FETT
    return zeile + 2


def blatt_uebersicht(mappe, vergleich, bloecke):  # [Excel + Rechnung] zählt selbst
    """Blatt „Übersicht“: Übereinstimmung je Gruppe (gesamt, je Ansatz, je Fragetyp), darunter
    Cohens Kappa für correctness und die Gegenüberstellung der Urteile für correctness und supported.
    Wofür: Das Ergebnis der Stichprobe auf einen Blick. Übereinstimmung gesamt, je Ansatz und je
    Fragetyp, darunter Kappa und die Gegenüberstellungen."""
    # Eine neue Excel-Datei hat schon ein leeres Blatt, das hier verwendet wird
    blatt = mappe.active
    blatt.title = "Übersicht"
    blatt.cell(row=1, column=1, value="Übereinstimmung zwischen eigenem Urteil und Bewerter").font = TITEL
    blatt.cell(row=2, column=1, value="Anteil der Antworten, bei denen beide Urteile gleich sind.")
    kopfzeile(blatt, 4, ["Gruppe", "Anzahl Antworten", "correctness gleich", "in %", "supported gleich", "in %"])
    zeile = 5
    for block in bloecke:
        # Jeder Block ist eine Liste von Gruppen, jede Gruppe ein Paar aus Name und Teiltabelle
        for name, teil in block:
            if teil.empty:
                continue
            # Name, Zahl der Antworten, dann für correctness und supported je Anzahl und Anteil gleicher Urteile
            werte = [name, len(teil)]
            for feld in ERLAUBTE_WERTE:
                gleich = int((teil[f"{feld}_gleich"] == "ja").sum())   # sum() zählt die True-Werte
                werte.append(gleich)
                werte.append(gleich / len(teil))
            zellen = schreibe(blatt, zeile, werte)
            # Vierte und sechste Zelle sind Anteile und werden als Prozent angezeigt
            zellen[3].number_format = PROZENT
            zellen[5].number_format = PROZENT
            if name == "Gesamt":
                for zelle in zellen:
                    zelle.font = FETT
            zeile = zeile + 1
        zeile = zeile + 1   # Leerzeile nach jedem Block
    # Darunter supported ohne die Antworten, die beide Seiten mit no_answer bewertet haben.
    # Die Werte stehen in den Spalten E und F, also unter „supported gleich“ und „in %“.
    mit_inhalt = ohne_beidseitige_ablehnung(vergleich)
    blatt.cell(row=zeile, column=1,
               value="supported ohne Antworten, die beide Seiten mit no_answer bewertet haben").font = FETT
    zeile = zeile + 1
    if mit_inhalt.empty:
        schreibe(blatt, zeile, ["keine Antworten übrig"])
    else:
        gleich = int((mit_inhalt["supported_gleich"] == "ja").sum())   # sum() zählt die True-Werte
        zellen = schreibe(blatt, zeile, ["Gesamt ohne beidseitig no_answer", len(mit_inhalt), None, None,
                                         gleich, gleich / len(mit_inhalt)])
        zellen[5].number_format = PROZENT
    zeile = zeile + 2
    # Darunter Cohens Kappa für correctness, über alle Antworten der Stichprobe
    zeile = blatt_kappa(blatt, zeile, vergleich)
    # Darunter je Feld die Gegenüberstellung der Urteile
    for feld in ERLAUBTE_WERTE:
        zeile = gegenueberstellung(blatt, zeile, vergleich, feld)
    # Spaltenbreiten in Zeichen
    breiten = {"A": 34, "B": 17, "C": 17, "D": 12, "E": 17, "F": 12}
    for buchstabe in breiten:
        blatt.column_dimensions[buchstabe].width = breiten[buchstabe]


def blatt_vergleich(mappe, vergleich, ordnername):  # [Excel]
    """Blatt „Vergleich“: eine Zeile je Antwort mit allen Angaben, Zeilen mit Abweichung farbig.
    Wofür: Zum Nachsehen jeder Abweichung. Abweichende Zeilen sind farbig, Begründung des
    Bewerters und eigene Bemerkung stehen in derselben Zeile."""
    blatt = mappe.create_sheet("Vergleich")
    kopfzeile(blatt, 1, SPALTEN_VERGLEICH)
    zeile_nr = 2
    for zeile_werte in vergleich.to_dict("records"):
        # Werte der Zeile in der Reihenfolge von SPALTEN_VERGLEICH, der Kontext bei Bedarf gekürzt
        werte = []
        for spalte in SPALTEN_VERGLEICH:
            if spalte == "kontext":
                werte.append(kontext_fuer_zelle(zeile_werte["kontext"], zeile_werte["kontextdatei"]))
            else:
                werte.append(zellwert(zeile_werte[spalte]))
        zellen = schreibe(blatt, zeile_nr, werte)
        # Abweichung, wenn correctness oder supported nicht übereinstimmt. Dann wird die Zeile farbig.
        abweichung = zeile_werte["correctness_gleich"] == "nein" or zeile_werte["supported_gleich"] == "nein"
        for nr in range(len(SPALTEN_VERGLEICH)):
            spalte = SPALTEN_VERGLEICH[nr]
            zellen[nr].alignment = Alignment(vertical="top", wrap_text=spalte in LANGE_TEXTE)
            if abweichung:
                zellen[nr].fill = ABWEICHUNG_FARBE
        # Link auf die Textdatei mit dem vollständigen Kontext
        link_zelle = zellen[SPALTEN_VERGLEICH.index("kontextdatei")]
        als_link(link_zelle, f"{ordnername}/{zeile_werte['kontextdatei']}")
        blatt.row_dimensions[zeile_nr].height = ZEILENHOEHE
        zeile_nr = zeile_nr + 1
    blatt.auto_filter.ref = blatt.dimensions   # Filter-Pfeile in der Kopfzeile
    blatt.freeze_panes = "E2"   # Kopfzeile und nr, frage_id, typ, variante bleiben sichtbar
    spaltenbreiten(blatt, LANGE_TEXTE, breite_lang=45)
    blatt.column_dimensions[spaltenbuchstabe(SPALTEN_VERGLEICH, "kontext")].width = 60


def blatt_erklaerung(mappe, angaben):  # [Excel]
    """Blatt „Erklärung“: Quelldateien und Angaben zur Auswahl (Paare aus Beschriftung und Wert),
    danach je Blatt Beschreibung und Bedeutung der Spalten (aus ERKLAERUNG).
    Wofür: Damit die Vergleichsdatei auch ohne diesen Code verständlich ist. Die Angaben zeigen,
    aus welcher Prüfliste und welchem Lauf sie stammt."""
    blatt = mappe.create_sheet("Erklärung")
    blatt.cell(row=1, column=1, value="Erklärung der Blätter und Spalten").font = TITEL
    # Je Angabe eine Zeile ab Zeile 2: Beschriftung in Spalte A, Wert in Spalte B
    zeile = 2
    for beschriftung, wert in angaben:
        schreibe(blatt, zeile, [beschriftung, wert])
        zeile = zeile + 1
    # Danach nach einer Leerzeile je Blatt: Name und Beschreibung, darunter eine Tabelle mit den Spalten
    zeile = len(angaben) + 3
    for name in ERKLAERUNG:
        beschreibung = ERKLAERUNG[name][0]
        spalten = ERKLAERUNG[name][1]
        blatt.cell(row=zeile, column=1, value=f"Blatt „{name}“").font = TITEL
        blatt.cell(row=zeile + 1, column=1, value=beschreibung)
        kopfzeile(blatt, zeile + 2, ["Spalte", "Bedeutung"])
        zeile = zeile + 3
        for spalte, bedeutung in spalten:
            zellen = schreibe(blatt, zeile, [spalte, bedeutung])
            zellen[1].alignment = Alignment(wrap_text=True, vertical="top")
            zeile = zeile + 1
        zeile = zeile + 1   # Leerzeile vor dem nächsten Blatt
    blatt.column_dimensions["A"].width = 40
    blatt.column_dimensions["B"].width = 100


def zeige_uebereinstimmung(vergleich, gruppen, datei):  # [Terminal + Rechnung]
    """Kurzfassung im Terminal: je Gruppe Anzahl und Anteil gleicher Urteile für correctness und
    supported, Cohens Kappa für correctness, danach jede Antwort mit einer Abweichung.
    Wofür: Zeigt nach dem Auswerten sofort Kappa, ob er über der Schwelle liegt, und jede
    Abweichung, ohne dass die Excel-Datei geöffnet werden muss."""
    print(f"Übereinstimmung mit dem Bewerter ({len(vergleich)} Antworten):\n")
    print(f"  {'Gruppe':16}{'correctness':>20}{'supported':>20}")
    # Die Angaben nach dem Doppelpunkt legen Breite und Format fest (> rechtsbündig, < linksbündig,
    # 5.0% = Prozent ohne Nachkommastelle in 5 Zeichen)
    for name, teil in gruppen:
        ausgabe = f"  {name:16}"
        for feld in ERLAUBTE_WERTE:
            gleich = int((teil[f"{feld}_gleich"] == "ja").sum())
            ausgabe = ausgabe + f"{gleich:>8} von {len(teil):<3}{gleich / len(teil):5.0%}"
        print(ausgabe)
    # Dazu supported ohne die Antworten, die beide Seiten mit no_answer bewertet haben
    mit_inhalt = ohne_beidseitige_ablehnung(vergleich)
    if not mit_inhalt.empty:
        gleich = int((mit_inhalt["supported_gleich"] == "ja").sum())
        print(f"\nsupported ohne die {len(vergleich) - len(mit_inhalt)} Antworten, die beide Seiten mit "
              f"no_answer bewertet haben: {gleich} von {len(mit_inhalt)} ({gleich / len(mit_inhalt):.0%})")
    # Cohens Kappa für correctness über alle Antworten, mit dem Schwellenwert aus einstellungen.py.
    # replace(".", ",") schreibt die Zahlen mit Dezimalkomma, z. B. 0,72 statt 0.72.
    k, p_o, p_e = kappa(vergleich)
    anteile = f"p_o {p_o:.1%}, p_e {p_e:.1%}".replace(".", ",")
    schwelle = f"{E.KAPPA_SCHWELLE}".replace(".", ",")
    if k is None:
        print(f"\nCohens Kappa (correctness): nicht berechenbar, beide Seiten haben nur einen Wert vergeben ({anteile})")
    else:
        if k > E.KAPPA_SCHWELLE:
            ueber = "ja"
        else:
            ueber = "nein"
        kappa_text = f"{k:.2f}".replace(".", ",")
        print(f"\nCohens Kappa (correctness): {kappa_text} ({anteile}), über {schwelle}: {ueber}")
    # Antworten mit mindestens einer Abweichung (| verbindet die Bedingungen mit "oder")
    abweichungen = vergleich[(vergleich["correctness_gleich"] == "nein") | (vergleich["supported_gleich"] == "nein")]
    if abweichungen.empty:
        print("\nKeine Abweichungen.")
    else:
        print(f"\nAbweichungen ({len(abweichungen)}), jeweils Bewerter / eigenes Urteil:")
        for z in abweichungen.to_dict("records"):
            print(f"  Nr. {z['nr']:<4}{z['frage_id']:8}{NAME[z['variante']]:16}"
                  f"correctness {z['correctness_bewerter']} / {z['correctness_eigen']}, "
                  f"supported {z['supported_bewerter']} / {z['supported_eigen']}")
    print(f"\nGespeichert in {datei.relative_to(E.PROJEKT)}")


def werte_aus(experiment_pfad):  # [Ablauf + Excel] schreibt am Ende die Vergleichsdatei
    """Schritt 2 der Stichprobe: vergleicht die eigenen Urteile aus der Prüfliste mit denen des Bewerters.
    Wofür: Schritt 2 der Stichprobe, aufgerufen mit --auswerten, nachdem die Prüfliste
    ausgefüllt ist."""
    pfade = dateien(experiment_pfad)
    # Prüfliste und Auswahl müssen vorhanden sein
    for art in ["pruefliste", "auswahl"]:
        if not pfade[art].exists():
            raise SystemExit(f"Abbruch: {pfade[art].name} gibt es nicht. Zuerst die Prüfliste erstellen.")

    # Schritt 1: Auswahl und ausgefüllte Prüfliste einlesen, Eintragungen prüfen
    auswahl = json.loads(pfade["auswahl"].read_text(encoding="utf-8"))
    eintragungen = pruefe_eintragungen(lies_pruefliste(pfade["pruefliste"]), auswahl)

    # Schritt 2: Eigene Urteile mit Antworten und Urteilen des Bewerters zusammenführen.
    # Der Name des Fragenkatalogs wird hier nicht gebraucht.
    antworten, katalog, bewertung_pfad, katalogname = lies_antworten(experiment_pfad)
    vergleich = fuehre_zusammen(auswahl, eintragungen, antworten, experiment_pfad.name)
    # Fragetypen in der Reihenfolge des Fragenkatalogs, nur die in der Stichprobe vorkommenden
    typen = typen_in_reihenfolge(katalog, vergleich)
    # Gruppen für die Übersicht in drei Blöcken: alle Antworten, je Ansatz, je Fragetyp.
    # Jede Gruppe ist ein Paar aus Name und Teiltabelle.
    block_ansaetze = []
    for variante in ANSAETZE:
        block_ansaetze.append((NAME[variante], vergleich[vergleich["variante"] == variante]))
    block_typen = []
    for typ in typen:
        block_typen.append((typ, vergleich[vergleich["typ"] == typ]))
    bloecke = [[("Gesamt", vergleich)], block_ansaetze, block_typen]
    # Alle Gruppen in einer Liste für das Terminal. Ein Ansatz ohne Antworten fällt weg.
    gruppen = []
    for block in bloecke:
        for name, teil in block:
            if not teil.empty:
                gruppen.append((name, teil))

    # Schritt 3: Vergleichsdatei mit den Blättern Übersicht, Vergleich und Erklärung schreiben
    mappe = Workbook()
    blatt_uebersicht(mappe, vergleich, bloecke)
    blatt_vergleich(mappe, vergleich, pfade["kontexte"].name)
    blatt_erklaerung(mappe, [("Prüfliste", pfade["pruefliste"].name), ("Auswahl", pfade["auswahl"].name),
                             ("Experiment", experiment_pfad.name), ("Bewertung", bewertung_pfad.name),
                             ("Startwert", auswahl["startwert"]),
                             ("Antworten je Fragetyp und Ansatz", auswahl["anzahl_je_gruppe"]),
                             ("Schwelle für Kappa", E.KAPPA_SCHWELLE),
                             ("Prüfliste erstellt", auswahl["erstellt_am"]),
                             ("Vergleich erstellt", datetime.now().strftime("%d.%m.%Y %H:%M"))])
    mappe.save(pfade["vergleich"])

    zeige_uebereinstimmung(vergleich, gruppen, pfade["vergleich"])


# --- Aufruf ---------------------------------------------------------------------------------

# Befehlszeile: Experimentdatei, auf Wunsch eine andere Anzahl (für Tests) oder --auswerten
parser = argparse.ArgumentParser(description="Eigene Stichprobe: Prüfliste erstellen oder auswerten")
parser.add_argument("experimentdatei", help="CSV-Datei aus 07_experiment.py, z. B. ergebnisse/experiment_lauf1.csv")
parser.add_argument("--anzahl", type=int, default=E.STICHPROBE_ANZAHL,
                    help=f"Antworten je Fragetyp und Ansatz (Standard aus einstellungen.py: {E.STICHPROBE_ANZAHL})")
parser.add_argument("--auswerten", action="store_true", help="ausgefüllte Prüfliste mit dem Bewerter vergleichen")
args = parser.parse_args()
if args.anzahl < 1:
    parser.error("--anzahl muss mindestens 1 sein")   # parser.error beendet mit einer Fehlermeldung

# Mit --auswerten Schritt 2, sonst Schritt 1. resolve macht aus der Angabe einen vollständigen Pfad.
if args.auswerten:
    werte_aus(Path(args.experimentdatei).resolve())
else:
    erstelle_pruefliste(Path(args.experimentdatei).resolve(), args.anzahl)
