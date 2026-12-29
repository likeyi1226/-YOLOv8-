"""为 M7 之前已确认且已绑定责任人的违规补扣安全积分。

用法（backend 目录下）：
    python -m app.scripts.backfill_points
可重复执行：同一违规同一责任人不会重复扣分。
"""
from sqlalchemy import select

from app.db.session import SessionLocal
from app.models import ViolationRecord
from app.services.points import apply_violation_deduction


def main() -> None:
    with SessionLocal() as db:
        violations = db.scalars(
            select(ViolationRecord).where(
                ViolationRecord.status == "confirmed",
                ViolationRecord.user_id.is_not(None),
            )
        ).all()
        deducted = 0
        for violation in violations:
            log = apply_violation_deduction(
                db, violation, violation.confirmed_by
            )
            if log is not None:
                deducted += 1
        db.commit()
    print(f"已确认且已绑定责任人的违规 {len(violations)} 条，新扣分 {deducted} 条")


if __name__ == "__main__":
    main()
