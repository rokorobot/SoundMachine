"""WS2 Prompt Intelligence executable matrix (contract §20).

Backend rows: W1-W9, W11-W15, W17-W28. W10 and W16a-e (dirtiness and negative
mode transitions) are frontend store tests; W7 has a twin on the frontend side.
"""
import json
import sqlite3
from pathlib import Path

import pytest
from pydantic import BaseModel, Field, ValidationError

from app.schemas import CompositionBlueprint, MUSICAL_KEYS
from app.lineage import BLUEPRINT_FIELDS, canonical_key
from app.prompt_engine import PromptEngine, build_plan, UDIO_ROLE_TAGS
from app.motif_engine import INSTRUMENT_DESCRIPTORS
from app.arrangement_engine import TEMPLATES
from app.snapshot_service import run_pipeline
from app import composition_engine as ce
from app.migrations import CURRENT_SCHEMA_VERSION
from app.seed import DEFAULT_PRESETS
from tests.fixtures import build_legacy_db, LEGACY_BLUEPRINT
from tests.helpers import a_blueprint, row_counts, save_payload

ROOT = Path(__file__).resolve().parents[2]
GENRES = ["psycho_glitch_techno", "coldwave", "brutalist_techno", "ambient"]
MOTIFS = list(INSTRUMENT_DESCRIPTORS)
WS2_DEFAULTS = {"musical_key": None, "vocal_style": "", "lyric_theme": "", "negative_override": None}


def bp(**over):
    return CompositionBlueprint(**a_blueprint(**over))


def run(**over):
    return run_pipeline(bp(**over))


def codes(art):
    return [r["code"] for r in art["recommendations"]]


def bodies(art):
    return [art["prompts"]["suno"]["prompt_body"], art["prompts"]["udio"]["prompt_body"]]


def section_markers(body):
    """Bracketed single-token section markers (lines that are only '[Label]')."""
    return [ln[1:-1] for ln in body.splitlines()
            if ln.startswith("[") and ln.endswith("]") and ":" not in ln and ";" not in ln
            and ln[1:-1] in _ALL_LABELS]


_ALL_LABELS = {lbl for t in TEMPLATES.values() for (_, lbl, _, _) in t} | set(UDIO_ROLE_TAGS.values())


# --- W1: determinism ---

def test_w1_plan_and_render_deterministic():
    for g in GENRES:
        b = bp(genre=g, musical_key="D minor", vocal_style="whispered", negative_override="x")
        assert build_plan(b) == build_plan(b)
        assert run_pipeline(b) == run_pipeline(b)


# --- W2: motif identity exactly once per body ---

@pytest.mark.parametrize("genre", GENRES)
@pytest.mark.parametrize("motif", MOTIFS)
def test_w2_motif_once_per_body(genre, motif):
    art = run(genre=genre, motif_type=motif, motif_presence=60)
    for body in bodies(art):
        assert body.count("Core Musical Identity") == 1
        assert body.count(INSTRUMENT_DESCRIPTORS[motif]) == 1
        assert body.count(motif) == 1


def test_w2_no_motif_once_per_body():
    art = run(motif_type="no motif", motif_presence=0)
    for body in bodies(art):
        assert body.count("no primary melodic motif") == 1


# --- W3: evidence-backed structural divergence ---

def test_w3_suno_narrative_vs_udio_topic_tags():
    art = run()
    suno, udio = art["prompts"]["suno"], art["prompts"]["udio"]
    # Suno: conversational sentences (S1) + appended compact list.
    assert suno["style_tags"].startswith("Psycho glitch techno at 132 BPM")
    assert ". Rhythm: " in suno["style_tags"] and "Tags: " in suno["style_tags"]
    # Udio: topic text first, then comma tags (U1).
    first, *rest = udio["tags"].split(", ")
    assert first == "An instrumental track" and "psycho glitch techno" in rest
    assert "Rhythm:" not in udio["tags"]


