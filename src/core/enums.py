from enum import Enum, auto


class BasicSearchCombboxOperationEnum(Enum):
    Equal = 0
    Greater = auto()
    Less = auto()


class DatabasePresetViewEnum(Enum):
    """数据库页基础搜索的预置视图。"""

    Custom = 0
    InStock = auto()
    MonthlyInbound = auto()
    MonthlyOutbound = auto()
    BatchDetail = auto()


class TimeFilterEnum(Enum):
    Today = 0
    Week = auto()
    FiftenDays = auto()
    Month = auto()
    All = auto()


class AccountPermissionEnum(Enum):
    Admin = 0
    Viewer = auto()
    Worker = auto()
