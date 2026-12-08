"""
Zusatztest zum Antwortschritt bei Text-to-Cypher. Nachträglich durchgeführt, nicht Teil des
Hauptexperiments.

Fälle: die Antworten von Text-to-Cypher aus Lauf 1 (vier Fragetypen) mit dem Urteil no_answer,
obwohl der Kontext ausreichte (context_sufficient = yes). Das sind 16 Fälle.
Wiederholt wird nur der Antwortschritt, mit dem gespeicherten Kontext aus Lauf 1. Es wird keine
neue Abfrage erzeugt und keine Verbindung zu Neo4j aufgebaut. Modell und Parameter sind wie in 07
(Klasse GraphRAG und RagTemplate der Bibliothek, Antwortmodell aus experiment_hilfen).
Drei Varianten:
  A  eigene Anweisung, Kontext = nur die Ergebniszeilen (wie in Lauf 1)
  B  Standardanweisung der Bibliothek, Kontext = nur die Ergebniszeilen
  C  eigene Anweisung, Kontext = Abfrage und Ergebniszeilen

Eingabe (nur lesen): ergebnisse/experiment_lauf1.csv, experiment_lauf1_bewertung.csv,
experiment_lauf1_einstellungen.json und daten/fragenkatalog.csv.
Ausgabe (nur in diesem Ordner):
  antworten.csv                   neue Antworten, Spalte lauf = A, B oder C
  antworten_einstellungen.json    Einstellungen des Tests (08 liest daraus den Fragenkatalog)
  antworten_bewertung.csv         Urteile des Bewerters, erzeugt von 08_bewertung.py
  antworten_bewertung_einstellungen.json  Einstellungen der Bewertung, erzeugt von 08_bewertung.py
  auswertung.xlsx                 Excel-Datei mit den Blättern
    Übersicht   Anzahl richtiger Antworten je Fragetyp in Lauf 1, A, B und C
    Fälle       Urteil zur Korrektheit je Frage-ID in Lauf 1, A, B und C
    Antworten   eine Zeile je neuer Antwort mit Frage, Musterlösung, Abfrage, Ergebniszeilen und Urteil
    Erklärung   Zweck des Tests, die Varianten A, B und C, Bedeutung der Blätter und Spalten
Als richtig zählt nur das Urteil "correct". In antworten.csv steht in der Spalte kontext bei allen
drei Varianten der Kontext aus Lauf 1. So bekommt der Bewerter bei A, B und C dieselbe Eingabe,
nur die Antwort ist eine andere.

Aufruf im Projektordner:
  python zusatztest_antwortschritt/zusatztest_antwortschritt.py --vorschau     Eingaben für einen Fall zeigen, ohne API
  python zusatztest_antwortschritt/zusatztest_antwortschritt.py                alle Fälle beantworten (48 Aufrufe)
  python skripte/08_bewertung.py zusatztest_antwortschritt/antworten.csv       Bewertung mit dem unveränderten Skript 08
  python zusatztest_antwortschritt/zusatztest_antwortschritt.py --auswertung   Excel-Datei erstellen
Ein abgebrochener Lauf wird beim erneuten Aufruf fortgesetzt.

Ablauf:
  Schritt 1  die Fälle aus Lauf 1 auswählen (bei jedem Aufruf)
  Schritt 2  je Fall A, B und C beantworten und jede Antwort sofort speichern (Aufruf ohne Zusatz)
  Schritt 3  Urteile zählen und die Excel-Datei schreiben (--auswertung), Kurzfassung im Terminal
"""
# Aufbau dieser Datei, von oben nach unten:
#   Feste Angaben     Pfade, Spalten, Anweisungen, die drei Varianten und die Texte für das Blatt Erklärung
#   Rechnen           Fälle auswählen, Kontext zusammensetzen, richtige Antworten zählen
#   Antworten         Vorschau und Beantwortung mit dem Antwortmodell
#   Excel-Bausteine   eine kleine Funktion, die ein Blatt schreibt
#   Blätter (Excel)   je Blatt der Excel-Datei eine Funktion
#   Auswertung        Schritt 3: Antworten und Urteile einlesen, Blätter schreiben, Kurzfassung
#   Aufruf            Hier startet das Skript: Schritt 1, danach Vorschau, Schritt 2 oder Schritt 3.
# Python liest zuerst alle Funktionen ein und führt dann den Teil „Aufruf“ von oben nach unten aus.
# Eine Funktion muss dabei vor ihrem Aufruf stehen, deshalb steht der Aufruf am Ende.
#
# Markierungen an den Funktionen:
#   [Excel]             arbeitet nur mit der Excel-Datei (Zellen, Formate)
#   [Excel + Rechnung]  schreibt ins Blatt und rechnet dabei, dahinter steht, wo gerechnet wird
# Funktionen ohne Markierung lesen oder rechnen und schreiben nichts in die Excel-Datei. Ausnahme ist
# auswerten: Es legt die Excel-Datei an, ruft die Blatt-Funktionen auf und speichert die Datei.

