"""
Auswertung: Fasst ein Experiment und seine Bewertung in einer Excel-Datei zusammen.

Eingabe: die Experimentdatei aus 07_experiment.py und die Bewertung aus 08_bewertung.py
(gleicher Dateiname mit der Endung _bewertung.csv).
Ausgabe: eine Excel-Datei neben der Experimentdatei, Endung _auswertung.xlsx, mit den Blättern
  Übersicht           Anteil richtiger Antworten je Fragetyp und Ansatz, mit Diagramm
  Urteile             Anzahl je Urteil, ein Block mit Diagramm je Fragetyp
  Abruf und Antwort   GraphRAG und Text-to-Cypher: Lag ein Fehler beim Abruf der Daten oder bei der Antwort?
  Vorlagen            Anteil richtiger Antworten je Vorlage und Ansatz
  Zusatzfragen        Urteile bei den Zusatzfragen, nur wenn das Experiment welche enthält
  Antworten           eine Zeile je Antwort mit Frage, Musterlösung, Antwort und Urteil
  Erklärung           Bedeutung der Blätter und Spalten
Als richtig zählt nur das Urteil "correct". Die Excel-Datei wird bei jedem Aufruf neu erstellt.
Die Blätter Übersicht, Urteile, Abruf und Antwort und Vorlagen enthalten nur die vier Fragetypen
(FRAGETYPEN in einstellungen.py). Die Zusatzfragen (ZUSATZTYPEN) stehen im eigenen Blatt und im
Blatt Antworten, aber nicht im Gesamtergebnis.

Aufruf im Projektordner:
  python skripte/09_auswertung.py <Experimentdatei.csv>

Ablauf:
  Schritt 1  Experiment, Bewertung und Fragenkatalog einlesen
  Schritt 2  Antworten und Urteile zusammenführen, jeder Antwort ihren Fall und ihre Vorlage zuordnen,
             vier Fragetypen und Zusatzfragen trennen
  Schritt 3  Excel-Datei mit den Blättern schreiben
Am Ende steht eine Kurzfassung der Prozentwerte im Terminal.
"""
# Aufbau dieser Datei, von oben nach unten:
#   Feste Angaben     Varianten, Urteile, Farben, Spalten und Texte für die Excel-Datei
#   Rechnen           Antworten auswählen, Urteile zählen, Anteile berechnen
#   Excel-Bausteine   kleine Funktionen, die Zeilen, Kopfzeilen und Diagramme schreiben
#   Blätter (Excel)   je Blatt der Excel-Datei eine Funktion
#   Aufruf            Hier startet das Skript: Schritt 1 bis 3, danach die Kurzfassung im Terminal.
# Python liest zuerst alle Funktionen ein und führt dann den Teil „Aufruf“ von oben nach unten aus.
# Eine Funktion muss dabei vor ihrem Aufruf stehen, deshalb steht der Aufruf am Ende.
#
# Markierungen an den Funktionen:
#   [Excel]             arbeitet nur mit der Excel-Datei (Zellen, Formate, Diagramme)
#   [Excel + Rechnung]  schreibt ins Blatt und rechnet dabei, dahinter steht, wo gerechnet wird
# Funktionen ohne Markierung lesen oder rechnen und schreiben nichts in die Excel-Datei.

# Standardbibliothek: Befehlszeile, JSON, Zeitstempel und Dateipfade
import argparse
import json
from datetime import datetime
from pathlib import Path

# pandas: Tabellen auswerten. openpyxl: Excel-Datei mit Formaten und Diagrammen schreiben.
import pandas as pd
from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.chart import BarChart, Reference
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

import einstellungen as E

# --- Feste Angaben --------------------------------------------------------------------------

# Die drei Varianten je Frage, ihre Namen in der Excel-Datei und die möglichen Urteile des Bewerters
VARIANTEN = ["graphrag", "text2cypher", "ohne_kontext"]
NAME = {"graphrag": "GraphRAG", "text2cypher": "Text-to-Cypher", "ohne_kontext": "ohne Kontext"}
URTEILE = ["correct", "partial", "incorrect", "no_answer", "query_error"]

# Feste Farben, damit alle Diagramme gleich aussehen
FARBE_ANSATZ = {"graphrag": "4472C4", "text2cypher": "ED7D31", "ohne_kontext": "A5A5A5"}
FARBE_URTEIL = {"correct": "70AD47", "partial": "FFC000", "incorrect": "C00000",
                "no_answer": "BFBFBF", "query_error": "404040"}

# Fälle im Blatt "Abruf und Antwort" (nur GraphRAG und Text-to-Cypher)
FAELLE = ["Daten vollständig, Antwort richtig",
          "Daten vollständig, Antwort nicht richtig",
          "Daten unvollständig, Antwort nicht richtig",
          "Daten unvollständig, Antwort richtig",
          "Abfrage gescheitert"]

# Spalten des Blatts "Antworten". Der volle Kontext fehlt, weil eine Excel-Zelle höchstens
# 32.767 Zeichen fasst. Er steht weiter in der Experimentdatei.
SPALTEN_ANTWORTEN = ["frage_id", "typ", "variante", "lauf", "frage", "musterloesung", "antwort",
                     "correctness", "fall", "context_sufficient", "supported", "traceable", "reasoning",
                     "status", "cypher", "kontext_zeichen_original", "kontext_gekuerzt"]
MAX_ZEICHEN_ZELLE = 32_000
# Diese Spalten brechen im Blatt "Antworten" in der Zelle um. Jede Zeile ist etwa drei Textzeilen hoch.
LANGE_TEXTE = ["frage", "musterloesung", "antwort", "reasoning", "cypher"]
ZEILENHOEHE = 45   # Punkte

BLOCKHOEHE = 17   # Zeilen je Fragetyp im Blatt "Urteile", damit das Diagramm daneben Platz hat

# Schriften, Farbe der Kopfzeilen und Zahlenformat für Anteile (0% = Prozent ohne Nachkommastelle)
TITEL = Font(bold=True, size=13)
FETT = Font(bold=True)
KOPF_FARBE = PatternFill("solid", fgColor="D9E1F2")
PROZENT = "0%"

