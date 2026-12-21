"""数据库分析页的分组汇总与 EAN13 连续区间查询服务。

所有聚合与区间计算都在 SQL 内完成，避免把大量逐件记录读入 Python。
"""

from datetime import date, datetime, time, timedelta
from typing import Optional

from sqlalchemy import DateTime, bindparam, case, func, text
from sqlalchemy.sql.elements import ColumnElement

from src.common.database import Session
from src.common.database.entity import model


class DatabaseAnalysisService:
    """提供库存汇总、滞销/脱销、查看退货的分组汇总与区间查询。"""

    def __init__(self) -> None:
        self._session = Session

    def get_inventory_summary_groups(
        self,
        limit: Optional[int] = None,
        offset: Optional[int] = None,
    ) -> tuple[list[tuple[str, str, int, int, int]], int]:
        """按品牌与产品名称汇总库存件数。

        Returns:
            每行 ``(品牌名称, 产品名称, 总件数, 在库件数, 已售件数)`` 与分组总数。
        """
        total_count = func.count(1).label("total_count")
        unsold_count = func.sum(
            case((model.Inventory.is_sold == 0, 1), else_=0)
        ).label("unsold_count")
        sold_count = func.sum(
            case((model.Inventory.is_sold == 1, 1), else_=0)
        ).label("sold_count")
        query = (
            self._session.query(
                model.Inventory.brand,
                model.Inventory.item_name,
                total_count,
                unsold_count,
                sold_count,
            )
            .group_by(model.Inventory.brand, model.Inventory.item_name)
            .order_by(
                total_count.desc(),
                model.Inventory.brand.asc(),
                model.Inventory.item_name.asc(),
            )
        )
        if limit is not None:
            query = query.limit(limit)
        if offset is not None:
            query = query.offset(offset)
        rows = [
            (
                str(brand),
                str(item_name),
                int(total),
                int(unsold or 0),
                int(sold or 0),
            )
            for brand, item_name, total, unsold, sold in query.all()
        ]

        group_count_query = self._session.query(
            model.Inventory.brand, model.Inventory.item_name
        ).group_by(model.Inventory.brand, model.Inventory.item_name)
        group_count = self._session.query(func.count()).select_from(
            group_count_query.subquery()
        ).scalar()
        return rows, int(group_count or 0)

    def get_inventory_batch_ranges(
        self,
        brand: str,
        item_name: str,
        limit: Optional[int] = None,
        offset: Optional[int] = None,
    ) -> tuple[list[tuple[str, datetime, int, int, int, int, int]], int]:
        """查询指定品牌与产品名称按批次归类的 EAN13 连续区间。

        Returns:
            每行 ``(批次编号, 入库时间, 起始id, 结束id, 件数, 在库件数, 已售件数)``
            与区间总数。
        """
        sql = """
        WITH ordered AS (
            SELECT
                i.id AS id,
                i.is_sold AS is_sold,
                i.batch_id AS batch_id,
                b.batch_serial_number AS batch_serial_number,
                b.created_time AS batch_created_time,
                CASE
                    WHEN LAG(i.id) OVER (
                        PARTITION BY i.batch_id ORDER BY i.id
                    ) = i.id - 1 THEN 0 ELSE 1
                END AS is_new
            FROM inventory i
            JOIN batch b ON i.batch_id = b.id
            WHERE i.brand = :brand AND i.item_name = :item_name
        ),
        grouped AS (
            SELECT
                ordered.*,
                SUM(is_new) OVER (
                    PARTITION BY batch_id ORDER BY id
                ) AS run_group
            FROM ordered
        ),
        ranges AS (
            SELECT
                batch_id,
                batch_serial_number,
                batch_created_time,
                MIN(id) AS start_id,
                MAX(id) AS end_id,
                COUNT(*) AS item_count,
                SUM(CASE WHEN is_sold = 0 THEN 1 ELSE 0 END) AS unsold_count,
                SUM(CASE WHEN is_sold = 1 THEN 1 ELSE 0 END) AS sold_count
            FROM grouped
            GROUP BY batch_id, batch_serial_number, batch_created_time, run_group
        )
        SELECT
            r.batch_serial_number,
            r.batch_created_time,
            r.start_id,
            r.end_id,
            r.item_count,
            r.unsold_count,
            r.sold_count,
            COUNT(*) OVER() AS total_count
        FROM ranges r
        ORDER BY
            r.batch_created_time DESC,
            r.batch_serial_number DESC,
            r.start_id ASC
        """
        return self._execute_range_query(
            sql, {"brand": brand, "item_name": item_name}, limit, offset
        )

    def get_inventory_wave_ranges(
        self,
        brand: str,
        item_name: str,
        limit: Optional[int] = None,
        offset: Optional[int] = None,
    ) -> tuple[list[tuple[str, Optional[datetime], int, int, int, int, int]], int]:
        """查询指定品牌与产品名称按波次归类的 EAN13 连续区间。

        Returns:
            每行 ``(波次编号, 出库时间, 起始id, 结束id, 件数, 在库件数, 已售件数)``
            与区间总数。
        """
        sql = """
        WITH ordered AS (
            SELECT
                i.id AS id,
                i.is_sold AS is_sold,
                COALESCE(i.wave_id, 0) AS wave_key,
                CASE
                    WHEN i.wave_id IS NULL THEN '未出库'
                    ELSE COALESCE(w.wave_serial_number, '')
                END AS wave_serial_number,
                w.created_time AS wave_created_time,
                CASE
                    WHEN LAG(i.id) OVER (
                        PARTITION BY COALESCE(i.wave_id, 0) ORDER BY i.id
                    ) = i.id - 1 THEN 0 ELSE 1
                END AS is_new
            FROM inventory i
            LEFT JOIN wave w ON i.wave_id = w.id
            WHERE i.brand = :brand AND i.item_name = :item_name
        ),
        grouped AS (
            SELECT
                ordered.*,
                SUM(is_new) OVER (
                    PARTITION BY wave_key ORDER BY id
                ) AS run_group
            FROM ordered
        ),
        ranges AS (
            SELECT
                wave_key,
                wave_serial_number,
                wave_created_time,
                MIN(id) AS start_id,
                MAX(id) AS end_id,
                COUNT(*) AS item_count,
                SUM(CASE WHEN is_sold = 0 THEN 1 ELSE 0 END) AS unsold_count,
                SUM(CASE WHEN is_sold = 1 THEN 1 ELSE 0 END) AS sold_count
            FROM grouped
            GROUP BY wave_key, wave_serial_number, wave_created_time, run_group
        )
        SELECT
            r.wave_serial_number,
            r.wave_created_time,
            r.start_id,
            r.end_id,
            r.item_count,
            r.unsold_count,
            r.sold_count,
            COUNT(*) OVER() AS total_count
        FROM ranges r
        ORDER BY
            CASE WHEN r.wave_created_time IS NULL THEN 1 ELSE 0 END,
            r.wave_created_time DESC,
            r.wave_serial_number DESC,
            r.start_id ASC
        """
        return self._execute_range_query(
            sql, {"brand": brand, "item_name": item_name}, limit, offset
        )

    def get_unsold_ranges(
        self,
        brand: str,
        item_name: str,
        batch_serials: list[str],
        limit: Optional[int] = None,
        offset: Optional[int] = None,
    ) -> tuple[list[tuple[str, datetime, int, int, int]], int]:
        """查询指定品牌产品在指定批次中的未售 EAN13 连续区间。

        Returns:
            每行 ``(批次编号, 入库时间, 起始id, 结束id, 件数)`` 与区间总数。
        """
        if not batch_serials:
            return [], 0
        sql = """
        WITH target AS (
            SELECT
                i.id AS id,
                i.batch_id AS batch_id,
                b.batch_serial_number AS batch_serial_number,
                b.created_time AS batch_created_time
            FROM inventory i
            JOIN batch b ON i.batch_id = b.id
            WHERE i.brand = :brand
                AND i.item_name = :item_name
                AND i.is_sold = 0
                AND b.batch_serial_number IN :batch_serials
        ),
        ordered AS (
            SELECT
                target.*,
                CASE
                    WHEN LAG(id) OVER (
                        PARTITION BY batch_id ORDER BY id
                    ) = id - 1 THEN 0 ELSE 1
                END AS is_new
            FROM target
        ),
        grouped AS (
            SELECT
                ordered.*,
                SUM(is_new) OVER (
                    PARTITION BY batch_id ORDER BY id
                ) AS run_group
            FROM ordered
        ),
        ranges AS (
            SELECT
                batch_serial_number,
                batch_created_time,
                MIN(id) AS start_id,
                MAX(id) AS end_id,
                COUNT(*) AS item_count
            FROM grouped
            GROUP BY batch_id, batch_serial_number, batch_created_time, run_group
        )
        SELECT
            r.batch_serial_number,
            r.batch_created_time,
            r.start_id,
            r.end_id,
            r.item_count,
            COUNT(*) OVER() AS total_count
        FROM ranges r
        ORDER BY
            r.batch_created_time DESC,
            r.batch_serial_number DESC,
            r.start_id ASC
        """
        return self._execute_expanding_range_query(
            sql,
            {
                "brand": brand,
                "item_name": item_name,
                "batch_serials": batch_serials,
            },
            limit,
            offset,
        )

    def get_return_summary_groups(
        self,
        start_date: date | None = None,
        end_date: date | None = None,
        limit: Optional[int] = None,
        offset: Optional[int] = None,
    ) -> tuple[list[tuple[str, str, int, int]], int]:
        """按品牌与产品名称汇总退货件数与累计退货次数。

        Returns:
            每行 ``(品牌名称, 产品名称, 退货件数, 累计退货次数)`` 与分组总数。
        """
        conditions = self._return_conditions(start_date, end_date)
        return_count = func.count(model.Inventory.id).label("return_count")
        return_times_sum = func.sum(model.Inventory.return_times).label(
            "return_times_sum"
        )
        query = (
            self._session.query(
                model.Inventory.brand,
                model.Inventory.item_name,
                return_count,
                return_times_sum,
            )
            .join(model.Batch, model.Inventory.batch_id == model.Batch.id)
            .filter(*conditions)
            .group_by(model.Inventory.brand, model.Inventory.item_name)
            .order_by(
                return_times_sum.desc(),
                model.Inventory.brand.asc(),
                model.Inventory.item_name.asc(),
            )
        )
        if limit is not None:
            query = query.limit(limit)
        if offset is not None:
            query = query.offset(offset)
        rows = [
            (str(brand), str(item_name), int(count), int(total or 0))
            for brand, item_name, count, total in query.all()
        ]

        group_count_query = (
            self._session.query(model.Inventory.brand, model.Inventory.item_name)
            .join(model.Batch, model.Inventory.batch_id == model.Batch.id)
            .filter(*conditions)
            .group_by(model.Inventory.brand, model.Inventory.item_name)
        )
        group_count = self._session.query(func.count()).select_from(
            group_count_query.subquery()
        ).scalar()
        return rows, int(group_count or 0)

    def get_return_ranges(
        self,
        brand: str,
        item_name: str,
        start_date: date | None = None,
        end_date: date | None = None,
        limit: Optional[int] = None,
        offset: Optional[int] = None,
    ) -> tuple[list[tuple[str, datetime, int, int, int, int]], int]:
        """查询指定品牌产品在指定日期范围内的退货 EAN13 连续区间。

        Returns:
            每行 ``(批次编号, 入库时间, 起始id, 结束id, 件数, 退货次数合计)``
            与区间总数。
        """
        where_parts = [
            "i.return_times > 0",
            "i.brand = :brand",
            "i.item_name = :item_name",
        ]
        params: dict[str, object] = {"brand": brand, "item_name": item_name}
        if start_date is not None:
            where_parts.append("b.created_time >= :start_time")
            params["start_time"] = datetime.combine(start_date, time.min)
        if end_date is not None:
            where_parts.append("b.created_time < :end_time")
            params["end_time"] = datetime.combine(
                end_date + timedelta(days=1), time.min
            )
        where_sql = " AND ".join(where_parts)
        sql = f"""
        WITH target AS (
            SELECT
                i.id AS id,
                i.batch_id AS batch_id,
                i.return_times AS return_times,
                b.batch_serial_number AS batch_serial_number,
                b.created_time AS batch_created_time
            FROM inventory i
            JOIN batch b ON i.batch_id = b.id
            WHERE {where_sql}
        ),
        ordered AS (
            SELECT
                target.*,
                CASE
                    WHEN LAG(id) OVER (
                        PARTITION BY batch_id ORDER BY id
                    ) = id - 1 THEN 0 ELSE 1
                END AS is_new
            FROM target
        ),
        grouped AS (
            SELECT
                ordered.*,
                SUM(is_new) OVER (
                    PARTITION BY batch_id ORDER BY id
                ) AS run_group
            FROM ordered
        ),
        ranges AS (
            SELECT
                batch_serial_number,
                batch_created_time,
                MIN(id) AS start_id,
                MAX(id) AS end_id,
                COUNT(*) AS item_count,
                SUM(return_times) AS return_sum
            FROM grouped
            GROUP BY batch_id, batch_serial_number, batch_created_time, run_group
        )
        SELECT
            r.batch_serial_number,
            r.batch_created_time,
            r.start_id,
            r.end_id,
            r.item_count,
            r.return_sum,
            COUNT(*) OVER() AS total_count
        FROM ranges r
        ORDER BY
            r.batch_created_time DESC,
            r.batch_serial_number DESC,
            r.start_id ASC
        """
        return self._execute_dated_range_query(sql, params, limit, offset)

    @staticmethod
    def _return_conditions(
        start_date: date | None, end_date: date | None
    ) -> list[ColumnElement[bool]]:
        """构建退货统计共用的过滤条件。"""
        conditions: list[ColumnElement[bool]] = [
            model.Inventory.return_times > 0
        ]
        if start_date is not None:
            conditions.append(
                model.Batch.created_time >= datetime.combine(start_date, time.min)
            )
        if end_date is not None:
            conditions.append(
                model.Batch.created_time
                < datetime.combine(end_date + timedelta(days=1), time.min)
            )
        return conditions

    @staticmethod
    def _pagination_sql(limit: Optional[int], offset: Optional[int]) -> str:
        """生成分页 SQL 片段。"""
        if limit is None and offset is None:
            return ""
        if limit is None:
            return "LIMIT -1 OFFSET :offset"
        if offset is None:
            return "LIMIT :limit"
        return "LIMIT :limit OFFSET :offset"

    @staticmethod
    def _add_pagination_params(
        params: dict[str, object],
        limit: Optional[int],
        offset: Optional[int],
    ) -> None:
        """把分页参数写入绑定参数字典。"""
        if limit is not None:
            params["limit"] = limit
        if offset is not None:
            params["offset"] = offset

    def _execute_range_query(
        self,
        sql: str,
        params: dict[str, object],
        limit: Optional[int],
        offset: Optional[int],
    ) -> tuple[list[tuple], int]:
        """执行普通区间 SQL 并提取区间总数。"""
        bind_params = dict(params)
        self._add_pagination_params(bind_params, limit, offset)
        statement = text(sql + self._pagination_sql(limit, offset)).bindparams(
            bindparam("brand"), bindparam("item_name")
        )
        rows = self._session.execute(statement, bind_params).all()
        if not rows:
            return [], 0
        total_count = int(rows[0][-1] or 0)
        return [tuple(row[:-1]) for row in rows], total_count

    def _execute_expanding_range_query(
        self,
        sql: str,
        params: dict[str, object],
        limit: Optional[int],
        offset: Optional[int],
    ) -> tuple[list[tuple], int]:
        """执行包含 IN 展开参数的区间 SQL 并提取区间总数。"""
        bind_params = dict(params)
        self._add_pagination_params(bind_params, limit, offset)
        statement = text(sql + self._pagination_sql(limit, offset)).bindparams(
            bindparam("brand"),
            bindparam("item_name"),
            bindparam("batch_serials", expanding=True),
        )
        rows = self._session.execute(statement, bind_params).all()
        if not rows:
            return [], 0
        total_count = int(rows[0][-1] or 0)
        return [tuple(row[:-1]) for row in rows], total_count

    def _execute_dated_range_query(
        self,
        sql: str,
        params: dict[str, object],
        limit: Optional[int],
        offset: Optional[int],
    ) -> tuple[list[tuple], int]:
        """执行带日期过滤的区间 SQL 并提取区间总数。"""
        bind_params = dict(params)
        self._add_pagination_params(bind_params, limit, offset)
        bind_list = [bindparam("brand"), bindparam("item_name")]
        if "start_time" in params:
            bind_list.append(bindparam("start_time", type_=DateTime))
        if "end_time" in params:
            bind_list.append(bindparam("end_time", type_=DateTime))
        statement = text(sql + self._pagination_sql(limit, offset)).bindparams(
            *bind_list
        )
        rows = self._session.execute(statement, bind_params).all()
        if not rows:
            return [], 0
        total_count = int(rows[0][-1] or 0)
        return [tuple(row[:-1]) for row in rows], total_count
