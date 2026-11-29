from __future__ import annotations

import runpy
from datetime import UTC, datetime
from pathlib import Path

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import inspect, select, text
from sqlalchemy.exc import DBAPIError, IntegrityError

from fa26ai42_backend.models import AlertChannel, AlertDelivery, Event, EventGroup, User
from tests.integration.legacy_alert_fixtures import stored_group_operation, stored_group_tombstone
from tests.integration.test_event_groups import insert, occurrence
from tests.integration.test_event_ingestion import seed_contract_references


def migration():
    return runpy.run_path(str(Path(__file__).resolve().parents[2] / 'migrations/versions/f16e20261129_individual_alerts_v1_6.py'))


def snapshot(connection):
    result = {}
    for table in sorted(inspect(connection).get_table_names()):
        if table == 'alembic_version':
            continue
        columns = [column['name'] for column in inspect(connection).get_columns(table)]
        selection = ', '.join('"'+column+'"' for column in columns)
        result[table] = (columns, list(connection.execute(text(f'SELECT {selection} FROM "{table}" ORDER BY 1')).mappings()))
    return result


def test_individual_event_schema_has_revision_and_audited_tombstone(engine):
    columns = {column['name'] for column in inspect(engine).get_columns('events')}
    assert {'revision', 'deleted_at', 'deleted_by_user_id'} <= columns
    indexes = {index['name'] for index in inspect(engine).get_indexes('events')}
    assert {'ix_events_alert_feed', 'ix_events_alert_camera_feed'} <= indexes
    behavior_indexes = {index['name'] for index in inspect(engine).get_indexes('behavior_occurrences')}
    assert {'ix_behavior_occurrences_alert_feed', 'ix_behavior_occurrences_alert_camera_feed'} <= behavior_indexes


def test_delivery_schema_can_retain_uncertain_outcome(engine):
    checks = inspect(engine).get_check_constraints('alert_deliveries')
    status = next(item for item in checks if item['name'] == 'ck_alert_deliveries_status_allowed')
    assert 'uncertain' in status['sqltext']


def test_populated_e15_to_f16_preserves_all_original_columns_and_rows(session_factory):
    seed_contract_references(session_factory)
    insert(session_factory, occurrence(), occurrence(2))
    with session_factory.begin() as session:
        group_id = str(session.scalar(select(EventGroup)).public_id)
        event = session.scalar(select(Event).order_by(Event.id))
        channel = AlertChannel(name='Queue archive', channel_type='dashboard')
        session.add(channel)
        session.flush()
        session.add(AlertDelivery(event_id=event.id, channel_id=channel.id, status='pending'))
    stored_group_operation(session_factory, group_id)
    stored_group_tombstone(session_factory, group_id)
    steps = migration()
    with session_factory.begin() as session:
        connection = session.connection()
        with Operations.context(MigrationContext.configure(connection)):
            steps['downgrade']()
            before = snapshot(connection)
            assert 'revision' not in before['events'][0]
            steps['upgrade']()
            for table, (columns, rows) in before.items():
                selection = ', '.join('"'+column+'"' for column in columns)
                assert list(connection.execute(text(f'SELECT {selection} FROM "{table}" ORDER BY 1')).mappings()) == rows
            assert connection.execute(text('SELECT revision,deleted_at,deleted_by_user_id FROM events')).all() == [(1,None,None),(1,None,None)]
            # A second down/up on populated, unmodified new columns stays lossless.
            steps['downgrade']()
            steps['upgrade']()


@pytest.mark.parametrize('reason', ['tombstone', 'revision', 'uncertain'])
def test_f16_downgrade_refuses_to_erase_new_history(session_factory, reason):
    seed_contract_references(session_factory)
    insert(session_factory, occurrence())
    with session_factory.begin() as session:
        event = session.scalar(select(Event))
        if reason == 'tombstone':
            event.deleted_at = datetime.now(UTC)
            event.deleted_by_user_id = session.scalar(select(User.id))
        elif reason == 'revision':
            event.revision = 2
        else:
            channel = AlertChannel(name='Unknown outcome', channel_type='telegram')
            session.add(channel)
            session.flush()
            session.add(AlertDelivery(event_id=event.id, channel_id=channel.id, status='uncertain'))
        session.flush()
        with pytest.raises(DBAPIError, match='Cannot downgrade'):
            with session.begin_nested():
                with Operations.context(MigrationContext.configure(session.connection())):
                    migration()['downgrade']()


def test_event_revision_tombstone_pair_and_actor_fk_are_enforced(session_factory):
    seed_contract_references(session_factory)
    insert(session_factory, occurrence())
    with session_factory.begin() as session:
        for statement in ('UPDATE events SET revision=0',
                          'UPDATE events SET deleted_at=now()',
                          'UPDATE events SET deleted_at=now(), deleted_by_user_id=999999'):
            with pytest.raises(IntegrityError):
                with session.begin_nested():
                    session.execute(text(statement))
        assert session.scalar(select(Event)).revision == 1