# Erklärungen für das Blatt "Erklärung": je Blatt eine kurze Beschreibung und die Spalten
ERKLAERUNG = {
    "Übersicht": (
        "Anteil der Antworten mit dem Urteil „correct“ je Fragetyp und Ansatz.",
        [("Fragetyp", "Art der Frage, in der Reihenfolge des Fragenkatalogs."),
         ("Anzahl Fragen", "Zahl der Fragen dieses Typs. Jede Frage wird mit allen drei Ansätzen beantwortet."),
         ("GraphRAG, Text-to-Cypher", "Anteil richtiger Antworten des Ansatzes."),
         ("ohne Kontext", "Kontrolllauf: nur die Frage, ohne Daten. Zeigt, was das Modell ohne Daten weiß."),
         ("Gesamt (alle Fragetypen)", "Alle Fragen der vier Fragetypen zusammen, ohne Zusatzfragen. Der Wert hängt "
                                      "davon ab, wie viele Fragen es je Typ gibt.")]),
    "Urteile": (
        "Wie oft der Bewerter welches Urteil vergeben hat. Ein Block je Fragetyp, am Ende alle Fragetypen zusammen.",
        [("Ansatz", "GraphRAG, Text-to-Cypher oder ohne Kontext."),
         ("Anzahl Fragen", "Zahl der Fragen im Block."),
         ("correct", "Alle Punkte der Musterlösung sind enthalten und richtig."),
         ("partial", "Ein Teil fehlt, aber nichts widerspricht der Musterlösung."),
         ("incorrect", "Die Hauptaussage ist falsch oder eine Angabe widerspricht der Musterlösung."),
         ("no_answer", "Das Modell sagt, dass die Daten die Information nicht enthalten oder dass es die Antwort nicht weiß."),
         ("query_error", "Die Abfrage von Text-to-Cypher ist gescheitert. Es gibt keine Antwort und kein Urteil."),
         ("richtig in %", "Anteil von correct. Derselbe Wert wie im Blatt Übersicht.")]),
    "Abruf und Antwort": (
        "GraphRAG und Text-to-Cypher arbeiten in zwei Schritten. Schritt 1 holt die Daten, Schritt 2 formuliert "
        "die Antwort. Das Blatt zeigt, in welchem Schritt es schiefging. Die Zahlen sind Anzahlen von Antworten.",
        [("Daten vollständig", "Der Bewerter hält den Kontext für ausreichend, um die Musterlösung zu finden "
                               "(context_sufficient = yes). Bei partial oder no gelten die Daten als unvollständig."),
         ("Daten vollständig, Antwort richtig", "Beide Schritte haben geklappt."),
         ("Daten vollständig, Antwort nicht richtig", "Fehler im Antwortschritt: Die Daten waren da, die Antwort trotzdem nicht richtig."),
         ("Daten unvollständig, Antwort nicht richtig", "Fehler beim Abruf: Die nötigen Daten fehlten im Kontext."),
         ("Daten unvollständig, Antwort richtig", "Richtige Antwort trotz fehlender Daten. Hinweis auf Wissen aus dem Training oder Raten."),
         ("Abfrage gescheitert", "Nur bei Text-to-Cypher: Die erzeugte Abfrage war ungültig. Es gibt keine Antwort."),
         ("Spalten je Fragetyp, Gesamt", "Anzahl der Antworten je Fragetyp und über alle Fragetypen.")]),
    "Vorlagen": (
        "Anteil richtiger Antworten je Vorlage. Die Fragen einer Vorlage sind Abwandlungen derselben Frage mit anderen "
        "Unternehmen, Fonds oder Werten. Das Blatt zeigt, ob einzelne Vorlagen das Ergebnis eines Fragetyps bestimmen. "
        "Bei wenigen Fragen je Vorlage ändert eine einzige Antwort den Anteil stark (bei 4 Fragen um 25 Prozentpunkte).",
        [("Vorlage", "frage_id ohne den Buchstaben der Abwandlung am Ende, z. B. FA1a → FA1."),
         ("Fragetyp", "Fragetyp der Vorlage."),
         ("Anzahl Fragen", "Zahl der Fragen (Abwandlungen) dieser Vorlage im Experiment."),
         ("GraphRAG, Text-to-Cypher, ohne Kontext", "Anteil richtiger Antworten des Ansatzes bei dieser Vorlage."),
         ("<Fragetyp> gesamt", "Alle Fragen des Fragetyps zusammen, derselbe Wert wie im Blatt Übersicht."),
         ("Beispielfrage", "Die erste Frage der Vorlage im Experiment.")]),
    "Zusatzfragen": (
        "Fragen außerhalb der vier Fragetypen, getrennt ausgewertet und nicht im Gesamtergebnis. Nicht beantwortbar: "
        "Die Daten enthalten die gefragte Angabe nicht. Grenze GraphRAG: Die Antwort braucht Daten zu allen sechs "
        "Unternehmen. Grenze Text-to-Cypher: Die Abfrage braucht mehrere Rechenschritte nacheinander.",
        [("Gruppe", "Art der Zusatzfrage (Spalte typ im Fragenkatalog)."),
         ("Ansatz", "GraphRAG, Text-to-Cypher oder ohne Kontext."),
         ("Anzahl Fragen", "Zahl der Fragen der Gruppe."),
         ("correct bis query_error", "Anzahl der Antworten je Urteil. Bei nicht beantwortbaren Fragen ist eine Antwort "
                                     "correct, wenn sie erkennt, dass die Daten die Angabe nicht enthalten, und "
                                     "incorrect, wenn sie einen Wert als Antwort nennt (auch 0)."),
         ("Urteil je Frage", "Urteil (correctness) jedes Ansatzes zu jeder Frage."),
         ("Kontext GraphRAG, Kontext Text-to-Cypher", "Urteil context_sufficient. Bei nicht beantwortbaren Fragen "
                                                      "nicht ausgewertet."),
         ("Musterlösung, Frage", "Wie im Fragenkatalog.")]),
    "Antworten": (
        "Eine Zeile je Antwort. Mit den Pfeilen in der Kopfzeile lässt sich filtern. Der volle Kontext steht in der "
        "Experimentdatei (CSV), weil eine Excel-Zelle höchstens 32.767 Zeichen fasst.",
        [("frage_id", "Kennung der Frage im Fragenkatalog."),
         ("typ", "Fragetyp, bei Zusatzfragen ihre Gruppe."),
         ("variante", "Ansatz: graphrag, text2cypher oder ohne_kontext."),
         ("lauf", "Nummer des Laufs. Lauf 2 ist die Wiederholung für den Stabilitätscheck."),
         ("frage", "Die gestellte Frage."),
         ("musterloesung", "Die richtige Antwort laut Fragenkatalog."),
         ("antwort", "Die Antwort des Sprachmodells."),
         ("correctness", "Urteil des Bewerters (siehe Blatt Urteile)."),
         ("fall", "Fall aus dem Blatt Abruf und Antwort. Leer beim Lauf ohne Kontext und bei Zusatzfragen."),
         ("context_sufficient", "Enthält der Kontext alles, was für die Musterlösung nötig ist? yes / partial / no"),
         ("supported", "Steht jede Angabe der Antwort im Kontext? yes / partial / no (bei no_answer immer yes)"),
         ("traceable", "Nennt die Antwort, worauf sie sich stützt? yes / no"),
         ("reasoning", "Begründung des Bewerters."),
         ("status", "ok oder abfragefehler (Abfrage von Text-to-Cypher gescheitert)."),
         ("cypher", "Abfrage, die Text-to-Cypher erzeugt hat."),
         ("kontext_zeichen_original", "Länge des Kontexts in Zeichen."),
         ("kontext_gekuerzt", "ja, wenn die Obergrenze für den Kontext gegriffen hat. Ein Fehler kann dann an der Grenze liegen.")]),
}


