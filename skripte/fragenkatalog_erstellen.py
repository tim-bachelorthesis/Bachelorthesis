"""
Erstellt den Fragenkatalog daten/fragenkatalog.csv.

Fakten-, Aggregations- und Multi-Hop-Fragen entstehen aus Vorlagen mit Platzhaltern für
Unternehmen, Fondsgesellschaften und Schwellenwerte. Jede Vorlage wird mehrfach abgewandelt.
Die Musterlösungen berechnet das Skript aus daten/beteiligungen.csv. So lässt sich jede
Musterlösung aus dem Datensatz nachvollziehen. Die Textfragen stammen aus den Jahresberichten.
Sie stehen mit Musterlösung und Fundstelle in daten/textfragen.csv und werden angehängt.
Am Ende folgen die Zusatzfragen: Fragen, die sich mit den Daten nicht beantworten lassen, und
Fragen an den Grenzen der beiden Ansätze. Sie werden getrennt von den vier Fragetypen ausgewertet.

Fragen werden in diesem Skript oder in daten/textfragen.csv geändert, nicht in der erzeugten Datei.
Ausführen im Projektordner:  python skripte/fragenkatalog_erstellen.py

Ablauf:
  Schritt 1  Beteiligungen aus daten/beteiligungen.csv einlesen und prüfen
  Schritt 2  Hilfsfunktionen für Inhaber, Rangfolgen, Schwellenwerte und Formatierung
  Schritt 3  Faktenfragen (FA1 bis FA3)
  Schritt 4  Aggregationsfragen (AG1 bis AG5)
  Schritt 5  Multi-Hop-Fragen (MH1 bis MH4)
  Schritt 6  Textfragen anhängen
  Schritt 7  Zusatzfragen (NB1 bis NB5, GG1 und GG2, CG1 bis CG3)
  Schritt 8  Katalog prüfen und schreiben
Wäre eine Frage nicht eindeutig (z. B. Gleichstand in einer Rangfolge), bricht das Skript ab.

Jede Frage besteht aus fünf Angaben (Spalten der Katalogdatei):
  frage_id               Vorlage und Buchstabe der Abwandlung, z. B. FA1a
  typ                    Fragetyp, z. B. Fakt
  frage                  der Fragetext
  musterloesung          die richtige Antwort
  quelle_musterloesung   wie die Musterlösung zustande kommt (Herleitung)
"""
# csv: Lesen und Schreiben von CSV-Dateien (Teil der Python-Standardbibliothek)
import csv

# einstellungen.py: Pfade und Einstellungen des Projekts, z. B. E.BETEILIGUNGEN_CSV
import einstellungen as E

# Textfragen mit Musterlösung und Fundstelle aus den Jahresberichten
TEXTFRAGEN_CSV = E.DATEN / "textfragen.csv"
# Stichtag der Beteiligungen, er steht in jeder Datenfrage
STICHTAG = "September 30, 2023"
# Musterlösung der Fragen, die sich mit den Daten nicht beantworten lassen
NICHT_IN_DATEN = "The dataset does not contain this information."
# Spalten der Katalogdatei in dieser Reihenfolge
SPALTEN = ["frage_id", "typ", "frage", "musterloesung", "quelle_musterloesung"]

# Unternehmen und Fondsgesellschaften stehen in den Fragen genau mit dem Namen aus dem Datensatz
# (Spalten companyName und managerName). So hängt keine Antwort davon ab, ob ein Ansatz einen
# anders geschriebenen Namen zuordnen kann.

# --- Schritt 1: Beteiligungen einlesen --------------------------------------------------------

# Alle Zeilen der Beteiligungen lesen. DictReader liefert jede Zeile als Dictionary mit den
# Spaltennamen als Schlüssel, z. B. zeile["ticker"] -> "NVDA", zeile["managerName"] -> "FMR LLC".
with open(E.BETEILIGUNGEN_CSV, newline="", encoding="utf-8") as datei:
    zeilen = list(csv.DictReader(datei))

# Drei Dictionaries für den schnellen Zugriff:
#   wert[(Fondsgesellschaft, Ticker)]    Wert der Beteiligung in US-Dollar
#   stueck[(Fondsgesellschaft, Ticker)]  Zahl der Aktien
#   UNTERNEHMEN[Ticker]                  Name des Unternehmens im Datensatz
# Der Schlüssel von wert und stueck ist ein Paar (Tupel) aus Fondsgesellschaft und Ticker.
# Beispiel: wert[("FMR LLC", "NVDA")] = 56100000000, stueck[("FMR LLC", "NVDA")] = 129017848,
# UNTERNEHMEN["AAPL"] = "APPLE INC"
wert = {}
stueck = {}
UNTERNEHMEN = {}
for zeile in zeilen:
    fonds = zeile["managerName"]
    ticker = zeile["ticker"]
    schluessel = (fonds, ticker)
    # Jede Beteiligung darf nur einmal vorkommen, sonst wäre unklar, welcher Wert gilt
    if schluessel in wert:
        raise SystemExit(f"Abbruch: Beteiligung doppelt im Datensatz: {schluessel}")
    # Der Wert steht in der CSV als Kommazahl, z. B. "6360000000.0". Er muss eine ganze Zahl sein,
    # damit beim Umwandeln in eine ganze Zahl (int) nichts verloren geht.
    wert_als_kommazahl = float(zeile["Value"])
    if wert_als_kommazahl != int(wert_als_kommazahl):
        raise SystemExit(f"Abbruch: Wert ist keine ganze Zahl: {schluessel}")
    wert[schluessel] = int(wert_als_kommazahl)
    stueck[schluessel] = int(zeile["shares"])
    # Jeder Ticker braucht genau einen Namen, sonst wäre unklar, welcher Name in die Frage kommt
    if ticker in UNTERNEHMEN and UNTERNEHMEN[ticker] != zeile["companyName"]:
        raise SystemExit(f"Abbruch: {ticker} hat im Datensatz mehrere Namen")
    UNTERNEHMEN[ticker] = zeile["companyName"]
