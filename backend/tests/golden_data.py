"""Deterministic engine golden matrix (T1/T26).

Covers all four genres, the vocal-phrase and no-motif special cases, slider
boundaries, the WS2 operator prompt controls, and (W27) both members of every
P39 descriptor discrimination pair across the supported genres. The committed golden JSON is regenerated with build_goldens() and
must be re-committed (with a PIPELINE_VERSION bump) whenever engine output changes.
"""
from app.schemas import CompositionBlueprint
from app.snapshot_service import run_pipeline
from app.pipeline_version import PIPELINE_VERSION


def _bp(**over):
    base = dict(
        genre="psycho_glitch_techno", bpm=132, energy=90, motif_type="cathedral organ",
        motif_presence=50, motif_behavior="fragmenting", harmony_mode="minor",
        harmony_complexity=60, bass_aggression=80, glitch_density=95, drum_intensity=85,
        atmosphere_depth=40, target_model="suno",
    )
    base.update(over)
    return base


MATRIX = {
    "psycho_default": _bp(),
    "coldwave": _bp(genre="coldwave", bpm=110, glitch_density=15, motif_type="FM synth hook",
                    harmony_mode="phrygian", target_model="udio"),
    "brutalist": _bp(genre="brutalist_techno", bpm=135, bass_aggression=95, drum_intensity=95,
                     motif_type="bass motif", harmony_mode="chromatic"),
    "ambient": _bp(genre="ambient", bpm=75, energy=20, drum_intensity=5, glitch_density=10,
                   motif_type="choir pad", motif_behavior="soaring", atmosphere_depth=95, target_model="udio"),
    "vocal_phrase": _bp(genre="coldwave", bpm=110, glitch_density=50, motif_type="vocal phrase",
                        motif_behavior="soaring"),
    "no_motif": _bp(motif_type="no motif", motif_presence=0),
    "min_boundary": _bp(genre="ambient", bpm=40, energy=0, motif_presence=0, harmony_complexity=0,
                        bass_aggression=0, glitch_density=0, drum_intensity=0, atmosphere_depth=0,
                        motif_type="no motif"),
    "max_boundary": _bp(bpm=240, energy=100, motif_presence=100, harmony_complexity=100,
                        bass_aggression=100, glitch_density=100, drum_intensity=100, atmosphere_depth=100),
    # --- WS2 operator prompt controls ---
    "key_compatible": _bp(musical_key="F minor"),
    "key_mismatch": _bp(genre="coldwave", bpm=110, glitch_density=15, musical_key="C major"),
    "vocal_by_operator": _bp(genre="coldwave", bpm=110, glitch_density=15,
                             vocal_style="cold spoken-word female vocal", lyric_theme="a city after the power fails"),
    "vocal_phrase_theme": _bp(genre="coldwave", bpm=110, glitch_density=50, motif_type="vocal phrase",
                              motif_behavior="soaring", lyric_theme="static between radio stations",
                              target_model="udio"),
    "negatives_none": _bp(negative_override=""),
    "negatives_custom": _bp(negative_override="acoustic guitar, -trumpet, happy pop"),
}

# W27: both members of each fixed P39 pair, spread across the supported genres.
_PAIRS = {
    "energy": (61, 84), "bass_aggression": (30, 55), "glitch_density": (25, 45),
    "drum_intensity": (55, 75), "atmosphere_depth": (55, 75), "harmony_complexity": (45, 70),
}
_PAIR_GENRES = {
    "psycho_glitch_techno": dict(genre="psycho_glitch_techno", bpm=132),
    "coldwave": dict(genre="coldwave", bpm=110, glitch_density=15),
    "brutalist_techno": dict(genre="brutalist_techno", bpm=135),
    "ambient": dict(genre="ambient", bpm=75, energy=20, drum_intensity=5, glitch_density=10),
}
for _dim, (_lo, _hi) in _PAIRS.items():
    for _g, _base in _PAIR_GENRES.items():
        for _tag, _v in (("lo", _lo), ("hi", _hi)):
            MATRIX[f"pair_{_dim}_{_tag}_{_g}"] = _bp(**{**_base, _dim: _v})


def build_case(blueprint_dict):
    art = run_pipeline(CompositionBlueprint(**blueprint_dict))
    return {k: art[k] for k in ("prompts", "scores", "recommendations", "motif_block",
                                "arrangement_timeline", "machine_negative_prompt")}


def build_goldens():
    return {
        "pipeline_version": PIPELINE_VERSION,
        "cases": {name: build_case(bp) for name, bp in MATRIX.items()},
    }