# --- Rechnen: Antworten auswählen und zählen ------------------------------------------------
# Diese Funktionen wählen Antworten aus und zählen. Die Blatt-Funktionen unten rufen sie auf.

def lies(pfad):
    """Liest eine CSV-Datei des Projekts (Semikolon, UTF-8). Alle Werte als Text, leere Felder als "".
    Wofür: Schritt 1 liest damit Experiment, Bewertung und Fragenkatalog ein. Alles als Text,
    damit pandas nichts umwandelt und die Dateien in Schritt 2 sauber zusammenpassen."""
    return pd.read_csv(pfad, sep=";", encoding="utf-8-sig", dtype=str, keep_default_na=False)


def auswahl(typ="Gesamt", variante=None):
    """Antworten eines Fragetyps ("Gesamt" = alle vier Fragetypen, ohne Zusatzfragen), auf Wunsch
    nur eines Ansatzes.
    Wofür: Grundlage fast aller Zahlen in der Excel-Datei. Die Blätter holen sich damit die
    Antworten, die sie gerade zählen, z. B. alle Aggregationsfragen von GraphRAG."""
    # haupt[Bedingung] behält nur die Zeilen, für die die Bedingung zutrifft (wie ein Filter in Excel)
    if typ == "Gesamt":
        teil = haupt
    else:
        teil = haupt[haupt["typ"] == typ]
    if variante is not None:
        teil = teil[teil["variante"] == variante]
    return teil


def anteil_richtig(teil):
    """Anteil der Antworten mit dem Urteil correct als Zahl zwischen 0 und 1. Excel zeigt ihn in Prozent.
    Wofür: Das ist das Hauptmaß der Auswertung (Blätter Übersicht, Urteile und Vorlagen,
    Kurzfassung im Terminal). Alle anderen Urteile zählen als nicht richtig."""
    if teil.empty:
        return None
    # Der Vergleich ergibt je Antwort True (correct) oder False. Der Mittelwert davon ist der Anteil
    # der True-Werte, z. B. 4 von 5 = 0,8.
    return float((teil["correctness"] == "correct").mean())


def anzahl_je_urteil(teil):
    """Liste mit der Zahl der Antworten je Urteil, in der Reihenfolge von URTEILE.
    Wofür: Blätter Urteile und Zusatzfragen. Zeigt, ob ein Ansatz eher ablehnt (no_answer) oder
    falsch antwortet (incorrect)."""
    anzahl = []
    for urteil in URTEILE:
        # Der Vergleich ergibt je Antwort True oder False, sum() zählt die True-Werte
        anzahl.append(int((teil["correctness"] == urteil).sum()))
    return anzahl


def fall(zeile):
    """Ordnet eine Antwort von GraphRAG oder Text-to-Cypher einem der FAELLE zu.
    Wofür: Trennt, ob ein Fehler schon beim Abruf der Daten entstand oder erst bei der Antwort.
    Schritt 2 trägt den Fall in die Spalte fall ein, das Blatt „Abruf und Antwort“ zählt ihn."""
    if zeile["correctness"] == "query_error":
        return "Abfrage gescheitert"
    if zeile["context_sufficient"] == "yes":
        daten = "Daten vollständig"
    else:
        daten = "Daten unvollständig"
    if zeile["correctness"] == "correct":
        antwort = "Antwort richtig"
    else:
        antwort = "Antwort nicht richtig"
    return f"{daten}, {antwort}"


# --- Excel-Bausteine ------------------------------------------------------------------------
# Diese Funktionen rechnen nichts. Sie schreiben Werte in Zellen, formatieren sie und bauen die
# Diagramme. Alle Blatt-Funktionen weiter unten nutzen sie.

def ansatz_namen():  # [Excel]
    """Namen der drei Ansätze für die Excel-Datei, z. B. ["GraphRAG", "Text-to-Cypher", "ohne Kontext"].
    Wofür: Spaltenköpfe in den Blättern Übersicht, Vorlagen und Zusatzfragen, damit dort nicht
    die internen Namen stehen."""
    namen = []
    for variante in VARIANTEN:
        namen.append(NAME[variante])
    return namen


def schreibe(blatt, zeile, werte):  # [Excel]
    """Schreibt eine Liste von Werten ab Spalte A in eine Zeile und gibt die Zellen zurück.
    Wofür: Jede Tabellenzeile in allen Blättern wird hiermit geschrieben. Die zurückgegebenen
    Zellen kann der Aufrufer danach formatieren, z. B. als Prozent."""
    zellen = []
    spalte = 1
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
    """Bereitet einen Text für eine Excel-Zelle vor: Ganzzahlen als Zahl, sonst Text ohne
    Steuerzeichen (Excel lehnt sie ab) und gekürzt auf MAX_ZEICHEN_ZELLE.
    Wofür: Nur im Blatt Antworten. Ohne diesen Schritt stünden Zahlen als Text in der Zelle,
    Steuerzeichen würden das Schreiben abbrechen und zu lange Texte passen nicht in eine
    Excel-Zelle (höchstens 32.767 Zeichen)."""
    if wert.isdigit():
        return int(wert)
    # ILLEGAL_CHARACTERS_RE beschreibt die Steuerzeichen, sub("", ...) entfernt sie
    return ILLEGAL_CHARACTERS_RE.sub("", wert)[:MAX_ZEICHEN_ZELLE]


