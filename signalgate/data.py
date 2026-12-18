"""Load the public Singapore repeated-run dataset and pseudonymise brand names.

Each source row is one AI answer: a question (prompt), an engine, a run number
1-10 and an ordered list of businesses named. We keep the order (it is the
"position" metric) and replace every business name with a stable ID such as
``brand_0042`` so no real business or practitioner name reaches any output.
"""

from __future__ import annotations

import csv
import hashlib
import os
import re
from dataclasses import dataclass, field

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(ROOT, "data")
SOURCE_FILES = (
    ("w1", os.path.join("wave1", "answers.csv")),
    ("w2", os.path.join("wave2", "answers-wave2.csv")),
)

ENGINES = {
    "openai/gpt-5.6-luna": "chatgpt",
    "perplexity/sonar": "perplexity",
}
ENGINE_LABELS = {"chatgpt": "ChatGPT", "perplexity": "Perplexity"}

GROUP_LABELS = {
    "accounting": "Accounting firms",
    "aesthetic": "Aesthetic clinics",
    "aircon": "Aircon servicing",
    "car": "Car workshops",
    "dental": "Dental clinics",
    "interior": "Interior designers",
    "lawyer": "Law firms",
    "maid": "Maid agencies",
    "movers": "Movers",
    "physio": "Physiotherapy",
    "tuition": "Tuition centres",
}

_SUFFIXES = {"pte", "ltd", "llp", "limited", "private", "singapore", "sg", "the", "inc", "co"}
_SALT = "signalgate-v1"


def normalise_name(name: str) -> str:
    """Collapse trivial spelling variants ("Deloitte Singapore", "Deloitte")."""
    s = name.lower()
    s = re.sub(r"\(.*?\)", " ", s)
    s = s.replace("&", " and ")
    s = re.sub(r"[^a-z0-9 ]+", " ", s)
    tokens = s.split()
    while tokens and tokens[-1] in _SUFFIXES:
        tokens.pop()
    while tokens and tokens[0] == "the":
        tokens.pop(0)
    return " ".join(tokens)


def _hash(norm: str) -> str:
    return hashlib.sha256(f"{_SALT}:{norm}".encode()).hexdigest()


@dataclass(frozen=True)
class Answer:
    """One AI answer. ``brands`` is the ordered tuple of brand IDs named."""

    row_id: str
    brands: tuple[str, ...]
    source: str = ""  # pointer to the source dataset row, e.g. "w2:accounting-T1:perplexity:run7"


@dataclass
class Corpus:
    # (group, engine) -> prompt_id -> list of 10 answers (the "truth" runs)
    runs: dict[tuple[str, str], dict[str, list[Answer]]] = field(default_factory=dict)
    prompt_text: dict[str, str] = field(default_factory=dict)
    n_brands: int = 0

    def groups(self) -> list[tuple[str, str]]:
        return sorted(self.runs)

    def prompts(self, key: tuple[str, str]) -> list[str]:
        return sorted(self.runs[key])


def load_corpus(data_dir: str = DATA_DIR) -> Corpus:
    rows = []
    for wave, rel in SOURCE_FILES:
        with open(os.path.join(data_dir, rel), newline="", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                rows.append((wave, row))

    # Stable pseudonyms: sort every distinct normalised name by its salted hash.
    norms = set()
    for _, row in rows:
        for raw in row["businesses_named"].split(" | "):
            n = normalise_name(raw)
            if n:
                norms.add(n)
    ordered = sorted(norms, key=_hash)
    pseudo = {n: f"brand_{i + 1:04d}" for i, n in enumerate(ordered)}

    corpus = Corpus(n_brands=len(pseudo))
    for wave, row in rows:
        engine = ENGINES[row["model"]]
        key = (row["trade"], engine)
        brands: list[str] = []
        for raw in row["businesses_named"].split(" | "):
            n = normalise_name(raw)
            if n and pseudo[n] not in brands:
                brands.append(pseudo[n])
        qid = row["question_id"]
        run = int(row["run"])
        src = f"{wave}:{qid}:{engine}:run{run}"
        ans = Answer(row_id=src, brands=tuple(brands), source=src)
        corpus.runs.setdefault(key, {}).setdefault(qid, []).append(ans)
        corpus.prompt_text[qid] = row["question"]

    for key, prompts in corpus.runs.items():
        for qid, answers in prompts.items():
            answers.sort(key=lambda a: int(a.source.rsplit("run", 1)[1]))
    return corpus


def truth_rates(corpus: Corpus) -> dict[tuple[str, str, str], list[float]]:
    """Per (group, engine, brand): the 10-run mention rate of each prompt in the group.

    The cell's true visibility is the mean of these per-prompt rates, which is
    exactly what one-answer-per-prompt-per-day sampling estimates.
    """
    out: dict[tuple[str, str, str], list[float]] = {}
    for key in corpus.groups():
        prompts = corpus.prompts(key)
        brands = sorted({b for p in prompts for a in corpus.runs[key][p] for b in a.brands})
        for b in brands:
            rates = []
            for p in prompts:
                runs = corpus.runs[key][p]
                rates.append(sum(b in a.brands for a in runs) / len(runs))
            out[(key[0], key[1], b)] = rates
    return out


def tracked_cells(corpus: Corpus, min_rate: float = 0.05) -> list[tuple[str, str, str]]:
    """Cells an account would realistically track: brands with >= 5% true visibility."""
    t = truth_rates(corpus)
    return sorted(c for c, r in t.items() if sum(r) / len(r) >= min_rate)
