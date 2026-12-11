"""Dry-run config3 conversion, apply only the reviewed checksum as an admin."""
import argparse
import json
import os

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from fa26ai42_backend.config_conversion_v3 import apply_conversion, plan_conversion
from fa26ai42_backend.models import User


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--actor')
    parser.add_argument('--expected-plan-checksum')
    args = parser.parse_args()
    if not os.getenv('DATABASE_URL'):
        parser.error('DATABASE_URL is required, no database is selected automatically')
    if args.apply and (not args.actor or not args.expected_plan_checksum):
        parser.error('--apply requires --actor and the reviewed --expected-plan-checksum')
    engine = create_engine(os.environ['DATABASE_URL'])
    try:
        with sessionmaker(engine).begin() as session:
            plan = plan_conversion(session)
            output = {'dry_run':not args.apply, 'plan_checksum':plan['plan_checksum'], 'blockers':plan['blockers'],
                      'items':[{key:value for key,value in item.items() if key not in ('config','source_id')} |
                               {'preserved_roots':list(item['config'])} for item in plan['items']]}
            if args.apply:
                actor = session.scalar(select(User).where(User.username==args.actor))
                output['created_revisions'] = apply_conversion(session, actor.id if actor else -1, args.expected_plan_checksum)
            print(json.dumps(output, ensure_ascii=False, indent=2))
    finally:
        engine.dispose()


if __name__ == '__main__':
    main()
