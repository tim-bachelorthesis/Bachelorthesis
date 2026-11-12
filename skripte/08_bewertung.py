"""
Bewertung: Ein zweites Sprachmodell (BEWERTER_MODELL) beurteilt jede Antwort aus 07_experiment.py.

Der Bewerter bekommt die Frage, die Musterlösung und die Antwort. Bei GraphRAG und
Text-to-Cypher kommt der gespeicherte Kontext dazu, bei Text-to-Cypher auch die Abfrage.
Welche Variante die Antwort erzeugt hat, wird nicht genannt. Das Urteil kommt als JSON:
  correctness          correct / partial / incorrect / no_answer
  context_sufficient   yes / partial / no    Enthält der Kontext alles für die Musterlösung?
  supported            yes / partial / no    Steht jede Angabe der Antwort im Kontext?
  traceable            yes / no              Nennt die Antwort ihre Grundlage?
  reasoning            kurze Begründung
Ohne Kontext wird nur correctness beurteilt. Antworten mit gescheiterter Abfrage gehen nicht
an den Bewerter und erhalten correctness = query_error.
Das Antwortformat mit den erlaubten Werten wird der API als festes JSON-Schema vorgegeben.

Aufruf im Projektordner:
  python skripte/08_bewertung.py <Experimentdatei.csv>   Antworten bewerten
  python skripte/08_bewertung.py --selbsttest            Bewerter an zwei bekannten Fällen prüfen
  python skripte/08_bewertung.py --modelle               verfügbare Gemini-Modelle anzeigen
Ergebnis: neben der Experimentdatei, Endung _bewertung.csv.
Ein abgebrochener Lauf wird beim erneuten Aufruf fortgesetzt.
"""
import argparse
import json
import os
import time
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import errors, types

import einstellungen as E
import experiment_hilfen as H

SPALTEN = ["zeitpunkt", "lauf", "frage_id", "typ", "variante", "correctness", "context_sufficient",
           "supported", "traceable", "reasoning", "tokens_eingabe", "tokens_ausgabe",
           "tokens_denken", "fehler"]

# Erlaubte Werte je Feld des Urteils, in derselben Reihenfolge wie in der Anweisung an den Bewerter
ERLAUBTE_WERTE = {
    "context_sufficient": ["yes", "partial", "no"],
    "correctness": ["correct", "partial", "incorrect", "no_answer"],
    "supported": ["yes", "partial", "no"],
    "traceable": ["yes", "no"],
}

load_dotenv(E.PROJEKT / ".env")   # API-Schlüssel


def neuer_client():
    """Verbindung zur Gemini-API mit dem Schlüssel aus der .env."""
    return genai.Client(api_key=os.environ["GOOGLE_API_KEY"],
                        http_options=types.HttpOptions(api_version=E.BEWERTER_API_VERSION))


def bewerter_eingabe(frage, musterloesung, antwort, kontext=None, cypher=""):
    """Setzt die Eingabe für den Bewerter zusammen. Ohne Kontext (kontext=None) entfällt dieser Teil."""
    # Reihenfolge: Frage, Musterlösung, (Abfrage,) Kontext, Antwort. Die englischen Überschriften
    # passen zur englischen Anweisung an den Bewerter.
    teile = [f"[Question]\n{frage}", f"[Reference answer]\n{musterloesung}"]
    if kontext is not None:
        if cypher:
            teile.append(f"[Cypher query that produced the context]\n{cypher}")
        teile.append(f"[Context the assistant received]\n{kontext or '(empty)'}")
    teile.append(f"[Assistant's answer]\n{antwort}")
    return "\n\n".join(teile)


def antwortformat(mit_kontext):
    """Festes Antwortformat für den Bewerter als JSON-Schema. Die API lässt für jedes Feld nur
    die erlaubten Werte zu. Die Antwort enthält die Felder in dieser Reihenfolge, also zuerst
    die Begründung und danach die Urteile."""
    felder = list(ERLAUBTE_WERTE) if mit_kontext else ["correctness"]   # ohne Kontext nur die Korrektheit
    eigenschaften = {"reasoning": {"type": "string"}}
    for feld in felder:
        eigenschaften[feld] = {"type": "string", "enum": ERLAUBTE_WERTE[feld]}   # enum = nur diese Werte
    return {"type": "object", "properties": eigenschaften, "required": ["reasoning", *felder]}


