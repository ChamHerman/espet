"""Deterministic, synthetic English memories and their human-labeled queries."""

from dataclasses import dataclass
from itertools import cycle
from random import Random
from typing import Iterator

NAMES = ("Juniper", "Marigold", "Orchid", "Cedar", "Redwood", "Jasmine", "Willow", "Maple")
SEED = 1729


@dataclass(frozen=True)
class FactType:
    saved: str
    nearby: str
    close_query: str
    loose_query: str
    answers: tuple[str, ...]


FACTS = (
    FactType(
        "Project {name}'s spare access badge is stored in {value}.",
        "The spare access badge for project {name} can be found in {value}.",
        "Where is the spare access badge for project {name} stored?",
        "Where can I pick up the backup keycard for {name}?",
        ("the blue cabinet", "the front desk drawer", "locker twelve", "the red toolbox"),
    ),
    FactType(
        "The monthly budget review for project {name} is scheduled for {value}.",
        "Project {name} holds its monthly budget review on {value}.",
        "When is project {name}'s monthly budget review scheduled?",
        "What day do we go over the finances for {name}?",
        ("the second Tuesday", "the first Monday", "the third Wednesday", "the last Friday"),
    ),
    FactType(
        "Project {name} uses {value} for its weekly status reports.",
        "For weekly status reports on project {name}, use {value}.",
        "What does project {name} use for its weekly status reports?",
        "Where should I share the regular progress update for {name}?",
        ("a shared spreadsheet", "a team email thread", "a private wiki page", "a printed handout"),
    ),
    FactType(
        "The preferred supplier for project {name}'s packaging is {value}.",
        "Order packaging for project {name} from the preferred supplier, {value}.",
        "Who is the preferred packaging supplier for project {name}?",
        "Who should we buy the boxes for {name} from?",
        ("Bay Cartons", "Kite Wrap", "Pine Paper", "Acorn Supplies"),
    ),
    FactType(
        "The emergency contact for project {name} is {value}.",
        "If project {name} has an emergency, contact {value}.",
        "Who is project {name}'s emergency contact?",
        "Who do I call if something goes seriously wrong with {name}?",
        ("Mina Shah", "Dara Lim", "Sam Okafor", "Lena Ortiz"),
    ),
    FactType(
        "The prototype for project {name} is displayed in {value}.",
        "Find the prototype for project {name} on display in {value}.",
        "Where is the prototype for project {name} displayed?",
        "Where can I see the first demo unit for {name}?",
        ("the north lobby", "studio two", "the glass gallery", "the engineering library"),
    ),
)

TARGETS = len(FACTS) * len(NAMES)


@dataclass(frozen=True)
class Probe:
    target: int  # zero-based index into target_memories()
    wording: str
    query: str


def target_memories() -> list[str]:
    return [
        fact.saved.format(name=name, value=fact.answers[i % len(fact.answers)])
        for fact in FACTS
        for i, name in enumerate(NAMES)
    ]


def probes(memories: list[str]) -> list[Probe]:
    result = []
    for f, fact in enumerate(FACTS):
        for i, name in enumerate(NAMES):
            target = f * len(NAMES) + i
            result.append(Probe(target, "close", fact.close_query.format(name=name)))
            result.append(Probe(target, "loose", fact.loose_query.format(name=name)))
            if i == 0:
                result.append(Probe(target, "verbatim", memories[target]))
    return result


# Background notes cover different everyday topics; no target project names or labels.
BACKGROUND = (
    "I prefer {a} tea with {b} when reading for {n} minutes in the morning.",
    "Water the {a} seedlings in the {b} planter every {n} hours during hot weather.",
    "For a {a} glaze, bake the {b} ceramic bowl for {n} minutes after preheating.",
    "Use the {a} route to reach the {b} campsite; the hike takes {n} minutes.",
    "Season the {a} stew with {b} and let it simmer for {n} minutes.",
    "The {a} knitting pattern needs {n} stitches per row with {b} yarn.",
    "Play the {a} piano exercise at {n} beats per minute, then try the {b} variation.",
    "The {a} aquarium needs {n} liters of water and a {b} filter.",
    "The {a} bike uses a {b} tire pump; inflate the tires to {n} PSI.",
    "Put the {a} laundry on a {b} wash cycle for {n} minutes.",
    "The {a} birdwatching trail has {n} marked stops near the {b} marsh.",
    "The {a} sourdough recipe uses {n} grams of starter in a {b} mixing bowl.",
)
COLORS = ("amber", "black", "blue", "brown", "cream", "gold", "green", "grey", "orange", "pink", "red", "silver", "teal", "violet", "white", "yellow")
PLACES = ("Annex", "Bridge", "Campus", "Depot", "Estate", "Forest", "Garden", "Harbor", "Island", "Junction", "Knoll", "Library", "Market", "Nursery", "Observatory", "Park")
REGIONS = ("North", "South", "East", "West", "Central", "Upper", "Lower", "Outer")


def distractors(workload: str) -> Iterator[str]:
    if workload == "background":
        num_colors = len(COLORS)
        for n, template in enumerate(cycle(BACKGROUND)):
            slot = ((n // len(BACKGROUND)) * 197 + SEED) % (num_colors**2 * 120)
            color_pair, duration = divmod(slot, 120)
            a, b = divmod(color_pair, num_colors)
            yield template.format(a=COLORS[a], b=COLORS[b], n=10 + duration)
    elif workload == "confusable":
        rng = Random(SEED)
        for n, target in enumerate(cycle(range(TARGETS))):
            fact, name_index = divmod(target, len(NAMES))
            group = n // TARGETS
            wing, place = divmod(group, len(PLACES))
            name = f"{NAMES[name_index]} {REGIONS[wing % len(REGIONS)]} {PLACES[place]}"
            if wing >= len(REGIONS):
                name += f" site {1 + wing // len(REGIONS)}"
            yield FACTS[fact].nearby.format(name=name, value=rng.choice(FACTS[fact].answers))
    else:
        raise ValueError(f"Unknown workload {workload!r}")
