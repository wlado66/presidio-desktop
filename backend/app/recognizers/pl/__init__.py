"""Polskie rozpoznawacze danych osobowych."""

from app.recognizers.pl.recognizers import POLISH_ENTITIES, polish_recognizers, register_polish
from app.recognizers.pl.special import SPECIAL_CATEGORY_ENTITIES

__all__ = ["POLISH_ENTITIES", "SPECIAL_CATEGORY_ENTITIES", "polish_recognizers", "register_polish"]
