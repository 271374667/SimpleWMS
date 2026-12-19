class SpeechText:
    """业务播报文案的片段序列拼装（纯逻辑，不涉及播放）。

    方法返回片段键列表，由 :class:`VoiceAssembler` 查表拼接为语音。
    所有剩余中文数字均按中文读法展开为复合数字片段（0-9999）。
    """

    WORD_GONG: str = "WORD_GONG"
    WORD_JIAN: str = "WORD_JIAN"
    WORD_DI: str = "WORD_DI"
    WORD_BO: str = "WORD_BO"
    WORD_PI: str = "WORD_PI"

    TPL_RETRIEVAL_OK: str = "TPL_RETRIEVAL_OK"
    TPL_STORAGE_OK: str = "TPL_STORAGE_OK"
    TPL_RETURN_OK: str = "TPL_RETURN_OK"
    TPL_ADDED: str = "TPL_ADDED"
    TPL_CONFIRM_OUT: str = "TPL_CONFIRM_OUT"
    TPL_CONFIRM_IN: str = "TPL_CONFIRM_IN"
    TPL_CONFIRM_RETURN: str = "TPL_CONFIRM_RETURN"
    TPL_MULTI_WAVES: str = "TPL_MULTI_WAVES"
    TPL_MULTI_BATCHES: str = "TPL_MULTI_BATCHES"

    SYS_RETURN_ON: str = "SYS_RETURN_ON"
    SYS_RETURN_OFF: str = "SYS_RETURN_OFF"
    SYS_NO_DATA: str = "SYS_NO_DATA"
    SYS_CLEARED: str = "SYS_CLEARED"
    SYS_VOICE_ON: str = "SYS_VOICE_ON"

    ERR_BARCODE: str = "ERR_BARCODE"
    ERR_DUP: str = "ERR_DUP"
    ERR_NOT_FOUND: str = "ERR_NOT_FOUND"
    ERR_SOLD: str = "ERR_SOLD"
    ERR_NOT_RETURNABLE: str = "ERR_NOT_RETURNABLE"
    ERR_RETURN_MODE_FIRST: str = "ERR_RETURN_MODE_FIRST"
    ERR_NEED_NAME: str = "ERR_NEED_NAME"
    ERR_NEED_BRAND: str = "ERR_NEED_BRAND"
    ERR_NEED_PRICE: str = "ERR_NEED_PRICE"
    ERR_BATCH_TOO_BIG: str = "ERR_BATCH_TOO_BIG"
    ERR_BATCH_LIMIT: str = "ERR_BATCH_LIMIT"
    ERR_EXIT_RETURN_MODE: str = "ERR_EXIT_RETURN_MODE"
    ERR_STORAGE_FAIL: str = "ERR_STORAGE_FAIL"
    ERR_RETRIEVAL_FAIL: str = "ERR_RETRIEVAL_FAIL"
    ERR_RETURN_FAIL: str = "ERR_RETURN_FAIL"

    @staticmethod
    def number_segments(number: int) -> list[str]:
        """把 0-9999 的整数转换为复合数字片段键序列。

        Args:
            number: 要读出的整数，范围 0-9999。

        Returns:
            片段键序列，例如 105 -> ``["NUM_HUNDREDS_1", "NUM_0", "NUM_5"]``。

        Raises:
            ValueError: 数字不在 0-9999 范围内。
        """
        if not 0 <= number <= 9999:
            raise ValueError(f"数字超出 0-9999 范围: {number}")
        if number == 0:
            return ["NUM_0"]
        digits = [
            (number // 1000) % 10,
            (number // 100) % 10,
            (number // 10) % 10,
            number % 10,
        ]
        kinds = ["THOUSANDS", "HUNDREDS", "TENS", "ONES"]
        out: list[str] = []
        started = False
        zero_pending = False
        for digit, kind in zip(digits, kinds):
            if digit == 0:
                if started:
                    zero_pending = True
                continue
            if started and zero_pending:
                out.append("NUM_0")
                zero_pending = False
            if kind == "THOUSANDS":
                out.append(f"NUM_THOUSANDS_{digit}")
            elif kind == "HUNDREDS":
                out.append(f"NUM_HUNDREDS_{digit}")
            elif kind == "TENS":
                if digit == 1 and not started:
                    out.append("NUM_10")
                else:
                    out.append(f"NUM_TENS_{digit}")
            else:
                out.append(f"NUM_{digit}")
            started = True
        return out

    @staticmethod
    def count_phrase(count: int) -> list[str]:
        """生成"共N件"的片段序列。

        Args:
            count: 件数。

        Returns:
            片段键序列。
        """
        return [
            SpeechText.WORD_GONG,
            *SpeechText.number_segments(count),
            SpeechText.WORD_JIAN,
        ]

    @staticmethod
    def fixed(*keys: str) -> list[str]:
        """把固定短句片段键组装为片段序列。

        Args:
            *keys: 固定短句片段键。

        Returns:
            片段键列表。
        """
        return list(keys)

    @staticmethod
    def _wave_or_batch_clause(numbers: list[int], single_key: str, unit_key: str, multi_key: str) -> list[str]:
        unique = sorted({number for number in numbers if 1 <= number <= 999})
        if len(unique) == 1:
            return [single_key, *SpeechText.number_segments(unique[0]), unit_key]
        if len(unique) > 1:
            return [multi_key]
        return []

    @staticmethod
    def outbound_confirm(count: int, waves: list[int]) -> list[str]:
        """生成出库确认前读回句"共N件，第X波，确认出库吗"。

        Args:
            count: 出库件数。
            waves: 表格行对应的波次序号列表。

        Returns:
            片段键序列。
        """
        clause = SpeechText._wave_or_batch_clause(
            waves, SpeechText.WORD_DI, SpeechText.WORD_BO, SpeechText.TPL_MULTI_WAVES
        )
        return [
            *SpeechText.count_phrase(count),
            *clause,
            SpeechText.TPL_CONFIRM_OUT,
        ]

    @staticmethod
    def outbound_success(count: int) -> list[str]:
        """生成"出库成功，共N件"的片段序列。

        Args:
            count: 出库件数。

        Returns:
            片段键序列。
        """
        return [
            SpeechText.TPL_RETRIEVAL_OK,
            *SpeechText.number_segments(count),
            SpeechText.WORD_JIAN,
        ]

    @staticmethod
    def storage_confirm(count: int, batches: list[int]) -> list[str]:
        """生成入库确认前读回句"共N件，第X批，确认入库吗"。

        Args:
            count: 入库件数。
            batches: 表格行对应的批次序号列表。

        Returns:
            片段键序列。
        """
        clause = SpeechText._wave_or_batch_clause(
            batches, SpeechText.WORD_DI, SpeechText.WORD_PI, SpeechText.TPL_MULTI_BATCHES
        )
        return [
            *SpeechText.count_phrase(count),
            *clause,
            SpeechText.TPL_CONFIRM_IN,
        ]

    @staticmethod
    def storage_added(count: int, batches: list[int]) -> list[str]:
        """生成"已添加N件，第X批"的片段序列。

        Args:
            count: 本次添加的件数。
            batches: 添加行对应的批次序号列表。

        Returns:
            片段键序列。
        """
        clause = SpeechText._wave_or_batch_clause(
            batches, SpeechText.WORD_DI, SpeechText.WORD_PI, SpeechText.TPL_MULTI_BATCHES
        )
        return [
            SpeechText.TPL_ADDED,
            *SpeechText.number_segments(count),
            SpeechText.WORD_JIAN,
            *clause,
        ]

    @staticmethod
    def storage_success(count: int) -> list[str]:
        """生成"入库成功，共N件"的片段序列。

        Args:
            count: 入库件数。

        Returns:
            片段键序列。
        """
        return [
            SpeechText.TPL_STORAGE_OK,
            *SpeechText.number_segments(count),
            SpeechText.WORD_JIAN,
        ]

    @staticmethod
    def return_confirm(count: int) -> list[str]:
        """生成"共N件，确认退货吗"的片段序列。

        Args:
            count: 退货件数。

        Returns:
            片段键序列。
        """
        return [*SpeechText.count_phrase(count), SpeechText.TPL_CONFIRM_RETURN]

    @staticmethod
    def return_success(count: int) -> list[str]:
        """生成"退货成功，共N件"的片段序列。

        Args:
            count: 退货件数。

        Returns:
            片段键序列。
        """
        return [
            SpeechText.TPL_RETURN_OK,
            *SpeechText.number_segments(count),
            SpeechText.WORD_JIAN,
        ]
