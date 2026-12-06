"""检测导入回单工作流的叙事示例数据。

场景锚点（与任务说明一一对应）：
- 同一批次 PC-AS-20261206-01 的第一版「原表」已载入，回单 HR-20261206-001；
- 原表第 3 行是主样管 LY-AS-01-M，质控员王丽华已在此登记启用第一份留样，
  并于 09:42 把本次实验交给检测台；检测台确认回执迟到（尚无耗样事实）；
- 第 4 行是平行样管 LY-AS-01-P：与主样同名同测值，但样品编号/管号独立，不得合并；
- 第 5 行总镉结果缺少单位字段：在回单中可见，但不能进入签发；
- 第二版补报表（另一合格方法）由工作流接口在核验时导入，种子不预置，
  以便重放「导入补报 → 待签提交 → 补发耗样」的完整过程。
"""
from __future__ import annotations

import hashlib
from typing import Any


def _fingerprint(text: str) -> str:
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


# 原表物理行：第 1 行批次抬头，第 2 行列头，第 3 行起为数据行。
ORIGINAL_TABLE_CSV = """土壤检测批次表·第一版（原表） 批次号：PC-AS-20261206-01 原检测编号：JC-AS-20261206-01
样品编号,样品名称,样别,管号,检测项目,分析方法,检出值,单位,标准限值,判定结论,检测日期
SP-2026-1206-07M,城北电镀A区表层土,主样,LY-AS-01-M,总砷,原子荧光光谱法（GB/T 22105.2-2008）,168.0,mg/kg,60,超标,2026-12-05
SP-2026-1206-07P,城北电镀A区表层土,平行样,LY-AS-01-P,总砷,原子荧光光谱法（GB/T 22105.2-2008）,168.0,mg/kg,60,超标,2026-12-05
SP-2026-1206-08M,城东印染C区表层土,主样,LY-AS-02-M,总镉,原子荧光光谱法（GB/T 22105.2-2008）,0.82,,0.3,超标,2026-12-05
SP-2026-1206-09M,城北电镀A区深层土,主样,LY-AS-03-M,总镍,电感耦合等离子体发射光谱法（HJ 776-2015）,92.5,mg/kg,150,达标,2026-12-05
"""

ORIGINAL_FILE_NAME = "砷测定批次_原表_第1版.csv"
DETECTION_NO = "JC-AS-20261206-01"
BATCH_NO = "PC-AS-20261206-01"
RECEIPT_NO = "HR-20261206-001"
QC_NAME = "王丽华"
BENCH_USER = "检测台-吴磊"


def _row(
    *,
    line_no: int,
    sample_no: str,
    sample_name: str,
    kind: str,
    tube_no: str,
    item: str,
    method: str,
    value: str,
    unit: str,
    limit: str,
    verdict: str,
    date: str,
) -> dict[str, Any]:
    row: dict[str, Any] = {
        "行号": line_no,
        "样品编号": sample_no,
        "样品名称": sample_name,
        "样别": kind,
        "管号": tube_no,
        "检测项目": item,
        "分析方法": method,
        "检出值": value,
        "单位": unit,
        "标准限值": limit,
        "判定结论": verdict,
        "检测日期": date,
    }
    missing: list[str] = []
    if not unit.strip():
        missing.append("单位缺失")
    for field, label in [
        ("样品编号", "样品编号缺失"),
        ("管号", "管号缺失"),
        ("检测项目", "检测项目缺失"),
        ("检出值", "检出值缺失"),
    ]:
        if not str(row.get(field, "")).strip():
            missing.append(label)
    row["可签发"] = not missing
    row["拦截原因"] = missing
    row["身份键"] = f"{DETECTION_NO}#{tube_no}"
    return row


