import { readFileSync } from 'node:fs';
import { beforeEach, afterEach, it, expect, vi } from 'vitest';
import { useProjectStore, canonicalKey, negativeMode, withDefaults, BLUEPRINT_FIELDS } from './projectStore';

const store = useProjectStore;

function jsonResponse(obj) {
  return { ok: true, json: async () => obj };
}

// Machine default depends on glitch_density here so tests can see it change.
function machineFor(bp) {
  return bp.glitch_density < 20 ? 'vocals, singing, glitch, noise' : 'vocals, singing';
}

function previewBody(reqBody) {
  const bp = JSON.parse(reqBody);
  return {
    prompts: { suno: { style_tags: 's', prompt_body: 'b', negative_prompt: 'n' }, udio: { tags: 't', prompt_body: 'b', negative_prompt: 'n' } },
    motif_block: 'm', arrangement_timeline: [], scores: { overall: 90 }, recommendations: [],
    machine_negative_prompt: machineFor(bp),
    client_revision: bp.client_revision ?? null,
  };
}

function bindClean(overrides = {}) {
  const bp = withDefaults({ ...store.getState().workingBlueprint, ...overrides });
  store.getState().__resetForTest({
    workingBlueprint: bp,
    boundSnapshotId: 'S1', boundBlueprint: { ...bp }, boundKey: canonicalKey(bp),
    boundArtifacts: { prompts: { suno: {}, udio: {} }, motif_block: 'B', arrangement_timeline: [], scores: {}, recommendations: [] },
    boundProvenance: 'STORED',
    lineage: { key: 'lk', displayName: 'X', originType: 'snapshot', originRef: 'S1', parentSnapshotId: 'S1' },
  });
}

beforeEach(() => {
  vi.useFakeTimers();
  store.getState().__resetForTest();
  global.fetch = vi.fn(async (url, opts) => jsonResponse(previewBody(opts.body)));
});

afterEach(() => {
  vi.useRealTimers();
  vi.restoreAllMocks();
});

// --- W7: frontend/backend canonical field lockstep via the shared fixture ---
it('W7: BLUEPRINT_FIELDS equals the shared fixture', () => {
  const shared = JSON.parse(readFileSync(new URL('../../../shared/blueprint_fields.json', import.meta.url), 'utf-8'));
  expect(BLUEPRINT_FIELDS).toEqual(shared.fields);
  expect(BLUEPRINT_FIELDS).toHaveLength(17);
});

it('P44: an old 13-field blueprint keys identically to one with explicit WS2 defaults', () => {
  const old = { ...store.getState().workingBlueprint };
  for (const f of ['musical_key', 'vocal_style', 'lyric_theme', 'negative_override']) delete old[f];
  expect(canonicalKey(old)).toBe(canonicalKey(withDefaults(old)));
});

// --- W10: each new field dirties on edit and cleans on revert ---
it.each([
  ['musical_key', 'F minor'],
  ['vocal_style', 'breathy alto'],
  ['lyric_theme', 'rust and neon'],
  ['negative_override', 'trumpet'],
  ['negative_override', ''],
])('W10: %s edit dirties, revert cleans', async (field, value) => {
  bindClean();
  const original = store.getState().workingBlueprint[field];
  const rev = store.getState().revision;
  store.getState().setBlueprintField(field, value);
  expect(store.getState().isDirty).toBe(true);
  expect(store.getState().revision).toBe(rev + 1);
  await vi.advanceTimersByTimeAsync(350);
  expect(global.fetch.mock.calls.some((c) => String(c[0]).includes('/api/preview'))).toBe(true);
  store.getState().setBlueprintField(field, original);
  expect(store.getState().isDirty).toBe(false);
});

// --- W16a: Machine -> Custom makes a one-time copy of the current machine default ---
it('W16a: entering Custom prefills once; later edits are operator-owned', async () => {
  bindClean({ glitch_density: 10 });
  await store.getState().setNegativeMode('custom');
  expect(store.getState().workingBlueprint.negative_override).toBe('vocals, singing, glitch, noise');
  expect(negativeMode(store.getState())).toBe('custom');
  store.getState().setCustomNegativeText('trumpet, kazoo');
  await vi.advanceTimersByTimeAsync(1200);
  expect(store.getState().workingBlueprint.negative_override).toBe('trumpet, kazoo');
  // Selecting Custom again while already Custom does not re-apply the prefill.
  await store.getState().setNegativeMode('custom');
  expect(store.getState().workingBlueprint.negative_override).toBe('trumpet, kazoo');
});

it('W16a: prefill uses the current-revision preview without an extra request', async () => {
  store.getState().setBlueprintField('glitch_density', 50);
  await vi.advanceTimersByTimeAsync(350);
  const calls = global.fetch.mock.calls.length;
  await store.getState().setNegativeMode('custom');
  expect(global.fetch.mock.calls.length).toBe(calls);
  expect(store.getState().workingBlueprint.negative_override).toBe('vocals, singing');
});