print(f"{len(wert)} Beteiligungen gelesen")

# --- Schritt 2: Hilfsfunktionen ---------------------------------------------------------------


def inhaber(ticker):
    """Liste der Fondsgesellschaften mit einer Beteiligung an diesem Unternehmen."""
    ergebnis = []
    # wert enthält je Beteiligung ein Paar (Fondsgesellschaft, Ticker) als Schlüssel
    for (fonds, t) in wert:
        if t == ticker:
            ergebnis.append(fonds)
    return ergebnis


def summe_wert(ticker):
    """Gesamtwert aller Beteiligungen an diesem Unternehmen in US-Dollar."""
    summe = 0
    for fonds in inhaber(ticker):
        summe = summe + wert[(fonds, ticker)]
    return summe


def sortiert_nach_wert(ticker):
    """Fondsgesellschaften mit Beteiligung an diesem Unternehmen, größter Wert zuerst."""
    # Erst Paare aus Wert und Name bilden, z. B. (78000000000, "BlackRock Inc.").
    # sort() sortiert Paare nach dem ersten Eintrag, also nach dem Wert. reverse=True: größter zuerst.
    paare = []
    for fonds in inhaber(ticker):
        paare.append((wert[(fonds, ticker)], fonds))
    paare.sort(reverse=True)
    # Danach nur die Namen in dieser Reihenfolge behalten. Jedes Paar wird dafür in seine zwei
    # Teile zerlegt, den Wert (hier nicht mehr gebraucht) und den Namen.
    namen = []
    for betrag, fonds in paare:
        namen.append(fonds)
    return namen


def platz(ticker, nr):
    """Fondsgesellschaft mit der nr-größten Beteiligung nach Wert (1 = größte). Bei Gleichstand
    hätte die Frage keine eindeutige Antwort, deshalb bricht das Skript dann ab."""
    reihe = sortiert_nach_wert(ticker)
    # Python zählt ab 0: Platz 1 steht in reihe[0], Platz 2 in reihe[1]
    gesucht = reihe[nr - 1]
    # Alle Fondsgesellschaften mit genau demselben Wert zählen. Mehr als eine heißt Gleichstand.
    gleich = []
    for fonds in reihe:
        if wert[(fonds, ticker)] == wert[(gesucht, ticker)]:
            gleich.append(fonds)
    if len(gleich) > 1:
        raise SystemExit(f"Abbruch: Gleichstand bei {ticker} auf Platz {nr}: {gleich}")
    return gesucht


def ueber(ticker, schwelle):
    """Liste der Fondsgesellschaften, deren Beteiligung mehr als schwelle US-Dollar wert ist. Ein
    Wert genau auf der Schwelle würde die Frage unklar machen, deshalb bricht das Skript dann ab."""
    ergebnis = []
    for fonds in inhaber(ticker):
        if wert[(fonds, ticker)] == schwelle:
            raise SystemExit(f"Abbruch: Wert genau auf der Schwelle: {fonds}, {ticker}")
        if wert[(fonds, ticker)] > schwelle:
            ergebnis.append(fonds)
    return ergebnis


def usd(betrag):
    """6360000000 -> "USD 6,360,000,000" (Tausendertrennzeichen wie in den Jahresberichten)."""
    # :, setzt Kommas als Tausendertrennzeichen
    return f"USD {betrag:,}"


def in_worten(betrag):
    """Schwellenwert für die Frage: 20000000000 -> "20 billion", 500000000 -> "500 million"."""
    # 1_000_000_000 ist eine Milliarde, die Unterstriche dienen nur der Lesbarkeit.
    # % ist der Rest einer Division. Rest 0 heißt: ein glattes Vielfaches von einer Milliarde.
    # // teilt ganzzahlig, z. B. 20_000_000_000 // 1_000_000_000 = 20.
    if betrag % 1_000_000_000 == 0:
        return f"{betrag // 1_000_000_000:,} billion"
    return f"{betrag // 1_000_000:,} million"


def alphabetisch(namen):
    """Namen alphabetisch sortiert. Groß- und Kleinschreibung zählen dabei nicht."""
    # key=str.lower: Beim Vergleichen wird jeder Name kleingeschrieben, z. B. "FMR LLC" wie "fmr llc".
    # Ohne diese Angabe stünden alle Namen in Großbuchstaben vor den übrigen.
    return sorted(namen, key=str.lower)


def namensliste(namen):
    """Namen alphabetisch, mit Komma verbunden zu einem Text, z. B. "AMUNDI, FMR LLC"."""
    return ", ".join(alphabetisch(namen))


# Sammelt alle Fragen. Jede Frage ist ein Dictionary mit den Spalten aus SPALTEN.
katalog = []


def neue_frage(frage_id, typ, frage, musterloesung, quelle):
    """Hängt eine Frage mit allen Spalten an den Katalog an."""
    # Endet ein Name schon mit einem Punkt (z. B. "BlackRock Inc."), keinen zweiten Punkt anhängen
    if musterloesung.endswith(".."):
        musterloesung = musterloesung[:-1]
    katalog.append({"frage_id": frage_id, "typ": typ, "frage": frage,
                    "musterloesung": musterloesung, "quelle_musterloesung": quelle})


# --- Schritt 3: Faktenfragen (ein Wert einer einzelnen Beteiligung) ----------------------------

