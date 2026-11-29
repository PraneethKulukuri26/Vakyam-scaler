"""Application DTOs for List orchestration and exports."""

from dataclasses import dataclass
from enum import StrEnum


class ListExportFormat(StrEnum):
    """Supported canonical export formats generated from persisted list state."""

    MARKDOWN = "md"
    TXT = "txt"
    JSON = "json"
    CSV = "csv"


@dataclass(frozen=True)
class ExportedListFile:
    """Rendered export payload ready for HTTP streaming."""

    filename: str
    media_type: str
    content: str
