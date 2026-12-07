"""Versioned knowledge records and evidence returned by retrieval."""

from dataclasses import dataclass
from enum import StrEnum


class TrustTier(StrEnum):
    OFFICIAL = "official"
    PEER_REVIEWED = "peer-reviewed"
    TECHNICAL_PREPRINT = "technical preprint"
    VENDOR_BLOG = "vendor blog"
    GENERAL_WEB = "general web"
    UNTRUSTED_UPLOAD = "untrusted upload"


@dataclass(frozen=True)
class Source:
    source_id: str
    uri: str
    trust_tier: TrustTier


@dataclass(frozen=True)
class SourceVersion:
    source_version_id: str
    source_id: str
    content_sha256: str
    provenance_json: str
    fetched_at: str


@dataclass(frozen=True)
class Chunk:
    chunk_id: str
    source_version_id: str
    ordinal: int
    start_char: int
    end_char: int
    text: str


@dataclass(frozen=True)
class Citation:
    source_version_id: str
    chunk_id: str
    content_sha256: str
    start_char: int
    end_char: int
    quote: str


class CitationError(ValueError):
    """A citation could not be verified against its recorded source version."""


@dataclass(frozen=True)
class RetrievedText:
    """Untrusted text supplied as data."""

    text: str


@dataclass(frozen=True)
class SearchHit:
    source: Source
    ordinal: int
    text: RetrievedText
    citation: Citation
    bm25: float