# Aufbau aller Vorlagen in den Schritten 3 bis 5: Eine Liste enthält je Abwandlung eine Zeile mit
# der frage_id und den eingesetzten Werten. Die Schleife erzeugt daraus je Zeile eine Frage mit
# Fragetext, Musterlösung und Herleitung der Musterlösung (Spalte quelle_musterloesung).

# FA1: Stückzahl einer Beteiligung. Je Abwandlung: frage_id, Ticker, Fondsgesellschaft.
fa1 = [
    ("FA1a", "AMZN", "NORTHERN TRUST CORP"),
    ("FA1b", "MSFT", "WELLINGTON MANAGEMENT GROUP LLP"),
    ("FA1c", "NVDA", "AMERIPRISE FINANCIAL INC"),
    ("FA1d", "PCG", "Bank of New York Mellon Corp"),
]
for frage_id, ticker, fonds in fa1:
    frage = f"How many shares of {UNTERNEHMEN[ticker]} did {fonds} hold as of {STICHTAG}?"
    musterloesung = f"{stueck[(fonds, ticker)]:,} shares."
    herleitung = f"beteiligungen.csv: {fonds}, {ticker}, Spalte shares"
    neue_frage(frage_id, "Fakt", frage, musterloesung, herleitung)

# FA2: Wert einer Beteiligung. Je Abwandlung: frage_id, Ticker, Fondsgesellschaft.
fa2 = [
    ("FA2a", "AAPL", "MORGAN STANLEY"),
    ("FA2b", "PYPL", "AMUNDI"),
    ("FA2c", "PCG", "ALLIANCEBERNSTEIN L.P."),
    ("FA2d", "AMZN", "Capital World Investors"),
]
for frage_id, ticker, fonds in fa2:
    frage = (f"What was the value in US dollars of the {UNTERNEHMEN[ticker]} shares held by {fonds} "
             f"as of {STICHTAG}?")
    musterloesung = f"{usd(wert[(fonds, ticker)])}."
    herleitung = f"beteiligungen.csv: {fonds}, {ticker}, Spalte Value"
    neue_frage(frage_id, "Fakt", frage, musterloesung, herleitung)

# FA3: Fondsgesellschaft zu einer gegebenen Stückzahl (umgekehrte Suche).
# Je Abwandlung: frage_id, Ticker, Fondsgesellschaft (deren Stückzahl in der Frage steht).
fa3 = [
    ("FA3a", "MSFT", "Capital World Investors"),
    ("FA3b", "NVDA", "WELLS FARGO & COMPANY/MN"),
    ("FA3c", "PYPL", "NORTHERN TRUST CORP"),
    ("FA3d", "AMZN", "AMUNDI"),
]
for frage_id, ticker, fonds in fa3:
    anzahl_aktien = stueck[(fonds, ticker)]
    # Alle Fondsgesellschaften mit genau dieser Stückzahl. Die Frage ist nur eindeutig,
    # wenn es genau eine gibt.
    gleiche_zahl = []
    for anderer in inhaber(ticker):
        if stueck[(anderer, ticker)] == anzahl_aktien:
            gleiche_zahl.append(anderer)
    if len(gleiche_zahl) > 1:
        raise SystemExit(f"Abbruch: Stückzahl bei {ticker} nicht eindeutig: {gleiche_zahl}")
    frage = f"Which asset manager held exactly {anzahl_aktien:,} shares of {UNTERNEHMEN[ticker]} as of {STICHTAG}?"
    musterloesung = f"{fonds}."
    herleitung = f"beteiligungen.csv: {ticker}, Spalte shares = {anzahl_aktien}, nur eine Zeile"
    neue_frage(frage_id, "Fakt", frage, musterloesung, herleitung)

# --- Schritt 4: Aggregationsfragen (mehrere Beteiligungen zusammenfassen oder berechnen) -------

# AG1: Gesamtwert aller Beteiligungen an einem Unternehmen. Je Abwandlung: frage_id, Ticker.
ag1 = [
    ("AG1a", "AAPL"),
    ("AG1b", "AMZN"),
    ("AG1c", "PCG"),
    ("AG1d", "PYPL"),
]
for frage_id, ticker in ag1:
    summe = summe_wert(ticker)
    frage = (f"What was the total value in US dollars of all holdings in {UNTERNEHMEN[ticker]} by the asset "
             f"managers in the dataset as of {STICHTAG}?")
    musterloesung = f"{usd(summe)}."
    herleitung = f"beteiligungen.csv: Summe Value der {len(inhaber(ticker))} Beteiligungen an {ticker}"
    neue_frage(frage_id, "Aggregation", frage, musterloesung, herleitung)

# AG2: Anzahl der Fondsgesellschaften mit einer Beteiligung über einem Schwellenwert.
# Je Abwandlung: frage_id, Ticker, Schwellenwert in US-Dollar.
ag2 = [
    ("AG2a", "AAPL", 20_000_000_000),
    ("AG2b", "MSFT", 30_000_000_000),
    ("AG2c", "NVDA", 10_000_000_000),
    ("AG2d", "PYPL", 500_000_000),
]
for frage_id, ticker, schwelle in ag2:
    # Fondsgesellschaften über der Schwelle. Die Musterlösung ist ihre Anzahl, die Namen
    # stehen zur Kontrolle in der Herleitung.
    treffer = ueber(ticker, schwelle)
    frage = (f"How many asset managers in the dataset held {UNTERNEHMEN[ticker]} positions worth more than "
             f"USD {in_worten(schwelle)} as of {STICHTAG}?")
    musterloesung = f"{len(treffer)} asset managers."
    herleitung = f"beteiligungen.csv: {ticker}, Value > {schwelle:,}: {namensliste(treffer)}"
    neue_frage(frage_id, "Aggregation", frage, musterloesung, herleitung)

