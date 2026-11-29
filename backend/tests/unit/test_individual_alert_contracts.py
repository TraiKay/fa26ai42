import json
from copy import deepcopy
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[3] / 'docs/contracts'


def test_v3_contract_accepts_track_scope_and_rejects_regional_scope():
    schema = json.loads((ROOT/'events-config-schema-v3.json').read_text(encoding='utf-8'))
    config = json.loads((ROOT/'examples/events-config-v3.json').read_text(encoding='utf-8'))
    validator = Draft202012Validator(schema)
    validator.validate(config)
    wrong = deepcopy(config)
    wrong['timing']['cooldown_scope'] = 'camera_roi_event_type'
    assert list(validator.iter_errors(wrong))
    wrong = deepcopy(config)
    wrong['schema_version'] = '2.0.0'
    assert list(validator.iter_errors(wrong))
    assert config['dedup']['fields'] == ['camera_id','roi_id','event_type','canonical_track_id']


def test_v2_contract_remains_unchanged_and_readable():
    schema = json.loads((ROOT/'events-config-schema-v2.json').read_text(encoding='utf-8'))
    config = json.loads((ROOT/'examples/events-config-v2.json').read_text(encoding='utf-8'))
    Draft202012Validator(schema).validate(config)
