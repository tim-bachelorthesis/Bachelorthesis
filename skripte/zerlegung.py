"""
Zerlegt die Jahresberichte in Kapitel und satzweise Textabschnitte.

Ablauf je Jahresbericht (Funktion alle_abschnitte):
  1. Text aus dem PDF lesen (pdf_text)
  2. Text in die Kapitel Item 1, 1A, 7 und 7A teilen (kapitel)
  3. jedes Kapitel in Sätze teilen und die Sätze zu Abschnitten von höchstens MAX_ZEICHEN
     Zeichen zusammenfassen (saetze, abschnitte)
Die Werte MAX_ZEICHEN (1500) und UEBERLAPPUNG_SAETZE (2) stehen in einstellungen.py.

Braucht keine Datenbank und keinen API-Schlüssel. Testen mit:
    python skripte/zerlegung.py
"""
import csv
import re
from statistics import median

from pypdf import PdfReader

import einstellungen as E


def zuordnung():
    """Liest aus daten/zuordnung_berichte.csv, welcher Jahresbericht zu welchem Unternehmen gehört.
    Die Zuordnung ist manuell geprüft, weil die Originaldatei des Datensatzes fehlerhaft ist
    (siehe daten/LIESMICH.md).
    Ergebnis: {"AAPL": {"ticker": "AAPL", "unternehmen": "APPLE INC", "jahresbericht_pdf": "...pdf", ...}, ...}"""
    ergebnis = {}
    with open(E.ZUORDNUNG_CSV, newline="", encoding="utf-8") as f:
        # DictReader liefert jede Zeile als Dictionary mit den Spaltennamen als Schlüsseln
        for zeile in csv.DictReader(f):
            ergebnis[zeile["ticker"]] = zeile
    return ergebnis


def pdf_text(pfad):
    """Liest das PDF, entfernt Zeilenumbrüche, doppelte Leerzeichen und den Metadaten-Anhang am Ende."""
    # Text aller Seiten hintereinander, mit einem Leerzeichen dazwischen
    seiten = []
    for seite in PdfReader(pfad).pages:
        text_seite = seite.extract_text()
        # Seiten ohne Text (z. B. nur Bilder) liefern None, dann zählt die Seite als leerer Text
        if text_seite is None:
            text_seite = ""
        seiten.append(text_seite)
    text = " ".join(seiten)
    # split() teilt an jeder Folge von Leerraum (Leerzeichen, Zeilenumbruch, Tabulator),
    # join setzt mit genau einem Leerzeichen wieder zusammen
    text = " ".join(text.split())
    # Am Ende jedes PDFs des Datensatzes hängen Metadaten ("Metadata CIK: ..."). Sie gehören nicht zum Bericht.
    # re.sub ersetzt alles ab "Metadata CIK:" bis zum Textende durch einen leeren Text und löscht
    # den Anhang damit. \s* erfasst die Leerzeichen davor, .*$ alles danach bis zum Ende.
    return re.sub(r"\s*Metadata CIK:.*$", "", text)


def kapitel_nach_markern(text):
    """Teilt den Text an den Markierungen 'Section: Item...' des Datensatzes in Kapitel auf."""
    # Die PDFs des Datensatzes enthalten vor jedem Kapitel eine Marke wie "Section: Item1a >".
    # re.split teilt an diesen Marken. Der Teil in Klammern (z. B. "Item1a") bleibt in der Liste erhalten.
    teile = re.split(r"Section: ?(Item ?\w+) ?>", text)
    # teile = [vorspann, 'Item1', text1, 'Item1a', text1a, ...]
    ergebnis = []
    # Ab Position 1 in Zweierschritten: teile[i] ist das Kürzel, teile[i + 1] der Text des Kapitels
    for i in range(1, len(teile) - 1, 2):
        kuerzel = teile[i].replace(" ", "")
        # Lesbarer Kapitelname aus KAPITELNAMEN, z. B. "Item1a" -> "Item 1A Risk Factors".
        # get() liefert das Kürzel selbst, wenn es dafür keinen Namen gibt.
        name = E.KAPITELNAMEN.get(kuerzel, kuerzel)
        # strip() entfernt Leerzeichen am Anfang und Ende des Kapiteltexts
        ergebnis.append((name, teile[i + 1].strip()))
    return ergebnis


