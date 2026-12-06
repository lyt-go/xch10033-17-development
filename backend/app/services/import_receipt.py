"""检测导入回单工作流各聚合的通用资源服务。

富工作流操作在 app.routers.import_flow / app.services.import_flow 中实现；
这里让九个新存储模块同时接入既有的统一资源路由（列表/详情/导出/通用动作），
保持「全部模块共享一套资源路由」的脚手架约定。
"""
from __future__ import annotations

from app.services.base import BaseModuleService


class ImportReceiptService(BaseModuleService):
    MODULE = "import_receipt"
    ENTITY = "检测导入回单"
    LIST_FIELDS = ["回单号", "批次号", "检测编号", "来源文件", "版次名称", "方法名称", "方法版本", "导入人", "导入时间", "状态"]
    REQUIRED_FIELDS = ["回单号", "检测编号", "来源文件"]
    STATUS_ORDER = ["已载入", "已质控启用", "已交检测台", "已纳入签发", "已退回"]
    ACTION_RULES = {
        "质控启用": "已质控启用",
        "交检测台": "已交检测台",
        "纳入签发": "已纳入签发",
        "退回补正": "已退回",
    }


class DetectionCaseService(BaseModuleService):
    MODULE = "detection_case"
    ENTITY = "检测编号案件"
    LIST_FIELDS = ["检测编号", "批次号", "案件状态", "质控状态", "首次回单号", "最新回单号", "签发单号"]
    REQUIRED_FIELDS = ["检测编号"]
    STATUS_ORDER = ["已载入", "质控中", "待签发", "已签发", "有新修订"]
    ACTION_RULES = {
        "登记案件": "已载入",
        "提交质控": "质控中",
        "转待签发": "待签发",
        "完成签发": "已签发",
    }


class RetentionTubeService(BaseModuleService):
    MODULE = "retention_tube"
    ENTITY = "留样管"
    LIST_FIELDS = ["管号", "检测编号", "样品编号", "样品名称", "样别", "来源回单号", "来源行号", "管状态", "留样资格"]
    REQUIRED_FIELDS = ["管号", "检测编号", "样别"]
    STATUS_ORDER = ["在库", "已取用待确认", "待交回", "已消耗", "已交回"]
    ACTION_RULES = {
        "取走留样": "已取用待确认",
        "结清消耗": "已消耗",
        "登记交回": "已交回",
    }


class ConsumptionRecordService(BaseModuleService):
    MODULE = "consumption_record"
    ENTITY = "耗样记录"
    LIST_FIELDS = ["耗样单号", "检测编号", "管号", "样品编号", "样别", "消耗数量", "消耗时间", "来源", "确认回执号", "登记人"]
    REQUIRED_FIELDS = ["耗样单号", "检测编号", "管号"]
    STATUS_ORDER = ["已登记"]
    ACTION_RULES = {}


class TubeMovementService(BaseModuleService):
    MODULE = "tube_movement"
    ENTITY = "留样流转事件"
    LIST_FIELDS = ["事件号", "管号", "检测编号", "事件类型", "事件时间", "操作人", "来源回单号", "来源行号"]
    REQUIRED_FIELDS = ["事件号", "管号", "事件类型"]
    STATUS_ORDER = ["已记录"]
    ACTION_RULES = {}


class SigningRecordService(BaseModuleService):
    MODULE = "signing_record"
    ENTITY = "签发记录"
    LIST_FIELDS = ["签发单号", "检测编号", "回单号", "版次名称", "来源文件", "方法名称", "方法版本", "签发人", "签发时间", "状态"]
    REQUIRED_FIELDS = ["签发单号", "检测编号"]
    STATUS_ORDER = ["待签发", "已签发"]
    ACTION_RULES = {"提交签发": "已签发"}


class QcRecheckService(BaseModuleService):
    MODULE = "qc_recheck"
    ENTITY = "复检登记"
    LIST_FIELDS = ["复检单号", "检测编号", "关联回单号", "关联版次号", "复核对象", "回单方法名称", "回单方法版本", "核对结果", "质控员", "状态"]
    REQUIRED_FIELDS = ["复检单号", "检测编号", "关联回单号"]
    STATUS_ORDER = ["待核对", "已核对", "已核准", "不通过"]
    ACTION_RULES = {
        "核对方法": "已核对",
        "核准编号": "已核准",
        "判定不通过": "不通过",
    }


class RevisionRecordService(BaseModuleService):
    MODULE = "revision_record"
    ENTITY = "修订记录"
    LIST_FIELDS = ["修订编号", "检测编号", "回单号", "版次号", "版次名称", "修订类型", "来源文件", "来源行号清单", "方法名称", "方法版本", "导入时间"]
    REQUIRED_FIELDS = ["修订编号", "检测编号", "来源文件"]
    STATUS_ORDER = ["已留痕"]
    ACTION_RULES = {}


class BenchConfirmationService(BaseModuleService):
    MODULE = "bench_confirmation"
    ENTITY = "检测台确认回执"
    LIST_FIELDS = ["确认回执号", "检测编号", "确认人", "确认时间", "送达时间", "状态", "备注说明"]
    REQUIRED_FIELDS = ["确认回执号", "检测编号"]
    STATUS_ORDER = ["已送达", "已收到并结清"]
    ACTION_RULES = {"收到确认": "已收到并结清"}
