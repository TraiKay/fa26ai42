"""Safety boundaries for the D5 release; never connect to production."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from group_delete_release_guard import require_backup, require_quiesced, require_source, require_preserved


def source():
    return dict(APP_ENV="production",DATABASE_HOST="127.0.0.1",DATABASE_PORT="5432",
                DATABASE_NAME="fa26ai42",DATABASE_USER="fa26ai42",
                GROUP_DELETE_APPROVED="keep_media",GROUP_DELETE_RUN_ID="20261126170000_aabbccdd")


def test_exact_source_is_permitted():
    require_source(source(),"20261126170000_aabbccdd")


@pytest.mark.parametrize("key",list(source()))
def test_wrong_source_or_approval_is_rejected(key):
    env=source();env[key]="wrong"
    with pytest.raises(ValueError):require_source(env,"20261126170000_aabbccdd")


@pytest.mark.parametrize("run",["", "../../elsewhere", "20261126170000_aabbccdd_extra"])
def test_run_id_cannot_escape_release(run):
    with pytest.raises(ValueError):require_source(source(),run)


def stopped():return {name:False for name in ("backend","frontend","event-consumer","config-exporter","alert-worker","ai-worker")}


def test_drained_stopped_source_is_permitted():
    require_quiesced(stopped(),[{"pending":0,"lag":0}])


@pytest.mark.parametrize("service",list(stopped()))
def test_any_running_writer_blocks_backup(service):
    states=stopped();states[service]=True
    with pytest.raises(ValueError):require_quiesced(states,[{"pending":0,"lag":0}])


@pytest.mark.parametrize("groups",[[],[{"pending":1,"lag":0}],[{"pending":0,"lag":1}],[{"pending":0}], [{"pending":0,"lag":None}]])
def test_unknown_or_nonempty_queue_blocks_backup(groups):
    with pytest.raises(ValueError):require_quiesced(stopped(),groups)


def backup():return dict(project="fa26ai42-wall-preview",run_id="20261126170000_aabbccdd",writers_quiesced=True,independent_restore_verified=True,sha256="a"*64)


def test_verified_exact_backup_is_permitted():
    require_backup(backup(),"20261126170000_aabbccdd","a"*64)


@pytest.mark.parametrize("key,value",[("project","another"),("run_id","another"),("writers_quiesced",False),("independent_restore_verified",False),("sha256","b"*64)])
def test_stale_or_wrong_backup_is_rejected(key,value):
    proof=backup();proof[key]=value
    with pytest.raises(ValueError):require_backup(proof,"20261126170000_aabbccdd","a"*64)


def test_complete_history_preserved():
    require_preserved({"events":{"rows":4,"sha256":"abc"}},{"events":{"rows":4,"sha256":"abc"}})


@pytest.mark.parametrize("actual",[{}, {"events":{"rows":3,"sha256":"abc"}}, {"events":{"rows":4,"sha256":"changed"}}])
def test_any_row_or_column_change_blocks_release(actual):
    with pytest.raises(ValueError):require_preserved({"events":{"rows":4,"sha256":"abc"}},actual)
