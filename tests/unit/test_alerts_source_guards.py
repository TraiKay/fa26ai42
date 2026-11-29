import importlib.util
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location("apply_alerts_source",Path(__file__).resolve().parents[2]/"tools/apply_alerts_source.py")
source = importlib.util.module_from_spec(spec)
spec.loader.exec_module(source)


def environment():
    return {"APP_ENV":"production","DATABASE_HOST":"127.0.0.1","DATABASE_PORT":"5432","DATABASE_NAME":"fa26ai42",
            "DATABASE_USER":"fa26ai42","ALERTS_WRITE_APPROVED":"keep_media"}


def approval():
    return {"project":"fa26ai42-wall-preview","choice":"keep_media","writers_quiesced":True,
            "independent_restore_verified":True,"run_id":"20261126090000abcd1234"}


@pytest.mark.parametrize("key",list(environment()))
def test_requires_every_fixed_source_target_and_explicit_approval(key):
    values = environment()
    values[key] = "wrong"
    with pytest.raises(ValueError):
        source.validate_approval(values,approval())


@pytest.mark.parametrize("key,value",[("project","other"),("choice","other"),("writers_quiesced",False),
                                      ("independent_restore_verified",False),("run_id","../source")])
def test_rejects_unverified_or_wrong_cutover(key,value):
    manifest = approval()
    manifest[key] = value
    with pytest.raises(ValueError):
        source.validate_approval(environment(),manifest)


def test_accepts_exact_approved_verified_target():
    source.validate_approval(environment(),approval())


@pytest.mark.parametrize("counts",[{"events":2,"users":1},{"events":1,"users":2},{"events":0,"users":1}])
def test_cannot_apply_when_rows_were_added_or_removed_after_backup(counts):
    with pytest.raises(ValueError):
        source.validate_source_counts({"events":{"rows":1},"users":{"rows":1}},counts)


def test_exact_frozen_row_counts_match():
    source.validate_source_counts({"events":{"rows":1},"users":{"rows":1}},{"events":1,"users":1})
