"""Dry-run by default; apply only the exact reviewed plan as an active admin."""
import argparse
import json
import os

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from fa26ai42_backend.config_conversion import plan_conversion, apply_conversion
from fa26ai42_backend.models import User


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply",action="store_true")
    parser.add_argument("--actor",help="Existing active administrator username")
    parser.add_argument("--expected-plan-checksum")
    args=parser.parse_args()
    if args.apply and (not args.actor or not args.expected_plan_checksum):
        parser.error("--apply requires --actor and --expected-plan-checksum from the reviewed dry-run")
    engine=create_engine(os.environ["DATABASE_URL"])
    try:
        with sessionmaker(engine).begin() as session:
            plan=plan_conversion(session)
            public={"dry_run":not args.apply,"plan_checksum":plan["plan_checksum"],"blockers":plan["blockers"],
                "items":[{key:value for key,value in item.items() if key not in ("config","source_id")} | {"preserved_roots":list(item["config"])} for item in plan["items"]]}
            if args.apply:
                actor=session.scalar(select(User).where(User.username==args.actor))
                public["created_revisions"]=apply_conversion(session,actor.id if actor else -1,args.expected_plan_checksum)
            print(json.dumps(public,ensure_ascii=False,indent=2))
    finally:
        engine.dispose()


if __name__=="__main__":
    main()