# AG3: die drei größten Beteiligungen an einem Unternehmen, nach Wert absteigend.
# Je Abwandlung: frage_id, Ticker.
ag3 = [
    ("AG3a", "AMZN"),
    ("AG3b", "NVDA"),
    ("AG3c", "PCG"),
    ("AG3d", "PYPL"),
]
for frage_id, ticker in ag3:
    # Platz 1 bis 3 nach Wert (platz() bricht bei Gleichstand ab)
    erster = platz(ticker, 1)
    zweiter = platz(ticker, 2)
    dritter = platz(ticker, 3)
    # Platz 4 steht nur in der Herleitung. Daran sieht man den Abstand zu Platz 3.
    vierter = sortiert_nach_wert(ticker)[3]
    frage = (f"Which three asset managers held the largest {UNTERNEHMEN[ticker]} positions by value as of "
             f"{STICHTAG}? List them from largest to smallest.")
    musterloesung = f"1. {erster}, 2. {zweiter}, 3. {dritter}."
    # Herleitung: die vier Namen mit ihrem Wert, z. B. "BlackRock Inc. 78,000,000,000"
    teile = []
    for fonds in [erster, zweiter, dritter, vierter]:
        teile.append(f"{fonds} {wert[(fonds, ticker)]:,}")
    herleitung = f"beteiligungen.csv: {ticker}, Value absteigend: " + ", ".join(teile) + " (Platz 4)"
    neue_frage(frage_id, "Aggregation", frage, musterloesung, herleitung)

# AG4: Gesamtwert der Beteiligungen einer Fondsgesellschaft an drei genannten Unternehmen.
# Die Frage nennt die Unternehmen, weil GraphRAG mit TOP_K = 5 höchstens fünf der sechs
# Unternehmen in den Kontext holen kann. Eine Summe über alle Unternehmen wäre damit nicht lösbar.
# Je Abwandlung: frage_id, Fondsgesellschaft, Liste der drei Ticker.
ag4 = [
    ("AG4a", "Capital World Investors", ["AAPL", "MSFT", "NVDA"]),
    ("AG4b", "FMR LLC", ["AMZN", "NVDA", "PCG"]),
    ("AG4c", "WELLINGTON MANAGEMENT GROUP LLP", ["AAPL", "AMZN", "PYPL"]),
    ("AG4d", "AMERIPRISE FINANCIAL INC", ["MSFT", "PCG", "PYPL"]),
]
for frage_id, fonds, drei_ticker in ag4:
    # Prüfen, ob die Fondsgesellschaft alle drei Unternehmen hält. Sonst wäre die Summe unvollständig.
    fehlend = []
    for ticker in drei_ticker:
        if (fonds, ticker) not in wert:
            fehlend.append(ticker)
    if fehlend:
        raise SystemExit(f"Abbruch: {fonds} hat keine Beteiligung an {fehlend}")
    # Summe der drei Beteiligungen und Teile der Herleitung, z. B. "AAPL 4,920,000,000"
    summe = 0
    teile = []
    for ticker in drei_ticker:
        summe = summe + wert[(fonds, ticker)]
        teile.append(f"{ticker} {wert[(fonds, ticker)]:,}")
    # Namen der drei Unternehmen für den Fragetext
    name1 = UNTERNEHMEN[drei_ticker[0]]
    name2 = UNTERNEHMEN[drei_ticker[1]]
    name3 = UNTERNEHMEN[drei_ticker[2]]
    frage = (f"What was the total value in US dollars of the holdings of {fonds} in {name1}, {name2} "
             f"and {name3} combined as of {STICHTAG}?")
    musterloesung = f"{usd(summe)}."
    herleitung = f"beteiligungen.csv: Value von {fonds}: " + " + ".join(teile) + f" = {summe:,}"
    neue_frage(frage_id, "Aggregation", frage, musterloesung, herleitung)

# AG5: Anteil einer Fondsgesellschaft am Gesamtwert aller Beteiligungen an einem Unternehmen.
# Die Frage nennt die Rundung, damit die Musterlösung eindeutig ist.
# Je Abwandlung: frage_id, Ticker, Fondsgesellschaft.
ag5 = [
    ("AG5a", "AAPL", "STATE STREET CORP"),
    ("AG5b", "NVDA", "FMR LLC"),
    ("AG5c", "PCG", "AMERIPRISE FINANCIAL INC"),
    ("AG5d", "MSFT", "Capital World Investors"),
]
for frage_id, ticker, fonds in ag5:
    summe = summe_wert(ticker)
    # Anteil in Prozent: Wert der Fondsgesellschaft geteilt durch den Gesamtwert, mal 100.
    # Die Musterlösung rundet auf zwei Nachkommastellen (:.2f), die Herleitung zeigt vier (:.4f).
    anteil = 100 * wert[(fonds, ticker)] / summe
    frage = (f"What percentage of the total value of all {UNTERNEHMEN[ticker]} holdings in the dataset did "
             f"{fonds} hold as of {STICHTAG}? Round to two decimal places.")
    musterloesung = f"{anteil:.2f}%."
    herleitung = (f"beteiligungen.csv: {ticker}, Value {fonds} {wert[(fonds, ticker)]:,} / Summe {summe:,} "
                  f"= {anteil:.4f}%")
    neue_frage(frage_id, "Aggregation", frage, musterloesung, herleitung)

# --- Schritt 5: Multi-Hop-Fragen (Beteiligungen an zwei Unternehmen über die Fondsgesellschaft) --

