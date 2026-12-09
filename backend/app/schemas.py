from datetime import datetime, timezone
from typing import Optional, List, Literal

from pydantic import BaseModel, Field, ConfigDict, field_serializer, field_validator

# --- Enumerated vocabularies (proven safe against all 186 stored blueprints) ---
Genre = Literal["psycho_glitch_techno", "coldwave", "brutalist_techno", "ambient"]
MotifType = Literal[
    "cathedral organ", "synth piano", "FM synth hook", "electric guitar riff",
    "vocal phrase", "bass motif", "bell motif", "choir pad", "no motif",
]
MotifBehavior = Literal["fragmenting", "repeating", "soaring", "staccato", "ascending"]
HarmonyMode = Literal["minor", "major", "phrygian", "chromatic", "dorian"]
TargetModel = Literal["suno", "udio"]
OriginType = Literal["preset", "snapshot", "custom"]

# --- WS2 operator prompt controls (P25-P35, P55) ---
# Bounds are SoundMachina validation bounds, NOT claimed Suno/Udio platform limits (F3).
NEGATIVE_OVERRIDE_MAX = 400
VOCAL_STYLE_MAX = 120
LYRIC_THEME_MAX = 200

KEY_ROOTS = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
KEY_MODES = ["major", "minor"]
MUSICAL_KEYS = [f"{r} {m}" for r in KEY_ROOTS for m in KEY_MODES]  # 24 canonical values
_FLAT_TO_SHARP = {"Db": "C#", "Eb": "D#", "Gb": "F#", "Ab": "G#", "Bb": "A#"}


def normalize_musical_key(value):
    """P34: trim, case-normalize, map enharmonic flats to canonical sharps.
    Returns the canonical "<Root> <mode>" or raises ValueError."""
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("musical_key must be a string or null")
    parts = value.strip().split()
    if len(parts) != 2:
        raise ValueError("musical_key must be '<Root> <mode>'")
    raw_root, raw_mode = parts
    root = raw_root[:1].upper() + raw_root[1:].lower()
    root = _FLAT_TO_SHARP.get(root, root)
    mode = raw_mode.lower()
    if root not in KEY_ROOTS or mode not in KEY_MODES:
        raise ValueError("musical_key is not a supported key")
    return f"{root} {mode}"


def iso_z(dt: Optional[datetime]) -> Optional[str]:
    """Serialize a datetime as UTC ISO-8601 with a trailing Z. Naive datetimes
    (legacy rows) are defined as UTC."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    else:
        dt = dt.astimezone(timezone.utc)
    return dt.isoformat().replace("+00:00", "Z")


class CompositionBlueprint(BaseModel):
    genre: Genre
    bpm: int = Field(..., ge=40, le=240)
    energy: int = Field(..., ge=0, le=100)
    motif_type: MotifType
    motif_presence: int = Field(..., ge=0, le=100)
    motif_behavior: MotifBehavior
    harmony_mode: HarmonyMode
    harmony_complexity: int = Field(..., ge=0, le=100)
    bass_aggression: int = Field(..., ge=0, le=100)
    glitch_density: int = Field(..., ge=0, le=100)
    drum_intensity: int = Field(..., ge=0, le=100)
    atmosphere_depth: int = Field(..., ge=0, le=100)
    target_model: TargetModel = "suno"
    # WS2 (P6): optional, behavior-preserving defaults.
    musical_key: Optional[str] = None
    vocal_style: str = ""
    lyric_theme: str = ""
    negative_override: Optional[str] = None

    @field_validator("musical_key", mode="before")
    @classmethod
    def _v_musical_key(cls, v):
        return normalize_musical_key(v)

    @field_validator("vocal_style", "lyric_theme")
    @classmethod
    def _v_vocal_text(cls, v, info):
        # P29: trimmed; trims-to-empty is the absent state ""; length in code points.
        v = v.strip()
        limit = VOCAL_STYLE_MAX if info.field_name == "vocal_style" else LYRIC_THEME_MAX
        if len(v) > limit:
            raise ValueError(f"{info.field_name} exceeds {limit} characters")
        return v

    @field_validator("negative_override")
    @classmethod
    def _v_negative_override(cls, v):
        # P27: null (machine) | "" (none) | non-whitespace custom text, stored verbatim.
        if v is None or v == "":
            return v
        if not v.strip():
            raise ValueError("negative_override must not be whitespace-only; use \"\" for no negatives")
        if len(v) > NEGATIVE_OVERRIDE_MAX:
            raise ValueError(f"negative_override exceeds {NEGATIVE_OVERRIDE_MAX} characters")
        return v


class PresetBase(BaseModel):
    name: str
    bank: str = "BANK_A"
    blueprint: CompositionBlueprint


class PresetCreate(PresetBase):
    pass


class PresetResponse(PresetBase):
    model_config = ConfigDict(from_attributes=True)
    id: int
    created_at: datetime

    @field_serializer("created_at")
    def _ser_created_at(self, dt: datetime, _info):
        return iso_z(dt)


# --- Lifecycle: preview (non-persistent) ---
class PreviewRequest(CompositionBlueprint):
    client_revision: Optional[int] = None


class PreviewResponse(BaseModel):
    prompts: dict
    motif_block: str
    arrangement_timeline: list
    scores: dict
    recommendations: list
    # WS2 (P26/F4): the machine-derived negative prompt for this blueprint regardless
    # of negative mode, so the UI can make its one-time Custom prefill copy.
    machine_negative_prompt: str = ""
    client_revision: Optional[int] = None


# --- Lifecycle: save snapshot (server-authoritative, immutable) ---
class LineageInput(BaseModel):
    lineage_key: Optional[str] = None
    display_name: Optional[str] = None
    origin_type: OriginType = "custom"
    origin_ref: Optional[str] = None
    parent_snapshot_id: Optional[str] = None


class SnapshotSaveRequest(BaseModel):
    blueprint: CompositionBlueprint
    lineage: LineageInput


class SnapshotRecord(BaseModel):
    """Complete artifact contract (R40): identical for save response and detail."""
    snapshot_id: str
    lineage_key: str
    lineage_display: str
    version: int
    parent_snapshot_id: Optional[str] = None
    origin_type: Optional[str] = None
    origin_ref: Optional[str] = None
    blueprint: CompositionBlueprint
    prompts: dict
    scores: dict
    recommendations: list
    motif_block: str
    arrangement_timeline: list
    engine_version: Optional[str] = None
    artifacts_provenance: str
    created_at: datetime

    @field_serializer("created_at")
    def _ser_created_at(self, dt: datetime, _info):
        return iso_z(dt)


class SnapshotListItem(BaseModel):
    id: int
    snapshot_id: str
    lineage_key: Optional[str] = None
    lineage_name: str
    version: int
    parent_snapshot_id: Optional[str] = None
    blueprint: CompositionBlueprint
    overall_score: int
    engine_version: Optional[str] = None
    created_at: datetime

    @field_serializer("created_at")
    def _ser_created_at(self, dt: datetime, _info):
        return iso_z(dt)


class SnapshotPage(BaseModel):
    items: List[SnapshotListItem]
    total: int
    next_cursor: Optional[int] = None


# --- Comparison (unchanged behavior; retained for /api/compare) ---
class CompareRequest(BaseModel):
    blueprint_a: CompositionBlueprint
    blueprint_b: CompositionBlueprint
