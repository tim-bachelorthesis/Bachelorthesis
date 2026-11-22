"""
Auswahl der Fragen für den Stabilitätscheck (Lauf 2).
Je Fragetyp (Fakt, Aggregation, Multi-Hop, Text) werden 10 Fragen zufällig gezogen, Startwert 2026,
verteilt auf möglichst viele Vorlagen. Zusatzfragen sind nicht dabei.

Vorgehen je Fragetyp:
  1. Die Fragen des Typs mit pandas zufällig mischen (sample, fester Startwert).
  2. In Runden auswählen: In jeder Runde kommt jede Vorlage höchstens einmal dran, in der
     gemischten Reihenfolge. Erst wenn jede Vorlage einmal dran war, beginnt die nächste Runde.

Aufruf im Projektordner:  python skripte/lauf2_auswahl.py
Ausgabe: die gewählten frage_ids je Fragetyp und die Angabe für 07 (--fragen ...)
"""
# pandas: Katalog lesen und mischen (wie bei der Stichprobe in 11)
import pandas as pd

import einstellungen as E

ANZAHL_JE_TYP = 10
STARTWERT = 2026


def vorlage_von(frage_id):
    """Vorlage = frage_id ohne die Kleinbuchstaben am Ende, z. B. TX10a -> TX10 (wie in 09)."""
    vorlage = frage_id
    while vorlage[-1].islower():
        vorlage = vorlage[:-1]
    return vorlage


# Katalog als Text lesen (keine Umwandlung von Zahlen, leere Zellen bleiben leer)
katalog = pd.read_csv(E.FRAGENKATALOG, sep=";", encoding="utf-8-sig", dtype=str, keep_default_na=False)

alle_gewaehlten = []
for typ in E.FRAGETYPEN:
    fragen_typ = katalog[katalog["typ"] == typ]
    if len(fragen_typ) < ANZAHL_JE_TYP:
        raise SystemExit(f"Abbruch: {typ} hat nur {len(fragen_typ)} Fragen.")

    # Schritt 1: mischen. sample(frac=1) gibt alle Zeilen in zufälliger Reihenfolge zurück,
    # random_state legt den Zufall fest, damit die Auswahl wiederholbar ist.
    gemischt = fragen_typ.sample(frac=1, random_state=STARTWERT)
    gemischte_ids = list(gemischt["frage_id"])

    # Schritt 2: in Runden auswählen, je Runde jede Vorlage höchstens einmal
    gewaehlt = []
    while len(gewaehlt) < ANZAHL_JE_TYP:
        vorlagen_in_dieser_runde = []
        for frage_id in gemischte_ids:
            if frage_id in gewaehlt:
                continue                      # schon in einer früheren Runde gewählt
            vorlage = vorlage_von(frage_id)
            if vorlage in vorlagen_in_dieser_runde:
                continue                      # diese Vorlage war in dieser Runde schon dran
            gewaehlt.append(frage_id)
            vorlagen_in_dieser_runde.append(vorlage)
            if len(gewaehlt) == ANZAHL_JE_TYP:
                break

    print(f"{typ:12} {', '.join(gewaehlt)}")
    for frage_id in gewaehlt:
        alle_gewaehlten.append(frage_id)

# Angabe für 07 in der Reihenfolge des Katalogs
in_katalog_reihenfolge = []
for frage_id in katalog["frage_id"]:
    if frage_id in alle_gewaehlten:
        in_katalog_reihenfolge.append(frage_id)
print(f"\n{len(in_katalog_reihenfolge)} Fragen, Startwert {STARTWERT}")
print("python skripte/07_experiment.py --lauf 2 --fragen " + ",".join(in_katalog_reihenfolge))