# Standardbibliothek: Befehlszeile, JSON, Suchpfad für die eigenen Module, Zeitstempel und Dateipfade
import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

# Excel-Datei schreiben (wie in 09_auswertung.py)
from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter

# --- Feste Angaben ---------------------------------------------------------------------------

# Pfade: dieser Ordner und der Projektordner. skripte/ kommt in den Suchpfad, damit Python die
# eigenen Module einstellungen und experiment_hilfen findet. Sie werden nur benutzt, nicht geändert.
ORDNER = Path(__file__).resolve().parent
PROJEKT = ORDNER.parent
sys.path.insert(0, str(PROJEKT / "skripte"))

import einstellungen as E
import experiment_hilfen as H

# Dateien des Hauptlaufs (nur lesen)
EXPERIMENT = E.ERGEBNISSE / "experiment_lauf1.csv"
BEWERTUNG = E.ERGEBNISSE / "experiment_lauf1_bewertung.csv"
EINSTELLUNGEN_LAUF1 = E.ERGEBNISSE / "experiment_lauf1_einstellungen.json"

# Neue Dateien (nur in diesem Ordner)
ANTWORTEN = ORDNER / "antworten.csv"
EINSTELLUNGEN_TEST = ORDNER / "antworten_einstellungen.json"
BEWERTUNG_TEST = ORDNER / "antworten_bewertung.csv"
EXCEL = ORDNER / "auswertung.xlsx"

# Gleiche Spalten wie in 07, damit 08 die Datei unverändert bewerten kann
SPALTEN = ["zeitpunkt", "lauf", "frage_id", "typ", "variante", "frage", "antwort", "status",
           "fehler", "cypher", "unternehmen_im_kontext", "abschnitte_im_kontext", "datensaetze",
           "kontext_zeichen_original", "kontext_gekuerzt", "kontext"]

# Standardanweisung der Bibliothek für den Antwortschritt (RagTemplate.DEFAULT_SYSTEM_INSTRUCTIONS in
# neo4j-graphrag 1.22.0, generation/prompts.py). GraphRAG nutzt sie, wenn keine eigene Anweisung
# übergeben wird. In Lauf 1 hat 07 sie bei beiden Ansätzen durch die eigene Anweisung ersetzt.
STANDARDANWEISUNG = "Answer the user question using the provided context."

# Kontext in Variante C: die Abfrage aus Lauf 1 vor den Ergebniszeilen. {abfrage} und {ergebnis}
# werden je Fall eingesetzt (kontext_fuer).
VORLAGE_KONTEXT_C = "Cypher query that produced the following result:\n{abfrage}\n\nQuery result:\n{ergebnis}"

# Die drei Varianten: Anweisung an das Modell und ob die Abfrage im Kontext steht
VARIANTEN = {
    "A": {"anweisung": E.ANWEISUNG_MIT_KONTEXT, "abfrage_im_kontext": False,
          "beschreibung": "eigene Anweisung, nur Ergebniszeilen (wie in Lauf 1)"},
    "B": {"anweisung": STANDARDANWEISUNG, "abfrage_im_kontext": False,
          "beschreibung": "Standardanweisung der Bibliothek, nur Ergebniszeilen"},
    "C": {"anweisung": E.ANWEISUNG_MIT_KONTEXT, "abfrage_im_kontext": True,
          "beschreibung": "eigene Anweisung, Abfrage und Ergebniszeilen"},
}