def kapitel_nach_ueberschriften(text, grenzen):
    """Teilt den Text an den tatsächlichen Kapitelüberschriften statt an den Marken des Datensatzes.
    Gilt nur für den Microsoft-Bericht, dessen Marken verschoben sind (siehe daten/LIESMICH.md).
    grenzen: Liste aus (Überschrift im Text, Kürzel), siehe KAPITEL_KORREKTUR in einstellungen.py."""
    # Die falsch gesetzten Marken entfernen, damit sie nicht im Text der Abschnitte stehen
    text = re.sub(r"Section: ?Item ?\w+ ?>", " ", text)
    # Position jeder Kapitelüberschrift im Text suchen
    positionen = []
    for anker, kuerzel in grenzen:
        treffer = text.find(anker)
        # find() liefert -1, wenn die Überschrift nicht vorkommt. repr() zeigt sie in Anführungszeichen.
        if treffer < 0:
            raise ValueError(f"Kapitelueberschrift nicht gefunden: {repr(anker)}")
        positionen.append((treffer, kuerzel))
    # Nach der Position im Text sortieren (sort() vergleicht die Paare nach ihrem ersten Wert)
    positionen.sort()
    # Jedes Kapitel reicht von seiner Überschrift bis zur nächsten Überschrift (das letzte bis zum Textende)
    ergebnis = []
    for i in range(len(positionen)):
        start = positionen[i][0]
        kuerzel = positionen[i][1]
        if i + 1 < len(positionen):
            ende = positionen[i + 1][0]
        else:
            ende = len(text)
        # Kapitel außerhalb von Item 1, 1A, 7, 7A werden nicht geladen. split() und join() machen
        # aus jeder Folge von Leerraum genau ein Leerzeichen.
        if kuerzel in E.KAPITELNAMEN:
            kapiteltext = " ".join(text[start:ende].split())
            ergebnis.append((E.KAPITELNAMEN[kuerzel], kapiteltext))
    return ergebnis


def kapitel(text, datei):
    """Teilt einen Bericht in Kapitel. Für Berichte mit fehlerhaften Marken (nur Microsoft) gilt
    die Korrektur aus KAPITEL_KORREKTUR, für alle anderen die Marken des Datensatzes.
    Ergebnis: Liste aus (Kapitelname, Text des Kapitels)."""
    if datei in E.KAPITEL_KORREKTUR:
        return kapitel_nach_ueberschriften(text, E.KAPITEL_KORREKTUR[datei])
    return kapitel_nach_markern(text)


def saetze(text):
    """Trennt nach Satzende (. ! ?), wenn danach ein Großbuchstabe, eine Ziffer oder ein Anführungszeichen folgt."""
    # Die Bedingung nach dem Satzende verhindert Trennungen, wenn kleingeschrieben weitergeht,
    # z. B. bei "e.g. the". Vor einem Großbuchstaben wird trotzdem getrennt, z. B. bei
    # "U.S. Government". Für die Zerlegung reicht das, weil ein Abschnitt mehrere Sätze umfasst.
    # re.split trennt den Text an den Stellen, auf die das Muster passt. (?<=[.!?]) heißt: davor steht
    # ein Satzzeichen, (?=[A-Z0-9"“(]) heißt: danach folgt eines dieser Zeichen.
    ergebnis = []
    for satz in re.split(r'(?<=[.!?])\s+(?=[A-Z0-9"“(])', text):
        if satz.strip():   # leere Teile weglassen
            ergebnis.append(satz)
    return ergebnis


