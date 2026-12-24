"""Kadıköy Kentsel Dönüşüm Teklif Motoru (1. Aşama)."""

__version__ = "1.0.0"

from .models import (
    ApprovalAction,
    ApprovalEvent,
    CepheTuru,
    ExistingUnit,
    Field,
    FieldSource,
    MalikRow,
    ManzaraTuru,
    NewSlot,
    OfferResult,
    Parcel,
    RegionRule,
    SerefiyeConfig,
    UnitType,
)
from .approval import ApprovalGate, MissingDataError
from .engine import calculate_offer
from .regions import detect_region, get_region, load_regions

__all__ = [
    "__version__",
    "ApprovalAction",
    "ApprovalEvent",
    "ApprovalGate",
    "CepheTuru",
    "ExistingUnit",
    "Field",
    "FieldSource",
    "MalikRow",
    "ManzaraTuru",
    "MissingDataError",
    "NewSlot",
    "OfferResult",
    "Parcel",
    "RegionRule",
    "SerefiyeConfig",
    "UnitType",
    "calculate_offer",
    "detect_region",
    "get_region",
    "load_regions",
]