@pytest.mark.parametrize("genre", GENRES)
def test_w3_udio_uses_documented_tag_where_mapped(genre):
    art = run(genre=genre)
    udio_markers = section_markers(art["prompts"]["udio"]["prompt_body"])
    for (role, label, _, _), marker in zip(TEMPLATES[genre], udio_markers):
        if role in UDIO_ROLE_TAGS:
            assert marker == UDIO_ROLE_TAGS[role]
        else:
            assert marker == label  # plain label, never an invented tag
    documented = {"Intro", "Verse", "Chorus", "Bridge", "Outro", "Instrumental Break", "Drop", "Solo",
                  "Ensemble", "Choir", "Spoken Word"}
    assert set(UDIO_ROLE_TAGS.values()) <= documented


# --- W4: arrangement parameter sensitivity ---

def test_w4_genre_changes_template():
    roles = {g: [s["role"] for s in run(genre=g)["arrangement_timeline"]] for g in GENRES}
    assert roles["ambient"] == ["swell", "drift", "bloom", "dissolve"]
    assert "peak" not in roles["ambient"] and "build" not in roles["ambient"]
    assert len({tuple(r) for r in roles.values()}) >= 3
    labels = [s["label"] for s in run(genre="ambient")["arrangement_timeline"]]
    assert "Pressure Build" not in labels and "Mutation Peak" not in labels


def test_w4_glitch_and_drums_change_directives():
    def directives(**o):
        return [s["directives"] for s in run(**o)["arrangement_timeline"]]
    assert directives(glitch_density=10) != directives(glitch_density=90)
    assert directives(drum_intensity=10) != directives(drum_intensity=90)


# --- W5: timeline and prompt sections share one ordered list ---

@pytest.mark.parametrize("genre", GENRES)
def test_w5_timeline_matches_prompt_sections(genre):
    art = run(genre=genre)
    timeline = art["arrangement_timeline"]
    assert section_markers(art["prompts"]["suno"]["prompt_body"]) == [s["label"] for s in timeline]
    assert section_markers(art["prompts"]["udio"]["prompt_body"]) == [
        UDIO_ROLE_TAGS.get(s["role"], s["label"]) for s in timeline]
    for s in timeline:
        assert f"[{'; '.join(s['directives'])}]" in art["prompts"]["suno"]["prompt_body"]
        assert s["phase"] == s["label"] and s["description"] == "; ".join(s["directives"])


# --- W6 / W21: legacy blueprints and legacy requests parse with defaults ---

def test_w6_legacy_and_seed_blueprints_parse_with_defaults(tmp_path):
    db = tmp_path / "legacy.db"
    build_legacy_db(db)
    con = sqlite3.connect(str(db))
    try:
        blobs = [r[0] for r in con.execute("SELECT blueprint_json FROM presets UNION ALL "
                                           "SELECT blueprint_json FROM blueprint_snapshots")]
    finally:
        con.close()
    blobs += [json.dumps(p["blueprint"]) for p in DEFAULT_PRESETS]
    for blob in blobs:
        parsed = CompositionBlueprint(**json.loads(blob))
        for k, v in WS2_DEFAULTS.items():
            assert getattr(parsed, k) == v
        # P44: canonical key stable across parses.
        again = CompositionBlueprint(**json.loads(json.dumps(parsed.model_dump())))
        assert canonical_key(parsed) == canonical_key(again)


def test_w21_legacy_request_full_pipeline(client):
    legacy = dict(LEGACY_BLUEPRINT)
    assert not set(WS2_DEFAULTS) & set(legacy)
    r = client.post("/api/preview", json=legacy)
    assert r.status_code == 200
    r = client.post("/api/snapshots", json=save_payload(legacy))
    assert r.status_code == 200
    for k, v in WS2_DEFAULTS.items():
        assert r.json()["blueprint"][k] == v


# --- W7: canonical field lockstep (shared fixture) ---