# Schriften wie in 09: Titel im Blatt "Erklärung" und fett gedruckte Kopfzeilen
TITEL = Font(bold=True, size=13)
FETT = Font(bold=True)

# Erklärungen für das Blatt "Erklärung": je Blatt eine kurze Beschreibung und die Spalten (wie in 09)
ERKLAERUNG = {
    "Übersicht": (
        "Anzahl der Antworten mit dem Urteil „correct“ je Fragetyp, in Lauf 1 und in den Varianten A, B und C.",
        [("Fragetyp", "Art der Frage. Textfragen fehlen, weil dort kein Fall die Auswahlbedingung erfüllt."),
         ("Fälle", "Zahl der ausgewählten Fälle dieses Fragetyps."),
         ("Lauf 1", "Richtige Antworten im Hauptlauf. Überall 0, weil genau die abgelehnten Fälle ausgewählt wurden."),
         ("A, B, C", "Richtige Antworten in der Variante."),
         ("Gesamt", "Alle ausgewählten Fälle zusammen.")]),
    "Fälle": (
        "Urteil zur Korrektheit je Frage-ID in Lauf 1 und in den Varianten A, B und C.",
        [("Frage-ID", "Kennung der Frage im Fragenkatalog (daten/fragenkatalog.csv)."),
         ("Fragetyp", "Art der Frage."),
         ("Lauf 1", "Urteil des Bewerters im Hauptlauf (bei allen Fällen no_answer)."),
         ("A, B, C", "Urteil des Bewerters zur neuen Antwort in der Variante.")]),
    "Antworten": (
        "Eine Zeile je neuer Antwort. Frage, Abfrage und Ergebniszeilen stammen aus Lauf 1 und sind bei A, B "
        "und C gleich, nur die Antwort ist neu.",
        [("Frage-ID", "Kennung der Frage im Fragenkatalog."),
         ("Fragetyp", "Art der Frage."),
         ("Variante", "A, B oder C."),
         ("Frage", "Die gestellte Frage."),
         ("Musterlösung", "Die richtige Antwort laut Fragenkatalog."),
         ("Abfrage", "Cypher-Abfrage aus Lauf 1. Das Antwortmodell sieht sie nur in Variante C."),
         ("Ergebniszeilen", "Ergebnis der Abfrage aus Lauf 1. In A und B ist das der ganze Kontext."),
         ("Antwort", "Die neue Antwort des Antwortmodells."),
         ("correctness", "Urteil des Bewerters: correct, partial, incorrect oder no_answer."),
         ("supported", "Steht jede Angabe der Antwort im Kontext? yes / partial / no (bei no_answer immer yes)."),
         ("Begründung Bewerter", "Begründung des Bewerters zu seinen Urteilen.")]),
}

# --- Rechnen: Fälle auswählen und zählen -----------------------------------------------------

def urteile_lauf1():
    """Die Urteile des Bewerters zu den Antworten von Text-to-Cypher aus Lauf 1, je Frage-ID.
    Wofür: Schritt 1 wählt damit die Fälle aus. Die Blätter Übersicht und Fälle zeigen daraus
    die Spalte Lauf 1."""
    urteile = {}
    for zeile in H.lies_csv(BEWERTUNG):
        if zeile["variante"] == "text2cypher":
            urteile[zeile["frage_id"]] = zeile
    return urteile


def faelle(lauf1):
    """Die Antworten von Text-to-Cypher aus Lauf 1 (vier Fragetypen) mit no_answer, obwohl der
    Kontext reichte.
    Wofür: Das sind die 16 Fälle, die der Test wiederholt. Jede Zeile enthält Frage, Abfrage und
    Kontext aus Lauf 1."""
    auswahl = []
    for zeile in H.lies_csv(EXPERIMENT):
        if zeile["variante"] != "text2cypher" or zeile["typ"] not in E.FRAGETYPEN:
            continue
        urteil = lauf1[zeile["frage_id"]]
        if urteil["correctness"] == "no_answer" and urteil["context_sufficient"] == "yes":
            auswahl.append(zeile)
    return auswahl


