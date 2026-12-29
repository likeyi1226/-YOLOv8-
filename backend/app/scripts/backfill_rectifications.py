"""为历史上已确认但还没有整改单的违规记录补建整改单。

用法（backend 目录下）：
    python -m app.scripts.backfill_rectifications
"""
from sqlalchemy import select

from app.db.session import SessionLocal
from app.models import RectificationOrder, ViolationRecord
from app.services.rectifications import ensure_rectification_order


def main() -> None:
    with SessionLocal() as db:
        violations = db.scalars(
            select(ViolationRecord).where(ViolationRecord.status == "confirmed")
        ).all()
        created = 0
        for violation in violations:
            exists = db.scalar(
                select(RectificationOrder).where(
                    RectificationOrder.violation_id == violation.id
                )
            )
            if exists is None:
                ensure_rectification_order(db, violation, violation.confirmed_by)
                created += 1
        db.commit()
    print(f"已确认违规 {len(violations)} 条，新建整改单 {created} 条")


if __name__ == "__main__":
    main()