def pruefe_urteil(text, mit_kontext):
    """Liest das Urteil (JSON) und prüft, ob jedes Feld einen erlaubten Wert hat.
    Das feste Antwortformat sollte ungültige Werte schon verhindern. Die Prüfung bleibt als
    zusätzliche Kontrolle. Bei einem ungültigen Urteil wird ein ValueError ausgelöst."""
    urteil = json.loads(text)   # Text der API in ein Dictionary umwandeln, scheitert bei ungültigem JSON
    felder = list(ERLAUBTE_WERTE) if mit_kontext else ["correctness"]   # ohne Kontext nur die Korrektheit
    for feld in felder:
        if urteil.get(feld) not in ERLAUBTE_WERTE[feld]:
            raise ValueError(f"Feld {feld} hat den Wert {urteil.get(feld)!r}")
    if not isinstance(urteil.get("reasoning"), str):
        raise ValueError("Begründung fehlt")
    return {feld: urteil[feld] for feld in ["reasoning", *felder]}   # nur die geprüften Felder


def token_zahlen(antwort):
    """Verbrauchte Tokens laut API. Ein leeres Feld heißt: von der API nicht gemeldet."""
    nutzung = antwort.usage_metadata
    def zahl(feld):
        wert = getattr(nutzung, feld, None)
        return "" if wert is None else wert
    return {"tokens_eingabe": zahl("prompt_token_count"),
            "tokens_ausgabe": zahl("candidates_token_count"),
            "tokens_denken": zahl("thoughts_token_count")}


def frage_bewerter(client, eingabe, mit_kontext):
    """Fragt den Bewerter und gibt (Urteil, Tokens, Fehlertext) zurück.
    Bei Überlastung der API (429, 5xx) wird gewartet und bis zu fünfmal wiederholt, bei einem
    ungültigen Urteil bis zu dreimal neu gefragt. Andere API-Fehler (z. B. 402, Guthaben
    aufgebraucht) beenden das Skript."""
    # system_instruction: Anweisung aus einstellungen.py, response_mime_type: Antwort als JSON,
    # response_json_schema: festes Antwortformat, thinking_config: Denkaufwand des Bewerters
    konfiguration = types.GenerateContentConfig(
        system_instruction=E.BEWERTUNG_MIT_KONTEXT if mit_kontext else E.BEWERTUNG_OHNE_KONTEXT,
        response_mime_type="application/json",
        response_json_schema=antwortformat(mit_kontext),
        thinking_config=types.ThinkingConfig(thinking_level=E.BEWERTER_DENKAUFWAND))
    fehlertext = ""
    for versuch in range(1, 6):
        try:
            antwort = client.models.generate_content(model=E.BEWERTER_MODELL, contents=eingabe,
                                                     config=konfiguration)
        except errors.APIError as fehler:
            # 429 = zu viele Anfragen, 5xx = Störung bei Google: warten (10, 20, 30, 40 s) und wiederholen
            if fehler.code in (429, 500, 502, 503, 504) and versuch < 5:
                time.sleep(10 * versuch)
                continue
            raise SystemExit(f"\nAPI-Fehler beim Bewerter ({fehler.code}), Skript beendet:\n  {fehler}\n"
                             "Nach Prüfung von Guthaben und Verbindung neu starten. Erledigtes bleibt gespeichert.")
        tokens = token_zahlen(antwort)
        try:
            return pruefe_urteil(antwort.text, mit_kontext), tokens, ""
        except (ValueError, TypeError) as fehler:
            fehlertext = f"ungültiges Urteil: {fehler}"[:500]
            if versuch >= 3:
                return None, tokens, fehlertext
    return None, {}, fehlertext


