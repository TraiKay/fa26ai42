#!/bin/sh
set -eu

DATA_DIR="${REDIS_DATA_DIR:-/data}"
AOF_DIR_NAME="${REDIS_APPENDONLY_DIR:-appendonlydir}"
MANIFEST_NAME="${REDIS_AOF_MANIFEST:-appendonly.aof.manifest}"
TAIL_MAX="${REDIS_AOF_CORRUPT_TAIL_MAX_SIZE:-65536}"
MAX_BACKUPS="${REDIS_AOF_BACKUP_MAX_KEEP:-3}"
HEAL_MODE="${REDIS_AOF_SELF_HEAL_MODE:-truncate_or_reset}"

case "$TAIL_MAX" in
    ''|*[!0-9]*)
        printf '{"event":"redis_aof_recovery","level":"error","outcome":"invalid_config","field":"REDIS_AOF_CORRUPT_TAIL_MAX_SIZE"}\n' >&2
        exit 1
        ;;
esac

case "$MAX_BACKUPS" in
    ''|*[!0-9]*|0)
        printf '{"event":"redis_aof_recovery","level":"error","outcome":"invalid_config","field":"REDIS_AOF_BACKUP_MAX_KEEP"}\n' >&2
        exit 1
        ;;
esac

case "$HEAL_MODE" in
    truncate_or_reset|truncate_only) ;;
    *)
        printf '{"event":"redis_aof_recovery","level":"error","outcome":"invalid_config","field":"REDIS_AOF_SELF_HEAL_MODE"}\n' >&2
        exit 1
        ;;
esac

aof_dir="$DATA_DIR/$AOF_DIR_NAME"
manifest="$aof_dir/$MANIFEST_NAME"
marker_path="$DATA_DIR/last-aof-recovery.json"

if [ "${1:-}" = "redis-server" ] && [ -d "$aof_dir" ]; then
    need_heal=0
    if [ ! -s "$manifest" ]; then
        need_heal=1
    else
        redis-check-aof "$manifest" >/dev/null 2>&1 || need_heal=1
    fi
    if [ "$need_heal" -ne 0 ]; then
        keep_before=$((MAX_BACKUPS - 1))
        idx=0
        for existing in $(ls -1dr "$DATA_DIR"/aof-backup-* 2>/dev/null || true); do
            [ -d "$existing" ] || continue
            idx=$((idx + 1))
            if [ "$idx" -gt "$keep_before" ]; then
                rm -rf "$existing"
            fi
        done

        ts_compact=$(date -u +"%Y%m%dT%H%M%SZ")
        ts_iso=$(date -u +"%Y-%m-%dT%H:%M:%SZ")
        backup_dir="$DATA_DIR/aof-backup-${ts_compact}"
        if [ -e "$backup_dir" ]; then
            backup_dir="$DATA_DIR/aof-backup-${ts_compact}-$$"
        fi
        cp -a "$aof_dir" "$backup_dir"

        verify_rc=1
        if [ -s "$manifest" ]; then
            fix_rc=0
            printf 'y\n' | redis-check-aof --fix "$manifest" >/dev/null 2>&1 || fix_rc=$?
            if [ "$fix_rc" -eq 0 ] && [ -s "$manifest" ]; then
                verify_rc=0
                redis-check-aof "$manifest" >/dev/null 2>&1 || verify_rc=$?
            fi
        fi

        if [ "$verify_rc" -eq 0 ]; then
            level="warning"
            outcome="repaired_truncated_tail"
        elif [ "$HEAL_MODE" = "truncate_or_reset" ]; then
            level="error"
            outcome="reset_corrupt_aof"
            rm -rf "$aof_dir"
        else
            record_json=$(printf '{"event":"redis_aof_recovery","level":"error","timestamp_utc":"%s","outcome":"failed_unrecoverable","backup_path":"%s","max_backups_kept":%s,"corrupt_tail_max_size":%s,"self_heal_mode":"%s"}' \
                "$ts_iso" "$backup_dir" "$MAX_BACKUPS" "$TAIL_MAX" "$HEAL_MODE")
            printf '%s\n' "$record_json" > "$marker_path"
            printf '%s\n' "$record_json" >&2
            if [ "$(id -u)" = "0" ] && id redis >/dev/null 2>&1; then
                chown -R redis:redis "$backup_dir" "$marker_path" 2>/dev/null || true
            fi
            exit 1
        fi

        record_json=$(printf '{"event":"redis_aof_recovery","level":"%s","timestamp_utc":"%s","outcome":"%s","backup_path":"%s","max_backups_kept":%s,"corrupt_tail_max_size":%s,"self_heal_mode":"%s"}' \
            "$level" "$ts_iso" "$outcome" "$backup_dir" "$MAX_BACKUPS" "$TAIL_MAX" "$HEAL_MODE")
        printf '%s\n' "$record_json" > "$marker_path"
        printf '%s\n' "$record_json" >&2
        if [ "$(id -u)" = "0" ] && id redis >/dev/null 2>&1; then
            chown -R redis:redis "$backup_dir" "$marker_path" 2>/dev/null || true
            if [ -d "$aof_dir" ]; then
                chown -R redis:redis "$aof_dir" 2>/dev/null || true
            fi
        fi
    fi
fi

if [ "${1:-}" = "redis-server" ]; then
    has_tail_flag=0
    for arg in "$@"; do
        if [ "$arg" = "--aof-load-corrupt-tail-max-size" ]; then
            has_tail_flag=1
            break
        fi
    done
    if [ "$has_tail_flag" -eq 0 ]; then
        set -- "$@" --aof-load-corrupt-tail-max-size "$TAIL_MAX"
    fi
fi

if command -v docker-entrypoint.sh >/dev/null 2>&1; then
    exec docker-entrypoint.sh "$@"
fi
exec "$@"

