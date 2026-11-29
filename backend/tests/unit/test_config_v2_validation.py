import json
from pathlib import Path

import pytest

from fa26ai42_backend import configuration


@pytest.mark.parametrize("config,scope",[
    ({"unknown":{}},"global"),({"detector":{}},"roi"),({"risk":"invalid"},"global"),
    ({"tracker":{"track_low_threshold":.9,"track_high_threshold":.3}},"global"),
    ({"video":{"reconnect_initial_delay_seconds":5,"reconnect_max_delay_seconds":2}},"global"),
    ({"timing":{"debounce_seconds":float("nan")}},"global"),
])
def test_defensive_override_validation(config,scope):
    with pytest.raises(ValueError):configuration.validate_override(config,scope)


def test_unknown_effective_root_rejected_and_v1_expansion_uses_approved_defaults(tmp_path,monkeypatch):
    with pytest.raises(ValueError):configuration.effective_config([{"unknown":{}}])
    original=configuration.ROOT
    (tmp_path/"config").mkdir();(tmp_path/"docs/contracts/examples").mkdir(parents=True)
    for source,target in (("config/ai.yaml","config/ai.yaml"),("ai-worker/tests/fixtures/events-v1.json","config/events.yaml"),("docs/contracts/examples/events-config-v2.json","docs/contracts/examples/events-config-v2.json")):
        (tmp_path/target).write_bytes((original/source).read_bytes())
    monkeypatch.setattr(configuration,"ROOT",tmp_path)
    assert configuration.defaults()[1]["schema_version"]=="2.0.0"
