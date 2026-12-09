INSTRUMENT_DESCRIPTORS = {
    "cathedral organ": "cold cathedral organ motif",
    "synth piano": "glassy synth piano motif",
    "FM synth hook": "metallic FM synth hook motif",
    "electric guitar riff": "gritty electric guitar riff",
    "vocal phrase": "processed vocal phrase motif",
    "bass motif": "distorted analog bass motif",
    "bell motif": "crystalline chime bell motif",
    "choir pad": "ethereal choir pad motif",
}


def has_motif(motif_type: str, presence: int) -> bool:
    return not (motif_type == "no motif" or presence == 0)


class MotifEngine:
    @staticmethod
    def generate_block(motif_type: str, presence: int, behavior: str, harmony_mode: str) -> str:
        """
        Creates a structured "Core Musical Identity Block" separate from style tags.
        """
        parts = MotifEngine.identity_parts(motif_type, presence, behavior, harmony_mode)
        return "[Core Musical Identity:\n" + ",\n".join(parts) + "]"

    @staticmethod
    def identity_line(motif_type: str, presence: int, behavior: str, harmony_mode: str) -> str:
        """WS2 (P4/P10): the single-line motif identity statement used once per prompt body."""
        return ", ".join(MotifEngine.identity_parts(motif_type, presence, behavior, harmony_mode))

    @staticmethod
    def identity_parts(motif_type: str, presence: int, behavior: str, harmony_mode: str) -> list:
        if not has_motif(motif_type, presence):
            return [
                "no primary melodic motif",
                "focus strictly on micro-rhythm and texture",
                "drones and atmospheric tension serve as structural glue",
            ]

        # 1. Base instrument adjective
        instrument = INSTRUMENT_DESCRIPTORS.get(motif_type, f"custom {motif_type} motif")

        # 2. Harmony key phrase
        harmony_descriptors = {
            "minor": "minor-key obsessive 4-bar phrase",
            "major": "major-key bright diatonic 4-bar phrase",
            "phrygian": "phrygian-mode tense eastern-flavored 4-bar phrase",
            "chromatic": "chromatic-mode dissonant complex 2-bar phrase",
            "dorian": "dorian-mode retro-melancholic 4-bar phrase"
        }
        harmony_phrase = harmony_descriptors.get(harmony_mode, f"{harmony_mode}-mode melodic phrase")

        # 3. Behavior translation
        behavior_descriptors = {
            "fragmenting": "gradually fragmented by glitch processing",
            "repeating": "hypnotically repeating in tight loops",
            "soaring": "soaring dynamically over the rhythm track",
            "staccato": "broken into sharp staccato stabs",
            "ascending": "escalating in pitch and pressure"
        }
        behavior_phrase = behavior_descriptors.get(behavior, f"characterized by {behavior} motions")

        # 4. Presence modifiers
        if presence > 80:
            presence_phrase = "highly dominant, front-and-center in the mix, overriding background signals"
            role_phrase = "serves as the absolute structural anchor of the entire composition"
        elif presence > 40:
            presence_phrase = "reintroduced after each structural breakdown or hard reset"
            role_phrase = "serves as the emotional anchor inside the industrial chaos"
        else:
            presence_phrase = "ghostly sub-level presence drifting behind main mix elements"
            role_phrase = "serves as a faint memory cell popping up occasionally"

        return [instrument, harmony_phrase, behavior_phrase, presence_phrase, role_phrase]
