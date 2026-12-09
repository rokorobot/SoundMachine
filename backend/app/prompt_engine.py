"""WS2 Prompt Intelligence: unified PromptPlan + per-platform renderers.

``build_plan`` is a pure function of the blueprint (P5); renderers are pure
functions of the plan. The plan is internal and never persisted (P11).

Evidence convention (P21/C3): every platform-specific choice below is tagged
either with a contract §24 evidence id (S1-S4, U1-U4) or as deliberate
SoundMachina design. Nothing here asserts undocumented platform behavior, and
no platform character limit is enforced anywhere (P7/P37).
"""
from app.composition_engine import CompositionEngine
from app.motif_engine import MotifEngine, has_motif
from app.arrangement_engine import ArrangementEngine
from app.pipeline_version import PIPELINE_VERSION

GENRE_LABELS = {
    "psycho_glitch_techno": "psycho glitch techno",
    "coldwave": "coldwave",
    "brutalist_techno": "brutalist techno",
    "ambient": "ambient",
}

VOCAL_MOTIF = "vocal phrase"
DEFAULT_VOCAL_MOTIF_DIRECTION = "processed, chopped vocal delivery, fragmented and mostly wordless"

# U4: Udio's documented guidance tags. Roles without a documented tag render as
# plain bracketed labels (deliberate design, P23). The mapping of opening/closing
# roles (swell/dissolve) onto [Intro]/[Outro] and peaks onto [Drop] is our design
# choice; adherence is advisory per U4.
UDIO_ROLE_TAGS = {
    "intro": "Intro",
    "swell": "Intro",
    "verse": "Verse",
    "chorus": "Chorus",
    "bridge": "Bridge",
    "peak": "Drop",
    "outro": "Outro",
    "dissolve": "Outro",
}
# U4: vocal-style keywords that map onto documented guidance tags (P31).
UDIO_VOCAL_TAGS = [("spoken", "Spoken Word"), ("choir", "Choir")]


def vocal_applicable(bp) -> bool:
    """P30 (F1): vocal direction applies when the motif is a vocal phrase, or the
    operator explicitly supplied vocal_style or lyric_theme (already trimmed)."""
    return bp.motif_type == VOCAL_MOTIF or bool(bp.vocal_style) or bool(bp.lyric_theme)


def vocal_by_operator(bp) -> bool:
    """P30: operator input activated vocal direction despite a non-vocal motif."""
    return bp.motif_type != VOCAL_MOTIF and (bool(bp.vocal_style) or bool(bp.lyric_theme))


def negative_mode(bp) -> str:
    """P25: tri-state negative_override -> machine | none | custom."""
    if bp.negative_override is None:
        return "machine"
    if bp.negative_override == "":
        return "none"
    return "custom"


def machine_negative_items(bp) -> list:
    """Machine-mode negative derivation (rules carried from WS1), made vocal-aware
    per P30: no vocal exclusions whenever vocal direction is applicable."""
    items = []
    if not vocal_applicable(bp):
        items += ["vocals", "singing"]
    if bp.glitch_density < 20:
        items += ["glitch", "noise"]
    return items


def _head(phrase: str) -> str:
    return phrase.split(",")[0].strip()


def build_plan(bp) -> dict:
    """Pure, deterministic PromptPlan (P10)."""
    c = CompositionEngine.process(bp)
    applicable = vocal_applicable(bp)

    vocal_line = None
    theme_line = None
    if applicable:
        if bp.vocal_style:
            vocal_line = bp.vocal_style
        elif bp.motif_type == VOCAL_MOTIF:
            vocal_line = DEFAULT_VOCAL_MOTIF_DIRECTION
        if bp.lyric_theme:
            theme_line = bp.lyric_theme  # strictly lyrical (P30/W9d)

    descriptors = [
        c["bpm_description"],
        c["energy_description"],
        c["drum_description"],
        c["bass_description"],
        c["glitch_description"],
        c["atmosphere_description"],
        c["harmony_description"],
    ]
    genre_label = GENRE_LABELS.get(bp.genre, bp.genre.replace("_", " "))
    voice = "vocal-led" if applicable else "instrumental"
    narrative = (
        f"{genre_label[0].upper()}{genre_label[1:]} at {bp.bpm} BPM, {voice}. "
        f"Tempo feel: {c['bpm_description']}. Energy: {c['energy_description']}. "
        f"Rhythm: {c['drum_description']}. Low end: {c['bass_description']}. "
        f"Texture: {c['glitch_description']}. Space: {c['atmosphere_description']}. "
        f"Harmony: {c['harmony_description']}. Arrangement: {c['structure_description']}."
    )

    mode = negative_mode(bp)
    machine_items = machine_negative_items(bp)
    if mode == "machine":
        items = machine_items
    elif mode == "none":
        items = []
    else:
        items = [bp.negative_override]  # operator-owned, verbatim (P25/P26)

    return {
        "identity": {
            "motif_line": MotifEngine.identity_line(
                bp.motif_type, bp.motif_presence, bp.motif_behavior, bp.harmony_mode),
            "key_line": bp.musical_key,
            "vocal_line": vocal_line,
            "theme_line": theme_line,
        },
        "style": {
            "genre_label": genre_label,
            "bpm": bp.bpm,
            "vocal": applicable,
            "has_motif": has_motif(bp.motif_type, bp.motif_presence),
            "motif_type": bp.motif_type,
            "descriptors": descriptors,
            "narrative": narrative,
            "compact_tags": _compact_tags(bp, genre_label, applicable),
        },
        "sections": ArrangementEngine.generate_sections(
            bp.genre, bp.bpm, bp.energy, bp.glitch_density, bp.drum_intensity),
        "negatives": {"mode": mode, "items": items, "machine_items": machine_items},
        "meta": {"pipeline_version": PIPELINE_VERSION},
    }


