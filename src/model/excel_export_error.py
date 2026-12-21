"""数据库写入成功后 Excel 导出失败的领域异常。"""


class ExcelExportError(RuntimeError):
    """表示数据库事务已经提交，但后续生成 Excel 文件失败。"""
