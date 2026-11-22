"""
Gemeinsame Hilfsfunktionen für Vorab-Prüfung, Experiment und Bewertung:
Fragenkatalog lesen, Ergebnisse zeilenweise in CSV-Dateien schreiben und die Einstellungen
eines Laufs speichern.
"""
# Standardbibliothek: CSV, JSON, Protokollmeldungen (logging), Systemgrenzen (sys), Zeitstempel
# und installierte Paketversionen (importlib.metadata)
import csv
import json
import logging
import sys
from datetime import datetime
from importlib.metadata import version

# Anbindung des Sprachmodells aus der Bibliothek neo4j-graphrag
from neo4j_graphrag.llm import OpenAILLM

import einstellungen as E

TRENNER = ";"                        # Semikolon, damit Excel (deutsch) die Spalten erkennt
csv.field_size_limit(sys.maxsize)    # Kontexte können länger sein als die Standardgrenze des csv-Moduls


def lies_csv(pfad):
    """Liest eine CSV-Datei dieses Projekts. Jede Zeile wird ein Dictionary (Spaltenname -> Wert)."""
    # utf-8-sig liest auch Dateien mit BOM-Markierung am Anfang, newline="" ist die Vorgabe des
    # csv-Moduls, damit Zeilenumbrüche innerhalb einer Zelle erhalten bleiben
    with open(pfad, newline="", encoding="utf-8-sig") as f:
        # DictReader liest die Kopfzeile als Spaltennamen, list() liest danach alle Zeilen ein
        leser = csv.DictReader(f, delimiter=TRENNER)
        zeilen = list(leser)
    return zeilen


def schreibe_zeile(pfad, spalten, zeile):
    """Hängt eine Zeile an eine CSV-Datei an. Gibt es die Datei noch nicht, wird sie mit
    Kopfzeile angelegt. Jede Zeile wird sofort geschrieben, damit bei einem Abbruch nichts verloren geht."""
    neu = not pfad.exists()
    if neu:
        # Neue Datei: Ordner anlegen, falls er noch fehlt. Die Datei beginnt mit einer
        # BOM-Markierung (utf-8-sig), damit Excel die Umlaute richtig anzeigt.
        pfad.parent.mkdir(parents=True, exist_ok=True)
        kodierung = "utf-8-sig"
    else:
        # Vorhandene Datei: ohne zweite BOM-Markierung anhängen
        kodierung = "utf-8"
    # "a" heißt anhängen (append). DictWriter schreibt ein Dictionary als Zeile, in der Reihenfolge der Spalten.
    with open(pfad, "a", newline="", encoding=kodierung) as f:
        schreiber = csv.DictWriter(f, fieldnames=spalten, delimiter=TRENNER)
        if neu:
            schreiber.writeheader()
        schreiber.writerow(zeile)


def erledigte(pfad, spalten):
    """Liefert für jede Zeile, die schon in der Ergebnisdatei steht, die Werte der genannten
    Spalten als Liste, z. B. ["FA1a", "graphrag"] für die Spalten frage_id und variante.
    Damit setzt ein abgebrochener Lauf beim nächsten Start an der richtigen Stelle fort."""
    erledigt = []
    # Neuer Lauf: Die Ergebnisdatei gibt es noch nicht, also ist noch nichts erledigt
    if not pfad.exists():
        return erledigt
    for zeile in lies_csv(pfad):
        # Werte der genannten Spalten in dieser Zeile, in der Reihenfolge der Spalten
        werte = []
        for spalte in spalten:
            werte.append(zeile[spalte])
        erledigt.append(werte)
    return erledigt


def lies_fragenkatalog(pfad, nur_ids=""):
    """Liest den Fragenkatalog und prüft, ob die Pflichtspalten vorhanden sind und jede frage_id
    nur einmal vorkommt. Mit nur_ids (z. B. "FA1a,TX3e") werden nur diese Fragen zurückgegeben."""
    fragen = lies_csv(pfad)
    if len(fragen) == 0:
        raise SystemExit(f"Abbruch: {pfad.name} enthält keine Fragen.")

    # Pflichtspalten prüfen: Jede muss in der ersten Zeile vorkommen (alphabetisch geprüft,
    # damit die Fehlermeldung die Spalten immer in derselben Reihenfolge nennt)
    fehlende_spalten = []
    for spalte in ["frage", "frage_id", "typ"]:
        if spalte not in fragen[0]:
            fehlende_spalten.append(spalte)
    if fehlende_spalten:
        raise SystemExit(f"Abbruch: In {pfad.name} fehlen die Spalten {', '.join(fehlende_spalten)}.")

    # Jede frage_id darf nur einmal vorkommen, sonst lassen sich die Ergebnisse nicht zuordnen.
    # ids sammelt alle frage_ids, doppelt jede doppelte frage_id einmal.
    ids = []
    doppelt = []
    for frage in fragen:
        frage_id = frage["frage_id"]
        if frage_id in ids and frage_id not in doppelt:
            doppelt.append(frage_id)
        ids.append(frage_id)
    if doppelt:
        raise SystemExit(f"Abbruch: Doppelte frage_id in {pfad.name}: {', '.join(sorted(doppelt))}")

    # Auswahl einzelner Fragen, z. B. für den zweiten Lauf zur Stabilität
    if nur_ids:
        # "FA1a, TX3e" -> ["FA1a", "TX3e"]. strip() entfernt Leerzeichen, leere Einträge fallen weg.
        gewuenscht = []
        for teil in nur_ids.split(","):
            teil = teil.strip()
            if teil != "":
                gewuenscht.append(teil)
        # Gewünschte Fragen, die es im Katalog nicht gibt
        unbekannt = []
        for frage_id in gewuenscht:
            if frage_id not in ids and frage_id not in unbekannt:
                unbekannt.append(frage_id)
        if unbekannt:
            raise SystemExit(f"Abbruch: Diese Fragen gibt es nicht: {', '.join(sorted(unbekannt))}")
        # Nur die gewünschten Fragen behalten, in der Reihenfolge des Katalogs
        ausgewaehlt = []
        for frage in fragen:
            if frage["frage_id"] in gewuenscht:
                ausgewaehlt.append(frage)
        fragen = ausgewaehlt
    return fragen