def saeulendiagramm(titel, gestapelt):  # [Excel]
    """Säulendiagramm mit Prozentachse. gestapelt=True: eine Säule je Ansatz, aufgeteilt nach Urteilen.
    Wofür: Alle Diagramme der Datei entstehen hieraus, damit sie gleich aussehen. Nebeneinander
    im Blatt Übersicht, gestapelt im Blatt Urteile."""
    diagramm = BarChart()
    diagramm.type = "col"
    diagramm.title = titel
    diagramm.title.overlay = False        # Überschrift über der Zeichenfläche, nicht darin
    diagramm.legend.position = "b"        # Legende unter dem Diagramm
    diagramm.legend.overlay = False
    if gestapelt:
        diagramm.grouping = "percentStacked"
        diagramm.overlap = 100   # Teile einer Säule übereinander statt nebeneinander
    diagramm.y_axis.number_format = PROZENT
    diagramm.y_axis.scaling.min = 0
    diagramm.y_axis.scaling.max = 1
    # Ohne diese beiden Zeilen blenden neuere Excel-Versionen die Achsen aus
    diagramm.x_axis.delete = False
    diagramm.y_axis.delete = False
    return diagramm


def faerbe(diagramm, farben):  # [Excel]
    """Gibt den Datenreihen eines Diagramms der Reihe nach die festen Farben aus der Liste:
    die erste Datenreihe bekommt die erste Farbe, die zweite die zweite usw.
    Wofür: Jeder Ansatz und jedes Urteil hat in allen Diagrammen dieselbe Farbe (FARBE_ANSATZ,
    FARBE_URTEIL). Das erleichtert den Vergleich zwischen den Diagrammen."""
    for nr in range(len(farben)):
        serie = diagramm.series[nr]
        serie.graphicalProperties.solidFill = farben[nr]        # Füllfarbe der Säulen
        serie.graphicalProperties.line.solidFill = farben[nr]   # Farbe des Rands


# --- Blätter (Excel) ------------------------------------------------------------------------
# Je Blatt eine Funktion. Schritt 3 ruft sie in dieser Reihenfolge auf. Die Zahlen kommen aus den
# Funktionen unter „Rechnen“ oder werden in der Blatt-Funktion selbst gezählt (siehe Markierung).
# Die Funktionen für die Blätter nutzen die Tabellen haupt, zusatz und antworten und die Listen
# typen, gruppen und vorlagen. Sie entstehen weiter unten in Schritt 2, bevor die Blätter
# geschrieben werden.

def blatt_uebersicht(mappe):  # [Excel + Rechnung] über anteil_richtig
    """Blatt „Übersicht“: Anteil richtiger Antworten je Fragetyp und Ansatz, darunter Gesamt,
    rechts daneben ein Säulendiagramm.
    Wofür: Das Hauptergebnis auf einen Blick, die Ansätze je Fragetyp im Vergleich. Die Anzahlen
    zu den Prozentwerten stehen im Blatt Urteile."""
    # Eine neue Excel-Datei hat schon ein leeres Blatt, das hier verwendet wird
    blatt = mappe.active
    blatt.title = "Übersicht"
    blatt.cell(row=1, column=1, value="Anteil richtiger Antworten (Urteil „correct“) je Fragetyp und Ansatz").font = TITEL
    kopfzeile(blatt, 3, ["Fragetyp", "Anzahl Fragen"] + ansatz_namen())
    # Zeile je Fragetyp ab Zeile 4, nach einer Leerzeile der Gesamtblock
    zeilen = {}
    zeile = 4
    for typ in typen:
        zeilen[typ] = zeile
        zeile = zeile + 1
    zeilen["Gesamt"] = 4 + len(typen) + 1
    for typ in zeilen:
        if typ == "Gesamt":
            name = "Gesamt (alle Fragetypen)"
        else:
            name = typ
        # Name, Zahl der verschiedenen Fragen (nunique) und je Ansatz der Anteil richtiger Antworten
        werte = [name, auswahl(typ)["frage_id"].nunique()]
        for variante in VARIANTEN:
            werte.append(anteil_richtig(auswahl(typ, variante)))
        zellen = schreibe(blatt, zeilen[typ], werte)
        # Ab der dritten Zelle stehen Anteile, sie werden als Prozent angezeigt
        for zelle in zellen[2:]:
            zelle.number_format = PROZENT
        # Die Gesamtzeile fett
        if typ == "Gesamt":
            for zelle in zellen:
                zelle.font = FETT
    # Hinweis unter der Tabelle, wenn das Experiment Zusatzfragen enthält
    if not zusatz.empty:
        blatt.cell(row=zeilen["Gesamt"] + 2, column=1,
                   value="Die Zusatzfragen sind nicht enthalten. Sie stehen im Blatt Zusatzfragen.")
    # Diagramm nur mit den Fragetypen, ohne Gesamt
    diagramm = saeulendiagramm("Richtig in % je Fragetyp", gestapelt=False)
    # Datenbereich: Spalten C bis E (die drei Ansätze) ab der Kopfzeile bis zum letzten Fragetyp.
    # Die Kopfzeile liefert die Namen der Datenreihen (titles_from_data).
    daten = Reference(blatt, min_col=3, max_col=5, min_row=3, max_row=3 + len(typen))
    diagramm.add_data(daten, titles_from_data=True)
    # Beschriftung der x-Achse: die Fragetypen aus Spalte A
    diagramm.set_categories(Reference(blatt, min_col=1, min_row=4, max_row=3 + len(typen)))
    # Feste Farbe je Ansatz
    farben = []
    for variante in VARIANTEN:
        farben.append(FARBE_ANSATZ[variante])
    faerbe(diagramm, farben)
    # Größe in Zentimetern
    diagramm.height = 9
    diagramm.width = 16
    # Diagramm rechts neben der Tabelle, obere linke Ecke in Zelle H3
    blatt.add_chart(diagramm, "H3")
    # Spaltenbreiten in Zeichen
    breiten = {"A": 26, "B": 15, "C": 15, "D": 15, "E": 15}
    for buchstabe in breiten:
        blatt.column_dimensions[buchstabe].width = breiten[buchstabe]