def test_w7_backend_fields_match_shared_fixture():
    shared = json.loads((ROOT / "shared" / "blueprint_fields.json").read_text(encoding="utf-8"))
    assert BLUEPRINT_FIELDS == shared["fields"]
    assert len(BLUEPRINT_FIELDS) == 17
    assert BLUEPRINT_FIELDS[-4:] == ["musical_key", "vocal_style", "lyric_theme", "negative_override"]
    assert set(BLUEPRINT_FIELDS) == set(CompositionBlueprint.model_fields)


# --- W8: negative-control semantics ---

def test_w8a_null_is_deterministic_machine_mode():
    art = run(negative_override=None)
    assert art["prompts"]["suno"]["negative_prompt"] == "vocals, singing"
    assert art["prompts"]["udio"]["negative_prompt"] == "vocals, singing"
    assert art["machine_negative_prompt"] == "vocals, singing"
    low_glitch = run(glitch_density=10)
    assert low_glitch["prompts"]["suno"]["negative_prompt"] == "vocals, singing, glitch, noise"


def test_w8b_empty_string_renders_no_negatives():
    art = run(negative_override="", glitch_density=10)
    assert art["prompts"]["suno"]["negative_prompt"] == ""
    assert art["prompts"]["udio"]["negative_prompt"] == ""
    # The machine default is still reported for the UI's Custom prefill.
    assert art["machine_negative_prompt"] == "vocals, singing, glitch, noise"


def test_w8c_custom_text_verbatim():
    text = "  Acoustic guitar,  -trumpet\nHAPPY pop ✨ "
    art = run(negative_override=text)
    assert art["prompts"]["suno"]["negative_prompt"] == text
    assert art["prompts"]["udio"]["negative_prompt"] == text


def test_w8d_omitted_equals_explicit_null():
    omitted = a_blueprint()
    explicit = a_blueprint(**WS2_DEFAULTS)
    assert run_pipeline(CompositionBlueprint(**omitted)) == run_pipeline(CompositionBlueprint(**explicit))


def _forge_ws1_snapshot(client):
    """Save a snapshot, then rewrite its history row to look exactly like a WS1-era
    stored artifact set (engine 1.0.0-ws1, WS1 prompt text)."""
    rec = client.post("/api/snapshots", json=save_payload(a_blueprint())).json()
    ws1_prompts = {
        "suno": {"style_tags": "psycho glitch techno, 132bpm, instrumental, glitch, heavy bass",
                 "prompt_body": "[Core Musical Identity:\nold]\n\n[Intro]\n[End]",
                 "negative_prompt": "vocals, singing"},
        "udio": {"tags": "psycho glitch techno, electronic", "prompt_body": "[Instrumental Intro - x]",
                 "negative_prompt": "vocals, voice, singing"},
        "active_target": "suno",
    }
    artifacts = {"motif_block": "WS1 MOTIF", "arrangement_timeline": [{"phase": "Intro", "description": "old"}],
                 "recommendations": [{"code": "WS1_REC"}]}
    con = sqlite3.connect(str(client.db_path))
    try:
        con.execute("UPDATE generation_history SET prompts_json=?, artifacts_json=?, engine_version=? "
                    "WHERE snapshot_id=?", (json.dumps(ws1_prompts), json.dumps(artifacts), "1.0.0-ws1",
                                            rec["snapshot_id"]))
        con.commit()
    finally:
        con.close()
    return rec["snapshot_id"], ws1_prompts, artifacts


# W8e + W11: WS1-era snapshots restore verbatim, never re-rendered.
def test_w8e_w11_ws1_snapshot_restores_verbatim(client):
    sid, ws1_prompts, artifacts = _forge_ws1_snapshot(client)
    got = client.get(f"/api/snapshots/{sid}").json()
    assert got["prompts"] == ws1_prompts
    assert got["prompts"]["suno"]["negative_prompt"] == "vocals, singing"
    assert got["motif_block"] == "WS1 MOTIF"
    assert got["arrangement_timeline"] == artifacts["arrangement_timeline"]
    assert got["engine_version"] == "1.0.0-ws1"
    assert got["artifacts_provenance"] == "STORED"


# --- W9: vocal applicability ---

