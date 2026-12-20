from dataclasses import dataclass, field
import re
import unicodedata

@dataclass(slots=True)
class Reference:
    title: str
    authors: list[str] = field(default_factory=list)
    year: str = ""
    journal: str = ""
    volume: str = ""
    issue: str = ""
    pages: str = ""
    doi: str = ""
    url: str = ""
    abstract: str = ""
    keywords: list[str] = field(default_factory=list)
    kind: str = "JOUR"
    language: str = ""
    publisher: str = ""
    accession: str = ""
    notes: str = ""
    attachment: str = ""
    id: int | None = None

    def __post_init__(self):
        self.title = self.title.strip()
        self.doi = normalize_doi(self.doi)
        self.authors = [a.strip() for a in self.authors if a.strip()]
        self.keywords = [k.strip() for k in self.keywords if k.strip()]

def normalize_doi(value: str) -> str:
    value = value.strip()
    return re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi\s*:\s*)", "", value, flags=re.I).strip().lower()

def normalize_text(value: str) -> str:
    return "".join(ch for ch in unicodedata.normalize("NFKC", value).casefold() if ch.isalnum())

def fingerprint(ref: Reference) -> str:
    return normalize_text(ref.title) + "|" + (ref.year or "")[:4]