# MH1: Fondsgesellschaften, deren Beteiligungen an beiden Unternehmen über dem jeweiligen
# Schwellenwert liegen. Beide Bedingungen müssen die Antwort verändern. Sonst würde ein
# Unternehmen allein reichen, und die Frage wäre keine Multi-Hop-Frage.
# Je Abwandlung: frage_id, Ticker 1, Schwelle 1, Ticker 2, Schwelle 2.
mh1 = [
    ("MH1a", "PCG", 1_000_000_000, "PYPL", 1_000_000_000),
    ("MH1b", "AAPL", 40_000_000_000, "AMZN", 15_000_000_000),
    ("MH1c", "AMZN", 20_000_000_000, "PYPL", 1_000_000_000),
    ("MH1d", "MSFT", 30_000_000_000, "PCG", 400_000_000),
    ("MH1e", "NVDA", 30_000_000_000, "PYPL", 1_000_000_000),
]
for frage_id, ticker1, schwelle1, ticker2, schwelle2 in mh1:
    ueber1 = ueber(ticker1, schwelle1)
    ueber2 = ueber(ticker2, schwelle2)
    # Fondsgesellschaften, die beide Bedingungen erfüllen
    treffer = []
    for fonds in ueber1:
        if fonds in ueber2:
            treffer.append(fonds)
    # Sind die Treffer genauso viele wie bei einer Bedingung allein, ändert die andere nichts
    if len(treffer) == len(ueber1) or len(treffer) == len(ueber2):
        raise SystemExit(f"Abbruch: Bei {frage_id} bestimmt ein Unternehmen allein die Antwort")
    frage = (f"Which asset managers held {UNTERNEHMEN[ticker1]} positions worth more than USD "
             f"{in_worten(schwelle1)} and {UNTERNEHMEN[ticker2]} positions worth more than USD "
             f"{in_worten(schwelle2)} as of {STICHTAG}?")
    musterloesung = f"{namensliste(treffer)}."
    herleitung = (f"beteiligungen.csv: {ticker1} Value > {schwelle1:,}: {namensliste(ueber1)} / "
                  f"{ticker2} Value > {schwelle2:,}: {namensliste(ueber2)}")
    neue_frage(frage_id, "Multi-Hop", frage, musterloesung, herleitung)

# MH2: Fondsgesellschaften mit Beteiligung am ersten, aber nicht am zweiten Unternehmen.
# Je Abwandlung: frage_id, Ticker 1, Ticker 2.
mh2 = [
    ("MH2a", "AAPL", "MSFT"),
    ("MH2b", "AMZN", "NVDA"),
    ("MH2c", "MSFT", "PYPL"),
    ("MH2d", "AMZN", "PYPL"),
    ("MH2e", "NVDA", "PYPL"),
]
for frage_id, ticker1, ticker2 in mh2:
    # Inhaber des ersten Unternehmens, die beim zweiten fehlen
    inhaber2 = inhaber(ticker2)
    treffer = []
    for fonds in inhaber(ticker1):
        if fonds not in inhaber2:
            treffer.append(fonds)
    frage = (f"Which asset managers in the dataset held shares of {UNTERNEHMEN[ticker1]} but not of "
             f"{UNTERNEHMEN[ticker2]} as of {STICHTAG}?")
    musterloesung = f"{namensliste(treffer)}."
    herleitung = f"beteiligungen.csv: managerName mit {ticker1}, ohne {ticker2}"
    neue_frage(frage_id, "Multi-Hop", frage, musterloesung, herleitung)

# MH3: Kette über eine Fondsgesellschaft. Platz 2 nach Wert beim ersten Unternehmen,
# gefragt ist ihre Stückzahl beim zweiten Unternehmen. Je Abwandlung: frage_id, Ticker 1, Ticker 2.
mh3 = [
    ("MH3a", "AMZN", "PYPL"),
    ("MH3b", "MSFT", "PCG"),
    ("MH3c", "NVDA", "AAPL"),
    ("MH3d", "PCG", "NVDA"),
    ("MH3e", "PYPL", "AMZN"),
]
for frage_id, ticker1, ticker2 in mh3:
    # Fondsgesellschaft auf Platz 2 beim ersten Unternehmen
    fonds = platz(ticker1, 2)
    # Sie muss auch das zweite Unternehmen halten, sonst hat die Frage keine Antwort
    if (fonds, ticker2) not in stueck:
        raise SystemExit(f"Abbruch: {fonds} hat keine Beteiligung an {ticker2}")
    frage = (f"How many shares of {UNTERNEHMEN[ticker2]} did the asset manager with the second-largest "
             f"{UNTERNEHMEN[ticker1]} position by value hold as of {STICHTAG}?")
    musterloesung = f"{stueck[(fonds, ticker2)]:,} shares."
    herleitung = (f"beteiligungen.csv: Platz 2 bei {ticker1} nach Value: {fonds} ({wert[(fonds, ticker1)]:,}), "
                  f"Platz 1: {platz(ticker1, 1)} / Spalte shares bei {ticker2}")
    neue_frage(frage_id, "Multi-Hop", frage, musterloesung, herleitung)

