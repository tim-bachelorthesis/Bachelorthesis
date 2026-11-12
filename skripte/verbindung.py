"""Gemeinsame Verbindung zu Neo4j (Zugangsdaten aus der Datei .env im Projektordner)."""
import os

from dotenv import load_dotenv
from neo4j import GraphDatabase

import einstellungen as E

load_dotenv(E.PROJEKT / ".env")


def neo4j_treiber():
    treiber = GraphDatabase.driver(
        os.environ["NEO4J_URI"],
        auth=(os.environ["NEO4J_USERNAME"], os.environ["NEO4J_PASSWORD"]),
    )
    treiber.verify_connectivity()
    return treiber
