"""Schema and generator for the synthetic records used in the simulation."""

from typing import TypedDict

from faker import Faker


class ClinicalProfile(TypedDict):
    symptoms: str
    diagnosis: str
    treatment: str
    medical_history: str


class MedicalRecord(ClinicalProfile):
    record_id: str
    name: str
    personal_id: str
    phone: str
    email: str
    age: int
    sex: str
    city: str
    postal_code: str


ATTRIBUTE_GROUPS = {
    "Técnico": ("record_id",),
    "EID": ("name", "personal_id", "phone", "email"),
    "QID": ("age", "sex", "city", "postal_code"),
    "MI": ("symptoms", "diagnosis", "treatment", "medical_history"),
}
RECORD_COLUMNS = tuple(field for fields in ATTRIBUTE_GROUPS.values() for field in fields)
MAX_RECORDS = 10_000
MAX_SEED = 2**32 - 1

CITY_POSTAL_CODES = {
    "Villa Ejemplo": ("00001", "00002"),
    "Puerto Simulado": ("00003", "00004"),
    "Valle Ficticio": ("00005", "00006"),
}
SEX_VALUES = ("Femenino", "Masculino")
CLINICAL_CATALOG: tuple[ClinicalProfile, ...] = (
    {
        "symptoms": "Tos y sibilancias",
        "diagnosis": "Asma",
        "treatment": "Control respiratorio simulado",
        "medical_history": "Episodios ficticios previos de sibilancias",
    },
    {
        "symptoms": "Cefalea y sensibilidad a la luz",
        "diagnosis": "Migraña",
        "treatment": "Seguimiento simulado de cefaleas",
        "medical_history": "Cefaleas episódicas ficticias",
    },
    {
        "symptoms": "Estornudos y congestión nasal",
        "diagnosis": "Rinitis alérgica",
        "treatment": "Seguimiento simulado de síntomas nasales",
        "medical_history": "Alergia estacional ficticia",
    },
)


def _contact_details(record_id: str, index: int) -> dict[str, str]:
    return {
        "phone": f"000-000-{index - 1:04d}",
        "email": f"{record_id.lower()}@securemed.invalid",
    }


def generate_records(count: int, seed: int) -> list[MedicalRecord]:
    """Generate a reproducible batch using an isolated Faker instance."""
    if type(count) is not int or not 1 <= count <= MAX_RECORDS:
        raise ValueError(f"El número de historiales debe ser un entero entre 1 y {MAX_RECORDS}.")
    if type(seed) is not int or not 0 <= seed <= MAX_SEED:
        raise ValueError(f"La semilla debe ser un entero entre 0 y {MAX_SEED}.")

    fake = Faker("es_ES")
    fake.seed_instance(seed)
    cities = tuple(CITY_POSTAL_CODES)
    records: list[MedicalRecord] = []
    for index in range(1, count + 1):
        record_id = f"SIM-{seed}-{index:05d}"
        city = fake.random_element(cities)
        sex = fake.random_element(SEX_VALUES)
        first_name = (
            fake.first_name_female() if sex == "Femenino" else fake.first_name_male()
        )
        contact = _contact_details(record_id, index)
        records.append(
            MedicalRecord(
                record_id=record_id,
                name=f"Paciente ficticio {first_name} {fake.last_name()}",
                personal_id=f"FICTICIO-{seed}-{index:05d}",
                phone=contact["phone"],
                email=contact["email"],
                age=fake.random_int(min=18, max=90),
                sex=sex,
                city=city,
                postal_code=fake.random_element(CITY_POSTAL_CODES[city]),
                **fake.random_element(CLINICAL_CATALOG),
            )
        )
    return records


def reference_records() -> list[MedicalRecord]:
    """Return fresh copies of the four Table 3 records with synthetic extra fields."""
    rows = (
        ("Ana", "F001", 23, "Femenino", "Sevilla", "41001", "Asma"),
        ("Luis", "F002", 27, "Masculino", "Sevilla", "41001", "Migraña"),
        ("Clara", "F003", 42, "Femenino", "Jerez", "11401", "Asma"),
        ("Pablo", "F004", 46, "Masculino", "Jerez", "11401", "Migraña"),
    )
    profiles = {profile["diagnosis"]: profile for profile in CLINICAL_CATALOG}
    records: list[MedicalRecord] = []
    for index, (name, personal_id, age, sex, city, postal_code, diagnosis) in enumerate(
        rows, start=1
    ):
        record_id = f"REF-{index:03d}"
        contact = _contact_details(record_id, index)
        records.append(
            MedicalRecord(
                record_id=record_id,
                name=name,
                personal_id=personal_id,
                phone=contact["phone"],
                email=contact["email"],
                age=age,
                sex=sex,
                city=city,
                postal_code=postal_code,
                **profiles[diagnosis],
            )
        )
    return records
