"""Validate game_design_pack.json against pack.schema.json and check eval dataset integrity."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / 'data'
pack = json.loads((ROOT / 'packs/game_design_pack.json').read_text(encoding='utf-8'))
schema = json.loads((ROOT / 'packs/pack.schema.json').read_text(encoding='utf-8'))
eval_ds = json.loads((ROOT / 'eval/f35_eval_dataset.json').read_text(encoding='utf-8'))

try:
    import jsonschema
    jsonschema.validate(instance=pack, schema=schema)
    schema_mode = 'jsonschema'
except ImportError:
    for k in schema['required']:
        assert k in pack, f'Missing key: {k}'
    schema_mode = 'builtin_assert'

source_ids = {s['id'] for s in pack['sources']}
node_ids = {n['node_id'] for n in pack['nodes']}
for n in pack['nodes']:
    assert len(n['probes']) == 3
    assert len(n['warmup_questions']) >= 2
    for sid in n['source_ids']:
        assert sid in source_ids, f'Broken source ref: {sid}'
for ch in pack['chapters']:
    for nid in ch['node_ids']:
        assert nid in node_ids, f'Broken node ref: {nid}'

assert eval_ds['total'] == len(eval_ds['items']) == 30
assert eval_ds['split_summary'] == {'dev': 6, 'test': 24}
assert eval_ds['category_summary'] == {'normal': 10, 'boundary': 10, 'trap': 10}
assert eval_ds['self_error_count'] >= 5

print(f'PACK_VALID ({schema_mode}): {len(pack["nodes"])} nodes, {len(pack["chapters"])} chapters, {len(pack["badges"])} badges, {len(pack["sources"])} sources')
print(f'EVAL_VALID: {eval_ds["total"]} items (dev=6, test=24, self_errors={eval_ds["self_error_count"]})')
