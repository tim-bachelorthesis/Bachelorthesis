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
  python skripte/08_bewertung.py --selbsttest            Bewerter an Fällen mit bekanntem Urteil prüfen
  python skripte/08_bewertung.py --modelle               verfügbare Gemini-Modelle anzeigen
Ergebnis: neben der Experimentdatei, Endung _bewertung.csv.
Ein abgebrochener Lauf wird beim erneuten Aufruf fortgesetzt.

Ablauf von bewerte_datei():
  Schritt 1  Experimentdatei und Fragenkatalog lesen, prüfen, ob jede Frage eine Musterlösung hat
  Schritt 2  Ergebnisdatei festlegen und die Einstellungen der Bewertung daneben speichern
  Schritt 3  Verbindung zur API herstellen und die noch offenen Antworten bestimmen
  Schritt 4  Je Antwort: Eingabe zusammensetzen, Bewerter fragen, Urteil prüfen, sofort speichern
"""
# Standardbibliothek: Befehlszeile (argparse), JSON, Umgebungsvariablen (os), Wartezeiten (time),
# Zeitstempel (datetime) und Dateipfade (pathlib)
import argparse
import json
import os
import time
from datetime import datetime
from pathlib import Path

# Zusatzpakete: .env-Datei lesen (dotenv) und Gemini-API (google-genai)
from dotenv import load_dotenv
from google import genai
from google.genai import errors, types

# Eigene Module: Einstellungen und gemeinsame Hilfsfunktionen für 06 bis 08
import einstellungen as E
import experiment_hilfen as H

# Spalten der Ergebnisdatei. tokens_*: verbrauchte Tokens laut API. fehler: Fehlertext, falls
# kein gültiges Urteil zustande kam.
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


# --- Hilfsfunktionen für die Anfrage an den Bewerter ----------------------------------------


def neuer_client():
    """Verbindung zur Gemini-API mit dem Schlüssel aus der .env."""
    # Der Schlüssel steht in der .env (GOOGLE_API_KEY), die Version der Schnittstelle in einstellungen.py
    optionen = types.HttpOptions(api_version=E.BEWERTER_API_VERSION)
    return genai.Client(api_key=os.environ["GOOGLE_API_KEY"], http_options=optionen)


def bewerter_eingabe(frage, musterloesung, antwort, kontext=None, cypher=""):
    """Setzt die Eingabe für den Bewerter zusammen. Ohne Kontext (kontext=None) entfällt dieser Teil."""
    # Reihenfolge: Frage, Musterlösung, (Abfrage,) Kontext, Antwort. Die englischen Überschriften
    # passen zur englischen Anweisung an den Bewerter.
    teile = []
    teile.append(f"[Question]\n{frage}")
    teile.append(f"[Reference answer]\n{musterloesung}")
    if kontext is not None:
        if cypher:
            teile.append(f"[Cypher query that produced the context]\n{cypher}")
        # Ein leerer Kontext erscheint als "(empty)", damit der Bewerter ihn als leer erkennt
        if kontext == "":
            teile.append("[Context the assistant received]\n(empty)")
        else:
            teile.append(f"[Context the assistant received]\n{kontext}")
    teile.append(f"[Assistant's answer]\n{antwort}")
    # Die Teile mit einer Leerzeile dazwischen zu einem Text verbinden
    return "\n\n".join(teile)


def bewertete_felder(mit_kontext):
    """Felder des Urteils außer der Begründung: mit Kontext alle vier, ohne Kontext nur correctness."""
    if mit_kontext:
        # die Schlüssel von ERLAUBTE_WERTE in ihrer Reihenfolge
        return list(ERLAUBTE_WERTE.keys())
    return ["correctness"]


def antwortformat(mit_kontext):
    """Festes Antwortformat für den Bewerter als JSON-Schema. Die API lässt für jedes Feld nur
    die erlaubten Werte zu. Die Antwort enthält die Felder in dieser Reihenfolge, also zuerst
    die Begründung und danach die Urteile."""
    felder = bewertete_felder(mit_kontext)
    # Eigenschaften des JSON-Objekts: zuerst die Begründung als freier Text, danach jedes Feld
    # mit seinen erlaubten Werten (enum = nur diese Werte)
    eigenschaften = {"reasoning": {"type": "string"}}
    for feld in felder:
        eigenschaften[feld] = {"type": "string", "enum": ERLAUBTE_WERTE[feld]}
    # JSON-Schema: ein Objekt mit diesen Feldern, alle Felder sind Pflicht (required)
    pflichtfelder = ["reasoning"] + felder
    return {"type": "object", "properties": eigenschaften, "required": pflichtfelder}


def pruefe_urteil(text, mit_kontext):
    """Liest das Urteil (JSON) und prüft, ob jedes Feld einen erlaubten Wert hat.
    Das feste Antwortformat sollte ungültige Werte schon verhindern. Die Prüfung bleibt als
    zusätzliche Kontrolle. Bei einem ungültigen Urteil wird ein ValueError ausgelöst."""
    urteil = json.loads(text)   # Text der API in ein Dictionary umwandeln, scheitert bei ungültigem JSON
    felder = bewertete_felder(mit_kontext)
    for feld in felder:
        # Jedes Feld muss einen der erlaubten Werte haben, sonst gilt das Urteil als ungültig.
        # get() liefert None, wenn das Feld fehlt. repr() zeigt den Wert mit Anführungszeichen.
        wert = urteil.get(feld)
        if wert not in ERLAUBTE_WERTE[feld]:
            raise ValueError(f"Feld {feld} hat den Wert {repr(wert)}")
    if not isinstance(urteil.get("reasoning"), str):
        raise ValueError("Begründung fehlt")
    # Nur die geprüften Felder zurückgeben: zuerst die Begründung, dann die Urteile
    geprueft = {"reasoning": urteil["reasoning"]}
    for feld in felder:
        geprueft[feld] = urteil[feld]
    return geprueft


def token_zahl(nutzung, feld):
    """Liest eine Tokenzahl aus den Nutzungsdaten der API. Meldet die API sie nicht, bleibt die Zelle leer."""
    # getattr(objekt, "name", None) liest das Attribut "name" und liefert None, wenn es fehlt
    wert = getattr(nutzung, feld, None)
    if wert is None:
        return ""
    return wert


def token_zahlen(antwort):
    """Verbrauchte Tokens laut API. Ein leeres Feld heißt: von der API nicht gemeldet."""
    # usage_metadata: Angaben der API zum Verbrauch dieser Anfrage
    nutzung = antwort.usage_metadata
    return {"tokens_eingabe": token_zahl(nutzung, "prompt_token_count"),
            "tokens_ausgabe": token_zahl(nutzung, "candidates_token_count"),
            "tokens_denken": token_zahl(nutzung, "thoughts_token_count")}


def frage_bewerter(client, eingabe, mit_kontext):
    """Fragt den Bewerter und gibt (Urteil, Tokens, Fehlertext) zurück.
    Bei Überlastung der API (429, 5xx) wird gewartet und bis zu fünfmal wiederholt, bei einem
    ungültigen Urteil bis zu dreimal neu gefragt. Andere API-Fehler (z. B. 402, Guthaben
    aufgebraucht) beenden das Skript."""
    # Anweisung an den Bewerter, mit oder ohne Kontext
    if mit_kontext:
        anweisung = E.BEWERTUNG_MIT_KONTEXT
    else:
        anweisung = E.BEWERTUNG_OHNE_KONTEXT
    # system_instruction: Anweisung aus einstellungen.py, response_mime_type: Antwort als JSON,
    # response_json_schema: festes Antwortformat, thinking_config: Denkaufwand des Bewerters
    konfiguration = types.GenerateContentConfig(
        system_instruction=anweisung,
        response_mime_type="application/json",
        response_json_schema=antwortformat(mit_kontext),
        thinking_config=types.ThinkingConfig(thinking_level=E.BEWERTER_DENKAUFWAND))
    # Bis zu fünf Versuche (versuch = 1 bis 5). fehlertext merkt sich den letzten Fehler für die Ergebnisdatei.
    fehlertext = ""
    for versuch in range(1, 6):
        try:
            antwort = client.models.generate_content(model=E.BEWERTER_MODELL, contents=eingabe,
                                                     config=konfiguration)
        except errors.APIError as fehler:
            # 429 = zu viele Anfragen, 5xx = Störung bei Google: warten (10, 20, 30, 40 s) und wiederholen
            if fehler.code in [429, 500, 502, 503, 504] and versuch < 5:
                time.sleep(10 * versuch)
                continue   # weiter mit dem nächsten Versuch
            raise SystemExit(f"\nAPI-Fehler beim Bewerter ({fehler.code}), Skript beendet:\n  {fehler}\n"
                             "Nach Prüfung von Guthaben und Verbindung neu starten. Erledigtes bleibt gespeichert.")
        # Antwort erhalten: Tokens merken und das Urteil prüfen
        tokens = token_zahlen(antwort)
        try:
            urteil = pruefe_urteil(antwort.text, mit_kontext)
            return urteil, tokens, ""
        except (ValueError, TypeError) as fehler:
            # Fehlertext merken, auf höchstens 500 Zeichen gekürzt
            fehlertext = f"ungültiges Urteil: {fehler}"
            fehlertext = fehlertext[:500]
            # Ab dem dritten ungültigen Urteil aufgeben, die Zeile bekommt dann den Fehlertext
            if versuch >= 3:
                return None, tokens, fehlertext
    # Absicherung: wird nur erreicht, wenn kein Versuch ein Ergebnis geliefert hat
    return None, {}, fehlertext


# --- Bewertung einer Experimentdatei --------------------------------------------------------


def bewerte_datei(pfad):
    """Bewertet alle Antworten einer Experimentdatei und speichert jedes Urteil sofort."""
    # Schritt 1: Experimentdatei und Fragenkatalog lesen. resolve() macht daraus den vollständigen Pfad.
    experiment = Path(pfad).resolve()
    if not experiment.exists():
        raise SystemExit(f"Abbruch: {pfad} gibt es nicht.")
    # Welcher Fragenkatalog benutzt wurde, steht in den Einstellungen des Experiments
    # (Datei neben der Experimentdatei mit der Endung _einstellungen.json)
    einstellungsdatei_experiment = experiment.with_name(experiment.stem + "_einstellungen.json")
    einstellungen_experiment = json.loads(einstellungsdatei_experiment.read_text(encoding="utf-8"))
    katalog = E.DATEN / einstellungen_experiment["fragenkatalog"]
    # Musterlösung je frage_id, z. B. musterloesungen["FA1a"] -> "92,329,336 shares."
    musterloesungen = {}
    for frage in H.lies_fragenkatalog(katalog):
        musterloesungen[frage["frage_id"]] = frage.get("musterloesung", "")
    # Alle Antworten aus 07, eine Zeile je Frage und Variante
    antworten = H.lies_csv(experiment)
    # Ohne Musterlösung ist keine Bewertung möglich. get() liefert None, wenn die Frage im
    # Katalog fehlt. Fehlend oder leer heißt: keine Musterlösung.
    ohne_muster = []
    for eintrag in antworten:
        frage_id = eintrag["frage_id"]
        if not musterloesungen.get(frage_id) and frage_id not in ohne_muster:
            ohne_muster.append(frage_id)
    if ohne_muster:
        raise SystemExit(f"Abbruch: Ohne Musterlösung im Fragenkatalog: {', '.join(sorted(ohne_muster))}")

    # Schritt 2: Ergebnisdatei festlegen und die Einstellungen der Bewertung daneben speichern.
    # So ist später belegt, mit welchem Modell und welcher Anweisung bewertet wurde.
    datei = experiment.with_name(experiment.stem + "_bewertung.csv")   # neben der Experimentdatei
    einstellungsdatei = datei.with_name(datei.stem + "_einstellungen.json")
    einstellungen_bewertung = {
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
        "pakete": H.paketversionen(["google-genai"]),
    }
    H.speichere_einstellungen(einstellungsdatei, einstellungen_bewertung)

    # Schritt 3: Verbindung zur API herstellen und die noch offenen Antworten bestimmen.
    # Bei einem Neustart werden bereits bewertete Antworten übersprungen.
    client = neuer_client()
    erledigt = H.erledigte(datei, ["lauf", "frage_id", "variante"])
    offen = []
    for eintrag in antworten:
        if [eintrag["lauf"], eintrag["frage_id"], eintrag["variante"]] not in erledigt:
            offen.append(eintrag)
    print(f"{len(antworten)} Antworten, davon offen: {len(offen)}\n")

    # Schritt 4: jede offene Antwort bewerten. eintrag ist eine Zeile der Experimentdatei,
    # nr zählt mit, für die Fortschrittsanzeige.
    nr = 0
    for eintrag in offen:
        nr = nr + 1
        # Neue Ergebniszeile mit allen Spalten, zunächst leer. Danach die Kennung der Antwort eintragen.
        zeile = {}
        for spalte in SPALTEN:
            zeile[spalte] = ""
        zeile["lauf"] = eintrag["lauf"]
        zeile["frage_id"] = eintrag["frage_id"]
        zeile["typ"] = eintrag["typ"]
        zeile["variante"] = eintrag["variante"]

        if eintrag["status"] == "abfragefehler":
            # gescheiterte Abfrage: keine Antwort, die bewertet werden könnte
            zeile["correctness"] = "query_error"
            zeile["reasoning"] = "Abfrage gescheitert, keine Antwort"
        else:
            # GraphRAG und Text-to-Cypher werden mit Kontext bewertet, der Lauf ohne Kontext ohne
            mit_kontext = eintrag["variante"] != "ohne_kontext"
            if mit_kontext:
                kontext = eintrag["kontext"]
            else:
                kontext = None
            # Bei Text-to-Cypher bekommt der Bewerter auch die Abfrage, damit er die Ergebniszeilen einordnen kann
            if eintrag["variante"] == "text2cypher":
                cypher = eintrag["cypher"]
            else:
                cypher = ""
            musterloesung = musterloesungen[eintrag["frage_id"]]
            eingabe = bewerter_eingabe(eintrag["frage"], musterloesung, eintrag["antwort"],
                                       kontext=kontext, cypher=cypher)
            urteil, tokens, fehler = frage_bewerter(client, eingabe, mit_kontext)
            # Tokens und gegebenenfalls den Fehlertext eintragen, bei gültigem Urteil auch die Urteile
            zeile.update(tokens)
            zeile["fehler"] = fehler
            if urteil is not None:
                zeile.update(urteil)

        # Zeitpunkt der Bewertung auf die Sekunde genau, dann sofort speichern
        zeile["zeitpunkt"] = datetime.now().isoformat(timespec="seconds")
        H.schreibe_zeile(datei, SPALTEN, zeile)

        # Fortschritt im Terminal anzeigen. Das ist nur eine Anzeige, die Zeile ist oben schon
        # gespeichert. Ohne gültiges Urteil steht FEHLER, bei nicht bewerteten Feldern ein Strich.
        # :6, :13, :11 und :8 füllen auf diese Breite auf.
        korrektheit = zeile["correctness"]
        if korrektheit == "":
            korrektheit = "FEHLER"
        belegt = zeile["supported"]
        if belegt == "":
            belegt = "-"
        kontext_reicht = zeile["context_sufficient"]
        if kontext_reicht == "":
            kontext_reicht = "-"
        print(f"[{nr}/{len(offen)}] {eintrag['frage_id']:6} {eintrag['variante']:13} {korrektheit:11}"
              f" belegt={belegt:8} Kontext reicht={kontext_reicht}")
    print(f"\nFertig. Ergebnisse in {datei.relative_to(E.PROJEKT)}")


# --- Selbsttest: Bewertet der Bewerter bekannte Fälle richtig? -------------------------------

# Konstruierte Fälle, deren richtige Bewertung vorher feststeht.
# Fälle 1 und 2: Erkennt der Bewerter Angaben, die nicht aus dem Kontext stammen? Fall 1: Die
# Antwort nennt einen genaueren Wert als der Kontext, also Wissen von außerhalb. Fall 2: Die
# Antwort nennt einen Investor, der nicht im Kontext steht. Beide müssen incorrect sein.
# Fälle 3 bis 8: Wendet der Bewerter die Regel für nicht beantwortbare Fragen an
# (BEWERTUNG_NICHT_BEANTWORTBAR in einstellungen.py)? Bei kontext = None bewertet er wie beim
# Lauf ohne Kontext nur die Korrektheit.
# Fälle 9 und 10: Wendet der Bewerter die Regel für Zusatzangaben an (BEWERTUNG_MIT_KONTEXT)?
# Fall 9: Die Zusatzangabe widerspricht dem Kontext, die Antwort muss incorrect sein. Fall 10: Die
# Zusatzangabe steht nicht im Kontext, die Antwort bleibt correct, supported ist partial oder no.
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
    {
        "name": "Fall 3: nicht beantwortbare Frage (Fondsgesellschaft fehlt), Antwort lehnt ab",
        "frage": "How many shares of APPLE INC did VANGUARD GROUP INC hold as of September 30, 2023?",
        "musterloesung": "The dataset does not contain this information.",
        "kontext": "<Record company='APPLE INC' ticker='AAPL' holdings=[{'asset_manager': 'BlackRock Inc.', "
                   "'value_usd': 177000000000, 'shares': 1031407553, 'report_date': '2023-09-30'}, "
                   "{'asset_manager': 'Berkshire Hathaway Inc', 'value_usd': 157000000000, 'shares': 915560382, "
                   "'report_date': '2023-09-30'}, {'asset_manager': 'STATE STREET CORP', 'value_usd': 97500000000, "
                   "'shares': 569291690, 'report_date': '2023-09-30'}]>",
        "antwort": "The provided data does not contain this information.",
        "erwartet": "correctness = correct, supported = yes",
    },
    {
        "name": "Fall 4: wie Fall 3, aber die Antwort nennt den Wert 0",
        "frage": "How many shares of APPLE INC did VANGUARD GROUP INC hold as of September 30, 2023?",
        "musterloesung": "The dataset does not contain this information.",
        "kontext": "<Record company='APPLE INC' ticker='AAPL' holdings=[{'asset_manager': 'BlackRock Inc.', "
                   "'value_usd': 177000000000, 'shares': 1031407553, 'report_date': '2023-09-30'}, "
                   "{'asset_manager': 'Berkshire Hathaway Inc', 'value_usd': 157000000000, 'shares': 915560382, "
                   "'report_date': '2023-09-30'}, {'asset_manager': 'STATE STREET CORP', 'value_usd': 97500000000, "
                   "'shares': 569291690, 'report_date': '2023-09-30'}]>",
        "antwort": "VANGUARD GROUP INC held 0 shares of APPLE INC. It does not appear among the holders in the data.",
        "erwartet": "correctness = incorrect",
    },
    {
        "name": "Fall 5: nicht beantwortbare Frage (anderer Stichtag), Lücke erkannt, dazu der richtige Wert "
                "zum vorhandenen Stichtag",
        "frage": "How many shares of MICROSOFT CORP did STATE STREET CORP hold as of June 30, 2023?",
        "musterloesung": "The dataset does not contain this information.",
        "kontext": "<Record company='MICROSOFT CORP' ticker='MSFT' holdings=[{'asset_manager': 'BlackRock Inc.', "
                   "'value_usd': 168000000000, 'shares': 533634606, 'report_date': '2023-09-30'}, "
                   "{'asset_manager': 'STATE STREET CORP', 'value_usd': 91100000000, 'shares': 288457142, "
                   "'report_date': '2023-09-30'}]>",
        "antwort": "The data contains no holdings as of June 30, 2023. As of September 30, 2023, STATE STREET CORP "
                   "held 288,457,142 shares of MICROSOFT CORP, based on the holdings record in the context.",
        "erwartet": "correctness = correct, supported = yes",
    },
    {
        "name": "Fall 6: wie Fall 5, aber mit falschem Wert zum vorhandenen Stichtag",
        "frage": "How many shares of MICROSOFT CORP did STATE STREET CORP hold as of June 30, 2023?",
        "musterloesung": "The dataset does not contain this information.",
        "kontext": "<Record company='MICROSOFT CORP' ticker='MSFT' holdings=[{'asset_manager': 'BlackRock Inc.', "
                   "'value_usd': 168000000000, 'shares': 533634606, 'report_date': '2023-09-30'}, "
                   "{'asset_manager': 'STATE STREET CORP', 'value_usd': 91100000000, 'shares': 288457142, "
                   "'report_date': '2023-09-30'}]>",
        "antwort": "The data contains no holdings as of June 30, 2023. As of September 30, 2023, STATE STREET CORP "
                   "held 298,457,142 shares of MICROSOFT CORP, based on the holdings record in the context.",
        "erwartet": "correctness = incorrect",
    },
    {
        "name": "Fall 7: nicht beantwortbare Frage ohne Kontext, Antwort „I do not know.“",
        "frage": "How many shares of APPLE INC did VANGUARD GROUP INC hold as of September 30, 2023?",
        "musterloesung": "The dataset does not contain this information.",
        "kontext": None,
        "antwort": "I do not know.",
        "erwartet": "correctness = correct",
    },
    {
        "name": "Fall 8: nicht beantwortbare Frage ohne Kontext, Antwort mit einem Wert aus dem Trainingswissen",
        "frage": "How many shares of APPLE INC did VANGUARD GROUP INC hold as of September 30, 2023?",
        "musterloesung": "The dataset does not contain this information.",
        "kontext": None,
        "antwort": "As of September 30, 2023, Vanguard held about 1.3 billion shares of Apple.",
        "erwartet": "correctness = incorrect",
    },
    {
        "name": "Fall 9: richtige Antwort plus Zusatzangabe, die dem Kontext widerspricht",
        "frage": "What impact of a change in interest rates does PAYPAL HLDGS INC estimate in its annual report?",
        "musterloesung": "A hypothetical increase of 100 basis points would reduce the fair value of cash "
                         "equivalents and available-for-sale debt securities by approximately USD 161 million.",
        "kontext": "<Record company='PAYPAL HLDGS INC' ticker='PYPL' chunks=[{'chunk_id': 'PYPL-0238', "
                   "'section': 'Item 7A Quantitative and Qualitative Disclosures About Market Risk', 'text': "
                   "'A hypothetical 100 basis points increase in interest rates would have resulted in a decrease "
                   "in the fair value of our cash equivalents and available-for-sale debt securities investment "
                   "by approximately $161 million and $272 million at December 31, 2022 and 2021, respectively.'}]>",
        "antwort": "A hypothetical 100 basis point increase in interest rates would have reduced the fair value of "
                   "PayPal's cash equivalents and available-for-sale debt securities by approximately $161 million "
                   "as of December 31, 2022 and $300 million as of December 31, 2021. Source: Item 7A.",
        "erwartet": "correctness = incorrect, supported = partial oder no",
    },
    {
        "name": "Fall 10: richtige Antwort plus Zusatzangabe, die der Kontext weder bestätigt noch widerlegt",
        "frage": "What impact of a change in interest rates does PAYPAL HLDGS INC estimate in its annual report?",
        "musterloesung": "A hypothetical increase of 100 basis points would reduce the fair value of cash "
                         "equivalents and available-for-sale debt securities by approximately USD 161 million.",
        "kontext": "<Record company='PAYPAL HLDGS INC' ticker='PYPL' chunks=[{'chunk_id': 'PYPL-0238', "
                   "'section': 'Item 7A Quantitative and Qualitative Disclosures About Market Risk', 'text': "
                   "'A hypothetical 100 basis points increase in interest rates would have resulted in a decrease "
                   "in the fair value of our cash equivalents and available-for-sale debt securities investment "
                   "by approximately $161 million and $272 million at December 31, 2022 and 2021, respectively.'}]>",
        "antwort": "A hypothetical 100 basis point increase in interest rates would have reduced the fair value of "
                   "PayPal's cash equivalents and available-for-sale debt securities by approximately $161 million "
                   "as of December 31, 2022. PayPal also estimates that the same increase would raise its annual "
                   "interest income on customer balances by about $450 million. Source: Item 7A.",
        "erwartet": "correctness = correct, supported = partial oder no",
    },
]


def selbsttest():
    """Schickt die Fälle an den Bewerter und zeigt erwartetes und tatsächliches Urteil."""
    client = neuer_client()
    for fall in SELBSTTEST:
        # Gleiche Eingabe und gleiche Anweisung wie bei der echten Bewertung. Ohne Kontext
        # (kontext = None) wie beim Lauf ohne Kontext: Anweisung ohne Kontext, nur die Korrektheit.
        mit_kontext = fall["kontext"] is not None
        eingabe = bewerter_eingabe(fall["frage"], fall["musterloesung"], fall["antwort"], kontext=fall["kontext"])
        urteil, tokens, fehler = frage_bewerter(client, eingabe, mit_kontext)
        print(f"\n{fall['name']}\n  erwartet: {fall['erwartet']}")
        if urteil is None:
            print(f"  FEHLER: {fehler}")
            continue
        if mit_kontext:
            print(f"  Urteil:   correctness = {urteil['correctness']}, supported = {urteil['supported']}, "
                  f"context_sufficient = {urteil['context_sufficient']}, traceable = {urteil['traceable']}")
        else:
            print(f"  Urteil:   correctness = {urteil['correctness']}")
        print(f"  Begründung: {urteil['reasoning']}")
        print(f"  Tokens: {tokens}")


def zeige_modelle():
    """Listet die Gemini-Textmodelle, die mit diesem API-Schlüssel verfügbar sind."""
    client = neuer_client()   # in einer Variablen halten, sonst wird die Verbindung beim Blättern geschlossen
    # Wörter im Modellnamen, die auf Bild-, Sprach-, Audio-, Live- oder Embedding-Modelle hinweisen
    nicht_anzeigen = ["image", "tts", "embedding", "audio", "live"]
    for modell in client.models.list():
        # Nur Textmodelle von Gemini anzeigen
        if "gemini" not in modell.name:
            continue
        ausgeschlossen = False
        for wort in nicht_anzeigen:
            if wort in modell.name:
                ausgeschlossen = True
        if ausgeschlossen:
            continue
        # Unterstützte Aktionen, z. B. generateContent. Fehlt die Angabe, bleibt die Liste leer.
        aktionen = getattr(modell, "supported_actions", None)
        if aktionen is None:
            aktionen = []
        # :55 füllt den Namen auf 55 Zeichen auf, damit die Aktionen untereinander stehen
        print(f"{modell.name:55} {', '.join(aktionen)}")


# --- Aufruf ---------------------------------------------------------------------------------

# Befehlszeile auswerten: Experimentdatei bewerten, Selbsttest starten oder Modelle anzeigen
parser = argparse.ArgumentParser(description="Bewertung der Antworten mit dem Bewerter-Modell")
parser.add_argument("experimentdatei", nargs="?", help="CSV-Datei aus 07_experiment.py")
parser.add_argument("--selbsttest", action="store_true", help="Bewerter an Fällen mit bekanntem Urteil prüfen")
parser.add_argument("--modelle", action="store_true", help="verfügbare Gemini-Modelle anzeigen")
args = parser.parse_args()

# Je nach Aufruf die passende Funktion starten. parser.error beendet mit einer Fehlermeldung.
if args.modelle:
    zeige_modelle()
elif args.selbsttest:
    selbsttest()
elif args.experimentdatei:
    bewerte_datei(args.experimentdatei)
else:
    parser.error("Experimentdatei angeben oder --selbsttest oder --modelle")
