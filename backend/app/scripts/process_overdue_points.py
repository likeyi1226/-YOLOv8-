"""结算逾期未整改的追加扣分，可由 Windows 任务计划 / cron 定时执行。

用法（backend 目录下）：
    python -m app.scripts.process_overdue_points
"""
from app.db.session import SessionLocal
from app.services.points import settle_overdue_points


def main() -> None:
    with SessionLocal() as db:
        result = settle_overdue_points(db)
    print(
        "逾期结算完成："
        f"追加扣分整改单 {result['settled_orders']} 条，"
        f"跳过 {result['skipped_orders']} 条，"
        f"共扣 {result['deducted_points']} 分"
    )


if __name__ == "__main__":
    main()