def abschnitte(text):
    """Sammelt ganze Sätze bis MAX_ZEICHEN. Die letzten Sätze werden in den nächsten Abschnitt übernommen."""
    # ergebnis: fertige Abschnitte, aktuell: Sätze des Abschnitts, der gerade gefüllt wird
    ergebnis = []
    aktuell = []
    for satz in saetze(text):
        # Überlange Einzelsätze (z. B. Tabellenzeilen) notfalls hart teilen
        while len(satz) > E.MAX_ZEICHEN:
            if aktuell:
                ergebnis.append(" ".join(aktuell))
                aktuell = []
            ergebnis.append(satz[:E.MAX_ZEICHEN])
            satz = satz[E.MAX_ZEICHEN:]
        # Passt der nächste Satz nicht mehr hinein, ist der Abschnitt fertig. Der neue Abschnitt
        # beginnt mit den letzten UEBERLAPPUNG_SAETZE Sätzen des alten. So geht kein Zusammenhang
        # verloren, der genau an der Grenze zweier Abschnitte steht.
        if aktuell and len(" ".join(aktuell + [satz])) > E.MAX_ZEICHEN:
            ergebnis.append(" ".join(aktuell))
            # [-2:] sind die letzten beiden Einträge einer Liste
            if E.UEBERLAPPUNG_SAETZE:
                aktuell = aktuell[-E.UEBERLAPPUNG_SAETZE:]
            else:
                aktuell = []
            # Überlappung kürzen, falls sie zusammen mit dem neuen Satz zu lang ist.
            # pop(0) entfernt den ersten Satz der Liste.
            while aktuell and len(" ".join(aktuell + [satz])) > E.MAX_ZEICHEN:
                aktuell.pop(0)
        aktuell.append(satz)
    # Den letzten, noch nicht vollen Abschnitt nicht vergessen
    if aktuell:
        ergebnis.append(" ".join(aktuell))
    return ergebnis


def alle_abschnitte():
    """Zerlegt alle Jahresberichte aus der Zuordnung und liefert eine gemeinsame Liste aller
    Abschnitte, je Abschnitt mit ID, Ticker, laufender Nummer, Kapitel, Quelle und Text."""
    ergebnis = []
    berichte = zuordnung()
    for ticker in berichte:
        datei = berichte[ticker]["jahresbericht_pdf"]
        text = pdf_text(E.BERICHTE_ORDNER / datei)
        nr = 0   # laufende Nummer der Abschnitte je Bericht
        for kap, kap_text in kapitel(text, datei):
            for chunk in abschnitte(kap_text):
                # Die ID setzt sich aus Ticker und vierstelliger Nummer zusammen, z. B. "PCG-0222".
                # zfill füllt links mit Nullen auf, z. B. "222".zfill(4) -> "0222".
                ergebnis.append({
                    "id": f"{ticker}-{str(nr).zfill(4)}", "ticker": ticker, "nr": nr,
                    "section": kap, "source": datei, "text": chunk,
                })
                nr = nr + 1
    return ergebnis


# Wird die Datei direkt gestartet (python skripte/zerlegung.py), zeigt sie eine Übersicht der
# Zerlegung: Anzahl und Länge der Abschnitte sowie Abschnitte je Unternehmen und Kapitel.
# Beim Import aus einem anderen Skript läuft dieser Teil nicht.
if __name__ == "__main__":
    teile = alle_abschnitte()
    # Länge jedes Abschnitts in Zeichen. median() ist der mittlere Wert, max() der größte der Liste.
    laengen = []
    for t in teile:
        laengen.append(len(t["text"]))
    print(f"{len(teile)} Abschnitte, Laenge Median {median(laengen):.0f}, max. {max(laengen)} Zeichen\n")
    # Anzahl der Abschnitte je Unternehmen und Kapitel, Schlüssel ist das Paar (Ticker, Kapitel)
    zaehler = {}
    for t in teile:
        schluessel = (t["ticker"], t["section"])
        if schluessel not in zaehler:
            zaehler[schluessel] = 0
        zaehler[schluessel] = zaehler[schluessel] + 1
    for schluessel in zaehler:
        ticker = schluessel[0]
        kap = schluessel[1]
        print(f"{ticker:5} {kap:70} {zaehler[schluessel]:4}")
