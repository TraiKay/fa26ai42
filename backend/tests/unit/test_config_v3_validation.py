from copy import deepcopy
import json

import pytest
from pydantic import ValidationError

from fa26ai42_backend import configuration
from fa26ai42_backend.schemas import ConfigRevisionCreate


def test_v3_model_accepts_cas_and_behavior_and_v3_effective_schema():
    request = {'scope':'global', 'scope_public_id':None, 'config_version':'3.0.0',
               'expected_revision':0, 'config':{'behaviors':{'presence':{'threshold_seconds':5}}}}
    assert ConfigRevisionCreate(**request).config_version == '3.0.0'
    ai, events = configuration.defaults()
    events['schema_version'] = '3.0.0'
    events['timing']['cooldown_scope'] = 'camera_session_roi_event_type_track'
    configuration.validate_effective(ai, events)
    invalid = deepcopy(events)
    invalid['timing']['cooldown_scope'] = 'camera_roi_event_type'
    with pytest.raises(ValueError):
        configuration.validate_effective(ai, invalid)
    request.pop('expected_revision')
    with pytest.raises(ValidationError):
        ConfigRevisionCreate(**request)


def test_request_validation_uses_declared_version_before_scope_downgrade_gate(monkeypatch):
    regional = {'scope':'global', 'scope_public_id':None, 'config_version':'2.0.0',
                'expected_revision':1, 'config':{'timing':{'cooldown_scope':'camera_roi_event_type'}}}
    assert ConfigRevisionCreate(**regional).config_version == '2.0.0'
    ai, _ = configuration.defaults()
    legacy = json.loads((configuration.ROOT/'docs/contracts/examples/events-config-v2.json').read_text(encoding='utf8'))
    monkeypatch.setattr(configuration, 'defaults', lambda: (deepcopy(ai), deepcopy(legacy)))
    modern = {**regional, 'config_version':'3.0.0',
              'config':{'timing':{'cooldown_scope':'camera_session_roi_event_type_track'}}}
    assert ConfigRevisionCreate(**modern).config_version == '3.0.0'
