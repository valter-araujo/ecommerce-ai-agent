"""Invented customer names that sound like each customer's country.

Common first names and surnames, combined at random: no real person is meant. The customers
that the demo script names keep a fixed name (STAGE_NAMES).
"""

import random

NAMES_BY_COUNTRY = {
    "US": (
        ["James", "Emily", "Michael", "Olivia", "Daniel", "Sophia", "Ryan", "Madison", "Tyler", "Hannah", "Ethan"],
        ["Johnson", "Williams", "Brown", "Davis", "Miller", "Wilson", "Anderson", "Taylor", "Thomas", "Moore"],
    ),
    "ES": (
        ["Lucía", "Pablo", "Carmen", "Javier", "Marta", "Alejandro", "Elena", "Sergio", "Laura", "Andrés"],
        ["García", "Fernández", "López", "Martínez", "Sánchez", "Romero", "Navarro", "Torres", "Gil", "Ortega"],
    ),
    "DE": (
        ["Lukas", "Anna", "Jonas", "Lea", "Felix", "Laura", "Maximilian", "Sophie", "Paul", "Marie"],
        ["Müller", "Schmidt", "Schneider", "Fischer", "Weber", "Meyer", "Wagner", "Becker", "Hoffmann", "Koch"],
    ),
    "FR": (
        ["Lucas", "Chloé", "Hugo", "Léa", "Louis", "Manon", "Gabriel", "Camille", "Arthur", "Inès"],
        ["Martin", "Bernard", "Dubois", "Thomas", "Robert", "Richard", "Petit", "Durand", "Leroy", "Moreau"],
    ),
    "IT": (
        ["Marco", "Giulia", "Luca", "Francesca", "Matteo", "Chiara", "Alessandro", "Sara", "Lorenzo", "Martina"],
        ["Rossi", "Russo", "Ferrari", "Esposito", "Bianchi", "Romano", "Colombo", "Ricci", "Marino", "Greco"],
    ),
    "BR": (
        ["João", "Mariana", "Pedro", "Beatriz", "Lucas", "Camila", "Gabriel", "Larissa", "Rafael", "Juliana", "Ana"],
        ["Silva", "Santos", "Oliveira", "Souza", "Lima", "Pereira", "Costa", "Ferreira", "Almeida", "Ribeiro"],
    ),
    "MX": (
        ["José", "María", "Luis", "Guadalupe", "Carlos", "Fernanda", "Jorge", "Valeria", "Miguel", "Daniela", "Diego"],
        ["Hernández", "García", "Martínez", "López", "González", "Pérez", "Rodríguez", "Sánchez", "Ramírez", "Flores"],
    ),
    "SG": (
        [
            "Wei Ling",
            "Jun Hao",
            "Hui Min",
            "Zhi Wei",
            "Mei Xin",
            "Darren",
            "Rachel",
            "Bryan",
            "Jia Hui",
            "Kelvin",
            "Marcus",
        ],
        ["Tan", "Lim", "Lee", "Ng", "Ong", "Wong", "Goh", "Chua", "Koh", "Teo"],
    ),
    "AU": (
        ["Jack", "Charlotte", "Oliver", "Amelia", "William", "Mia", "Noah", "Isla", "Thomas", "Grace"],
        ["Smith", "Jones", "Williams", "Brown", "Wilson", "Taylor", "Martin", "Anderson", "Thompson", "White"],
    ),
}
# The customers named by the demo script (scripts/scene.py, frontend/src/demoStories.ts).
STAGE_NAMES = {
    "CUS-0001": "Javier Ortega",  # Madrid, Spain
    "CUS-0002": "Marcus Tan",  # Singapore
    "CUS-0003": "Ethan Carter",  # United States
    "CUS-0004": "Diego Ramírez",  # Mexico
    "CUS-0020": "Ana Souza",  # Brazil
}


def name_customers(rng: random.Random, customers: list[dict]) -> None:
    """A displayName from the customer's country, never repeated; the stage customers keep their fixed name."""
    used = set(STAGE_NAMES.values())
    for customer in customers:
        name = STAGE_NAMES.get(customer["_id"]) or unused_name(rng, customer["country"], used)
        used.add(name)
        customer["displayName"] = name


def unused_name(rng: random.Random, country: str, used: set[str]) -> str:
    first_names, surnames = NAMES_BY_COUNTRY[country]
    free = [f"{first} {last}" for first in first_names for last in surnames if f"{first} {last}" not in used]
    return rng.choice(free)