// --- W16b: Custom -> Machine is null; Custom -> None is "" ---
it('W16b: mode transitions map to the exact tri-state values', async () => {
  await store.getState().setNegativeMode('custom');
  store.getState().setCustomNegativeText('trumpet');
  store.getState().setNegativeMode('machine');
  expect(store.getState().workingBlueprint.negative_override).toBeNull();
  expect(negativeMode(store.getState())).toBe('machine');
  await store.getState().setNegativeMode('custom');
  store.getState().setNegativeMode('none');
  expect(store.getState().workingBlueprint.negative_override).toBe('');
  expect(negativeMode(store.getState())).toBe('none');
  store.getState().setNegativeMode('machine');
  expect(store.getState().workingBlueprint.negative_override).toBeNull();
});

it('W16b: emptying the Custom editor means no negatives, never whitespace', async () => {
  await store.getState().setNegativeMode('custom');
  store.getState().setCustomNegativeText('   ');
  expect(store.getState().workingBlueprint.negative_override).toBe('');
  expect(negativeMode(store.getState())).toBe('custom'); // editor stays open
});

// --- W16c: parameter edits never rewrite custom text ---
it('W16c: slider edits while Custom leave the operator text untouched', async () => {
  await store.getState().setNegativeMode('custom');
  store.getState().setCustomNegativeText('my exact text ');
  store.getState().setBlueprintField('glitch_density', 5);
  store.getState().setBlueprintField('energy', 12);
  await vi.advanceTimersByTimeAsync(1200);
  expect(store.getState().workingBlueprint.negative_override).toBe('my exact text ');
});

// --- W16d: re-entering Custom uses the then-current default; no fourth state persisted ---
it('W16d: re-entering Custom re-initializes from the then-current machine default', async () => {
  store.getState().setBlueprintField('glitch_density', 50);
  await vi.advanceTimersByTimeAsync(350);
  await store.getState().setNegativeMode('custom');
  expect(store.getState().workingBlueprint.negative_override).toBe('vocals, singing');
  store.getState().setNegativeMode('none');
  store.getState().setBlueprintField('glitch_density', 5);
  await vi.advanceTimersByTimeAsync(350);
  await store.getState().setNegativeMode('custom');
  expect(store.getState().workingBlueprint.negative_override).toBe('vocals, singing, glitch, noise');
});

it('W16d: a saved payload carries only the 17 blueprint fields (no mode field)', async () => {
  global.fetch = vi.fn(async (url, opts) => {
    if (String(url).includes('/api/snapshots') && opts && opts.method === 'POST') {
      const body = JSON.parse(opts.body);
      return jsonResponse({
        snapshot_id: 'C_0001', lineage_key: 'lk', lineage_display: 'C', version: 1, blueprint: body.blueprint,
        prompts: {}, scores: {}, recommendations: [], motif_block: '', arrangement_timeline: [],
        engine_version: '2.0.0-ws2', artifacts_provenance: 'STORED', created_at: '2026-12-09T00:00:00Z',
      });
    }
    if (String(url).includes('/api/snapshots?')) return jsonResponse({ items: [], total: 0, next_cursor: null });
    return jsonResponse(previewBody(opts.body));
  });
  await store.getState().setNegativeMode('custom');
  store.getState().setCustomNegativeText('');
  await store.getState().saveSnapshot('P');
  const saveCall = global.fetch.mock.calls.find((c) => opts(c).method === 'POST' && String(c[0]).endsWith('/api/snapshots'));
  const sent = JSON.parse(saveCall[1].body).blueprint;
  expect(Object.keys(sent).sort()).toEqual([...BLUEPRINT_FIELDS].sort());
  expect(sent.negative_override).toBe('');
});

function opts(call) {
  return call[1] || {};
}

// --- W16e: edit-and-revert across negative modes returns to clean ---
it('W16e: mode round-trip returns to clean by canonical hash', async () => {
  bindClean();
  await store.getState().setNegativeMode('custom');
  expect(store.getState().isDirty).toBe(true);
  store.getState().setNegativeMode('none');
  expect(store.getState().isDirty).toBe(true);
  store.getState().setNegativeMode('machine');
  expect(store.getState().isDirty).toBe(false);
  expect(store.getState().canSave()).toBe(false);
});

// --- save adopts the server-normalized blueprint (trimmed vocal fields) ---
it('save with no edits adopts the server-normalized blueprint and is clean', async () => {
  global.fetch = vi.fn(async (url, o) => {
    if (String(url).includes('/api/snapshots') && o && o.method === 'POST') {
      const bp = JSON.parse(o.body).blueprint;
      return jsonResponse({
        snapshot_id: 'C_0001', lineage_key: 'lk', lineage_display: 'C', version: 1,
        blueprint: { ...bp, vocal_style: bp.vocal_style.trim() },
        prompts: {}, scores: {}, recommendations: [], motif_block: '', arrangement_timeline: [],
        engine_version: '2.0.0-ws2', artifacts_provenance: 'STORED', created_at: '2026-12-09T00:00:00Z',
      });
    }
    if (String(url).includes('/api/snapshots?')) return jsonResponse({ items: [], total: 0, next_cursor: null });
    return jsonResponse(previewBody(o.body));
  });
  store.getState().setBlueprintField('vocal_style', '  low  ');
  await store.getState().saveSnapshot('P');
  expect(store.getState().workingBlueprint.vocal_style).toBe('low');
  expect(store.getState().isDirty).toBe(false);
});