def _compact_tags(bp, genre_label, applicable):
    tags = [genre_label, f"{bp.bpm}bpm", "vocals" if applicable else "instrumental"]
    if has_motif(bp.motif_type, bp.motif_presence):
        tags.append(bp.motif_type)
    if bp.glitch_density > 60:
        tags.append("glitch")
    if bp.bass_aggression > 60:
        tags.append("heavy bass")
    if bp.atmosphere_depth > 60:
        tags.append("atmospheric")
    return tags


def _render_negatives(plan) -> str:
    """Machine items comma-joined (S2/S3, U3: element lists); none -> "" (P25);
    custom -> operator text verbatim (P25/W8c)."""
    neg = plan["negatives"]
    if neg["mode"] == "custom":
        return neg["items"][0]
    return ", ".join(neg["items"])


def _identity_lines(plan, include_theme: bool) -> list:
    ident = plan["identity"]
    lines = [f"[Core Musical Identity: {ident['motif_line']}]"]
    if ident["key_line"]:
        lines.append(f"[Key: {ident['key_line']}]")
    if ident["vocal_line"]:
        lines.append(f"[Vocal Direction: {ident['vocal_line']}]")
    if include_theme and ident["theme_line"]:
        lines.append(f"[Lyrical Theme: {ident['theme_line']}]")
    return lines


def render_suno(plan) -> dict:
    # S1: style field carries a detailed conversational style description; a
    # compact descriptor list is appended (P18). No length cap (P7).
    style = plan["style"]
    style_tags = f"{style['narrative']} Tags: {', '.join(style['compact_tags'])}."

    # S4: extra context goes in the Lyrics box. Suno's bracket vocabulary is not
    # officially itemized, so section markers are our own plain labels and all
    # directions are bracketed so they are not read as lyrics (deliberate design).
    blocks = ["\n".join(_identity_lines(plan, include_theme=True))]
    for sec in plan["sections"]:
        blocks.append(f"[{sec['label']}]\n[{'; '.join(sec['directives'])}]")
    return {
        "style_tags": style_tags,
        "prompt_body": "\n\n".join(blocks),
        "negative_prompt": _render_negatives(plan),
    }


def render_udio(plan) -> dict:
    # U1/U2: free-form topic text + comma-separated genre/mood/instrument tags.
    style = plan["style"]
    ident = plan["identity"]
    if ident["theme_line"]:
        topic = f"A song about {ident['theme_line']}"  # U1 "A song about ..." (P31)
    elif style["vocal"]:
        topic = "A vocal track"
    else:
        topic = "An instrumental track"
    d = style["descriptors"]  # [bpm, energy, drums, bass, glitch, atmosphere, harmony]
    tags = [topic, style["genre_label"], "electronic", f"{style['bpm']} bpm",
            _head(d[1]), _head(d[2]), _head(d[3]), _head(d[5])]
    if style["has_motif"]:
        tags.append(style["motif_type"])
    if ident["theme_line"]:
        tags.append("vocals")
    if "glitch" in style["compact_tags"]:
        tags += ["idm", "glitch"]

    # Identity block uses plain bracketed labels (deliberate design); lyric_theme
    # is carried by the topic text instead (P31).
    lines = _identity_lines(plan, include_theme=False)
    vocal_line = (ident["vocal_line"] or "").lower()
    for keyword, tag in UDIO_VOCAL_TAGS:
        if keyword in vocal_line:
            lines.append(f"[{tag}]")  # U4 documented tag
    blocks = ["\n".join(lines)]
    for sec in plan["sections"]:
        tag = UDIO_ROLE_TAGS.get(sec["role"], sec["label"])  # U4 where mapped, else plain label
        blocks.append(f"[{tag}]\n[{'; '.join(sec['directives'])}]")
    return {
        "tags": ", ".join(tags),
        "prompt_body": "\n\n".join(blocks),
        "negative_prompt": _render_negatives(plan),  # U3: Style Reduction element list
    }


class PromptEngine:
    @staticmethod
    def build_plan(bp) -> dict:
        return build_plan(bp)

    @staticmethod
    def render(plan, target_model: str = "suno") -> dict:
        return {"suno": render_suno(plan), "udio": render_udio(plan), "active_target": target_model}

    @classmethod
    def generate(cls, bp) -> dict:
        """Blueprint -> {suno, udio, active_target}."""
        return cls.render(build_plan(bp), bp.target_model)
