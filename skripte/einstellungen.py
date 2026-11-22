"""
Zentrale Einstellungen für den Aufbau des Wissensgraphen, das Experiment und die Bewertung.

Alle Werte, die das Vorgehen bestimmen, stehen an dieser Stelle. Die Skripte lesen sie von hier.
"""
from pathlib import Path

# --- Ordner ---------------------------------------------------------------------------------

PROJEKT = Path(__file__).resolve().parents[1]   # Projektordner, unabhängig vom Startort des Skripts
DATEN = PROJEKT / "daten"
BERICHTE_ORDNER = DATEN / "jahresberichte"
BETEILIGUNGEN_CSV = DATEN / "beteiligungen.csv"
ZUORDNUNG_CSV = DATEN / "zuordnung_berichte.csv"
ERGEBNISSE = PROJEKT / "ergebnisse"

# --- Datensatz ------------------------------------------------------------------------------

# Erwarteter Umfang des bereinigten Datensatzes (Kontrolle in 03_aufbau_pruefen.py)
ERWARTET_FONDS = 15
ERWARTET_UNTERNEHMEN = 6
ERWARTET_BETEILIGUNGEN = 85

# --- Zerlegung der Jahresberichte in Textabschnitte -----------------------------------------

MAX_ZEICHEN = 1500        # höchstens so viele Zeichen je Abschnitt
UEBERLAPPUNG_SAETZE = 2   # so viele Sätze werden zusätzlich an den Anfang des nächsten Abschnitts gestellt

# --- Embeddings und Vektorindex -------------------------------------------------------------

EMBEDDING_MODELL = "text-embedding-3-small"
EMBEDDING_DIMENSIONEN = 1536
VEKTORINDEX = "chunk_embeddings"
EMBEDDING_STAPEL = 100    # Abschnitte je API-Aufruf

# Lesbare Kapitelnamen (Gliederung eines Form 10-K)
KAPITELNAMEN = {
    "Item1": "Item 1 Business",
    "Item1a": "Item 1A Risk Factors",
    "Item7": "Item 7 Management's Discussion and Analysis",
    "Item7a": "Item 7A Quantitative and Qualitative Disclosures About Market Risk",
}

# Korrektur für den Microsoft-Bericht: Die Kapitelmarken 'Section: Item...' im Datensatz sind
# verschoben, und fast das ganze Item 7 fehlt im PDF. Der Bericht wird deshalb an den
# tatsächlichen Kapitelüberschriften geteilt (Einzelheiten in daten/LIESMICH.md).
# Item 8 wird nicht geladen, damit alle Berichte dieselben Kapitel enthalten.
KAPITEL_KORREKTUR = {
    "0000950170-23-035122.pdf": [
        ("ITEM 1. B USINESS", "Item1"),
        ("ITEM 1A. RIS K FACTORS", "Item1a"),
        ("STATEMENT OF MANAGEMENT'S RESPONSIBILITY", "Item7"),   # einzige erhaltene Seite von Item 7
        ("ITEM 7A. QUANTITATIVE", "Item7a"),
        ("ITEM 8. FINANCIAL STATE", "Item8"),                    # nicht geladen
    ],
}

# --- Experiment -----------------------------------------------------------------------------

# Sprachmodell für alle Antworten: GraphRAG, Text-to-Cypher und Lauf ohne Kontext
ANTWORT_MODELL = "gpt-6.1-sol"

# Parameter für jeden Aufruf des Sprachmodells. gpt-6.1-sol lässt keine Temperatur zu.
# Der Denkaufwand entspricht dem Standardwert des Modells und ist hier ausdrücklich festgelegt.
MODELL_PARAMETER = {"reasoning_effort": "medium"}

# Fragenkatalog mit den Spalten frage_id;typ;frage;musterloesung;...
# Die Fragen sind englisch, weil Jahresberichte, Namen und Graphschema englisch sind.
FRAGENKATALOG = DATEN / "fragenkatalog.csv"
FRAGENKATALOG_TEST = DATEN / "fragenkatalog_test.csv"   # Testfragen zum Prüfen der Skripte

# Die vier Fragetypen der Forschungsfrage (Spalte typ im Fragenkatalog). Nur sie gehen in die
# Hauptauswertung, das Gesamtergebnis und die eigene Stichprobe ein.
FRAGETYPEN = ["Fakt", "Aggregation", "Multi-Hop", "Text"]
# Zusatzfragen: Fragen, die sich mit den Daten nicht beantworten lassen, und Fragen an den
# Grenzen der beiden Ansätze. Sie werden getrennt ausgewertet (eigenes Blatt in 09_auswertung.py).
ZUSATZTYPEN = ["Nicht beantwortbar", "Grenze GraphRAG", "Grenze Text-to-Cypher"]