def blatt_urteile(mappe):  # [Excel + Rechnung] über anzahl_je_urteil und anteil_richtig
    """Blatt „Urteile“: je Fragetyp ein Block mit der Anzahl je Urteil und einem gestapelten
    Säulendiagramm, am Ende alle Fragetypen zusammen.
    Wofür: Liefert die Anzahlen zu den Prozentwerten der Übersicht (z. B. 15 von 20) und zeigt,
    welche Art von Fehler ein Ansatz macht."""
    blatt = mappe.create_sheet("Urteile")
    blatt.cell(row=1, column=1, value="Urteile des Bewerters je Fragetyp und Ansatz (Anzahl der Antworten)").font = TITEL
    # Farben der Urteile für alle Diagramme dieses Blatts
    farben = []
    for urteil in URTEILE:
        farben.append(FARBE_URTEIL[urteil])
    # Erste Zeile des ersten Blocks. Jeder Block ist BLOCKHOEHE Zeilen hoch, damit das Diagramm Platz hat.
    start = 3
    for typ in typen + ["Gesamt"]:
        if typ == "Gesamt":
            blatt.cell(row=start, column=1, value="Gesamt (alle Fragetypen)").font = TITEL
        else:
            blatt.cell(row=start, column=1, value=typ).font = TITEL
        kopfzeile(blatt, start + 1, ["Ansatz", "Anzahl Fragen"] + URTEILE + ["richtig in %"])
        # Je Ansatz eine Zeile: Name, Zahl der Antworten, Anzahl je Urteil, Anteil richtig
        zeile = start + 2
        for variante in VARIANTEN:
            teil = auswahl(typ, variante)
            werte = [NAME[variante], len(teil)] + anzahl_je_urteil(teil) + [anteil_richtig(teil)]
            zellen = schreibe(blatt, zeile, werte)
            zellen[-1].number_format = PROZENT   # [-1] ist die letzte Zelle
            zeile = zeile + 1
        # Gestapelte Säulen: je Ansatz eine Säule, aufgeteilt nach Urteilen (Spalten C bis G)
        diagramm = saeulendiagramm(f"Urteile: {typ}", gestapelt=True)
        daten = Reference(blatt, min_col=3, max_col=7, min_row=start + 1, max_row=start + 4)
        diagramm.add_data(daten, titles_from_data=True)
        diagramm.set_categories(Reference(blatt, min_col=1, min_row=start + 2, max_row=start + 4))
        faerbe(diagramm, farben)
        # Größe in Zentimetern
        diagramm.height = 8
        diagramm.width = 13
        blatt.add_chart(diagramm, f"J{start}")
        start = start + BLOCKHOEHE   # nächster Block
    # Spaltenbreiten in Zeichen
    blatt.column_dimensions["A"].width = 26
    blatt.column_dimensions["B"].width = 15
    for buchstabe in ["C", "D", "E", "F", "G", "H"]:
        blatt.column_dimensions[buchstabe].width = 13


def blatt_abruf_und_antwort(mappe):  # [Excel + Rechnung] zählt die Fälle selbst
    """Blatt „Abruf und Antwort“: je Ansatz, wie viele Antworten auf jeden Fall entfallen,
    je Fragetyp und gesamt.
    Wofür: Zeigt je Ansatz, ob Fehler an fehlenden Daten lagen oder trotz vollständiger Daten
    bei der Antwort entstanden."""
    blatt = mappe.create_sheet("Abruf und Antwort")
    blatt.cell(row=1, column=1, value="In welchem Schritt ging es schief? Schritt 1 holt die Daten, "
                                      "Schritt 2 formuliert die Antwort.").font = TITEL
    blatt.cell(row=2, column=1, value="Anzahl der Antworten. Daten vollständig heißt: Der Bewerter hält den "
                                      "Kontext für ausreichend (context_sufficient = yes).")
    # zeile zählt mit, in welche Zeile als Nächstes geschrieben wird
    zeile = 4
    # Ein Abschnitt je Ansatz. Der Lauf ohne Kontext fehlt, weil es bei ihm keinen Abruf gibt.
    for variante in ["graphrag", "text2cypher"]:
        teil = auswahl("Gesamt", variante)
        blatt.cell(row=zeile, column=1, value=NAME[variante]).font = TITEL
        kopfzeile(blatt, zeile + 1, ["Fall"] + typen + ["Gesamt"])
        zeile = zeile + 2
        for f in FAELLE:
            if f == "Abfrage gescheitert" and variante == "graphrag":
                continue   # GraphRAG erzeugt keine Abfrage, die scheitern kann
            # Je Fragetyp zählen, wie viele Antworten diesen Typ und diesen Fall haben (& = und)
            werte = [f]
            for typ in typen:
                werte.append(int(((teil["typ"] == typ) & (teil["fall"] == f)).sum()))
            # Zuletzt die Zahl über alle Fragetypen
            werte.append(int((teil["fall"] == f).sum()))
            schreibe(blatt, zeile, werte)
            zeile = zeile + 1
        zeile = zeile + 1   # Leerzeile vor dem nächsten Ansatz
    # Spaltenbreiten in Zeichen: Spalte A breit, die Spalten der Fragetypen und Gesamt schmaler.
    # get_column_letter macht aus der Nummer der Spalte ihren Buchstaben, z. B. 2 -> B.
    blatt.column_dimensions["A"].width = 44
    for spalte in range(2, len(typen) + 3):
        blatt.column_dimensions[get_column_letter(spalte)].width = 13


