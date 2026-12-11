"""Reviewed config2/2.1-to3 revisions preserving every threshold and behavior."""
from copy import deepcopy
import hashlib
from uuid import UUID

from sqlalchemy import select, text

from fa26ai42_backend.behavior_configuration import validate_behavior_targets, validate_scope
from fa26ai42_backend.configuration import config_checksum, validate_active_scopes, validate_override
from fa26ai42_backend.models import ConfigRevision, User
from fa26ai42_backend.schemas import reject_sensitive_keys


def plan_conversion(session) -> dict:
    items, blockers, context = [], [], []
    for row in session.scalars(select(ConfigRevision).where(ConfigRevision.is_active).order_by(ConfigRevision.id)):
        context.append({'id':row.id, 'revision':row.revision, 'version':row.config_version,
                        'scope':row.scope, 'target':str(row.scope_public_id) if row.scope_public_id else None,
                        'checksum':row.checksum, 'actual_checksum':config_checksum(row.config)})
        if row.config_version in ('3.0.0', '3.1.0'):
            continue
        config = deepcopy(row.config)
        converted_scope = False
        timing = config.get('timing')
        if isinstance(timing, dict) and timing.get('cooldown_scope') == 'camera_roi_event_type':
            timing['cooldown_scope'] = 'camera_session_roi_event_type_track'
            converted_scope = True
        try:
            if row.config_version not in ('2.0.0', '2.1.0'):
                raise ValueError('Legacy version requires separate review')
            reject_sensitive_keys(config, 'config')
            validate_override({key:value for key,value in config.items() if key != 'behaviors'}, row.scope)
            if 'behaviors' in config:
                validate_scope(config['behaviors'], row.scope)
                validate_behavior_targets(session, row.scope, row.scope_public_id, config['behaviors'])
        except ValueError:
            blockers.append({'scope':row.scope, 'scope_public_id':str(row.scope_public_id) if row.scope_public_id else None,
                             'revision':row.revision, 'reason':'Cấu hình cần kiểm tra riêng, không tự bỏ mục hoặc ngưỡng.'})
        items.append({'source_id':row.id, 'scope':row.scope,
                      'scope_public_id':str(row.scope_public_id) if row.scope_public_id else None,
                      'from_revision':row.revision, 'from_version':row.config_version, 'from_checksum':row.checksum,
                      'converted_cooldown_scope':converted_scope, 'config':config})
    return {'items':items, 'blockers':blockers,
            'plan_checksum':config_checksum({'items':items, 'blockers':blockers, 'active_context':context})}


def apply_conversion(session, actor_id: int, expected_plan_checksum: str) -> int:
    actor = session.get(User, actor_id)
    if actor is None or actor.role != 'admin' or not actor.is_active:
        raise ValueError('An active admin actor is required')
    lock = int.from_bytes(hashlib.sha256(b'config-revisions').digest()[:8], 'big', signed=True)
    session.execute(text('SELECT pg_advisory_xact_lock(:key)'), {'key':lock})
    plan = plan_conversion(session)
    if plan['plan_checksum'] != expected_plan_checksum:
        raise ValueError('Conversion plan changed; run dry-run again')
    if plan['blockers']:
        raise ValueError('Conversion plan has blockers')
    with session.begin_nested():
        for item in plan['items']:
            session.get(ConfigRevision, item['source_id']).is_active = False
        session.flush()
        for item in plan['items']:
            config = item['config']
            session.add(ConfigRevision(scope=item['scope'],
                scope_public_id=UUID(item['scope_public_id']) if item['scope_public_id'] else None,
                revision=item['from_revision']+1, config_version='3.0.0', config=config,
                checksum=config_checksum(config), is_active=True, created_by_user_id=actor_id))
        session.flush()
        try:
            active_global = session.scalar(select(ConfigRevision).where(ConfigRevision.scope=='global', ConfigRevision.is_active))
            global_config = active_global.config if active_global else {}
            validate_active_scopes(session, 'global', None, global_config)
            validate_behavior_targets(session, 'global', None, global_config.get('behaviors', {}))
        except ValueError:
            raise ValueError('Converted scopes conflict; review dry-run before applying') from None
    return len(plan['items'])