def kontext_fuer(variante, zeile):
    """Der Kontext, den das Antwortmodell in einer Variante bekommt.
    Wofür: Nur hier unterscheidet sich C von A. Bei C steht die Abfrage aus Lauf 1 vor den
    Ergebniszeilen, bei A und B stehen nur die Ergebniszeilen im Kontext."""
    if VARIANTEN[variante]["abfrage_im_kontext"]:
        return VORLAGE_KONTEXT_C.format(abfrage=zeile["cypher"], ergebnis=zeile["kontext"])
    return zeile["kontext"]


def gruppen(auswahl):
    """Liste von (Fragetyp, Frage-IDs) in der Reihenfolge aus einstellungen.py, am Ende "Gesamt"
    mit allen Fällen. Fragetypen ohne Fall fehlen (hier die Textfragen).
    Wofür: Zeilen des Blatts Übersicht und der Kurzfassung im Terminal."""
    ergebnis = []
    for typ in E.FRAGETYPEN:
        ids = []
        for zeile in auswahl:
            if zeile["typ"] == typ:
                ids.append(zeile["frage_id"])
        if ids:
            ergebnis.append((typ, ids))
    alle = []
    for zeile in auswahl:
        alle.append(zeile["frage_id"])
    ergebnis.append(("Gesamt", alle))
    return ergebnis


def anzahl_richtig(frage_ids, urteile):
    """Zahl der Fragen mit dem Urteil correct. urteile enthält je Frage-ID die Zeile des Bewerters.
    Wofür: Blatt Übersicht und Kurzfassung im Terminal zählen damit für Lauf 1, A, B und C."""
    anzahl = 0
    for frage_id in frage_ids:
        if urteile[frage_id]["correctness"] == "correct":
            anzahl = anzahl + 1
    return anzahl

# --- Antworten: Vorschau und Beantwortung ----------------------------------------------------

def vorschau(zeile):
    """Zeigt für einen Fall, was das Antwortmodell in A, B und C bekommt. Kein Aufruf der API.
    Wofür: Vor dem Lauf prüfen, ob Anweisung und Kontext in jeder Variante stimmen."""
    from neo4j_graphrag.generation import RagTemplate
    for variante in VARIANTEN:
        vorlage = RagTemplate(system_instructions=VARIANTEN[variante]["anweisung"])
        # So setzt GraphRAG.search die Nachricht zusammen (generation/graphrag.py)
        nachricht = vorlage.format(query_text=zeile["frage"], context=kontext_fuer(variante, zeile),
                                   examples="")
        print(f"===== Variante {variante} ({VARIANTEN[variante]['beschreibung']}), Frage {zeile['frage_id']}")
        print("--- Systemanweisung:")
        print(vorlage.system_instructions)
        print("--- Nachricht:")
        print(nachricht)


