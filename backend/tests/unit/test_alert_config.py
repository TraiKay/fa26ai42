import json

import pytest
from pydantic import ValidationError

from fa26ai42_backend.alert_config import DEFAULT_ALERTS_PATH, load_alert_policy


@pytest.mark.parametrize(("changes", "message"), [
    ({"lease_seconds": 1}, "lease_seconds"),
    ({"max_attempts": 1}, "khoảng chờ"),
    ({"max_attempts": 32768}, "max_attempts"),
    ({"retry_delays_seconds": [0, 1, 2]}, "retry_delays_seconds"),
])
def test_load_alert_policy_rejects_invalid_values(tmp_path, changes, message):
    data = json.loads(DEFAULT_ALERTS_PATH.read_bytes())
    config = tmp_path / "alerts.yaml"
    config.write_text(json.dumps(data | changes), encoding="utf-8")
    with pytest.raises(ValidationError, match=message):
        load_alert_policy(config)
