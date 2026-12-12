"""远程会诊受理派单系统。

把基层提交的会诊申请「病情简介」跑成一张固定列会诊要素表 + 派单建议 + 缺件清单，
人工逐条确认后一次写回区域远程会诊平台，形成正式受理结论。

交付形态：桌面常驻小工具（PySide6 主窗口 + 系统托盘 + 本机 SQLite）。
"""

__version__ = "0.1.0"

__all__ = ["__version__", "PRODUCT_NAME_ZH", "DELIVERY_FORM"]

PRODUCT_NAME_ZH = "远程会诊受理派单系统"
DELIVERY_FORM = "桌面常驻小工具（PySide6 主窗口 + 系统托盘 + 本机 SQLite）"
