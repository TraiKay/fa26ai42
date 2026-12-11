"""Read-only inventory of historical grouping after independent alert cutover."""
import argparse
import json
import os

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from fa26ai42_backend.event_groups import backfill_groups


def main():
    parser = argparse.ArgumentParser(description="Gom nhóm lịch sử; mặc định chỉ dry-run")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--batch-size", type=int, default=500)
    arguments = parser.parse_args()
    if arguments.apply:
        parser.error("Gom nhóm đã dừng trong API3, chỉ hỗ trợ dry-run")
    if arguments.batch_size < 1:
        parser.error("batch-size phải dương")
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        parser.error("Thiếu DATABASE_URL; không tự chọn database")
    engine = create_engine(database_url)
    try:
        with Session(engine) as session:
            print(json.dumps(backfill_groups(session, dry_run=not arguments.apply, batch_size=arguments.batch_size)))
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