def beantworte_alle(auswahl):
    """Beantwortet jeden Fall in A, B und C und speichert jede Antwort sofort in antworten.csv.
    Ruft das Antwortmodell auf (48 Aufrufe, kostet Geld). Bereits gespeicherte Antworten werden
    übersprungen, ein abgebrochener Lauf wird so fortgesetzt.
    Wofür: Schritt 2, die neuen Antworten für die Bewertung mit 08."""
    from neo4j_graphrag.exceptions import LLMGenerationError
    from neo4j_graphrag.generation import GraphRAG, RagTemplate
    from neo4j_graphrag.retrievers.base import Retriever
    from neo4j_graphrag.types import RetrieverResult, RetrieverResultItem
    from dotenv import load_dotenv
    load_dotenv(E.PROJEKT / ".env")   # Zugangsdaten (API-Schlüssel) aus der .env laden, wie in verbindung.py

    # Die Klasse GraphRAG der Bibliothek (nicht der Ansatz GraphRAG der Arbeit) führt den Antwortschritt
    # aus. In 07 läuft auch Text-to-Cypher über diese Klasse. Sie verlangt einen Retriever. Diese kleine
    # Klasse ersetzt die Suche: Sie gibt den gespeicherten Kontext aus Lauf 1 zurück. So läuft der
    # Antwortschritt wie in 07, nur ohne neue Abfrage.
    class GespeicherterKontext(Retriever):
        """Gibt statt einer Suche den gespeicherten Kontext zurück. Ohne super().__init__(),
        weil das eine Verbindung zu Neo4j aufbauen würde."""
        def __init__(self):
            self.kontext = ""

        def get_search_results(self, *args, **kwargs):
            # In der Basisklasse als Pflichtmethode angelegt. Wird hier nicht benutzt, weil search() ersetzt ist.
            raise NotImplementedError

        def search(self, *args, **kwargs):
            return RetrieverResult(items=[RetrieverResultItem(content=self.kontext)])

    frage_ids = []
    for zeile in auswahl:
        frage_ids.append(zeile["frage_id"])
    print(f"{len(auswahl)} Fälle: {', '.join(frage_ids)}")

    # Einstellungen speichern. 08 liest daraus den Namen des Fragenkatalogs.
    lauf1 = json.loads(EINSTELLUNGEN_LAUF1.read_text(encoding="utf-8"))
    einstellungen = {
        "skript": "zusatztest_antwortschritt.py",
        "zweck": "Zusatztest zum Antwortschritt bei Text-to-Cypher, nicht Teil des Hauptexperiments",
        "quelle": "ergebnisse/experiment_lauf1.csv und experiment_lauf1_bewertung.csv",
        "fragenkatalog": lauf1["fragenkatalog"],
        "faelle": frage_ids,
        "antwortmodell": E.ANTWORT_MODELL,
        "modell_parameter": E.MODELL_PARAMETER,
        "varianten": VARIANTEN,
        "vorlage_kontext_c": VORLAGE_KONTEXT_C,
        "pakete": H.paketversionen(["neo4j-graphrag", "openai"]),
    }
    H.speichere_einstellungen(EINSTELLUNGEN_TEST, einstellungen)

    # Je Variante eine GraphRAG-Instanz mit ihrer Anweisung, alle mit demselben Antwortmodell
    llm = H.antwortmodell()
    retriever = GespeicherterKontext()
    rag = {}
    for variante in VARIANTEN:
        vorlage = RagTemplate(system_instructions=VARIANTEN[variante]["anweisung"])
        rag[variante] = GraphRAG(retriever=retriever, llm=llm, prompt_template=vorlage)

    erledigt = H.erledigte(ANTWORTEN, ["lauf", "frage_id"])
    gesamt = len(auswahl) * len(VARIANTEN)
    nr = 0
    for zeile in auswahl:
        for variante in VARIANTEN:
            nr = nr + 1
            if [variante, zeile["frage_id"]] in erledigt:
                continue
            retriever.kontext = kontext_fuer(variante, zeile)
            try:
                ergebnis = rag[variante].search(query_text=zeile["frage"], return_context=True)
            except LLMGenerationError as fehler:
                # API-Fehler (z. B. Guthaben aufgebraucht): beenden, ohne diese Antwort zu speichern.
                # Beim Neustart wird sie neu erzeugt (wie in 07).
                raise SystemExit(f"\nAPI-Fehler bei {zeile['frage_id']} / {variante}, Skript beendet:\n  {fehler}\n"
                                 "Nach Prüfung von Guthaben und Verbindung neu starten. "
                                 "Erledigte Antworten bleiben gespeichert.")
            neu = dict(zeile)   # alle Felder aus Lauf 1, auch der Kontext für den Bewerter
            neu["zeitpunkt"] = datetime.now().isoformat(timespec="seconds")
            neu["lauf"] = variante
            neu["antwort"] = ergebnis.answer
            H.schreibe_zeile(ANTWORTEN, SPALTEN, neu)
            kurz = ergebnis.answer.replace("\n", " ")[:70]
            print(f"[{nr}/{gesamt}] {zeile['frage_id']:6} {variante}  {kurz}")
    print(f"\nFertig. Antworten in {ANTWORTEN.relative_to(PROJEKT)}")
    print(f"Bewerten: python skripte/08_bewertung.py {ANTWORTEN.relative_to(PROJEKT)}")

# --- Excel-Bausteine -------------------------------------------------------------------------

