"""
Zerlegt die Jahresberichte in Kapitel und satzweise Textabschnitte.

Braucht keine Datenbank und keinen API-Schlüssel. Testen mit:
    python skripte/zerlegung.py
"""
import csv
import re
from statistics import median

from pypdf import PdfReader

import einstellungen as E


def zuordnung():
    """Liest die manuell geprüfte Zuordnung Ticker -> Jahresbericht."""
    with open(E.ZUORDNUNG_CSV, newline="", encoding="utf-8") as f:
        return {z["ticker"]: z for z in csv.DictReader(f)}


def pdf_text(pfad):
    """Liest das PDF, entfernt Zeilenumbrüche, doppelte Leerzeichen und den Metadaten-Anhang am Ende."""
    text = " ".join(seite.extract_text() or "" for seite in PdfReader(pfad).pages)
    text = " ".join(text.split())
    return re.sub(r"\s*Metadata CIK:.*$", "", text)


def kapitel_nach_markern(text):
    """Teilt den Text an den Markierungen 'Section: Item...' des Datensatzes in Kapitel auf."""
    teile = re.split(r"Section: ?(Item ?\w+) ?>", text)
    # teile = [vorspann, 'Item1', text1, 'Item1a', text1a, ...]
    ergebnis = []
    for i in range(1, len(teile) - 1, 2):
        kuerzel = teile[i].replace(" ", "")
        ergebnis.append((E.KAPITELNAMEN.get(kuerzel, kuerzel), teile[i + 1].strip()))
    return ergebnis


def kapitel_nach_ueberschriften(text, grenzen):
    """Teilt den Text an den tatsächlichen Kapitelüberschriften (Korrektur für fehlerhafte Marker)."""
    text = re.sub(r"Section: ?Item ?\w+ ?>", " ", text)
    positionen = []
    for anker, kuerzel in grenzen:
        treffer = text.find(anker)
        if treffer < 0:
            raise ValueError(f"Kapitelueberschrift nicht gefunden: {anker!r}")
        positionen.append((treffer, kuerzel))
    positionen.sort()
    ergebnis = []
    for i, (start, kuerzel) in enumerate(positionen):
        ende = positionen[i + 1][0] if i + 1 < len(positionen) else len(text)
        if kuerzel in E.KAPITELNAMEN:  # Kapitel außerhalb von Item 1, 1A, 7, 7A werden nicht geladen
            ergebnis.append((E.KAPITELNAMEN[kuerzel], " ".join(text[start:ende].split())))
    return ergebnis


def kapitel(text, datei):
    if datei in E.KAPITEL_KORREKTUR:
        return kapitel_nach_ueberschriften(text, E.KAPITEL_KORREKTUR[datei])
    return kapitel_nach_markern(text)


def saetze(text):
    """Trennt nach Satzende (. ! ?), wenn danach ein Großbuchstabe, eine Ziffer oder ein Anführungszeichen folgt."""
    return [s for s in re.split(r'(?<=[.!?])\s+(?=[A-Z0-9"“(])', text) if s.strip()]


def abschnitte(text):
    """Sammelt ganze Sätze bis MAX_ZEICHEN. Die letzten Sätze werden in den nächsten Abschnitt übernommen."""
    ergebnis, aktuell = [], []
    for satz in saetze(text):
        # Überlange Einzelsätze (z. B. Tabellenzeilen) notfalls hart teilen
        while len(satz) > E.MAX_ZEICHEN:
            if aktuell:
                ergebnis.append(" ".join(aktuell))
                aktuell = []
            ergebnis.append(satz[:E.MAX_ZEICHEN])
            satz = satz[E.MAX_ZEICHEN:]
        if aktuell and len(" ".join(aktuell + [satz])) > E.MAX_ZEICHEN:
            ergebnis.append(" ".join(aktuell))
            aktuell = aktuell[-E.UEBERLAPPUNG_SAETZE:] if E.UEBERLAPPUNG_SAETZE else []
            # Überlappung kürzen, falls sie zusammen mit dem neuen Satz zu lang ist
            while aktuell and len(" ".join(aktuell + [satz])) > E.MAX_ZEICHEN:
                aktuell.pop(0)
        aktuell.append(satz)
    if aktuell:
        ergebnis.append(" ".join(aktuell))
    return ergebnis


def alle_abschnitte():
    """Liefert für jeden Bericht eine Liste von Abschnitten mit Kapitel und Quelle."""
    ergebnis = []
    for ticker, z in zuordnung().items():
        datei = z["jahresbericht_pdf"]
        text = pdf_text(E.BERICHTE_ORDNER / datei)
        nr = 0
        for kap, kap_text in kapitel(text, datei):
            for chunk in abschnitte(kap_text):
                ergebnis.append({
                    "id": f"{ticker}-{nr:04d}", "ticker": ticker, "nr": nr,
                    "section": kap, "source": datei, "text": chunk,
                })
                nr += 1
    return ergebnis


if __name__ == "__main__":
    teile = alle_abschnitte()
    laengen = [len(t["text"]) for t in teile]
    print(f"{len(teile)} Abschnitte, Laenge Median {median(laengen):.0f}, max. {max(laengen)} Zeichen\n")
    zaehler = {}
    for t in teile:
        zaehler.setdefault((t["ticker"], t["section"]), 0)
        zaehler[(t["ticker"], t["section"])] += 1
    for (ticker, kap), n in zaehler.items():
        print(f"{ticker:5} {kap:70} {n:4}")