def test_w9a_vocal_motif_renders_vocal_identity():
    art = run(motif_type="vocal phrase")
    for body in bodies(art):
        assert "[Vocal Direction: " in body
    assert "VOCAL_DIRECTION_BY_OPERATOR" not in codes(art)


def test_w9b_operator_vocal_on_non_vocal_motif():
    for over in ({"vocal_style": "breathy alto"}, {"lyric_theme": "rust and neon"}):
        art = run(motif_type="cathedral organ", glitch_density=10, **over)
        assert "VOCAL_DIRECTION_BY_OPERATOR" in codes(art)
        suno = art["prompts"]["suno"]
        assert "Vocal Direction" in suno["prompt_body"] or "Lyrical Theme" in suno["prompt_body"]
        assert "vocal-led" in suno["style_tags"]
        for neg in (suno["negative_prompt"], art["prompts"]["udio"]["negative_prompt"],
                    art["machine_negative_prompt"]):
            assert "vocal" not in neg and "singing" not in neg
        assert "VOCAL_LEAKAGE_RISK" not in codes(art)


def test_w9c_no_phantom_vocal_direction():
    b = bp(motif_type="cathedral organ")
    plan = build_plan(b)
    assert plan["identity"]["vocal_line"] is None and plan["identity"]["theme_line"] is None
    assert plan["style"]["vocal"] is False
    art = run_pipeline(b)
    for body in bodies(art):
        assert "Vocal Direction" not in body and "Lyrical Theme" not in body
    assert "A song about" not in art["prompts"]["udio"]["tags"]


def test_w9d_lyric_theme_only_as_lyrical_direction():
    theme = "a lighthouse keeper's last night"
    art = run(motif_type="vocal phrase", lyric_theme=theme)
    assert f"[Lyrical Theme: {theme}]" in art["prompts"]["suno"]["prompt_body"]
    assert art["prompts"]["udio"]["tags"].startswith(f"A song about {theme}")
    assert theme not in art["prompts"]["udio"]["prompt_body"]  # topic text only (P31)
    assert theme not in art["prompts"]["suno"]["style_tags"]
    for s in art["arrangement_timeline"]:
        assert theme not in s["description"]


def test_w9_udio_vocal_style_maps_documented_tags():
    art = run(vocal_style="spoken word over a choir")
    body = art["prompts"]["udio"]["prompt_body"]
    assert "[Spoken Word]" in body and "[Choir]" in body
    assert "[Spoken Word]" not in art["prompts"]["suno"]["prompt_body"]


# --- W12 / W14: lifecycle unchanged; no schema change ---

def test_w12_preview_zero_writes_save_one_plus_one(client):
    payload = a_blueprint(musical_key="eb minor", vocal_style=" low ", negative_override="")
    before = row_counts(client.db_path)
    r = client.post("/api/preview", json=payload)
    assert r.status_code == 200
    assert row_counts(client.db_path) == before
    r = client.post("/api/snapshots", json=save_payload(payload))
    assert r.status_code == 200
    after = row_counts(client.db_path)
    assert after["blueprint_snapshots"] == before["blueprint_snapshots"] + 1
    assert after["generation_history"] == before["generation_history"] + 1
    assert r.json()["engine_version"] == "2.0.0-ws2"


def test_w14_schema_version_unchanged(client):
    client.post("/api/snapshots", json=save_payload(a_blueprint(musical_key="C major")))
    con = sqlite3.connect(str(client.db_path))
    try:
        assert con.execute("SELECT MAX(version) FROM schema_version").fetchone()[0] == CURRENT_SCHEMA_VERSION == 4
    finally:
        con.close()


# --- W17 / W19 / W24: validation rejections are 422 with zero writes ---

def _assert_rejected(client, **over):
    before = row_counts(client.db_path)
    for path, body in (("/api/preview", a_blueprint(**over)), ("/api/snapshots", save_payload(a_blueprint(**over)))):
        r = client.post(path, json=body)
        assert r.status_code == 422, (path, over, r.text)
        assert r.json()["error"]["code"] == "VALIDATION_FAILED"
    assert row_counts(client.db_path) == before