def build_flow_seed() -> dict[str, list[dict[str, Any]]]:
    original_rows = [
        _row(
            line_no=3, sample_no="SP-2026-1206-07M", sample_name="城北电镀A区表层土",
            kind="主样", tube_no="LY-AS-01-M", item="总砷",
            method="原子荧光光谱法（GB/T 22105.2-2008）",
            value="168.0", unit="mg/kg", limit="60", verdict="超标", date="2026-12-05",
        ),
        _row(
            line_no=4, sample_no="SP-2026-1206-07P", sample_name="城北电镀A区表层土",
            kind="平行样", tube_no="LY-AS-01-P", item="总砷",
            method="原子荧光光谱法（GB/T 22105.2-2008）",
            value="168.0", unit="mg/kg", limit="60", verdict="超标", date="2026-12-05",
        ),
        _row(
            line_no=5, sample_no="SP-2026-1206-08M", sample_name="城东印染C区表层土",
            kind="主样", tube_no="LY-AS-02-M", item="总镉",
            method="原子荧光光谱法（GB/T 22105.2-2008）",
            value="0.82", unit="", limit="0.3", verdict="超标", date="2026-12-05",
        ),
        _row(
            line_no=6, sample_no="SP-2026-1206-09M", sample_name="城北电镀A区深层土",
            kind="主样", tube_no="LY-AS-03-M", item="总镍",
            method="电感耦合等离子体发射光谱法（HJ 776-2015）",
            value="92.5", unit="mg/kg", limit="150", verdict="达标", date="2026-12-05",
        ),
    ]

    receipt = {
        "id": 1,
        "回单号": RECEIPT_NO,
        "批次号": BATCH_NO,
        "检测编号": DETECTION_NO,
        "来源文件": ORIGINAL_FILE_NAME,
        "文件指纹": _fingerprint(ORIGINAL_TABLE_CSV),
        "版次号": 1,
        "版次名称": "原表（第一版）",
        "方法名称": "原子荧光光谱法",
        "方法版本": "GB/T 22105.2-2008",
        "导入人": "实验室录入员-周岚",
        "导入时间": "2026-12-06 09:12:00",
        "状态": "已交检测台",
        "file_content": ORIGINAL_TABLE_CSV,
        "行明细": original_rows,
        "parent_回单号": None,
        "质控启用记录": [
            {
                "时间": "2026-12-06 09:40:00",
                "质控员": QC_NAME,
                "行号": 3,
                "样品编号": "SP-2026-1206-07M",
                "管号": "LY-AS-01-M",
                "动作": "登记启用第一份留样",
                "说明": "质控员已在原表第 3 行登记启用第一份留样（主样管 LY-AS-01-M）",
            }
        ],
        "交接记录": [
            {
                "时间": "2026-12-06 09:42:00",
                "交出方": "质量控制-王丽华",
                "接收方": "检测台",
                "操作人": QC_NAME,
                "动作": "本次实验交检测台",
                "说明": "总砷批次实验交给检测台；检测确认回执迟到，尚未收到实际耗样确认",
            }
        ],
        "备注说明": "同一批两版表中的第一版原表；主样与平行样身份独立",
    }

    case = {
        "id": 1,
        "检测编号": DETECTION_NO,
        "批次号": BATCH_NO,
        "案件状态": "待签发",
        "质控状态": "已启用留样",
        "首次回单号": RECEIPT_NO,
        "最新回单号": RECEIPT_NO,
        "签发单号": None,
        "当前签发id": None,
        "已签发回单号": None,
        "主样管号": "LY-AS-01-M",
        "平行样管号": "LY-AS-01-P",
        "建立时间": "2026-12-06 09:12:00",
        "更新时间": "2026-12-06 09:42:00",
        "备注说明": "原表第 3 行启用第一份留样并交检测台；检测确认回执迟到，等待补报与签发",
    }

    tubes = [
        {
            "id": 1,
            "管号": "LY-AS-01-M",
            "检测编号": DETECTION_NO,
            "批次号": BATCH_NO,
            "样品编号": "SP-2026-1206-07M",
            "样品名称": "城北电镀A区表层土",
            "样别": "主样",
            "来源回单号": RECEIPT_NO,
            "来源文件": ORIGINAL_FILE_NAME,
            "来源行号": 3,
            "管状态": "已取用待确认",
            "留样资格": "合格留存",
            "登记时间": "2026-12-06 09:12:00",
            "更新时间": "2026-12-06 09:45:00",
            "消耗时间": None,
            "交回时间": None,
            "历次来源": [{"回单号": RECEIPT_NO, "来源文件": ORIGINAL_FILE_NAME, "行号": 3, "版次号": 1}],
            "备注说明": "原表第 3 行启用的第一份留样，检测台已取走，实验确认回执迟到",
        },
        {
            "id": 2,
            "管号": "LY-AS-01-P",
            "检测编号": DETECTION_NO,
            "批次号": BATCH_NO,
            "样品编号": "SP-2026-1206-07P",
            "样品名称": "城北电镀A区表层土",
            "样别": "平行样",
            "来源回单号": RECEIPT_NO,
            "来源文件": ORIGINAL_FILE_NAME,
            "来源行号": 4,
            "管状态": "在库",
            "留样资格": "合格留存",
            "登记时间": "2026-12-06 09:12:00",
            "更新时间": "2026-12-06 09:12:00",
            "消耗时间": None,
            "交回时间": None,
            "历次来源": [{"回单号": RECEIPT_NO, "来源文件": ORIGINAL_FILE_NAME, "行号": 4, "版次号": 1}],
            "备注说明": "平行样独立管号，与主样同名同值也不得合并；尚未发生消耗，可按待办交回",
        },
        {
            "id": 3,
            "管号": "LY-AS-02-M",
            "检测编号": DETECTION_NO,
            "批次号": BATCH_NO,
            "样品编号": "SP-2026-1206-08M",
            "样品名称": "城东印染C区表层土",
            "样别": "主样",
            "来源回单号": RECEIPT_NO,
            "来源文件": ORIGINAL_FILE_NAME,
            "来源行号": 5,
            "管状态": "在库",
            "留样资格": "单位缺失待补",
            "登记时间": "2026-12-06 09:12:00",
            "更新时间": "2026-12-06 09:12:00",
            "消耗时间": None,
            "交回时间": None,
            "历次来源": [{"回单号": RECEIPT_NO, "来源文件": ORIGINAL_FILE_NAME, "行号": 5, "版次号": 1}],
            "备注说明": "第 5 行单位字段缺失：回单可查但不能进入签发；留样继续在原编号下处理",
        },
        {
            "id": 4,
            "管号": "LY-AS-03-M",
            "检测编号": DETECTION_NO,
            "批次号": BATCH_NO,
            "样品编号": "SP-2026-1206-09M",
            "样品名称": "城北电镀A区深层土",
            "样别": "主样",
            "来源回单号": RECEIPT_NO,
            "来源文件": ORIGINAL_FILE_NAME,
            "来源行号": 6,
            "管状态": "在库",
            "留样资格": "合格留存",
            "登记时间": "2026-12-06 09:12:00",
            "更新时间": "2026-12-06 09:12:00",
            "消耗时间": None,
            "交回时间": None,
            "历次来源": [{"回单号": RECEIPT_NO, "来源文件": ORIGINAL_FILE_NAME, "行号": 6, "版次号": 1}],
            "备注说明": "总镍合格行对应留样，尚有资格，继续在原检测编号下准确处理",
        },
    ]

    movements = [
        {
            "id": 1,
            "事件号": "YD-20261206-001",
            "管号": "LY-AS-01-M",
            "检测编号": DETECTION_NO,
            "事件类型": "启用留样",
            "事件时间": "2026-12-06 09:40:00",
            "操作人": QC_NAME,
            "来源回单号": RECEIPT_NO,
            "来源行号": 3,
            "说明": "质控员在原表第 3 行登记启用第一份留样",
        },
        {
            "id": 2,
            "事件号": "YD-20261206-002",
            "管号": "LY-AS-01-M",
            "检测编号": DETECTION_NO,
            "事件类型": "取走留样",
            "事件时间": "2026-12-06 09:45:00",
            "操作人": BENCH_USER,
            "来源回单号": RECEIPT_NO,
            "来源行号": 3,
            "说明": "检测台取走主样管开展实验；实验确认回执迟到，暂未登记耗样结清",
        },
    ]

    revisions = [
        {
            "id": 1,
            "修订编号": f"REV-{DETECTION_NO}-V1",
            "检测编号": DETECTION_NO,
            "回单号": RECEIPT_NO,
            "版次号": 1,
            "版次名称": "原表（第一版）",
            "修订类型": "首次载入",
            "来源文件": ORIGINAL_FILE_NAME,
            "来源行号清单": [3, 4, 5, 6],
            "方法名称": "原子荧光光谱法",
            "方法版本": "GB/T 22105.2-2008",
            "导入人": "实验室录入员-周岚",
            "导入时间": "2026-12-06 09:12:00",
            "保留说明": "首次载入版本；一经签发，仍按本来源文件与原方法查看，修订记录另行保留来源文件和行号",
        }
    ]

    qc_rechecks = [
        {
            "id": 1,
            "复检单号": "FJ-20261206-001",
            "检测编号": DETECTION_NO,
            "关联回单号": RECEIPT_NO,
            "关联版次号": 1,
            "复核对象": "主样 LY-AS-01-M（第3行）、平行样 LY-AS-01-P（第4行）",
            "回单方法名称": "原子荧光光谱法",
            "回单方法版本": "GB/T 22105.2-2008",
            "申报方法版本": "",
            "实际方法版本": "",
            "核对结果": "待核对",
            "复核结论": "",
            "复核明细": [
                {"管号": "LY-AS-01-M", "样别": "主样", "行号": 3, "复核结论": "待复核"},
                {"管号": "LY-AS-01-P", "样别": "平行样", "行号": 4, "复核结论": "待复核"},
            ],
            "质控员": QC_NAME,
            "登记时间": "2026-12-06 09:50:00",
            "核对时间": None,
            "核准时间": None,
            "核准人": None,
            "状态": "待核对",
            "备注说明": "复检登记页面按关联的检测导入回单核对实际方法版本，对主样和平行样继续复核，可继续核准原检测编号",
        }
    ]

    extra_qc_rows = [
        {
            "id": 6,
            "status": "待质控",
            "pending": True,
            "abnormal": False,
            "质控项目": f"{DETECTION_NO} 砷批次主样/平行样复核（关联回单 {RECEIPT_NO}）",
            "质控措施": "按检测导入回单核对实际方法版本，对主样和平行样继续复核",
            "平行样": "SP-2026-1206-07P / 管号 LY-AS-01-P（独立身份）",
            "空白样": "待核对",
            "加标回收": "待检测",
            "质控员": QC_NAME,
            "质控日期": "2026-12-06",
            "备注说明": "复检登记 FJ-20261206-001 关联检测导入回单，核对方法版本后核准原检测编号",
        }
    ]

    return {
        "import_receipt": [receipt],
        "detection_case": [case],
        "retention_tube": tubes,
        "tube_movement": movements,
        "revision_record": revisions,
        "qc_recheck": qc_rechecks,
        "consumption_record": [],
        "bench_confirmation": [],
        "signing_record": [],
        "quality_control__append": extra_qc_rows,
    }
