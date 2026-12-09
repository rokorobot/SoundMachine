"""Arrangement engine (WS2 P12-P15).

Produces one ordered list of ArrangementSection dicts per blueprint. The same
list drives the visible Arrangement Timeline and the prompt sections (P8), so
the two can never disagree.

Each section keeps the WS1 timeline keys (``phase``, ``description``) so the
timeline panel renders WS2 output and stored WS1-era timelines alike, and adds
``role``, ``label`` and ``directives``.
"""
from typing import Any, Dict, List

# Per-genre phase templates (P13): (role, label, base_seconds_at_120bpm, energy_factor).
TEMPLATES = {
    "psycho_glitch_techno": [
        ("intro", "Intro", 30, 0.4),
        ("establish", "Establish Core", 45, 0.7),
        ("build", "Pressure Build", 40, 0.9),
        ("peak", "Mutation Peak", 60, 1.1),
        ("outro", "Outro / Residual Signal", 30, 0.3),
    ],
    "brutalist_techno": [
        ("intro", "Intro", 30, 0.5),
        ("establish", "Locked Groove", 50, 0.8),
        ("build", "Escalation", 40, 0.95),
        ("peak", "Noise Wall Peak", 60, 1.1),
        ("outro", "Outro", 25, 0.4),
    ],
    "coldwave": [
        ("intro", "Intro", 25, 0.4),
        ("verse", "Verse", 45, 0.7),
        ("chorus", "Chorus", 40, 1.0),
        ("bridge", "Bridge", 30, 0.6),
        ("outro", "Outro", 25, 0.3),
    ],
    "ambient": [
        ("swell", "Swell", 45, 0.3),
        ("drift", "Drift", 60, 0.6),
        ("bloom", "Bloom", 50, 0.8),
        ("dissolve", "Dissolve", 45, 0.2),
    ],
}

# Opening/closing roles share their arc behavior across genres.
_OPENING = {"intro", "swell"}
_CLOSING = {"outro", "dissolve"}
_PEAKS = {"peak", "chorus", "bloom"}
_RISING = {"build"}
_BREAKDOWN = {"bridge"}


def _glitch_directive(role: str, glitch: int):
    """P14: never emits glitch language when glitch_density < 20."""
    if glitch < 20:
        return "clean, artifact-free transitions" if role in _RISING | _PEAKS else None
    if role in _OPENING:
        return "faint digital artifacts hint at what is coming" if glitch >= 50 else None
    if role in _CLOSING:
        return "last glitch fragments scatter and fade" if glitch >= 50 else None
    if glitch < 50:
        return "sparse glitch accents punctuate the groove"
    if glitch < 80:
        return ("stutter-edits and micro-cuts intensify" if role in _RISING
                else "frequent stutter-edits and micro-cuts")
    return ("maximum glitch fragmentation" if role in _PEAKS
            else "glitch density climbing, stutter-edits everywhere")


def _drum_directive(role: str, drums: int, genre: str):
    """P14: never emits pounding/maxed drum language when drum_intensity < 20."""
    if drums < 20:
        if role in _OPENING or role in _CLOSING:
            return None
        return "percussion stays minimal or absent"
    if role in _OPENING:
        return "drums held back, only a muted pulse"
    if role in _CLOSING:
        return "rhythm elements drop out one by one"
    if role in _BREAKDOWN:
        return "drums pull back to a half-time pulse"
    if drums < 50:
        return "steady, restrained beat" if role not in _PEAKS else "beat locks in at full groove"
    if drums < 80:
        return ("drums thicken and push forward" if role in _RISING
                else "heavy drums drive the section")
    if role in _PEAKS:
        return "drum impact maxed, relentless kick pressure"
    if role in _RISING:
        return "drums escalating toward full impact"
    return "heavy, hard-hitting drums"


def _arc_directive(role: str, genre: str) -> str:
    """Role/genre narrative directive (parameter-independent phrasing)."""
    arcs = {
        "intro": "atmospheric layers initialize, slow swell",
        "establish": "core elements fade in, harmonic field established",
        "build": "filters rise, tension accumulates",
        "peak": "saturated peak, full mutation",
        "outro": "signal decays, reverb tails to silence",
        "verse": "cold, steady verse groove",
        "chorus": "chorus lift, brighter synths open up",
        "bridge": "stripped-back bridge, sparse retro synth breakdown",
        "swell": "slow organic swell out of silence",
        "drift": "formless drifting textures",
        "bloom": "harmonic bloom, layers open to full width",
        "dissolve": "everything dissolves into a long decay",
    }
    if genre == "brutalist_techno" and role == "establish":
        return "hypnotic locked loop, relentless repetition"
    if genre == "brutalist_techno" and role == "peak":
        return "escalating noise walls, maximum pressure"
    return arcs[role]


class ArrangementEngine:
    @staticmethod
    def generate_sections(genre: str, bpm: int, energy: int, glitch_density: int,
                          drum_intensity: int) -> List[Dict[str, Any]]:
        """Ordered, deterministic ArrangementSection list (P12). Time-code arithmetic
        is retained from WS1: base durations are scaled by 120/bpm."""
        factor = 120.0 / float(bpm)
        template = TEMPLATES.get(genre, TEMPLATES["psycho_glitch_techno"])
        sections = []
        current = 0
        for role, label, base_seconds, energy_factor in template:
            duration = int(base_seconds * factor)
            start_m, start_s = divmod(current, 60)
            end_m, end_s = divmod(current + duration, 60)
            directives = [d for d in (
                _arc_directive(role, genre),
                _drum_directive(role, drum_intensity, genre),
                _glitch_directive(role, glitch_density),
            ) if d]
            sections.append({
                "role": role,
                "label": label,
                "phase": label,  # WS1 timeline key, retained for the timeline panel
                "time_start": f"{start_m:02d}:{start_s:02d}",
                "time_end": f"{end_m:02d}:{end_s:02d}",
                "duration_seconds": duration,
                "energy_level": min(100, int(energy * energy_factor)),
                "directives": directives,
                "description": "; ".join(directives),  # WS1 timeline key
            })
            current += duration
        return sections
