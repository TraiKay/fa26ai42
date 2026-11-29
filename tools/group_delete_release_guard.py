"""Fail closed at the fixed D5 deployment boundaries; never include secrets in errors."""
import re


def require_source(environment, run_id):
    if not re.fullmatch(r"\d{14}_[a-f0-9]{8}",run_id):
        raise ValueError("Invalid release identifier")
    required=dict(APP_ENV="production",DATABASE_HOST="127.0.0.1",DATABASE_PORT="5432",
                  DATABASE_NAME="fa26ai42",DATABASE_USER="fa26ai42",
                  GROUP_DELETE_APPROVED="keep_media",GROUP_DELETE_RUN_ID=run_id)
    if any(environment.get(key)!=value for key,value in required.items()):
        raise ValueError("Source target or owner approval differs")


def require_quiesced(states, groups):
    expected={"backend","frontend","event-consumer","config-exporter","alert-worker","ai-worker"}
    if set(states)!=expected or any(states.values()):
        raise ValueError("All source application services must be stopped")
    if not groups or any(group.get("pending")!=0 or group.get("lag")!=0 for group in groups):
        raise ValueError("Consumer pending/lag must both be known zero")


def require_backup(proof,run_id,actual_sha256):
    if (proof.get("project")!="fa26ai42-wall-preview" or proof.get("run_id")!=run_id
            or proof.get("writers_quiesced") is not True
            or proof.get("independent_restore_verified") is not True
            or proof.get("sha256")!=actual_sha256):
        raise ValueError("Fresh independently verified backup required")


def require_preserved(expected,actual):
    if expected!=actual:
        raise ValueError("Historical row count or fingerprint changed")