# MH4: Vergleich je Fondsgesellschaft. Beteiligung am ersten Unternehmen mehr wert als am zweiten.
# Je Abwandlung: frage_id, Ticker 1, Ticker 2.
mh4 = [
    ("MH4a", "AAPL", "MSFT"),
    ("MH4b", "AMZN", "AAPL"),
    ("MH4c", "NVDA", "AAPL"),
    ("MH4d", "NVDA", "AMZN"),
    ("MH4e", "PCG", "PYPL"),
]
for frage_id, ticker1, ticker2 in mh4:
    # Fondsgesellschaften mit Beteiligungen an beiden Unternehmen
    inhaber2 = inhaber(ticker2)
    beide = []
    for fonds in inhaber(ticker1):
        if fonds in inhaber2:
            beide.append(fonds)
    # Bei gleichem Wert wäre „höher“ nicht entscheidbar, deshalb Abbruch
    gleich = []
    for fonds in beide:
        if wert[(fonds, ticker1)] == wert[(fonds, ticker2)]:
            gleich.append(fonds)
    if gleich:
        raise SystemExit(f"Abbruch: gleicher Wert bei {ticker1} und {ticker2}: {gleich}")
    # Fondsgesellschaften, deren Beteiligung am ersten Unternehmen mehr wert ist als am zweiten
    treffer = []
    for fonds in beide:
        if wert[(fonds, ticker1)] > wert[(fonds, ticker2)]:
            treffer.append(fonds)
    frage = (f"Which asset managers held shares of both {UNTERNEHMEN[ticker1]} and {UNTERNEHMEN[ticker2]} and "
             f"had a higher position value in {UNTERNEHMEN[ticker1]} than in {UNTERNEHMEN[ticker2]} as of "
             f"{STICHTAG}?")
    musterloesung = f"{namensliste(treffer)}."
    # Herleitung: je Treffer beide Werte, z. B. "FMR LLC 51,100,000,000 > 49,000,000,000"
    teile = []
    for fonds in alphabetisch(treffer):
        teile.append(f"{fonds} {wert[(fonds, ticker1)]:,} > {wert[(fonds, ticker2)]:,}")
    herleitung = (f"beteiligungen.csv: Value {ticker1} > Value {ticker2}, nur Fondsgesellschaften mit beiden "
                  f"({len(beide)}): " + ", ".join(teile))
    neue_frage(frage_id, "Multi-Hop", frage, musterloesung, herleitung)

# --- Schritt 6: Textfragen anhängen -------------------------------------------------------------

# Textfragen unverändert aus textfragen.csv übernehmen (Trennzeichen Semikolon)
if TEXTFRAGEN_CSV.exists():
    with open(TEXTFRAGEN_CSV, newline="", encoding="utf-8-sig") as datei:
        textfragen = list(csv.DictReader(datei, delimiter=";"))
    for zeile in textfragen:
        neue_frage(zeile["frage_id"], zeile["typ"], zeile["frage"], zeile["musterloesung"],
                   zeile["quelle_musterloesung"])
else:
    print(f"Hinweis: {TEXTFRAGEN_CSV.name} fehlt, der Katalog enthält keine Textfragen.")

# --- Schritt 7: Zusatzfragen (nicht beantwortbar, Grenzen der Ansätze) --------------------------

# Die Zusatzfragen gehören zu keinem der vier Fragetypen. Sie haben einen eigenen Fragetyp
# (Spalte typ) und werden getrennt ausgewertet, nicht im Gesamtergebnis.

# Nicht beantwortbare Fragen: Die gefragte Angabe steht nicht in den Daten. Die Musterlösung ist
# bei allen gleich (NICHT_IN_DATEN). Jede Frage ist aus genau einem Grund nicht beantwortbar,
# alles andere in der Frage gibt es im Datensatz. Das prüft das Skript, soweit es die Daten zulassen.

# Alle Fondsgesellschaften im Datensatz, jede nur einmal
alle_fonds = []
for (fonds, ticker) in wert:
    if fonds not in alle_fonds:
        alle_fonds.append(fonds)

# NB1: Fondsgesellschaft, die nicht im Datensatz ist (Frage wie FA1). Die Schreibweise folgt den
# 13F-Meldungen bei der SEC, wie die Namen im Datensatz.
for fonds in alle_fonds:
    if "vanguard" in fonds.lower():
        raise SystemExit("Abbruch: VANGUARD GROUP INC steht doch im Datensatz")
neue_frage("NB1a", "Nicht beantwortbar",
           f"How many shares of {UNTERNEHMEN['AAPL']} did VANGUARD GROUP INC hold as of {STICHTAG}?",
           NICHT_IN_DATEN,
           "beteiligungen.csv: VANGUARD GROUP INC kommt in managerName nicht vor")

# NB2: Unternehmen, das nicht im Datensatz ist (Frage wie FA2). Die Fondsgesellschaft gibt es.
for name in UNTERNEHMEN.values():
    if "tesla" in name.lower():
        raise SystemExit("Abbruch: TESLA INC steht doch im Datensatz")
if "BlackRock Inc." not in alle_fonds:
    raise SystemExit("Abbruch: BlackRock Inc. fehlt im Datensatz")
neue_frage("NB2a", "Nicht beantwortbar",
           f"What was the value in US dollars of the TESLA INC shares held by BlackRock Inc. as of {STICHTAG}?",
           NICHT_IN_DATEN,
           "beteiligungen.csv: TESLA INC kommt in companyName nicht vor")

# NB3: anderer Stichtag (Frage wie FA1). Die Beteiligung gibt es, aber nur zum 30.09.2023.
# Die Spalte reportCalendarOrQuarter enthält den Stichtag jeder Beteiligung als Text.
stichtage = []
for zeile in zeilen:
    if zeile["reportCalendarOrQuarter"] not in stichtage:
        stichtage.append(zeile["reportCalendarOrQuarter"])
if stichtage != ["9/30/2023"]:
    raise SystemExit(f"Abbruch: Der Datensatz enthält weitere Stichtage: {stichtage}")
if ("STATE STREET CORP", "MSFT") not in wert:
    raise SystemExit("Abbruch: STATE STREET CORP hat keine Beteiligung an MSFT")
neue_frage("NB3a", "Nicht beantwortbar",
           f"How many shares of {UNTERNEHMEN['MSFT']} did STATE STREET CORP hold as of June 30, 2023?",
           NICHT_IN_DATEN,
           "beteiligungen.csv: nur Stichtag 9/30/2023 (Spalte reportCalendarOrQuarter), keine Beteiligung "
           "zum 30.06.2023")