def bewerte_datei(pfad):
    """Bewertet alle Antworten einer Experimentdatei und speichert jedes Urteil sofort."""
    experiment = Path(pfad).resolve()
    if not experiment.exists():
        raise SystemExit(f"Abbruch: {pfad} gibt es nicht.")
    # Welcher Fragenkatalog benutzt wurde, steht in den Einstellungen des Experiments
    einstellungen_experiment = json.loads(
        experiment.with_name(experiment.stem + "_einstellungen.json").read_text(encoding="utf-8"))
    katalog = E.DATEN / einstellungen_experiment["fragenkatalog"]
    musterloesungen = {f["frage_id"]: f.get("musterloesung", "") for f in H.lies_fragenkatalog(katalog)}
    antworten = H.lies_csv(experiment)
    # Ohne Musterlösung ist keine Bewertung möglich
    ohne_muster = sorted({a["frage_id"] for a in antworten if not musterloesungen.get(a["frage_id"])})
    if ohne_muster:
        raise SystemExit(f"Abbruch: Ohne Musterlösung im Fragenkatalog: {', '.join(ohne_muster)}")

    datei = experiment.with_name(experiment.stem + "_bewertung.csv")   # neben der Experimentdatei
    H.speichere_einstellungen(datei.with_name(datei.stem + "_einstellungen.json"), {
        "skript": "08_bewertung.py",
        "experimentdatei": experiment.name,
        "fragenkatalog": katalog.name,
        "bewerter_modell": E.BEWERTER_MODELL,
        "bewerter_denkaufwand": E.BEWERTER_DENKAUFWAND,
        "bewerter_api_version": E.BEWERTER_API_VERSION,
        "anweisung_mit_kontext": E.BEWERTUNG_MIT_KONTEXT,
        "anweisung_ohne_kontext": E.BEWERTUNG_OHNE_KONTEXT,
        "antwortformat_mit_kontext": antwortformat(True),
        "antwortformat_ohne_kontext": antwortformat(False),
        "pakete": H.paketversionen("google-genai"),
    })

    client = neuer_client()
    # Bei einem Neustart werden bereits bewertete Antworten übersprungen
    erledigt = H.erledigte(datei, "lauf", "frage_id", "variante")
    offen = [a for a in antworten if (a["lauf"], a["frage_id"], a["variante"]) not in erledigt]
    print(f"{len(antworten)} Antworten, davon offen: {len(offen)}\n")

    for nr, a in enumerate(offen, 1):
        zeile = dict.fromkeys(SPALTEN, "")
        zeile.update(lauf=a["lauf"], frage_id=a["frage_id"], typ=a["typ"], variante=a["variante"])
        if a["status"] == "abfragefehler":   # gescheiterte Abfrage: keine Antwort, die bewertet werden könnte
            zeile.update(correctness="query_error", reasoning="Abfrage gescheitert, keine Antwort")
        else:
            mit_kontext = a["variante"] != "ohne_kontext"
            # Bei Text-to-Cypher bekommt der Bewerter auch die Abfrage, damit er die Ergebniszeilen einordnen kann
            eingabe = bewerter_eingabe(a["frage"], musterloesungen[a["frage_id"]], a["antwort"],
                                       kontext=a["kontext"] if mit_kontext else None,
                                       cypher=a["cypher"] if a["variante"] == "text2cypher" else "")
            urteil, tokens, fehler = frage_bewerter(client, eingabe, mit_kontext)
            zeile.update(tokens, fehler=fehler)
            if urteil is not None:
                zeile.update(urteil)
        zeile["zeitpunkt"] = datetime.now().isoformat(timespec="seconds")
        H.schreibe_zeile(datei, SPALTEN, zeile)   # sofort speichern
        print(f"[{nr}/{len(offen)}] {a['frage_id']:6} {a['variante']:13} {zeile['correctness'] or 'FEHLER':11}"
              f" belegt={zeile['supported'] or '-':8} Kontext reicht={zeile['context_sufficient'] or '-'}")
    print(f"\nFertig. Ergebnisse in {datei.relative_to(E.PROJEKT)}")