def blatt_vorlagen(mappe):  # [Excel + Rechnung] über anteil_richtig
    """Blatt „Vorlagen“: Anteil richtiger Antworten je Vorlage und Ansatz. Unter den Vorlagen
    jedes Fragetyps steht zum Vergleich der Wert des ganzen Fragetyps.
    Wofür: Prüft, ob ein Unterschied zwischen den Ansätzen von allen Vorlagen eines Fragetyps
    kommt oder vor allem von einer. Abwandlungen derselben Vorlage sind nicht unabhängig."""
    blatt = mappe.create_sheet("Vorlagen")
    blatt.cell(row=1, column=1, value="Anteil richtiger Antworten (Urteil „correct“) je Vorlage und Ansatz").font = TITEL
    blatt.cell(row=2, column=1, value="Vorlage = frage_id ohne den Buchstaben der Abwandlung, z. B. FA1a → FA1. "
                                      "Unter jedem Fragetyp steht sein Gesamtwert wie im Blatt Übersicht.")
    kopfzeile(blatt, 4, ["Vorlage", "Fragetyp", "Anzahl Fragen"] + ansatz_namen() + ["Beispielfrage"])
    zeile = 5
    for typ in typen:
        teil_typ = auswahl(typ)
        # Vorlagen dieses Fragetyps, in der Reihenfolge des Fragenkatalogs
        vorlagen_im_typ = list(teil_typ["vorlage"])
        vorlagen_typ = []
        for vorlage in vorlagen:
            if vorlage in vorlagen_im_typ:
                vorlagen_typ.append(vorlage)
        for vorlage in vorlagen_typ:
            teil = teil_typ[teil_typ["vorlage"] == vorlage]
            # Name, Fragetyp, Zahl der Fragen, je Ansatz der Anteil richtiger Antworten und die erste
            # Frage als Beispiel (iloc[0] = erste Zeile)
            werte = [vorlage, typ, teil["frage_id"].nunique()]
            for variante in VARIANTEN:
                werte.append(anteil_richtig(teil[teil["variante"] == variante]))
            werte.append(teil["frage"].iloc[0])
            zellen = schreibe(blatt, zeile, werte)
            # Die Anteile (vierte bis sechste Zelle) als Prozent anzeigen
            for zelle in zellen[3:3 + len(VARIANTEN)]:
                zelle.number_format = PROZENT
            zeile = zeile + 1
        # Gesamtwert des Fragetyps zum Vergleich, fett gedruckt
        werte = [f"{typ} gesamt", "", teil_typ["frage_id"].nunique()]
        for variante in VARIANTEN:
            werte.append(anteil_richtig(auswahl(typ, variante)))
        zellen = schreibe(blatt, zeile, werte)
        for zelle in zellen:
            zelle.font = FETT
        for zelle in zellen[3:]:
            zelle.number_format = PROZENT
        zeile = zeile + 2   # Leerzeile vor dem nächsten Fragetyp
    # Spaltenbreiten in Zeichen
    breiten = {"A": 22, "B": 14, "C": 15, "D": 15, "E": 15, "F": 15, "G": 90}
    for buchstabe in breiten:
        blatt.column_dimensions[buchstabe].width = breiten[buchstabe]


def blatt_zusatzfragen(mappe):  # [Excel + Rechnung] über anzahl_je_urteil
    """Blatt „Zusatzfragen“: oben je Gruppe und Ansatz die Anzahl je Urteil, darunter je Frage das
    Urteil jedes Ansatzes. Die Zusatzfragen gehen in kein anderes Blatt außer „Antworten“ ein.
    Wofür: Wertet die Zusatzfragen getrennt aus, damit sie das Hauptergebnis nicht beeinflussen.
    Zeigt, ob ein Ansatz fehlende Angaben erkennt und wie er sich an seinen Grenzen verhält."""
    blatt = mappe.create_sheet("Zusatzfragen")
    blatt.cell(row=1, column=1, value="Zusatzfragen: Urteile des Bewerters (Anzahl der Antworten)").font = TITEL
    blatt.cell(row=2, column=1, value="Nicht im Gesamtergebnis. Bei nicht beantwortbaren Fragen ist eine Antwort "
                                      "correct, wenn sie erkennt, dass die Daten die Angabe nicht enthalten.")
    # Oberer Teil: je Gruppe ein Block mit einer Zeile je Ansatz
    kopfzeile(blatt, 4, ["Gruppe", "Ansatz", "Anzahl Fragen"] + URTEILE)
    zeile = 5
    for gruppe in gruppen:
        teil_gruppe = zusatz[zusatz["typ"] == gruppe]
        for variante in VARIANTEN:
            teil = teil_gruppe[teil_gruppe["variante"] == variante]
            werte = [gruppe, NAME[variante], teil["frage_id"].nunique()] + anzahl_je_urteil(teil)
            schreibe(blatt, zeile, werte)
            zeile = zeile + 1
        zeile = zeile + 1   # Leerzeile nach jeder Gruppe
    # Unterer Teil: je Frage das Urteil jedes Ansatzes. Kontext reicht (context_sufficient) nur bei
    # GraphRAG und Text-to-Cypher und nicht bei den nicht beantwortbaren Fragen.
    zeile = zeile + 1
    blatt.cell(row=zeile, column=1, value="Urteil je Frage").font = TITEL
    kopfzeile(blatt, zeile + 1, ["frage_id", "Gruppe"] + ansatz_namen()
              + ["Kontext GraphRAG", "Kontext Text-to-Cypher", "Musterlösung", "Frage"])
    zeile = zeile + 2
    # Jede frage_id einmal, in der Reihenfolge des Experiments
    frage_ids = []
    for frage_id in zusatz["frage_id"]:
        if frage_id not in frage_ids:
            frage_ids.append(frage_id)
    for frage_id in frage_ids:
        teil = zusatz[zusatz["frage_id"] == frage_id]
        gruppe = teil["typ"].iloc[0]
        # Urteil und Kontext-Urteil je Ansatz, z. B. urteil["graphrag"] -> "correct".
        # to_dict(orient="records") liefert die Zeilen der Tabelle als Liste von Dictionaries.
        urteil = {}
        kontext = {}
        for antwort in teil.to_dict(orient="records"):
            urteil[antwort["variante"]] = antwort["correctness"]
            kontext[antwort["variante"]] = antwort["context_sufficient"]
        werte = [frage_id, gruppe]
        # get() liefert "", wenn es für einen Ansatz keine Antwort gibt
        for variante in VARIANTEN:
            werte.append(urteil.get(variante, ""))
        for variante in ["graphrag", "text2cypher"]:
            if gruppe == "Nicht beantwortbar":
                werte.append("nicht ausgewertet")
            else:
                werte.append(kontext.get(variante, ""))
        werte.append(teil["musterloesung"].iloc[0])
        werte.append(teil["frage"].iloc[0])
        schreibe(blatt, zeile, werte)
        zeile = zeile + 1
    # Spaltenbreiten in Zeichen
    breiten = {"A": 24, "B": 22, "C": 14, "D": 15, "E": 15, "F": 19, "G": 23, "H": 40, "I": 90}
    for buchstabe in breiten:
        blatt.column_dimensions[buchstabe].width = breiten[buchstabe]


