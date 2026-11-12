"""
Gemeinsame Hilfsfunktionen für Vorab-Prüfung, Experiment und Bewertung:
Fragenkatalog lesen, Ergebnisse zeilenweise in CSV-Dateien schreiben und die Einstellungen
eines Laufs speichern.
"""
import csv
import json
import logging
import sys
from datetime import datetime
from importlib.metadata import version

from neo4j_graphrag.llm import OpenAILLM

import einstellungen as E

TRENNER = ";"                        # Semikolon, damit Excel (deutsch) die Spalten erkennt
csv.field_size_limit(sys.maxsize)    # Kontexte können länger sein als die Standardgrenze des csv-Moduls


def lies_csv(pfad):
    """Liest eine CSV-Datei dieses Projekts. Jede Zeile wird ein Dictionary (Spaltenname -> Wert)."""
    with open(pfad, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f, delimiter=TRENNER))


def schreibe_zeile(pfad, spalten, zeile):
    """Hängt eine Zeile an eine CSV-Datei an. Gibt es die Datei noch nicht, wird sie mit
    Kopfzeile angelegt. Jede Zeile wird sofort geschrieben, damit bei einem Abbruch nichts verloren geht."""
    neu = not pfad.exists()
    if neu:
        pfad.parent.mkdir(parents=True, exist_ok=True)
    # Eine neue Datei beginnt mit einer BOM-Markierung, damit Excel die Umlaute richtig anzeigt
    with open(pfad, "a", newline="", encoding="utf-8-sig" if neu else "utf-8") as f:
        schreiber = csv.DictWriter(f, fieldnames=spalten, delimiter=TRENNER)
        if neu:
            schreiber.writeheader()
        schreiber.writerow(zeile)


def erledigte(pfad, *spalten):
    """Liefert die Schlüssel aller Zeilen, die schon in der Ergebnisdatei stehen.
    Damit setzt ein abgebrochener Lauf beim nächsten Start an der richtigen Stelle fort."""
    if not pfad.exists():
        return set()
    return {tuple(zeile[s] for s in spalten) for zeile in lies_csv(pfad)}


def lies_fragenkatalog(pfad, nur_ids=""):
    """Liest den Fragenkatalog und prüft die Pflichtspalten. Mit nur_ids (z. B. "F01,F07")
    werden nur diese Fragen zurückgegeben."""
    fragen = lies_csv(pfad)
    # Pflichtspalten prüfen
    if not fragen:
        raise SystemExit(f"Abbruch: {pfad.name} enthält keine Fragen.")
    fehlende_spalten = {"frage_id", "typ", "frage"} - set(fragen[0])
    if fehlende_spalten:
        raise SystemExit(f"Abbruch: In {pfad.name} fehlen die Spalten {', '.join(sorted(fehlende_spalten))}.")
    # Jede frage_id darf nur einmal vorkommen, sonst lassen sich die Ergebnisse nicht zuordnen
    ids = [f["frage_id"] for f in fragen]
    doppelt = sorted({i for i in ids if ids.count(i) > 1})
    if doppelt:
        raise SystemExit(f"Abbruch: Doppelte frage_id in {pfad.name}: {', '.join(doppelt)}")
    if nur_ids:   # Auswahl einzelner Fragen, z. B. für den zweiten Lauf zur Stabilität
        gewuenscht = [i.strip() for i in nur_ids.split(",") if i.strip()]
        unbekannt = sorted(set(gewuenscht) - set(ids))
        if unbekannt:
            raise SystemExit(f"Abbruch: Diese Fragen gibt es nicht: {', '.join(unbekannt)}")
        fragen = [f for f in fragen if f["frage_id"] in gewuenscht]
    return fragen


def antwortmodell():
    """Das Sprachmodell des Experiments mit den Parametern aus einstellungen.py."""
    return OpenAILLM(model_name=E.ANTWORT_MODELL, model_params=E.MODELL_PARAMETER)


def paketversionen(*pakete):
    """Installierte Versionen der genannten Python-Pakete."""
    return {paket: version(paket) for paket in pakete}


def neo4j_version(treiber):
    zeilen, _, _ = treiber.execute_query("CALL dbms.components() YIELD versions RETURN versions[0] AS v")
    return zeilen[0]["v"]


def speichere_einstellungen(pfad, werte):
    """Speichert die Einstellungen eines Laufs als JSON-Datei neben der Ergebnisdatei.
    Wird ein abgebrochener Lauf fortgesetzt, müssen die Einstellungen gleich sein,
    sonst bricht das Skript ab. So mischt eine Ergebnisdatei nie zwei Konfigurationen."""
    if pfad.exists():
        bisher = json.loads(pfad.read_text(encoding="utf-8"))
        bisher.pop("erstellt_am", None)   # der Zeitpunkt unterscheidet sich immer und zählt nicht
        if bisher != werte:
            unterschiede = sorted(k for k in set(bisher) | set(werte) if bisher.get(k) != werte.get(k))
            raise SystemExit(
                f"Abbruch: Die Einstellungen weichen von {pfad.name} ab ({', '.join(unterschiede)}).\n"
                "Für geänderte Einstellungen einen neuen Lauf mit anderer Laufnummer starten.")
        return
    pfad.parent.mkdir(parents=True, exist_ok=True)
    inhalt = {"erstellt_am": datetime.now().isoformat(timespec="seconds"), **werte}
    pfad.write_text(json.dumps(inhalt, ensure_ascii=False, indent=2), encoding="utf-8")


class AbfrageMerker(logging.Handler):
    """Merkt sich die letzte Cypher-Abfrage, die neo4j-graphrag in sein Protokoll schreibt.
    So lässt sich eine Abfrage auch dann speichern, wenn ihre Ausführung scheitert.

    neo4j-graphrag meldet jede erzeugte Abfrage über das Python-Modul logging als Debug-Meldung,
    z. B. "Text2CypherRetriever Cypher query: MATCH ...". Diese Klasse wird als Empfänger dieser
    Meldungen angemeldet und speichert den Teil nach dem Präfix."""

    def __init__(self, protokoll, praefix):
        super().__init__()
        self.praefix = praefix   # Anfang der Protokollzeile, auf die die Abfrage folgt
        self.abfrage = ""
        logger = logging.getLogger(protokoll)   # Protokoll des jeweiligen Moduls von neo4j-graphrag
        logger.setLevel(logging.DEBUG)          # Debug-Meldungen einschalten, sonst kommen sie nicht an
        logger.addHandler(self)                 # diese Klasse als Empfänger anmelden

    def emit(self, record):
        # wird von logging für jede Meldung aufgerufen
        meldung = record.getMessage()
        if meldung.startswith(self.praefix):
            self.abfrage = meldung[len(self.praefix):]