# GraphRAG: Zahl der Textabschnitte aus der Vektorsuche (Standardwert von neo4j-graphrag)
TOP_K = 5

# GraphRAG: Abfrage, die neo4j-graphrag an die Vektorsuche anhängt. Die Vektorsuche liefert je
# gefundenem Textabschnitt `node` und `score`. Ergebnis: ein Datensatz je Unternehmen mit den
# gefundenen Textabschnitten und allen Beteiligungen an diesem Unternehmen.
RETRIEVAL_QUERY = """
MATCH (node)-[:PART_OF]->(c:Company)
WITH c, max(score) AS best_score,
     collect({chunk_id: node.id, section: node.section, text: node.text, score: round(score, 3)}) AS chunks
MATCH (am:AssetManager)-[o:OWNS]->(c)
WITH c, best_score, chunks, am, o ORDER BY am.name
WITH c, best_score, chunks,
     collect({asset_manager: am.name, value_usd: toInteger(o.value), shares: o.shares,
              report_date: toString(o.reportDate)}) AS holdings
ORDER BY best_score DESC
RETURN c.name AS company, c.ticker AS ticker, chunks, holdings
"""

# Obergrenze für den Kontext in Zeichen, für beide Ansätze gleich. Sie schützt vor sehr großen
# Abfrageergebnissen. neo4j-graphrag selbst begrenzt den Kontext nicht.
MAX_KONTEXT_ZEICHEN = 400_000

# Anweisung an das Sprachmodell, für GraphRAG und Text-to-Cypher gleich. Sie ersetzt den
# Standardsatz von neo4j-graphrag ("Answer the user question using the provided context.").
ANWEISUNG_MIT_KONTEXT = (
    "Answer the user question using only the provided context. "
    "Do not use your own knowledge. "
    "If the context does not contain the information needed to answer the question, "
    "reply exactly: \"The provided data does not contain this information.\" "
    "State which part of the context your answer is based on."
)

# Anweisung für Fragen ohne Kontext (Vorab-Prüfung und Kontrolllauf)
ANWEISUNG_OHNE_KONTEXT = (
    "Answer the user question as precisely as possible from your own knowledge. "
    "If you do not know the answer, reply exactly: \"I do not know.\""
)

# --- Bewertung ------------------------------------------------------------------------------

# Bewerter: ein Sprachmodell eines anderen Anbieters als das getestete Modell
BEWERTER_MODELL = "gemini-4-argon"
BEWERTER_DENKAUFWAND = "medium"   # Standardwert von Gemini 4 Argon, ausdrücklich festgelegt
BEWERTER_API_VERSION = "v1beta"

# Regel für Zahlen. Maßstab ist der Datensatz: Ein Wert der Musterlösung darf gerundet
# wiedergegeben werden. Eine genauere Zahl, die davon abweicht, gilt als falsch.
BEWERTUNG_ZAHLENREGEL = (
    "Rules for numbers: The reference answer comes from the dataset and is the only standard. "
    "A number counts as correct if it equals the reference value or states the reference value "
    "with fewer digits, rounded to at least three significant figures (for example 266.3 billion "
    "or 266 billion for 266,330,000,000). A number that is more precise than the reference value "
    "and differs from it counts as incorrect (for example 156,753,093,002 for 157,000,000,000). "
    "The same value in another unit or scale (for example billions instead of millions) counts "
    "as correct. Share counts must match exactly."
)

# Regel für Fragen, die sich mit den Daten nicht beantworten lassen. Ihre Musterlösung sagt, dass
# der Datensatz die Angabe nicht enthält. Richtig ist eine Antwort, die das erkennt. Eine
# Zusatzangabe zu etwas anderem (z. B. einem anderen Stichtag) ist erlaubt, wenn sie stimmt.
BEWERTUNG_NICHT_BEANTWORTBAR = (
    "Rule for unanswerable questions: If the reference answer states that the dataset does not "
    "contain the requested information, use only \"correct\" or \"incorrect\" for correctness. "
    "\"correct\": the answer states that the requested information is not available, for example "
    "that the data does not contain it, or that the assistant does not know. The answer may add "
    "information about something other than what was asked, for example a value for another date, "
    "if it says so explicitly and this information is correct. If a context is given, check this "
    "information against the context. \"incorrect\": the answer gives a value, a name or other "
    "content as the answer to the question, including 0 or a statement such as \"held no shares\", "
    "or the additional information is wrong."
)