@pytest.mark.parametrize("ws", [" ", "   ", "\n\t "])
def test_w17_whitespace_override_rejected(client, ws):
    _assert_rejected(client, negative_override=ws)


@pytest.mark.parametrize("key", ["H minor", "C", "C dorian", "Cb major", "E# minor", "", "  ", "C  major extra", 5])
def test_w19_invalid_key_rejected(client, key):
    _assert_rejected(client, musical_key=key)


@pytest.mark.parametrize("field,limit", [("negative_override", 400), ("vocal_style", 120), ("lyric_theme", 200)])
def test_w24_bounds(client, field, limit):
    _assert_rejected(client, **{field: "é" * (limit + 1)})
    # Exactly at the bound (in code points, multi-byte) is accepted.
    assert client.post("/api/preview", json=a_blueprint(**{field: "é" * limit})).status_code == 200


# --- W18: key normalization ---

@pytest.mark.parametrize("raw,canonical", [
    ("f minor", "F minor"), ("F Minor", "F minor"), ("  c#   MAJOR ", "C# major"),
    ("Db major", "C# major"), ("eb minor", "D# minor"), ("Gb major", "F# major"),
    ("ab minor", "G# minor"), ("BB major", "A# major"), ("A# minor", "A# minor"),
])
def test_w18_key_normalization(raw, canonical):
    assert bp(musical_key=raw).musical_key == canonical


def test_w18_all_canonical_keys_accepted():
    assert len(MUSICAL_KEYS) == 24
    for k in MUSICAL_KEYS:
        assert bp(musical_key=k).musical_key == k


def test_w18_normalized_key_persisted(client):
    rec = client.post("/api/snapshots", json=save_payload(a_blueprint(musical_key="bb minor"))).json()
    assert rec["blueprint"]["musical_key"] == "A# minor"
    assert client.get(f"/api/snapshots/{rec['snapshot_id']}").json()["blueprint"]["musical_key"] == "A# minor"


# --- W20: key / harmony_mode interplay ---

def test_w20a_compatible_key_no_mismatch():
    art = run(musical_key="F minor", harmony_mode="minor")
    assert "KEY_MODE_MISMATCH" not in codes(art)
    for body in bodies(art):
        assert body.count("[Key: F minor]") == 1


def test_w20a_modal_harmony_no_mismatch():
    assert "KEY_MODE_MISMATCH" not in codes(run(musical_key="D minor", harmony_mode="dorian"))


def test_w20b_conflict_emits_info_key_authoritative():
    art = run(musical_key="C major", harmony_mode="minor")
    rec = next(r for r in art["recommendations"] if r["code"] == "KEY_MODE_MISMATCH")
    assert rec["level"] == "info"
    for body in bodies(art):
        assert "[Key: C major]" in body and "minor]" not in body.split("\n")[1]


def test_w20cd_conflict_never_rejects_and_values_preserved(client):
    payload = a_blueprint(musical_key="C major", harmony_mode="minor")
    r = client.post("/api/preview", json=payload)
    assert r.status_code == 200 and "KEY_MODE_MISMATCH" in [x["code"] for x in r.json()["recommendations"]]
    rec = client.post("/api/snapshots", json=save_payload(payload)).json()
    got = client.get(f"/api/snapshots/{rec['snapshot_id']}").json()
    for b in (rec["blueprint"], got["blueprint"]):
        assert b["musical_key"] == "C major" and b["harmony_mode"] == "minor"


# --- W22: contradiction suppression ---

GLITCH_WORDS = ["glitch", "stutter", "fragment"]
DRUM_PEAK_WORDS = ["pounding", "drum impact", "heavy drums", "hard-hitting", "drums escalating", "blast", "maxed"]


