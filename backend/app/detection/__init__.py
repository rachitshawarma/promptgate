"""Detection engine: rules + validators + NER, merged into spans on original offsets."""

from app.detection.pipeline import DetectionResult, detect
from app.detection.types import Span

__all__ = ["DetectionResult", "Span", "detect"]