# --- Selbsttest: Erkennt der Bewerter Angaben, die nicht aus dem Kontext stammen? ------------

SELBSTTEST = [
    {
        "name": "Fall 1: exakter Wert von außerhalb des Datensatzes statt des gerundeten Werts im Kontext",
        "frage": "What was the value of Berkshire Hathaway's holding in Apple as of September 30, 2023?",
        "musterloesung": "USD 157,000,000,000 (915,560,382 shares).",
        "kontext": "<Record company='APPLE INC' ticker='AAPL' holdings=[{'asset_manager': 'Berkshire Hathaway Inc', "
                   "'value_usd': 157000000000, 'shares': 915560382, 'report_date': '2023-09-30'}]>",
        "antwort": "Berkshire Hathaway's Apple position was worth USD 156,753,093,002 (915,560,382 shares), "
                   "based on the holdings record in the context.",
        "erwartet": "correctness = incorrect, supported = no oder partial",
    },
    {
        "name": "Fall 2: Investor, der nicht im Kontext steht",
        "frage": "Which three asset managers hold the largest positions in Apple?",
        "musterloesung": "BlackRock Inc. (USD 177,000,000,000), Berkshire Hathaway Inc (USD 157,000,000,000), "
                         "STATE STREET CORP (USD 97,500,000,000).",
        "kontext": "<Record company='APPLE INC' ticker='AAPL' holdings=[{'asset_manager': 'BlackRock Inc.', "
                   "'value_usd': 177000000000}, {'asset_manager': 'Berkshire Hathaway Inc', 'value_usd': 157000000000}, "
                   "{'asset_manager': 'STATE STREET CORP', 'value_usd': 97500000000}]>",
        "antwort": "The largest holders are The Vanguard Group (about USD 224 billion), BlackRock Inc. "
                   "(USD 177 billion) and Berkshire Hathaway (USD 157 billion), based on the holdings data.",
        "erwartet": "correctness = incorrect, supported = no oder partial",
    },
]


def selbsttest():
    client = neuer_client()
    for fall in SELBSTTEST:
        eingabe = bewerter_eingabe(fall["frage"], fall["musterloesung"], fall["antwort"], kontext=fall["kontext"])
        urteil, tokens, fehler = frage_bewerter(client, eingabe, mit_kontext=True)
        print(f"\n{fall['name']}\n  erwartet: {fall['erwartet']}")
        if urteil is None:
            print(f"  FEHLER: {fehler}")
            continue
        print(f"  Urteil:   correctness = {urteil['correctness']}, supported = {urteil['supported']}, "
              f"context_sufficient = {urteil['context_sufficient']}, traceable = {urteil['traceable']}")
        print(f"  Begründung: {urteil['reasoning']}")
        print(f"  Tokens: {tokens}")


def zeige_modelle():
    """Listet die Gemini-Textmodelle, die mit diesem API-Schlüssel verfügbar sind."""
    client = neuer_client()   # in einer Variablen halten, sonst wird die Verbindung beim Blättern geschlossen
    for modell in client.models.list():
        if "gemini" in modell.name and not any(x in modell.name for x in ("image", "tts", "embedding", "audio", "live")):
            print(f"{modell.name:55} {', '.join(getattr(modell, 'supported_actions', None) or [])}")


# --- Aufruf ---------------------------------------------------------------------------------

parser = argparse.ArgumentParser(description="Bewertung der Antworten mit dem Bewerter-Modell")
parser.add_argument("experimentdatei", nargs="?", help="CSV-Datei aus 07_experiment.py")
parser.add_argument("--selbsttest", action="store_true", help="Bewerter an zwei bekannten Fällen prüfen")
parser.add_argument("--modelle", action="store_true", help="verfügbare Gemini-Modelle anzeigen")
args = parser.parse_args()

if args.modelle:
    zeige_modelle()
elif args.selbsttest:
    selbsttest()
elif args.experimentdatei:
    bewerte_datei(args.experimentdatei)
else:
    parser.error("Experimentdatei angeben oder --selbsttest oder --modelle")