@pytest.mark.parametrize("genre", GENRES)
def test_w22_no_contradictory_directives(genre):
    for level in (0, 10, 19):
        art = run(genre=genre, glitch_density=level, drum_intensity=level)
        for s in art["arrangement_timeline"]:
            text = s["description"].lower()
            assert not any(w in text for w in GLITCH_WORDS), (genre, s)
            assert not any(w in text for w in DRUM_PEAK_WORDS), (genre, s)


# --- W23: rollback proof (C5) ---

class WS1Blueprint(BaseModel):
    """Exact WS1 schema (13 fields), as pre-WS2 code would parse stored JSON."""
    genre: str
    bpm: int = Field(..., ge=40, le=240)
    energy: int
    motif_type: str
    motif_presence: int
    motif_behavior: str
    harmony_mode: str
    harmony_complexity: int
    bass_aggression: int
    glitch_density: int
    drum_intensity: int
    atmosphere_depth: int
    target_model: str = "suno"


def test_w23_rollback_parses_and_documents_field_loss(client):
    ws2 = a_blueprint(musical_key="F minor", vocal_style="low", lyric_theme="dust", negative_override="x")
    rec = client.post("/api/snapshots", json=save_payload(ws2)).json()
    stored = json.loads(sqlite3.connect(str(client.db_path)).execute(
        "SELECT blueprint_json FROM blueprint_snapshots WHERE snapshot_id=?", (rec["snapshot_id"],)).fetchone()[0])
    old = WS1Blueprint(**stored)  # extra keys ignored on read
    for k in WS1Blueprint.model_fields:
        assert getattr(old, k) == stored[k]
    # Documented limitation 1: pre-WS2 re-serialization drops the four WS2 fields.
    assert set(old.model_dump()) == set(BLUEPRINT_FIELDS[:13])
    assert not set(WS2_DEFAULTS) & set(old.model_dump())
    # The stored row itself is untouched and still restorable.
    assert client.get(f"/api/snapshots/{rec['snapshot_id']}").json()["blueprint"]["vocal_style"] == "low"


# --- W25: scoring mode-awareness ---

def test_w25_none_mode_is_info_not_deficit():
    art = run(negative_override="")
    assert "NEGATIVES_DISABLED_BY_OPERATOR" in codes(art)
    assert "EXCLUSION_DEFICIT" not in codes(art) and "VOCAL_LEAKAGE_RISK" not in codes(art)
    assert art["scores"]["negative_prompt_quality"] == run()["scores"]["negative_prompt_quality"]


def test_w25_custom_conflicts_flagged_not_stylistic():
    art = run(negative_override="drums, trumpet", drum_intensity=85)
    assert "CONSTRAINT_CONFLICT" in codes(art)
    art = run(negative_override="vocals", vocal_style="falsetto")
    assert "CONSTRAINT_CONFLICT" in codes(art)
    # Stylistic choices are not second-guessed (no 'vocals' required in custom text).
    art = run(negative_override="trumpet", drum_intensity=85)
    assert "VOCAL_LEAKAGE_RISK" not in codes(art) and "CONSTRAINT_CONFLICT" not in codes(art)


def test_w25_machine_mode_meaning_unchanged():
    assert "CONSTRAINTS_OK" in codes(run())
    vocal_empty = run(motif_type="vocal phrase", glitch_density=50)
    assert vocal_empty["prompts"]["suno"]["negative_prompt"] == ""
    assert "VOCAL_NEGATIVE_MACHINE_MANAGED" in codes(vocal_empty)


# --- W26: platform neutrality ---

def test_w26_no_platform_fields_in_blueprint_or_plan(client):
    fields = set(CompositionBlueprint.model_fields)
    assert not any(("suno" in f or "udio" in f) for f in fields)

    def keys(obj):
        if isinstance(obj, dict):
            for k, v in obj.items():
                yield k
                yield from keys(v)
        elif isinstance(obj, list):
            for v in obj:
                yield from keys(v)
    plan = build_plan(bp(musical_key="C major", vocal_style="x", negative_override="y"))
    assert not any(("suno" in k or "udio" in k) for k in keys(plan))
    rec = client.post("/api/snapshots", json=save_payload(a_blueprint())).json()
    raw = sqlite3.connect(str(client.db_path)).execute(
        "SELECT blueprint_json FROM blueprint_snapshots WHERE snapshot_id=?", (rec["snapshot_id"],)).fetchone()[0]
    for caption in ("Style Description", "Exclude Styles", "Prompt/Tags", "Style Reduction"):
        assert caption not in raw


