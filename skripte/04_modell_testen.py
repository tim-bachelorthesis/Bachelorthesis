"""
Prüft, ob das Sprachmodell über die Python-Bibliothek neo4j-graphrag (Klasse OpenAILLM)
erreichbar ist und die Parameter aus einstellungen.py annimmt. Die Datenbank wird dafür
nicht gebraucht. Zeigt die Antwort und die verbrauchten Tokens.
Kosten: ein kurzer Aufruf.

Aufruf im Projektordner:  python skripte/04_modell_testen.py
"""
from importlib.metadata import version

from dotenv import load_dotenv
from neo4j_graphrag.llm import OpenAILLM

import einstellungen as E

load_dotenv(E.PROJEKT / ".env")   # API-Schlüssel

print(f"neo4j-graphrag {version('neo4j-graphrag')}, openai {version('openai')}")
print(f"Modell: {E.ANTWORT_MODELL}, Parameter: {E.MODELL_PARAMETER}\n")

llm = OpenAILLM(model_name=E.ANTWORT_MODELL, model_params=E.MODELL_PARAMETER)
try:
    antwort = llm.invoke("What is 17 * 23? Reply with the number only.")
except Exception as fehler:
    raise SystemExit(f"Aufruf abgelehnt:\n  {type(fehler).__name__}: {fehler}")
# repr() zeigt den Text mit Anführungszeichen, so sind auch Leerzeichen am Rand sichtbar
print(f"Antwort: {repr(antwort.content)}")
print(f"Tokens:  {antwort.usage}")