def blatt_anlegen(mappe, name, kopf, zeilen, breiten, umbruch=True):  # [Excel]
    """Legt ein Blatt mit fett gedruckter Kopfzeile und festen Spaltenbreiten an, auf Wunsch mit
    Zeilenumbruch in den Zellen.
    Wofür: Die Blätter Übersicht, Fälle und Antworten werden hiermit geschrieben, damit sie gleich
    aussehen."""
    blatt = mappe.create_sheet(name)
    blatt.append(kopf)
    for zelle in blatt[1]:
        zelle.font = FETT
    for zeile in zeilen:
        werte = []
        for wert in zeile:
            # Steuerzeichen entfernen, die Excel nicht speichern kann (wie in 09)
            if isinstance(wert, str):
                wert = ILLEGAL_CHARACTERS_RE.sub("", wert)
            werte.append(wert)
        blatt.append(werte)
    spalte = 1
    for breite in breiten:
        blatt.column_dimensions[get_column_letter(spalte)].width = breite
        spalte = spalte + 1
    if umbruch:
        for zeile in blatt.iter_rows():
            for zelle in zeile:
                zelle.alignment = Alignment(wrap_text=True, vertical="top")

# --- Blätter (Excel) -------------------------------------------------------------------------
# Je Blatt eine Funktion. auswerten (Schritt 3) ruft sie in dieser Reihenfolge auf.
# lauf1: Urteile aus Lauf 1 je Frage-ID. urteile: je Variante (A, B, C) die Urteile je Frage-ID.

def blatt_uebersicht(mappe, auswahl, lauf1, urteile):  # [Excel + Rechnung] über anzahl_richtig
    """Anzahl richtiger Antworten je Fragetyp in Lauf 1, A, B und C, darunter eine Erklärung.
    Wofür: die Tabelle für den Anhang der Arbeit."""
    zeilen = []
    for typ, ids in gruppen(auswahl):
        werte = [typ, len(ids), anzahl_richtig(ids, lauf1)]
        for variante in VARIANTEN:
            werte.append(anzahl_richtig(ids, urteile[variante]))
        zeilen.append(werte)
    zeilen.append([])
    zeilen.append(["Gezählt wird nur das Urteil correct. Ausgewählt wurden die Fälle, die in Lauf 1 "
                   "das Urteil no_answer bekamen, obwohl der Kontext reichte. In Lauf 1 ist der Wert "
                   "deshalb überall 0."])
    for variante in VARIANTEN:
        zeilen.append([f"{variante}: {VARIANTEN[variante]['beschreibung']}"])
    # Ohne Zeilenumbruch, damit die Erklärungen unter der Tabelle in einer Zeile lesbar bleiben
    blatt_anlegen(mappe, "Übersicht", ["Fragetyp", "Fälle", "Lauf 1", "A", "B", "C"], zeilen,
                  [16, 8, 8, 8, 8, 8], umbruch=False)


def blatt_faelle(mappe, auswahl, lauf1, urteile):  # [Excel]
    """Urteil zur Korrektheit je Frage-ID in Lauf 1, A, B und C.
    Wofür: zeigt, welche Fragen in welcher Variante richtig beantwortet wurden."""
    zeilen = []
    for zeile in auswahl:
        frage_id = zeile["frage_id"]
        werte = [frage_id, zeile["typ"], lauf1[frage_id]["correctness"]]
        for variante in VARIANTEN:
            werte.append(urteile[variante][frage_id]["correctness"])
        zeilen.append(werte)
    blatt_anlegen(mappe, "Fälle", ["Frage-ID", "Fragetyp", "Lauf 1", "A", "B", "C"], zeilen,
                  [10, 14, 12, 12, 12, 12])


def blatt_antworten(mappe, auswahl, urteile, antworten, muster):  # [Excel]
    """Eine Zeile je neuer Antwort mit Frage, Musterlösung, Abfrage, Ergebniszeilen, Antwort und Urteil.
    Wofür: Jede Antwort und jedes Urteil lässt sich nachlesen und prüfen."""
    zeilen = []
    for zeile in auswahl:
        frage_id = zeile["frage_id"]
        for variante in VARIANTEN:
            urteil = urteile[variante][frage_id]
            zeilen.append([frage_id, zeile["typ"], variante, zeile["frage"], muster[frage_id],
                           zeile["cypher"], zeile["kontext"], antworten[variante][frage_id]["antwort"],
                           urteil["correctness"], urteil["supported"], urteil["reasoning"]])
    blatt_anlegen(mappe, "Antworten",
                  ["Frage-ID", "Fragetyp", "Variante", "Frage", "Musterlösung", "Abfrage",
                   "Ergebniszeilen", "Antwort", "correctness", "supported", "Begründung Bewerter"],
                  zeilen, [10, 12, 9, 40, 30, 50, 40, 50, 12, 10, 60])