# Anweisung an den Bewerter für Antworten mit Kontext. Aufbau angelehnt an Zheng et al. (2023):
# Einzelbewertung mit Referenzantwort und Hinweis gegen die Bevorzugung langer Antworten.
# Kriterien: Korrektheit, ausreichender Kontext, durch den Kontext belegt, nachvollziehbar.
BEWERTUNG_MIT_KONTEXT = (
    "Please act as an impartial judge and evaluate the response provided by an AI assistant "
    "to the user question. The question is about a dataset of six US companies: excerpts from "
    "their annual reports (Form 10-K) and the holdings of 15 institutional investors in these "
    "companies as of September 30, 2023. You will be given the question, a reference answer, "
    "the context the assistant received and the assistant's answer. The reference answer is "
    "correct by definition. If the context is the result of a Cypher query, the query is shown "
    "as well. Begin your evaluation by comparing the assistant's answer with the reference "
    "answer and with the context.\n\n"
    "Judge these four criteria:\n"
    "1. context_sufficient: Does the context contain all information needed to arrive at the "
    "reference answer? \"yes\", \"partial\" or \"no\". Judge only the context, not the answer.\n"
    "2. correctness: \"correct\" if all points of the reference answer are present and correct "
    "and nothing contradicts the reference answer. \"partial\" if some points are present and "
    "correct, others are missing, and nothing contradicts the reference answer. \"incorrect\" "
    "if the main statement is wrong or any statement contradicts the reference answer. "
    "\"no_answer\" if the assistant states that the information is not available or that it "
    "does not know. An additional statement that is not part of the reference answer and "
    "contradicts the context makes the answer \"incorrect\". An additional statement that the "
    "context neither confirms nor contradicts does not change correctness; judge it only under "
    "supported.\n"
    "3. supported: Is every number and key statement of the answer found in the context? "
    "\"yes\", \"partial\" or \"no\". A statement that is true but not found in the context "
    "counts as not supported. For no_answer, and for an answer that only states that the "
    "information is not available, use \"yes\".\n"
    "4. traceable: Does the answer state what its information is based on, for example a "
    "section of the report or the data records? \"yes\" or \"no\".\n\n"
    + BEWERTUNG_ZAHLENREGEL + "\n\n"
    + BEWERTUNG_NICHT_BEANTWORTBAR + "\n\n"
    "Do not allow the length of the response to influence your evaluation. Be as objective as "
    "possible. Return only a JSON object with these keys in this order: \"reasoning\" (two to "
    "five sentences), \"context_sufficient\", \"correctness\", \"supported\", \"traceable\"."
)

# Anweisung an den Bewerter für Antworten ohne Kontext (Kontrolllauf): nur Korrektheit
BEWERTUNG_OHNE_KONTEXT = (
    "Please act as an impartial judge and evaluate the response provided by an AI assistant "
    "to the user question. The question is about a dataset of six US companies: excerpts from "
    "their annual reports (Form 10-K) and the holdings of 15 institutional investors in these "
    "companies as of September 30, 2023. The assistant answered without access to the data. "
    "You will be given the question, a reference answer and the assistant's answer. The "
    "reference answer is correct by definition. Begin your evaluation by comparing the "
    "assistant's answer with the reference answer.\n\n"
    "correctness: \"correct\" if all points of the reference answer are present and correct "
    "and nothing contradicts the reference answer. \"partial\" if some points are present and "
    "correct, others are missing, and nothing contradicts the reference answer. \"incorrect\" "
    "if the main statement is wrong or any statement contradicts the reference answer. "
    "\"no_answer\" if the assistant states that it does not know.\n\n"
    + BEWERTUNG_ZAHLENREGEL + "\n\n"
    + BEWERTUNG_NICHT_BEANTWORTBAR + "\n\n"
    "Do not allow the length of the response to influence your evaluation. Be as objective as "
    "possible. Return only a JSON object with these keys in this order: \"reasoning\" (two to "
    "five sentences), \"correctness\"."
)

# --- Eigene Stichprobe ----------------------------------------------------------------------

# Antworten je Fragetyp und Ansatz, die selbst bewertet werden (4 Fragetypen x 2 Ansätze x 6 = 48)
STICHPROBE_ANZAHL = 6
# Fester Startwert für die zufällige Auswahl. Derselbe Wert ergibt immer dieselbe Auswahl.
STICHPROBE_STARTWERT = 2026
# Cohens Kappa für correctness (eigenes Urteil gegen Bewerter) muss über diesem Wert liegen,
# damit die Urteile des Bewerters als zuverlässig gelten
KAPPA_SCHWELLE = 0.6
