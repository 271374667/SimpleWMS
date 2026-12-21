import locale
import re
from datetime import datetime

from barcode import EAN13

# locale.setlocale(locale.LC_CTYPE, 'Chinese')
locale.setlocale(locale.LC_ALL, "zh_CN.UTF-8")


class Converter:
    pass


class BatchConverter(Converter):
    @staticmethod
    def convert_batch_serial_number_to_datetime(batch_serial_number: str) -> datetime:
        """将批次序号转换为时间"""
        year = int(batch_serial_number[:4])
        month = int(batch_serial_number[4:6])
        # 因为批次的时间是以月为单位的，所以日期部分是未知的，这里默认为1号
        return datetime(year=year, month=month, day=1)

    @staticmethod
    def convert_batch_serial_number_to_batch_name(batch_serial_number: str) -> str:
        """将批次序号转换为批次名称"""
        batch_number = int(batch_serial_number[-3:])
        return BatchConverter.convert_batch_serial_number_to_datetime(
            batch_serial_number
        ).strftime(f"%Y年%m月第{batch_number:03d}批")

    @staticmethod
    def convert_batch_name_to_batch_serial_number(batch_name: str) -> str:
        """将批次名称转换为批次序号"""
        # 根据正则表达式匹配出年月,以及批次序号
        pattern = re.compile(r"(\d{4})年(\d{2})月第(\d{3})批")
        result = pattern.findall(batch_name)
        if not result:
            raise ValueError("The input is not a valid batch name.")
        year, month, batch_number = result[0]
        return f"{year}{int(month):02d}{int(batch_number):03d}"

    @staticmethod
    def convert_int_to_batch_serial_number(batch_number: int) -> str:
        """将批次数字转换为当天的批次编号"""
        today = datetime.today()
        return f"{today.year}{today.month:02d}{batch_number:03d}"

    @staticmethod
    def convert_batch_serial_number_to_int(batch_serial_number: str) -> int:
        """将批次序号转换为批次数字"""
        return int(batch_serial_number[-3:])


class WaveConverter(Converter):
    @staticmethod
    def convert_wave_serial_number_to_datetime(wave_serial_number: str) -> datetime:
        """将波次序号转换为时间（支持 9 位旧格式和 11 位新格式）"""
        year = int(wave_serial_number[:4])
        month = int(wave_serial_number[4:6])
        if len(wave_serial_number) >= 11:
            day = int(wave_serial_number[6:8])
        else:
            day = 1  # 旧 9 位格式不含日，默认取 1
        return datetime(year=year, month=month, day=day)

    @staticmethod
    def convert_wave_serial_number_to_wave_name(wave_serial_number: str) -> str:
        """将波次序号转换为波次名称"""
        wave_number = int(wave_serial_number[-3:])
        dt = WaveConverter.convert_wave_serial_number_to_datetime(wave_serial_number)
        return dt.strftime(f"%Y年%m月%d日第{wave_number:03d}波")

    @staticmethod
    def convert_wave_name_to_wave_serial_number(wave_name: str) -> str:
        """将波次名称转换为波次序号"""
        pattern = re.compile(r"(\d{4})年(\d{2})月(\d{2})日第(\d{3})波")
        result = pattern.findall(wave_name)
        if not result:
            raise ValueError("The input is not a valid wave name.")
        year, month, day, wave_number = result[0]
        return f"{year}{int(month):02d}{int(day):02d}{int(wave_number):03d}"

    @staticmethod
    def convert_int_to_wave_serial_number(wave_number: int) -> str:
        """将波次数字转换为当天的波次编号（YYYYMMDDNNN）"""
        today = datetime.today()
        return f"{today.year}{today.month:02d}{today.day:02d}{wave_number:03d}"

    @staticmethod
    def convert_wave_serial_number_to_int(wave_serial_number: str) -> int:
        """将波次序号转换为波次数字（取末尾 3 位序号）"""
        return int(wave_serial_number[-3:])


class EAN13Converter(Converter):
    @staticmethod
    def convert_length12str_to_ean13(number12length: str) -> str:
        """将12位数字字符串转换为EAN13条形码"""
        if len(number12length) != 12:
            raise ValueError("The length of the input must be 12.")
        return EAN13(number12length).get_fullcode()

    @staticmethod
    def convert_ean13_to_length12str(ean13: str) -> str:
        """将EAN13条形码转换为12位数字字符串"""
        if len(ean13) != 13:
            raise ValueError(f"The length of the input must be 13.Current are {ean13}")
        # Remove the check digit
        return ean13[:-1]

    @staticmethod
    def convert_id_to_ean13(item_id: int) -> str:
        """将数字转换为EAN13条形码"""
        return EAN13Converter.convert_length12str_to_ean13(str(item_id).zfill(12))

    @staticmethod
    def calculate_check_digit(number12length: str) -> str:
        """按 EAN13 规则计算 12 位数字字符串的校验位。

        Args:
            number12length: 12 位数字字符串（不含校验位）。

        Returns:
            一位数字校验位字符串。

        Raises:
            ValueError: 输入并非 12 位数字。
        """
        if len(number12length) != 12 or not number12length.isdigit():
            raise ValueError(
                f"计算校验位需要 12 位数字字符串，当前输入为: {number12length}"
            )
        total = sum(
            int(digit) * (1 if index % 2 == 0 else 3)
            for index, digit in enumerate(number12length)
        )
        return str((10 - total % 10) % 10)

    @staticmethod
    def format_id_to_ean13(item_id: int) -> str:
        """快速将库存 id 格式化为完整 13 位 EAN13（不依赖条码库对象）。"""
        payload = str(item_id).zfill(12)
        return payload + EAN13Converter.calculate_check_digit(payload)

    @staticmethod
    def convert_ean13_to_id(ean13: str) -> int:
        """将EAN13条形码转换为数字"""
        return int(EAN13Converter.convert_ean13_to_length12str(ean13))


if __name__ == "__main__":
    print()
    # print(convert_batch_serial_number_to_datetime('202401001'))
    # print(BatchConverter.convert_batch_name_to_batch_serial_number('2024年01月第040批'))
    # print(EAN13Converter.convert_id_to_ean13(7))
    # print(WaveConverter.convert_int_to_wave_serial_number(1))
    # print(EAN13Converter.convert_ean13_to_id('0000000114059'))
    # print(EAN13Converter.convert_ean13_to_id('0000001195842'))
    print(EAN13Converter.convert_id_to_ean13(11955))
    print(EAN13Converter.convert_id_to_ean13(11956))
    print(EAN13Converter.convert_id_to_ean13(11957))
    print(EAN13Converter.convert_id_to_ean13(11958))
    print(EAN13Converter.convert_id_to_ean13(11954))