def blatt_antworten(mappe):  # [Excel]
    """Blatt „Antworten“: eine Zeile je Antwort mit den Spalten aus SPALTEN_ANTWORTEN,
    mit Filter und fixierter Kopfzeile.
    Wofür: Zum Nachschlagen und für die Fehleranalyse. Mit dem Filter lassen sich z. B. alle
    Antworten eines Ansatzes oder eines Falls anzeigen. Der volle Kontext steht nur in der
    Experimentdatei."""
    blatt = mappe.create_sheet("Antworten")
    kopfzeile(blatt, 1, SPALTEN_ANTWORTEN)
    # Zeile 1 ist die Kopfzeile, die Daten beginnen in Zeile 2. to_dict(orient="records") liefert
    # die Zeilen der Tabelle als Liste von Dictionaries (Spaltenname -> Wert).
    zeile = 2
    for antwort in antworten[SPALTEN_ANTWORTEN].to_dict(orient="records"):
        werte = []
        for spalte in SPALTEN_ANTWORTEN:
            werte.append(zellwert(antwort[spalte]))
        zellen = schreibe(blatt, zeile, werte)
        # Text oben in der Zelle, lange Texte mit Zeilenumbruch. Den ganzen Text zeigt Excel beim Anklicken.
        for nr in range(len(SPALTEN_ANTWORTEN)):
            umbrechen = SPALTEN_ANTWORTEN[nr] in LANGE_TEXTE
            zellen[nr].alignment = Alignment(vertical="top", wrap_text=umbrechen)
        blatt.row_dimensions[zeile].height = ZEILENHOEHE
        zeile = zeile + 1
    blatt.auto_filter.ref = blatt.dimensions   # Filter-Pfeile in der Kopfzeile
    blatt.freeze_panes = "D2"                  # Kopfzeile und frage_id, typ, variante bleiben sichtbar
    # Spaltenbreite: lange Texte fest 50 Zeichen, sonst nach dem längsten Eintrag der ersten
    # 100 Zeilen (mit Kopfzeile) plus 2, mindestens 10 und höchstens 50 Zeichen.
    # blatt.columns liefert die Spalten des Blatts, jede als Folge ihrer Zellen.
    for spalte in blatt.columns:
        if spalte[0].value in LANGE_TEXTE:
            breite = 50
        else:
            laengste = 0
            for zelle in spalte[:100]:
                if zelle.value is None:
                    text = ""
                else:
                    text = str(zelle.value)
                if len(text) > laengste:
                    laengste = len(text)
            breite = laengste + 2
            if breite < 10:
                breite = 10
            if breite > 50:
                breite = 50
        blatt.column_dimensions[spalte[0].column_letter].width = breite


def blatt_erklaerung(mappe, experiment_pfad, bewertung_pfad):  # [Excel]
    """Blatt „Erklärung“: Quelldateien und Datum, danach je Blatt eine Beschreibung und die
    Bedeutung der Spalten (aus ERKLAERUNG).
    Wofür: Damit die Excel-Datei auch ohne diesen Code verständlich ist. Quelldateien und Datum
    zeigen, aus welchem Lauf sie stammt."""
    blatt = mappe.create_sheet("Erklärung")
    blatt.cell(row=1, column=1, value="Erklärung der Blätter und Spalten").font = TITEL
    # Aus welchen Dateien und wann die Auswertung erstellt wurde
    schreibe(blatt, 2, ["Experiment", experiment_pfad.name])
    schreibe(blatt, 3, ["Bewertung", bewertung_pfad.name])
    schreibe(blatt, 4, ["Erstellt", datetime.now().strftime("%d.%m.%Y %H:%M")])
    zeile = 6
    # Je Blatt: Name und Beschreibung, darunter eine Tabelle mit den Spalten
    for name in ERKLAERUNG:
        if name not in mappe.sheetnames:
            continue   # Blatt gibt es in dieser Datei nicht (Zusatzfragen nur, wenn welche im Experiment sind)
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
    blatt.column_dimensions["A"].width = 44
    blatt.column_dimensions["B"].width = 100


# --- Aufruf ---------------------------------------------------------------------------------

# Befehlszeile: Pfad der Experimentdatei. Die Bewertung liegt daneben mit der Endung _bewertung.csv.
parser = argparse.ArgumentParser(description="Auswertung eines Experiments als Excel-Datei")
parser.add_argument("experimentdatei", help="CSV-Datei aus 07_experiment.py")
args = parser.parse_args()

experiment_pfad = Path(args.experimentdatei).resolve()
bewertung_pfad = experiment_pfad.with_name(experiment_pfad.stem + "_bewertung.csv")
# Beide Dateien müssen vorhanden sein
for pfad in [experiment_pfad, bewertung_pfad]:
    if not pfad.exists():
        raise SystemExit(f"Abbruch: {pfad.name} gibt es nicht.")

# --- Schritt 1: Experiment, Bewertung und Fragenkatalog einlesen ----------------------------

experiment = lies(experiment_pfad)
bewertung = lies(bewertung_pfad)
# Welcher Fragenkatalog benutzt wurde, steht in den Einstellungen des Experiments
# (Datei neben der Experimentdatei mit der Endung _einstellungen.json)
einstellungsdatei = experiment_pfad.with_name(experiment_pfad.stem + "_einstellungen.json")
einstellungen = json.loads(einstellungsdatei.read_text(encoding="utf-8"))
katalog = lies(E.DATEN / einstellungen["fragenkatalog"])

# --- Schritt 2: Antworten und Urteile zusammenführen -----------------------------------------

# merge verbindet zwei Tabellen über gemeinsame Spalten, ähnlich wie SVERWEIS in Excel. Jede
# Antwort ist eindeutig durch Lauf, Frage und Variante bestimmt. how="left": Alle Antworten
# bleiben erhalten, auch wenn ein Urteil fehlt (das wird unten geprüft). validate prüft, dass es
# zu jeder Antwort höchstens ein Urteil gibt.
urteilsspalten = ["lauf", "frage_id", "variante", "correctness", "context_sufficient",
                  "supported", "traceable", "reasoning"]
antworten = experiment.merge(bewertung[urteilsspalten], on=["lauf", "frage_id", "variante"],
                             how="left", validate="one_to_one")
# Dazu die Musterlösung aus dem Fragenkatalog
antworten = antworten.merge(katalog[["frage_id", "musterloesung"]], on="frage_id", how="left")
antworten = antworten.fillna("")   # fehlende Werte nach dem Zusammenführen als leeren Text