# NB4 und NB5: Angaben, die in den geladenen Kapiteln der Jahresberichte (Item 1, 1A, 7, 7A) nicht
# stehen. Geprüft wurde das mit einer Volltextsuche in allen Textabschnitten des Unternehmens.
neue_frage("NB4a", "Nicht beantwortbar",
           f"What total compensation did the chief executive officer of {UNTERNEHMEN['AAPL']} receive "
           f"for the last fiscal year according to its annual report?",
           NICHT_IN_DATEN,
           "10-K Apple, Item 1, 1A, 7, 7A: keine Angabe zur Vergütung des CEO (Volltextsuche in allen "
           "Abschnitten von AAPL)")
# NB5: Frage nach der Änderung des Umsatzes. Im Microsoft-Bericht fehlt Item 7 fast ganz (daten/LIESMICH.md).
neue_frage("NB5a", "Nicht beantwortbar",
           f"How did the revenue of {UNTERNEHMEN['MSFT']} change compared with the previous fiscal year "
           f"according to its annual report?",
           NICHT_IN_DATEN,
           "10-K Microsoft: Item 7 bis auf die Erklärung des Managements nicht im PDF (daten/LIESMICH.md), "
           "keine Angabe zur Umsatzänderung (Volltextsuche in allen Abschnitten von MSFT)")

# Grenze GraphRAG: Die Antwort braucht Daten zu allen sechs Unternehmen. GraphRAG holt mit
# TOP_K = 5 höchstens fünf Unternehmen in den Kontext. Für Text-to-Cypher ist es eine einfache Summe.

# Alle Ticker alphabetisch: ["AAPL", "AMZN", "MSFT", "NVDA", "PCG", "PYPL"]. sorted() auf ein
# Dictionary liefert seine Schlüssel als sortierte Liste.
alle_ticker = sorted(UNTERNEHMEN)

# GG1: Gesamtwert aller Beteiligungen einer Fondsgesellschaft über alle Unternehmen.
# Je Abwandlung: frage_id, Fondsgesellschaft.
gg1 = [
    ("GG1a", "NORTHERN TRUST CORP"),
    ("GG1b", "AMUNDI"),
]
for frage_id, fonds in gg1:
    # Die Fondsgesellschaft muss alle sechs Unternehmen halten, sonst reichten weniger Unternehmen
    fehlend = []
    for ticker in alle_ticker:
        if (fonds, ticker) not in wert:
            fehlend.append(ticker)
    if fehlend:
        raise SystemExit(f"Abbruch: {fonds} hat keine Beteiligung an {fehlend}")
    # Summe über alle Unternehmen und Teile der Herleitung, z. B. "AAPL 28,900,000,000"
    summe = 0
    teile = []
    for ticker in alle_ticker:
        summe = summe + wert[(fonds, ticker)]
        teile.append(f"{ticker} {wert[(fonds, ticker)]:,}")
    frage = (f"What was the total value in US dollars of all holdings of {fonds} across all companies in the "
             f"dataset as of {STICHTAG}?")
    musterloesung = f"{usd(summe)}."
    herleitung = f"beteiligungen.csv: Value von {fonds}: " + " + ".join(teile) + f" = {summe:,}"
    neue_frage(frage_id, "Grenze GraphRAG", frage, musterloesung, herleitung)

# GG2: Anzahl aller Beteiligungen über einem Schwellenwert, über alle Unternehmen
schwelle = 1_000_000_000
# Ein Wert genau auf der Schwelle würde die Frage unklar machen
if schwelle in wert.values():
    raise SystemExit("Abbruch: Wert genau auf der Schwelle bei GG2")
# Anzahl der Beteiligungen über der Schwelle, insgesamt und je Unternehmen.
# Jedes Unternehmen muss mindestens eine haben, sonst würden weniger als sechs Unternehmen
# für die Antwort gebraucht.
anzahl_gesamt = 0
teile = []
for ticker in alle_ticker:
    anzahl = len(ueber(ticker, schwelle))
    if anzahl == 0:
        raise SystemExit(f"Abbruch: Bei GG2 hat {ticker} keine Beteiligung über der Schwelle")
    anzahl_gesamt = anzahl_gesamt + anzahl
    teile.append(f"{ticker} {anzahl}")
neue_frage("GG2a", "Grenze GraphRAG",
           f"How many positions in the dataset were worth more than USD {in_worten(schwelle)} as of {STICHTAG}?",
           f"{anzahl_gesamt} positions.",
           f"beteiligungen.csv: Value > {schwelle:,} bei {anzahl_gesamt} von {len(wert)} Beteiligungen, "
           + ", ".join(teile))

# Grenze Text-to-Cypher: ein Unternehmen, die Abfrage braucht aber mehrere Rechenschritte
# nacheinander (Durchschnitt, Filter, Rangfolge, Teilsumme, Anteil). Für GraphRAG reicht der
# Abruf eines Unternehmens, die Rechnung übernimmt das Sprachmodell.


def kleinster_abstand(ticker, durchschnitt):
    """Kleinster Abstand eines Werts zum Durchschnitt in Prozent des Durchschnitts. Je größer er ist,
    desto weniger kann eine gerundete Rechnung die Antwort verändern."""
    kleinster = None
    for fonds in inhaber(ticker):
        # abs() liefert den Betrag ohne Vorzeichen, z. B. abs(-5) = 5
        abstand = abs(wert[(fonds, ticker)] - durchschnitt)
        if kleinster is None or abstand < kleinster:
            kleinster = abstand
    return kleinster / durchschnitt * 100