def blatt_erklaerung(mappe):  # [Excel]
    """Blatt „Erklärung“: Zweck des Tests, die Varianten A, B und C, Quelldateien und Datum, danach
    je Blatt eine Beschreibung und die Bedeutung der Spalten (aus ERKLAERUNG).
    Wofür: Damit die Excel-Datei auch ohne diesen Code verständlich ist."""
    blatt = mappe.create_sheet("Erklärung")
    blatt.cell(row=1, column=1, value="Zusatztest zum Antwortschritt bei Text-to-Cypher").font = TITEL
    # Zweck und Ablauf des Tests, je Text eine Zeile
    texte = [
        "Nachträglich durchgeführt, nicht Teil des Hauptexperiments.",
        "Fälle: Antworten von Text-to-Cypher aus Lauf 1 (vier Fragetypen) mit dem Urteil no_answer, "
        "obwohl der Kontext reichte (context_sufficient = yes).",
        "Wiederholt wurde nur der Antwortschritt mit dem gespeicherten Kontext aus Lauf 1, ohne neue "
        "Abfrage. Antwortmodell und Parameter wie in Lauf 1. Bewertet mit 08_bewertung.py.",
        "Als richtig zählt nur das Urteil correct.",
    ]
    zeile = 2
    for text in texte:
        blatt.cell(row=zeile, column=1, value=text)
        zeile = zeile + 1

    # Die drei Varianten
    zeile = zeile + 1
    blatt.cell(row=zeile, column=1, value="Varianten").font = TITEL
    zeile = zeile + 1
    for variante in VARIANTEN:
        blatt.cell(row=zeile, column=1, value=variante)
        blatt.cell(row=zeile, column=2, value=VARIANTEN[variante]["beschreibung"])
        zeile = zeile + 1

    # Aus welchen Dateien und wann die Auswertung erstellt wurde
    zeile = zeile + 1
    dateien = [("Lauf 1", "ergebnisse/experiment_lauf1.csv und experiment_lauf1_bewertung.csv"),
               ("Antworten", ANTWORTEN.name),
               ("Bewertung", BEWERTUNG_TEST.name),
               ("Erstellt", datetime.now().strftime("%d.%m.%Y %H:%M"))]
    for name, wert in dateien:
        blatt.cell(row=zeile, column=1, value=name)
        blatt.cell(row=zeile, column=2, value=wert)
        zeile = zeile + 1

    # Je Blatt: Name und Beschreibung, darunter eine Tabelle mit den Spalten
    zeile = zeile + 1
    for name in ERKLAERUNG:
        beschreibung = ERKLAERUNG[name][0]
        spalten = ERKLAERUNG[name][1]
        blatt.cell(row=zeile, column=1, value=f"Blatt „{name}“").font = TITEL
        blatt.cell(row=zeile + 1, column=1, value=beschreibung)
        blatt.cell(row=zeile + 2, column=1, value="Spalte").font = FETT
        blatt.cell(row=zeile + 2, column=2, value="Bedeutung").font = FETT
        zeile = zeile + 3
        # Je Spalte eine Zeile: Name der Spalte und ihre Bedeutung
        for spalte, bedeutung in spalten:
            blatt.cell(row=zeile, column=1, value=spalte).alignment = Alignment(vertical="top")
            blatt.cell(row=zeile, column=2, value=bedeutung).alignment = Alignment(wrap_text=True, vertical="top")
            zeile = zeile + 1
        zeile = zeile + 1   # Leerzeile vor dem nächsten Blatt
    blatt.column_dimensions["A"].width = 22
    blatt.column_dimensions["B"].width = 100