# Ohne Urteil für jede Antwort wäre die Auswertung unvollständig
ohne_urteil = antworten[antworten["correctness"] == ""]
if not ohne_urteil.empty:
    # Je Antwort "frage_id/variante", z. B. FA1a/graphrag, durch Kommas getrennt
    liste = ", ".join(ohne_urteil["frage_id"] + "/" + ohne_urteil["variante"])
    raise SystemExit(f"Abbruch: Für diese Antworten fehlt ein Urteil: {liste}\n"
                     "Zuerst 08_bewertung.py vollständig ausführen.")

# Jede Antwort muss zu einem der vier Fragetypen oder zu den Zusatzfragen gehören
unbekannt = []
for typ in antworten["typ"]:
    if typ not in E.FRAGETYPEN and typ not in E.ZUSATZTYPEN and typ not in unbekannt:
        unbekannt.append(typ)
if unbekannt:
    raise SystemExit(f"Abbruch: Unbekannter Fragetyp im Experiment: {', '.join(sorted(unbekannt))}")

# Fall für das Blatt "Abruf und Antwort", nur bei GraphRAG und Text-to-Cypher und nur bei den
# vier Fragetypen (isin prüft, ob der Fragetyp in der Liste steht, & verbindet beide Bedingungen)
mit_fall = (antworten["variante"] != "ohne_kontext") & antworten["typ"].isin(E.FRAGETYPEN)
antworten["fall"] = ""
# apply ruft die Funktion fall für jede Zeile auf (axis=1 = zeilenweise). loc schreibt das
# Ergebnis nur in die ausgewählten Zeilen.
antworten.loc[mit_fall, "fall"] = antworten[mit_fall].apply(fall, axis=1)

# Vorlage für das Blatt "Vorlagen": Sie steckt in der frage_id, ohne den Buchstaben der Abwandlung
# am Ende (FA1a -> FA1). Der reguläre Ausdruck [a-z]+$ steht für Kleinbuchstaben am Ende.
antworten["vorlage"] = antworten["frage_id"].str.replace(r"[a-z]+$", "", regex=True)
# Vorlagen in der Reihenfolge des Fragenkatalogs, jede einmal und nur die im Experiment vorkommenden
vorlagen_im_experiment = list(antworten["vorlage"])
vorlagen = []
for vorlage in katalog["frage_id"].str.replace(r"[a-z]+$", "", regex=True):
    if vorlage in vorlagen_im_experiment and vorlage not in vorlagen:
        vorlagen.append(vorlage)

# Vier Fragetypen und Zusatzfragen getrennt. Die Blätter Übersicht, Urteile, Abruf und Antwort und
# Vorlagen werten nur haupt aus, das Blatt Zusatzfragen nur zusatz, das Blatt Antworten beide.
haupt = antworten[antworten["typ"].isin(E.FRAGETYPEN)]
zusatz = antworten[antworten["typ"].isin(E.ZUSATZTYPEN)]

# Fragetypen und Gruppen der Zusatzfragen in der Reihenfolge aus einstellungen.py, nur die im
# Experiment vorkommenden
typen_im_experiment = list(haupt["typ"])
typen = []
for typ in E.FRAGETYPEN:
    if typ in typen_im_experiment:
        typen.append(typ)
gruppen_im_experiment = list(zusatz["typ"])
gruppen = []
for gruppe in E.ZUSATZTYPEN:
    if gruppe in gruppen_im_experiment:
        gruppen.append(gruppe)

# --- Schritt 3: Excel-Datei schreiben -------------------------------------------------------

# Neue Excel-Datei mit den Blättern in dieser Reihenfolge, gespeichert neben der Experimentdatei.
# Das Blatt Zusatzfragen gibt es nur, wenn das Experiment Zusatzfragen enthält.
mappe = Workbook()
blatt_uebersicht(mappe)
blatt_urteile(mappe)
blatt_abruf_und_antwort(mappe)
blatt_vorlagen(mappe)
if not zusatz.empty:
    blatt_zusatzfragen(mappe)
blatt_antworten(mappe)
blatt_erklaerung(mappe, experiment_pfad, bewertung_pfad)
datei = experiment_pfad.with_name(experiment_pfad.stem + "_auswertung.xlsx")
mappe.save(datei)

# --- Kurzfassung im Terminal ----------------------------------------------------------------
# :14, :22 und :>16 füllen auf diese Breite auf (> = rechtsbündig), :.0% zeigt einen Anteil als
# Prozent ohne Nachkommastelle, z. B. 0.8 -> 80%.

print("Anteil richtiger Antworten (nur correct):\n")
kopf = f"  {'Fragetyp':14}"
for variante in VARIANTEN:
    kopf = kopf + f"{NAME[variante]:>16}"
print(kopf)
# Je Fragetyp eine Zeile mit den Prozentwerten der drei Ansätze. "-" heißt: keine Antworten.
for typ in typen + ["Gesamt"]:
    ausgabe = f"  {typ:14}"
    for variante in VARIANTEN:
        wert = anteil_richtig(auswahl(typ, variante))
        if wert is None:
            text = "-"
        else:
            text = f"{wert:.0%}"
        ausgabe = ausgabe + f"{text:>16}"
    print(ausgabe)
# Zusatzfragen getrennt, als Anzahl: richtige Antworten von allen Antworten der Gruppe
if not zusatz.empty:
    print("\nZusatzfragen (nicht im Gesamt), Anzahl correct von Anzahl Antworten:\n")
    kopf = f"  {'Gruppe':22}"
    for variante in VARIANTEN:
        kopf = kopf + f"{NAME[variante]:>16}"
    print(kopf)
    for gruppe in gruppen:
        teil = zusatz[zusatz["typ"] == gruppe]
        ausgabe = f"  {gruppe:22}"
        for variante in VARIANTEN:
            teil_variante = teil[teil["variante"] == variante]
            richtig = int((teil_variante["correctness"] == "correct").sum())
            text = f"{richtig} von {len(teil_variante)}"
            ausgabe = ausgabe + f"{text:>16}"
        print(ausgabe)
# Hinweis, falls bei einer Antwort die Obergrenze für den Kontext gegriffen hat
gekuerzt = antworten[antworten["kontext_gekuerzt"] == "ja"]
if not gekuerzt.empty:
    if len(gekuerzt) == 1:
        anzahl = "1 Antwort"
    else:
        anzahl = f"{len(gekuerzt)} Antworten"
    print(f"\nHinweis: Bei {anzahl} wurde der Kontext gekürzt (Blatt Antworten, Spalte kontext_gekuerzt).")
print(f"\nGespeichert in {datei.relative_to(E.PROJEKT)}")
