"""Gemeinsame Verbindung zu Neo4j (Zugangsdaten aus der Datei .env im Projektordner).

Alle Skripte, die mit der Datenbank arbeiten, holen sich die Verbindung über neo4j_treiber().
So stehen Adresse, Benutzername und Passwort nur an einer Stelle und nie im Code.
"""
import os

from dotenv import load_dotenv
from neo4j import GraphDatabase

import einstellungen as E

# Liest die Datei .env und stellt ihre Einträge (z. B. NEO4J_PASSWORD) als Umgebungsvariablen bereit
load_dotenv(E.PROJEKT / ".env")


def neo4j_treiber():
    """Baut die Verbindung zu Neo4j auf und prüft sie sofort. Scheitert sie, bricht das Skript
    hier mit einer Fehlermeldung ab und nicht erst bei der ersten Abfrage."""
    treiber = GraphDatabase.driver(
        os.environ["NEO4J_URI"],
        auth=(os.environ["NEO4J_USERNAME"], os.environ["NEO4J_PASSWORD"]),
    )
    treiber.verify_connectivity()
    return treiber