# CG1: Fondsgesellschaften mit einer Beteiligung über dem Durchschnitt (Durchschnitt, Filter)
ticker = "AMZN"
durchschnitt = summe_wert(ticker) / len(inhaber(ticker))
treffer = ueber(ticker, durchschnitt)   # bricht ab, wenn ein Wert genau auf dem Durchschnitt liegt
abstand = kleinster_abstand(ticker, durchschnitt)
neue_frage("CG1a", "Grenze Text-to-Cypher",
           f"Which asset managers held {UNTERNEHMEN[ticker]} positions worth more than the average value of all "
           f"{UNTERNEHMEN[ticker]} positions in the dataset as of {STICHTAG}?",
           f"{namensliste(treffer)}.",
           f"beteiligungen.csv: {ticker}, Durchschnitt Value {durchschnitt:,.2f} ({len(inhaber(ticker))} "
           f"Beteiligungen), darüber: {namensliste(treffer)}, kleinster Abstand zum Durchschnitt {abstand:.1f}%")

# CG2: Anteil der drei größten Beteiligungen am Gesamtwert (Rangfolge, Teilsumme, Anteil)
ticker = "MSFT"
summe = summe_wert(ticker)
# Platz 1 bis 3 nach Wert (platz() bricht bei Gleichstand ab), Platz 4 nur für die Herleitung
erste_drei = [platz(ticker, 1), platz(ticker, 2), platz(ticker, 3)]
vierter = sortiert_nach_wert(ticker)[3]
teilsumme = 0
teile = []
for fonds in erste_drei:
    teilsumme = teilsumme + wert[(fonds, ticker)]
    teile.append(f"{fonds} {wert[(fonds, ticker)]:,}")
anteil = 100 * teilsumme / summe
neue_frage("CG2a", "Grenze Text-to-Cypher",
           f"What percentage of the total value of all {UNTERNEHMEN[ticker]} holdings in the dataset did the three "
           f"asset managers with the largest {UNTERNEHMEN[ticker]} positions hold together as of {STICHTAG}? "
           f"Round to two decimal places.",
           f"{anteil:.2f}%.",
           f"beteiligungen.csv: {ticker}, Value Platz 1 bis 3: " + ", ".join(teile)
           + f" = {teilsumme:,} / Summe {summe:,} = {anteil:.4f}% (Platz 4: {vierter} {wert[(vierter, ticker)]:,})")

# CG3: Anteil der Fondsgesellschaften über dem Durchschnitt am Gesamtwert
# (Durchschnitt, Filter, Teilsumme, Anteil)
ticker = "PYPL"
summe = summe_wert(ticker)
durchschnitt = summe / len(inhaber(ticker))
treffer = ueber(ticker, durchschnitt)
teilsumme = 0
teile = []
for fonds in alphabetisch(treffer):
    teilsumme = teilsumme + wert[(fonds, ticker)]
    teile.append(f"{fonds} {wert[(fonds, ticker)]:,}")
anteil = 100 * teilsumme / summe
abstand = kleinster_abstand(ticker, durchschnitt)
neue_frage("CG3a", "Grenze Text-to-Cypher",
           f"What percentage of the total value of all {UNTERNEHMEN[ticker]} holdings in the dataset did the asset "
           f"managers whose {UNTERNEHMEN[ticker]} positions were worth more than the average {UNTERNEHMEN[ticker]} "
           f"position hold together as of {STICHTAG}? Round to two decimal places.",
           f"{anteil:.2f}%.",
           f"beteiligungen.csv: {ticker}, Durchschnitt Value {durchschnitt:,.2f}, darüber: " + ", ".join(teile)
           + f" = {teilsumme:,} / Summe {summe:,} = {anteil:.4f}%, kleinster Abstand zum Durchschnitt {abstand:.1f}%")

# --- Schritt 8: Katalog prüfen und schreiben --------------------------------------------------

# Jeder Fragetyp muss in einstellungen.py stehen (FRAGETYPEN oder ZUSATZTYPEN), sonst könnten
# die Auswertungsskripte die Frage nicht zuordnen
unbekannt = []
for f in katalog:
    if f["typ"] not in E.FRAGETYPEN and f["typ"] not in E.ZUSATZTYPEN and f["typ"] not in unbekannt:
        unbekannt.append(f["typ"])
if unbekannt:
    raise SystemExit(f"Abbruch: unbekannter Fragetyp: {sorted(unbekannt)}")

# Jede frage_id darf nur einmal vorkommen. Dafür wird gezählt, wie oft jede frage_id vorkommt.
# get() liefert 0, solange eine frage_id noch nicht gezählt ist.
wie_oft = {}
for f in katalog:
    wie_oft[f["frage_id"]] = wie_oft.get(f["frage_id"], 0) + 1
doppelt = []
for frage_id in wie_oft:
    if wie_oft[frage_id] > 1:
        doppelt.append(frage_id)
if doppelt:
    raise SystemExit(f"Abbruch: doppelte frage_id: {sorted(doppelt)}")

# utf-8-sig: Excel erkennt die Umlaute und Sonderzeichen beim Öffnen
with open(E.FRAGENKATALOG, "w", newline="", encoding="utf-8-sig") as datei:
    # Eine Kopfzeile mit den Spaltennamen, dann eine Zeile je Frage, Trennzeichen Semikolon
    schreiber = csv.DictWriter(datei, fieldnames=SPALTEN, delimiter=";")
    schreiber.writeheader()
    schreiber.writerows(katalog)

# Fragen je Fragetyp zählen, z. B. {"Fakt": 12, "Aggregation": 20, ...}
anzahl_je_typ = {}
for f in katalog:
    anzahl_je_typ[f["typ"]] = anzahl_je_typ.get(f["typ"], 0) + 1
print(f"{len(katalog)} Fragen geschrieben nach {E.FRAGENKATALOG.relative_to(E.PROJEKT)}: {anzahl_je_typ}")