def antwortmodell():
    """Das Sprachmodell des Experiments mit den Parametern aus einstellungen.py."""
    return OpenAILLM(model_name=E.ANTWORT_MODELL, model_params=E.MODELL_PARAMETER)


def paketversionen(pakete):
    """Installierte Versionen der genannten Python-Pakete, z. B. {"openai": "3.42.0"}."""
    versionen = {}
    for paket in pakete:
        versionen[paket] = version(paket)
    return versionen


def neo4j_version(treiber):
    """Versionsnummer der Neo4j-Datenbank. Sie wird in den Einstellungen eines Laufs festgehalten."""
    # dbms.components() liefert die Version der Datenbank. records sind die Ergebniszeilen,
    # gebraucht wird die Spalte v der ersten Zeile.
    ergebnis = treiber.execute_query("CALL dbms.components() YIELD versions RETURN versions[0] AS v")
    erste_zeile = ergebnis.records[0]
    return erste_zeile["v"]


def speichere_einstellungen(pfad, werte):
    """Speichert die Einstellungen eines Laufs als JSON-Datei neben der Ergebnisdatei.
    Wird ein abgebrochener Lauf fortgesetzt, müssen die Einstellungen gleich sein,
    sonst bricht das Skript ab. So mischt eine Ergebnisdatei nie zwei Konfigurationen."""
    # Fortgesetzter Lauf: gespeicherte Einstellungen mit den aktuellen vergleichen
    if pfad.exists():
        bisher = json.loads(pfad.read_text(encoding="utf-8"))
        # Der Zeitpunkt unterscheidet sich immer und zählt nicht
        if "erstellt_am" in bisher:
            del bisher["erstellt_am"]
        if bisher != werte:
            # Namen der Einstellungen, die sich unterscheiden, jeder Name nur einmal.
            # get() liefert None, wenn es eine Einstellung nur auf einer Seite gibt.
            unterschiede = []
            for name in list(bisher.keys()) + list(werte.keys()):
                if bisher.get(name) != werte.get(name) and name not in unterschiede:
                    unterschiede.append(name)
            raise SystemExit(
                f"Abbruch: Die Einstellungen weichen von {pfad.name} ab ({', '.join(sorted(unterschiede))}).\n"
                "Für geänderte Einstellungen einen neuen Lauf mit anderer Laufnummer starten.")
        return
    # Neuer Lauf: zuerst der Zeitpunkt, danach alle Einstellungen. update() fügt die Einträge
    # von werte an.
    pfad.parent.mkdir(parents=True, exist_ok=True)
    inhalt = {"erstellt_am": datetime.now().isoformat(timespec="seconds")}
    inhalt.update(werte)
    # Als JSON speichern. ensure_ascii=False behält die Umlaute, indent=2 rückt die Datei lesbar ein.
    pfad.write_text(json.dumps(inhalt, ensure_ascii=False, indent=2), encoding="utf-8")


class AbfrageMerker(logging.Handler):
    """Merkt sich die letzte Cypher-Abfrage, die neo4j-graphrag in sein Protokoll schreibt.
    So lässt sich eine Abfrage auch dann speichern, wenn ihre Ausführung scheitert.

    neo4j-graphrag meldet jede erzeugte Abfrage über das Python-Modul logging als Debug-Meldung,
    z. B. "Text2CypherRetriever Cypher query: MATCH ...". Einen anderen Weg an die Abfrage gibt
    es nicht, wenn sie scheitert. Ein logging.Handler ist ein Empfänger solcher Meldungen:
    logging ruft für jede Meldung seine Methode emit() auf. Diese Klasse wird als Empfänger
    angemeldet und speichert den Teil der Meldung nach dem Präfix."""

    def __init__(self, protokoll, praefix):
        """protokoll: Name des Protokolls, z. B. "neo4j_graphrag.retrievers.text2cypher".
        praefix: Text, auf den in der Protokollzeile die Abfrage folgt."""
        # Grundeinstellungen der Klasse logging.Handler übernehmen
        super().__init__()
        self.praefix = praefix   # Anfang der Protokollzeile, auf die die Abfrage folgt
        self.abfrage = ""        # zuletzt gemeldete Abfrage, am Anfang leer
        # Beim Protokoll des jeweiligen Moduls von neo4j-graphrag anmelden. Debug-Meldungen
        # müssen eingeschaltet werden, sonst kommen sie nicht an.
        logger = logging.getLogger(protokoll)
        logger.setLevel(logging.DEBUG)
        logger.addHandler(self)

    def emit(self, record):
        """Prüft jede Protokollmeldung und speichert die Abfrage, wenn die Meldung mit dem Präfix beginnt."""
        meldung = record.getMessage()   # Text der Meldung
        if meldung.startswith(self.praefix):
            # Alles nach dem Präfix ist die Abfrage. Die vorherige Abfrage wird dabei überschrieben.
            self.abfrage = meldung[len(self.praefix):]
