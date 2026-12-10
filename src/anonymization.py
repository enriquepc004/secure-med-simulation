"""Global generalization with k-anonymity and categorical t-closeness."""

from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from itertools import product

from src.dataset import ATTRIBUTE_GROUPS, MedicalRecord


QID_COLUMNS = ATTRIBUTE_GROUPS["QID"]
SUPPRESSED = "*"
AGE_LEVELS = ("Exacta", "Intervalo de 10 años", "Intervalo de 20 años", "Suprimida")
SEX_LEVELS = ("Exacto", "Suprimido")
GEOGRAPHY_LEVELS = (
    "Ciudad y código exactos", "Ciudad y prefijo", "Ciudad sin código",
    "Región sin código", "Ciudad y código suprimidos",
)
REGIONS = {
    "Villa Ejemplo": "Interior simulado",
    "Valle Ficticio": "Interior simulado",
    "Puerto Simulado": "Costa simulada",
    "Sevilla": "Andalucía",
    "Jerez": "Andalucía",
}


@dataclass(frozen=True)
class AnonymizationResult:
    rows: list[dict[str, str]]
    class_count: int
    smallest_class: int
    max_distance: float
    gcp: float
    k: int
    t: float
    levels: tuple[str, str, str] = ("", "", "")


def _age_levels(ages: tuple[int, ...]) -> list[tuple[tuple[str, ...], float]]:
    lower, upper = min(ages), max(ages)
    levels = [(tuple(map(str, ages)), 0.0)]
    for width in (10, 20):
        names = []
        penalty = 0.0
        for age in ages:
            start = age // width * width
            end = start + width - 1
            names.append(f"[{start},{end}]")
            if upper > lower:
                penalty += (min(end, upper) - max(start, lower)) / (upper - lower)
        levels.append((tuple(names), penalty / len(ages)))
    levels.append(((SUPPRESSED,) * len(ages), 1.0))
    return levels


def _category_loss(original: tuple[str, ...], generalized: tuple[str, ...]) -> float:
    members = defaultdict(set)
    for value, label in zip(original, generalized):
        members[label].add(value)
    domain_span = max(1, len(set(original)) - 1)
    return sum(
        1.0 if label == SUPPRESSED else (len(members[label]) - 1) / domain_span
        for label in generalized
    ) / len(original)


def _geography_levels(
    cities: tuple[str, ...], postal_codes: tuple[str, ...]
) -> list[tuple[tuple[str, ...], tuple[str, ...], float]]:
    suppressed = (SUPPRESSED,) * len(cities)
    prefixes = tuple(f"{code[:4]}*" for code in postal_codes)
    regions = tuple(REGIONS.get(city, "Otras localidades") for city in cities)
    pairs = (
        (cities, postal_codes),
        (cities, prefixes),
        (cities, suppressed),
        (regions, suppressed),
        (suppressed, suppressed),
    )
    return [
        (city, code, _category_loss(cities, city) + _category_loss(postal_codes, code))
        for city, code in pairs
    ]


def diagnosis_classes(
    qids_and_diagnoses: Iterable[tuple[tuple[str, ...], str]],
) -> dict[tuple[str, ...], Counter[str]]:
    classes = defaultdict(Counter)
    for qid, diagnosis in qids_and_diagnoses:
        classes[qid][diagnosis] += 1
    return classes


def max_diagnosis_distance(
    classes: dict[tuple[str, ...], Counter[str]],
    sizes: dict[tuple[str, ...], int],
    global_counts: Counter[str],
) -> float:
    total = sum(global_counts.values())
    return max(
        sum(
            abs(counts[diagnosis] * total - global_count * sizes[qid])
            for diagnosis, global_count in global_counts.items()
        )
        / (2 * total * sizes[qid])
        for qid, counts in classes.items()
    )


def anonymize_records(
    records: Sequence[MedicalRecord], k: int, t: float
) -> AnonymizationResult:
    """Choose the lowest-GCP valid candidate among the defined hierarchies."""
    if type(k) is not int or not 1 <= k <= len(records):
        raise ValueError("k debe ser un entero entre 1 y el número de historiales.")
    if type(t) not in (int, float) or not 0 <= t <= 1:
        raise ValueError("t debe ser un número entre 0 y 1.")

    total = len(records)
    diagnoses = tuple(record["diagnosis"] for record in records)
    global_counts = Counter(diagnoses)
    age_levels = _age_levels(tuple(record["age"] for record in records))
    sexes = tuple(record["sex"] for record in records)
    sex_levels = ((sexes, 0.0), ((SUPPRESSED,) * total, 1.0))
    geography_levels = _geography_levels(
        tuple(record["city"] for record in records),
        tuple(record["postal_code"] for record in records),
    )
    candidates = sorted(
        product(enumerate(age_levels), enumerate(sex_levels), enumerate(geography_levels)),
        key=lambda levels: (levels[0][1][1] + levels[1][1][1] + levels[2][1][2]) / len(QID_COLUMNS),
    )
    for (age_level, (age, age_loss)), (sex_level, (sex, sex_loss)), (
        geography_level, (city, postal_code, geography_loss)
    ) in candidates:
        generalized = list(zip(age, sex, city, postal_code))
        classes = diagnosis_classes(zip(generalized, diagnoses))
        sizes = {qid: sum(counts.values()) for qid, counts in classes.items()}
        smallest = min(sizes.values())
        if smallest < k:
            continue
        max_distance = max_diagnosis_distance(classes, sizes, global_counts)
        if max_distance <= t:
            return AnonymizationResult(
                rows=[
                    {"record_id": record["record_id"], **dict(zip(QID_COLUMNS, qid))}
                    for record, qid in zip(records, generalized)
                ],
                class_count=len(classes),
                smallest_class=smallest,
                max_distance=max_distance,
                gcp=(age_loss + sex_loss + geography_loss) / len(QID_COLUMNS),
                k=k,
                t=t,
                levels=(AGE_LEVELS[age_level], SEX_LEVELS[sex_level], GEOGRAPHY_LEVELS[geography_level]),
            )
    raise ValueError("Ninguna generalización explorada cumple los umbrales k y t.")
