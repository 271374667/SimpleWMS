class SpeechText:
    """业务播报文案的整句文本拼装（纯逻辑，不涉及播放）。

    所有方法返回完整中文句子，交给 TTS 整句合成，避免切片拼接导致的生硬与吞字。
    数字使用中文读法且只支持 0-9999（件数、批次/波次末 3 位序号足够）。

    Note:
        文案按自然完整语句书写，短词之间不要插入逗号制造碎句，否则 VITS 的停顿与语调会异常；
        逗号只用于自然分句（如确认句中的数量与波次/批次之间）。
        sherpa-onnx VITS 通过 ``lexicon.txt`` 把文字转为音素，同音字会得到相同音素、无法改善清晰度，
        误用异调同音字反而会改变声调；遇到多音字或词条缺失时应直接改文案或补词条。
    """

    SYS_RETURN_ON: str = "已进入退货模式"
    SYS_RETURN_OFF: str = "已退出退货模式"
    SYS_NO_DATA: str = "当前没有数据"
    SYS_CLEARED: str = "当前表格已经清空"
    SYS_ROW_DELETED: str = "已删除当前记录"
    SYS_VOICE_ON: str = "语音播报已开启"
    SYS_EXPORT_START: str = "开始导出数据"
    SYS_EXPORT_SUCCESS: str = "导出成功"
    SYS_EXPORT_FAIL: str = "导出失败"
    SYS_DB_EXPORT_START: str = "开始导出数据库"
    SYS_DB_EXPORT_SUCCESS: str = "数据库导出成功"
    SYS_DB_EXPORT_FAIL: str = "数据库导出失败"
    SYS_DB_IMPORT_CONFIRM: str = "导入会清空当前数据库，确认导入吗"
    SYS_DB_IMPORT_START: str = "开始导入数据库"
    SYS_DB_IMPORT_SUCCESS: str = "数据库导入成功"
    SYS_DB_IMPORT_FAIL: str = "数据库导入失败"
    SYS_BACKUP_SUCCESS: str = "数据库备份成功"
    SYS_BACKUP_FAIL: str = "数据库备份失败"
    SYS_RESTORE_CONFIRM: str = "恢复备份会覆盖当前数据库，确认恢复吗"
    SYS_RESTORE_SUCCESS: str = "数据库恢复成功，请重启软件"
    SYS_RESTORE_FAIL: str = "数据库恢复失败"

    ERR_BARCODE: str = "条码无效"
    ERR_DUP: str = "请勿重复添加"
    ERR_NOT_FOUND: str = "商品不存在"
    ERR_SOLD: str = "商品已出库"
    ERR_NOT_RETURNABLE: str = "该商品不可退货"
    ERR_RETURN_MODE_FIRST: str = "请先开启退货模式"
    ERR_NEED_NAME: str = "请填写商品名称"
    ERR_NEED_BRAND: str = "请填写品牌"
    ERR_NEED_PRICE: str = "请填写价格"
    ERR_BATCH_TOO_BIG: str = "批次号过大"
    ERR_BATCH_LIMIT: str = "批次号已达上限"
    ERR_EXIT_RETURN_MODE: str = "请先退出退货模式"
    ERR_STORAGE_FAIL: str = "入库失败"
    ERR_RETRIEVAL_FAIL: str = "出库失败"
    ERR_RETURN_FAIL: str = "退货失败"
    ERR_STORAGE_EXPORT_FAIL: str = "入库已写入，导出失败"
    ERR_RETRIEVAL_EXPORT_FAIL: str = "出库已写入，导出失败"
    ERR_RETURN_EXPORT_FAIL: str = "退货已写入，导出失败"

    _DIGITS: tuple[str, ...] = (
        "零",
        "一",
        "二",
        "三",
        "四",
        "五",
        "六",
        "七",
        "八",
        "九",
    )

    @staticmethod
    def number_text(number: int) -> str:
        """把 0-9999 的整数转换为中文读法文本。

        Args:
            number: 要读出的整数，范围 0-9999。

        Returns:
            中文读法文本，例如 12 -> ``十二``、105 -> ``一百零五``、1010 -> ``一千零一十``。

        Raises:
            ValueError: 数字不在 0-9999 范围内。
        """
        if not 0 <= number <= 9999:
            raise ValueError(f"数字超出 0-9999 范围: {number}")
        if number == 0:
            return "零"
        digits = (
            (number // 1000) % 10,
            (number // 100) % 10,
            (number // 10) % 10,
            number % 10,
        )
        units = ("千", "百", "十", "")
        parts: list[str] = []
        started = False
        zero_pending = False
        for digit, unit in zip(digits, units):
            if digit == 0:
                if started:
                    zero_pending = True
                continue
            if started and zero_pending:
                parts.append("零")
                zero_pending = False
            if unit == "十" and digit == 1 and not started:
                parts.append("十")
            else:
                parts.append(f"{SpeechText._DIGITS[digit]}{unit}")
            started = True
        return "".join(parts)

    @staticmethod
    def count_phrase(count: int) -> str:
        """生成"共N件"文本。"""
        return f"共{SpeechText.number_text(count)}件"

    @staticmethod
    def _wave_or_batch_clause(numbers: list[int], unit: str, multi_text: str) -> str:
        unique = sorted({number for number in numbers if 1 <= number <= 999})
        if len(unique) == 1:
            return f"第{SpeechText.number_text(unique[0])}{unit}"
        if len(unique) > 1:
            return multi_text
        return ""

    @staticmethod
    def outbound_confirm(count: int, waves: list[int]) -> str:
        """生成出库确认前读回句"共N件，第X波，确认出库吗"。"""
        clause = SpeechText._wave_or_batch_clause(waves, "波", "多个波次")
        if clause:
            return f"{SpeechText.count_phrase(count)}，{clause}，确认出库吗"
        return f"{SpeechText.count_phrase(count)}，确认出库吗"

    @staticmethod
    def outbound_success(count: int) -> str:
        """生成"出库成功，共N件"文本。"""
        return f"出库成功，{SpeechText.count_phrase(count)}"

    @staticmethod
    def storage_confirm(count: int, batches: list[int]) -> str:
        """生成入库确认前读回句"共N件，第X批，确认入库吗"。"""
        clause = SpeechText._wave_or_batch_clause(batches, "批", "多个批次")
        if clause:
            return f"{SpeechText.count_phrase(count)}，{clause}，确认入库吗"
        return f"{SpeechText.count_phrase(count)}，确认入库吗"

    @staticmethod
    def storage_added(count: int, batches: list[int]) -> str:
        """生成"已添加N件，第X批"文本。"""
        clause = SpeechText._wave_or_batch_clause(batches, "批", "多个批次")
        base = f"已添加{SpeechText.number_text(count)}件"
        return f"{base}，{clause}" if clause else base

    @staticmethod
    def storage_success(count: int) -> str:
        """生成"入库成功，共N件"文本。"""
        return f"入库成功，{SpeechText.count_phrase(count)}"

    @staticmethod
    def return_confirm(count: int) -> str:
        """生成"共N件，确认退货吗"文本。"""
        return f"{SpeechText.count_phrase(count)}，确认退货吗"

    @staticmethod
    def return_success(count: int) -> str:
        """生成"退货成功，共N件"文本。"""
        return f"退货成功，{SpeechText.count_phrase(count)}"
