import loguru

from src.common.database import get_session
from src.common.database.entity import model


class ClearService:
    def __init__(self):
        self._session = get_session()

    def clear_all(self, commit: bool = True) -> None:
        """清空全部库存、批次与波次数据。

        Args:
            commit: 是否在本次调用结束时提交事务；为 False 时由调用方统一提交。
        """
        try:
            # 只清除其中的数据,不清除表
            self.clear_wave(commit=commit)
            self.clear_batch(commit=commit)
            self.clear_inventory(commit=commit)
        except Exception:
            if not commit:
                self._session.rollback()
            raise

        loguru.logger.success("清空数据库完成")

    def clear_inventory(self, commit: bool = True) -> None:
        """清空库存表。"""
        self._session.query(model.Inventory).delete()
        if commit:
            self._session.commit()
        loguru.logger.success("清空库存完成")

    def clear_batch(self, commit: bool = True) -> None:
        """清空批次表。"""
        self._session.query(model.Batch).delete()
        if commit:
            self._session.commit()
        loguru.logger.success("清空批次完成")

    def clear_wave(self, commit: bool = True) -> None:
        """清空波次表。"""
        self._session.query(model.Wave).delete()
        if commit:
            self._session.commit()
        loguru.logger.success("清空波次完成")


if __name__ == "__main__":
    clear_service = ClearService()
    clear_service.clear_all()
