"""Common types for file content extraction."""

from dataclasses import dataclass, field


class UnsupportedFileError(Exception):
    """Raised when no extractor can handle the given file."""


@dataclass(frozen=True)
class ImagePart:
    """Raw image passed to the vision-capable model."""

    media_type: str
    data: bytes


@dataclass
class ExtractedContent:
    """Text and images pulled from a single uploaded file."""

    filename: str
    text: str = ""
    images: list[ImagePart] = field(default_factory=list)

    @property
    def is_empty(self) -> bool:
        """Return True if nothing usable was extracted."""
        return not self.text.strip() and not self.images