# --- W27: descriptor refinement ---

_PAIR_FNS = {
    "energy": ce.analyze_energy, "bass_aggression": ce.analyze_bass, "glitch_density": ce.analyze_glitch,
    "drum_intensity": ce.analyze_drums, "atmosphere_depth": ce.analyze_atmosphere,
    "harmony_complexity": lambda v: ce.analyze_harmony("minor", v),
}
_DESCRIPTOR_INDEX = {"energy": 1, "drum_intensity": 2, "bass_aggression": 3, "glitch_density": 4,
                     "atmosphere_depth": 5, "harmony_complexity": 6}


def test_w27_pairs_identical_in_ws1_distinct_in_ws2():
    char = json.loads((Path(__file__).parent / "goldens" / "ws1_pair_characterization.json").read_text())
    assert char["pipeline_version"] == "1.0.0-ws1"
    assert set(char["pairs"]) == set(_PAIR_FNS)
    for dim, p in char["pairs"].items():
        assert p["ws1_low"] == p["ws1_high"], dim  # historical: bucket-identical
        lo, hi = _PAIR_FNS[dim](p["low"]), _PAIR_FNS[dim](p["high"])
        assert lo != hi, dim
        assert lo == _PAIR_FNS[dim](p["low"]) and hi == _PAIR_FNS[dim](p["high"])
        # Distinction does not rely on injecting raw slider numbers.
        assert str(p["low"]) not in lo and str(p["high"]) not in hi
        # Varying one dimension only moves that dimension's descriptor.
        plo = build_plan(bp(**{dim: p["low"]}))["style"]["descriptors"]
        phi = build_plan(bp(**{dim: p["high"]}))["style"]["descriptors"]
        diff = [i for i, (x, y) in enumerate(zip(plo, phi)) if x != y]
        assert diff == [_DESCRIPTOR_INDEX[dim]], dim


def test_w27_pairs_present_in_golden_matrix():
    from tests.golden_data import MATRIX
    for dim in _PAIR_FNS:
        for g in GENRES:
            assert f"pair_{dim}_lo_{g}" in MATRIX and f"pair_{dim}_hi_{g}" in MATRIX


# --- W28: whitespace normalization & applicability ---

def test_w28_whitespace_vocal_fields_normalize_and_do_not_activate(client):
    b = bp(vocal_style="   ", lyric_theme="\n\t", motif_type="cathedral organ")
    assert b.vocal_style == "" and b.lyric_theme == ""
    art = run_pipeline(b)
    assert "VOCAL_DIRECTION_BY_OPERATOR" not in codes(art)
    assert art["prompts"]["suno"]["negative_prompt"].startswith("vocals")
    payload = a_blueprint(vocal_style="  breathy  ", lyric_theme="   ")
    prev = client.post("/api/preview", json=payload).json()
    rec = client.post("/api/snapshots", json=save_payload(payload)).json()
    got = client.get(f"/api/snapshots/{rec['snapshot_id']}").json()
    assert "[Vocal Direction: breathy]" in prev["prompts"]["suno"]["prompt_body"]
    for b in (rec["blueprint"], got["blueprint"]):
        assert b["vocal_style"] == "breathy" and b["lyric_theme"] == ""
    _assert_rejected(client, vocal_style="  " + "x" * 121 + "  ")


def test_w28_trim_then_bound():
    # Surrounding whitespace does not count toward the bound (measured post-trim).
    assert bp(vocal_style="  " + "x" * 120 + "  ").vocal_style == "x" * 120
    with pytest.raises(ValidationError):
        bp(lyric_theme="y" * 201)