# --- Auswertung (Schritt 3) ------------------------------------------------------------------
# Liest die neuen Antworten und Urteile und ruft die Blatt-Funktionen in dieser Reihenfolge auf.

def auswerten(auswahl, lauf1):
    """Liest die neuen Antworten und Urteile, schreibt auswertung.xlsx und eine Kurzfassung ins Terminal.
    Wofür: Schritt 3, nach der Bewertung mit 08."""
    if not BEWERTUNG_TEST.exists():
        raise SystemExit("Abbruch: Erst mit 08 bewerten (antworten_bewertung.csv fehlt).")

    # Antworten und Urteile je Variante und Frage-ID, z. B. urteile["C"]["MH1a"]
    antworten = {}
    urteile = {}
    for variante in VARIANTEN:
        antworten[variante] = {}
        urteile[variante] = {}
    for zeile in H.lies_csv(ANTWORTEN):
        antworten[zeile["lauf"]][zeile["frage_id"]] = zeile
    for zeile in H.lies_csv(BEWERTUNG_TEST):
        urteile[zeile["lauf"]][zeile["frage_id"]] = zeile

    # Ohne Antwort und Urteil für jeden Fall in jeder Variante wäre die Auswertung unvollständig
    for zeile in auswahl:
        for variante in VARIANTEN:
            if zeile["frage_id"] not in urteile[variante] or zeile["frage_id"] not in antworten[variante]:
                raise SystemExit(f"Abbruch: Antwort oder Urteil fehlt für {zeile['frage_id']}, "
                                 f"Variante {variante}.")
            # 08 lässt correctness leer, wenn es nach mehreren Versuchen kein gültiges Urteil bekommt
            if urteile[variante][zeile["frage_id"]]["correctness"] == "":
                raise SystemExit(f"Abbruch: Kein gültiges Urteil für {zeile['frage_id']}, Variante {variante} "
                                 "(Spalte fehler in antworten_bewertung.csv prüfen).")

    # Musterlösungen aus dem Fragenkatalog
    muster = {}
    for frage in H.lies_fragenkatalog(E.FRAGENKATALOG):
        muster[frage["frage_id"]] = frage["musterloesung"]

    mappe = Workbook()
    mappe.remove(mappe.active)   # das leere Standardblatt entfernen
    blatt_uebersicht(mappe, auswahl, lauf1, urteile)
    blatt_faelle(mappe, auswahl, lauf1, urteile)
    blatt_antworten(mappe, auswahl, urteile, antworten, muster)
    blatt_erklaerung(mappe)
    mappe.save(EXCEL)

    # Kurzfassung im Terminal, dieselben Zahlen wie im Blatt Übersicht
    print(f"{'Fragetyp':14} {'Fälle':>5} {'Lauf 1':>7}     A     B     C")
    for typ, ids in gruppen(auswahl):
        zeile = f"{typ:14} {len(ids):>5} {anzahl_richtig(ids, lauf1):>7}"
        for variante in VARIANTEN:
            zeile = zeile + f" {anzahl_richtig(ids, urteile[variante]):>5}"
        print(zeile)
    print(f"\nExcel-Datei: {EXCEL.relative_to(PROJEKT)}")

# --- Aufruf ----------------------------------------------------------------------------------

# Befehlszeile: ohne Zusatz beantworten (Schritt 2), mit --vorschau nur die Eingaben zeigen,
# mit --auswertung zählen und die Excel-Datei schreiben (Schritt 3)
parser = argparse.ArgumentParser(description="Zusatztest zum Antwortschritt bei Text-to-Cypher")
parser.add_argument("--vorschau", action="store_true", help="Eingaben für einen Fall zeigen, ohne API")
parser.add_argument("--auswertung", action="store_true", help="Urteile zählen und auswertung.xlsx schreiben")
args = parser.parse_args()

# --- Schritt 1: die Fälle aus Lauf 1 auswählen -----------------------------------------------

lauf1 = urteile_lauf1()
auswahl = faelle(lauf1)

# --- Vorschau, Schritt 2 oder Schritt 3 ------------------------------------------------------

if args.vorschau:
    vorschau(auswahl[0])
elif args.auswertung:
    auswerten(auswahl, lauf1)
else:
    beantworte_alle(auswahl)
