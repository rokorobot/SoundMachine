from app.schemas import CompositionBlueprint

# WS2 (P39): finer deterministic bands for the six numeric dimensions. Each band
# is a distinct descriptive phrase (never raw slider numbers). The fixed WS1
# discrimination pairs (energy 61/84, bass 30/55, glitch 25/45, drums 55/75,
# atmosphere 55/75, harmony complexity 45/70) fall into different bands.

def _band(value, bands):
    """bands: ordered [(upper_exclusive, phrase), ...]; last entry's bound is ignored."""
    for upper, phrase in bands[:-1]:
        if value < upper:
            return phrase
    return bands[-1][1]


ENERGY_BANDS = [
    (15, "near-still, hushed, barely moving"),
    (30, "calm, relaxed, subdued low energy"),
    (45, "gentle moderate energy, unhurried pulse"),
    (60, "moderate energy, steady pulse, solid groove"),
    (72, "high energy, driving rhythm, confident momentum"),
    (85, "very high energy, surging rhythm, intense forward pressure"),
    (95, "extreme energy, explosive impact, relentless power"),
    (None, "maximum intensity, total overdrive, unrelenting peak energy"),
]

BASS_BANDS = [
    (12, "soft rounded sub-bass, clean deep low-end"),
    (25, "smooth deep sub-bass, firm clean low-end"),
    (42, "warm analog bassline, rounded supportive low-end"),
    (60, "warm analog bassline with a gritty edge, punchy low-end drive"),
    (72, "heavy driving bass, saturated low-end"),
    (85, "heavy gritty bass, hard-clipped saturated low-end"),
    (95, "brutal distorted industrial bassline, punishing low-end"),
    (None, "overdriven, shredded industrial bass wall, maximum low-end aggression"),
]

GLITCH_BANDS = [
    (10, "pristine, clean digital production"),
    (20, "clean production, polished digital signals"),
    (35, "sparse glitch accents, occasional clicks and pops"),
    (50, "noticeable glitch textures, regular click-and-pop details, brief stutters"),
    (65, "dense glitch aesthetics, frequent micro-stutters"),
    (80, "heavy glitch processing, constant stutter-edits and tape stops"),
    (92, "chaotic digital fragmentation, severe glitching, granular degradation"),
    (None, "total granular disintegration, relentless stutter spray"),
]

DRUM_BANDS = [
    (10, "near-absent percussion, faint textural clicks"),
    (20, "minimalist sparse percussion, occasional soft kick"),
    (35, "light electronic beat, restrained kick and hats"),
    (50, "steady electronic beat, clean kick-snare pattern, driving hi-hats"),
    (65, "heavy drums, syncopated percussion, firm punchy kick"),
    (80, "pounding heavy drums, aggressive syncopated percussion, metallic snares"),
    (92, "punishing industrial drums, hyper-compressed kicks, dense breakbeats"),
    (None, "overwhelming rhythmic barrage, blast-beat intensity, relentless percussion"),
]

ATMOSPHERE_BANDS = [
    (10, "bone-dry production, no reverb, fully upfront"),
    (20, "dry close-mic production, minimal spatial treatment"),
    (35, "modest spatial depth, small-room ambience"),
    (50, "natural room reverb, warm spatial depth"),
    (65, "wide atmospheric space, lush pads, gentle echoes"),
    (80, "vast atmospheric depths, deep reverb pads, long sweeping echoes"),
    (92, "cavernous reverbs, long decay tails, immersive drone backdrops"),
    (None, "infinite cosmic reverb, endless decay, immense wall of sound"),
]

# Harmony keeps WS1's inclusive-upper boundaries (<=40, <=75) and splits within them.
HARMONY_BANDS = [
    (16, "sparse single-line"),
    (26, "simple minimalist"),
    (41, "simple, occasionally added-tone"),
    (56, "layered, rich"),
    (76, "dense extended-chord, lush voiced"),
    (89, "highly complex, intricate"),
    (None, "avant-garde, dissonant clustered"),
]


def analyze_bpm(bpm: int) -> str:
    if bpm < 90:
        return "downtempo, slow-paced"
    elif bpm < 120:
        return "midtempo, steady groove"
    elif bpm < 140:
        return "uptempo, fast-paced, high-speed energy"
    else:
        return "hyper-tempo, frenetic speed, breakneck pace"


def analyze_energy(energy: int) -> str:
    return _band(energy, ENERGY_BANDS)


def analyze_motif(motif_type: str, presence: int, behavior: str) -> str:
    if motif_type == "no motif" or presence == 0:
        return "no primary melodic theme, textured sound design focus"
    
    presence_word = "subtle"
    if presence > 75:
        presence_word = "dominant, front-and-center"
    elif presence > 40:
        presence_word = "clear, prominent"
        
    return f"{presence_word} {behavior} {motif_type} motif"

def analyze_harmony(mode: str, complexity: int) -> str:
    return f"{_band(complexity, HARMONY_BANDS)} harmonies in a {mode} scale"


def analyze_bass(aggression: int) -> str:
    return _band(aggression, BASS_BANDS)


def analyze_glitch(density: int) -> str:
    return _band(density, GLITCH_BANDS)


def analyze_drums(intensity: int) -> str:
    return _band(intensity, DRUM_BANDS)


def analyze_atmosphere(depth: int) -> str:
    return _band(depth, ATMOSPHERE_BANDS)


class CompositionEngine:
    @staticmethod
    def process(blueprint: CompositionBlueprint) -> dict:
        """
        Creates an augmented, rich internal representation of the track
        from the flat user controls.
        """
        # Formulate descriptions deterministically
        bpm_desc = analyze_bpm(blueprint.bpm)
        energy_desc = analyze_energy(blueprint.energy)
        motif_desc = analyze_motif(blueprint.motif_type, blueprint.motif_presence, blueprint.motif_behavior)
        harmony_desc = analyze_harmony(blueprint.harmony_mode, blueprint.harmony_complexity)
        bass_desc = analyze_bass(blueprint.bass_aggression)
        glitch_desc = analyze_glitch(blueprint.glitch_density)
        drum_desc = analyze_drums(blueprint.drum_intensity)
        atmosphere_desc = analyze_atmosphere(blueprint.atmosphere_depth)

        # Structure mapping based on energy and genre
        structure_desc = "standard dynamic build-up and release"
        if blueprint.genre == "psycho_glitch_techno":
            structure_desc = "fragmented anti-drop structure, unexpected jump cuts, micro-breakdowns"
        elif blueprint.genre == "brutalist_techno":
            structure_desc = "relentless linear repetition, hypnotic loops, escalating noise walls"
        elif blueprint.genre == "ambient":
            structure_desc = "no drum drops, slow organic swell, formless soundscapes"
        elif blueprint.genre == "coldwave":
            structure_desc = "verse-chorus division, retro synth breakdowns, sudden cold endings"

        return {
            "bpm_label": f"{blueprint.bpm} BPM",
            "bpm_description": bpm_desc,
            "energy_description": energy_desc,
            "motif_description": motif_desc,
            "harmony_description": harmony_desc,
            "bass_description": bass_desc,
            "glitch_description": glitch_desc,
            "drum_description": drum_desc,
            "atmosphere_description": atmosphere_desc,
            "structure_description": structure_desc,
            "raw_blueprint": blueprint.model_dump()
        }
