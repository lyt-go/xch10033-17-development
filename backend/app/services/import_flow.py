"""检测导入回单工作流领域服务。

覆盖任务说明中的全部业务不变量：
- 批量导入一批检测结果（替代逐条录入），回单保留来源文件与物理行号；
- 相同文件（内容指纹一致）重送不重建报告；
- 同一原检测编号的多版表（原表 / 另一合格方法补报）形成版本与修订记录；
- 主样、平行样以「管号 + 样品编号 + 样别」保有独立身份，同名同值也不合并；
- 单位等必填字段缺失的行在回单中可见、标记拦截，但永不进入签发结论；
- 同一原检测编号只能有一笔当前签发结论（幂等，重复提交返回原记录）；
- 已签发版本冻结在签发时的来源文件与方法版本，后续修订另行留痕；
- 留样按实际管号结清消耗事实（检测台迟到确认 / 实验室补发均可登记），
  未消耗管号可按待办交回，旧耗样事实永久可查；
- 复检登记按关联回单核对实际方法版本，质控员可核准原检测编号；
- 凭原检测编号的回查（trace）汇总消耗管号、可继续时点与另一支的交回待办。

持久化复用 Store 的模块 JSON 表；跨聚合写入在单个 sqlite 事务内完成。
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
from contextlib import contextmanager
from datetime import datetime
from typing import Any, Iterator

from app.store import store

MODULE_RECEIPT = "import_receipt"
MODULE_CASE = "detection_case"
MODULE_TUBE = "retention_tube"
MODULE_CONSUMPTION = "consumption_record"
MODULE_MOVEMENT = "tube_movement"
MODULE_SIGNING = "signing_record"
MODULE_QC = "qc_recheck"
MODULE_REVISION = "revision_record"
MODULE_CONFIRM = "bench_confirmation"

MAIN_KIND = "主样"
PARALLEL_KIND = "平行样"
QC_NAME_DEFAULT = "王丽华"

TUBE_STATUS_IN_STOCK = "在库"
TUBE_STATUS_TAKEN = "已取用待确认"
TUBE_STATUS_CONSUMED = "已消耗"
TUBE_STATUS_RETURN_TODO = "待交回"
TUBE_STATUS_RETURNED = "已交回"

SIGNING_STATUS_ISSUED = "已签发"
QC_STATUS_PENDING = "待核对"
QC_STATUS_CHECKED = "已核对"
QC_STATUS_APPROVED = "已核准"
QC_STATUS_REJECTED = "不通过"


# ---------------------------------------------------------------------------
# 基础工具
# ---------------------------------------------------------------------------

def now_text() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def today_text() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def fingerprint(text: str) -> str:
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def _rows(module: str) -> list[dict[str, Any]]:
    return list(store.rows(module))


def _next_id(rows: list[dict[str, Any]]) -> int:
    return max((int(r.get("id", 0) or 0) for r in rows), default=0) + 1


def _find(rows: list[dict[str, Any]], key: str, value: Any) -> dict[str, Any] | None:
    target = str(value).strip().casefold()
    return next(
        (r for r in rows if str(r.get(key, "")).strip().casefold() == target),
        None,
    )


@contextmanager
def _transaction(primary_module: str) -> Iterator[tuple[Any, list[dict[str, Any]]]]:
    """在 store.edit 的同一事务内操作主模块列表，并可直接写其它模块。"""
    with store.edit(primary_module):
        db, _current, primary_rows = store.active.get()  # type: ignore[misc]
        yield db, primary_rows


def _put_module(db: Any, module: str, rows: list[dict[str, Any]]) -> None:
    db.execute(
        "UPDATE modules SET records=? WHERE name=?",
        (json.dumps(rows, ensure_ascii=False), module),
    )


def _fail(message: str, **extra: Any) -> dict[str, Any]:
    result: dict[str, Any] = {"ok": False, "message": message}
    result.update(extra)
    return result


# ---------------------------------------------------------------------------
# 表格文本解析：识别表头行（允许前面有批次抬头行），保留物理行号
# ---------------------------------------------------------------------------

COLUMN_ALIASES: dict[str, list[str]] = {
    "行号": ["行号", "序号", "源行号", "表格行号"],
    "样品编号": ["样品编号", "样品号", "样本编号", "样品编码"],
    "样品名称": ["样品名称", "样品名", "名称", "样品"],
    "样别": ["样别", "样品类别", "类别", "主/平行", "主样/平行样"],
    "管号": ["管号", "留样管号", "留样编号", "试管号", "样品管号", "冻存管号"],
    "检测项目": ["检测项目", "项目", "污染物", "指标", "检测指标"],
    "分析方法": ["分析方法", "检测方法", "方法名称", "方法"],
    "检出值": ["检出值", "测值", "结果值", "测定值", "检测结果", "结果"],
    "单位": ["单位", "计量单位", "结果单位"],
    "标准限值": ["标准限值", "限值", "标准值", "限量", "筛选值"],
    "判定结论": ["判定结论", "结论", "判定", "是否达标"],
    "检测日期": ["检测日期", "分析日期", "测定日期", "报告日期"],
    "备注说明": ["备注说明", "备注", "说明"],
}

ROW_FIELDS = list(COLUMN_ALIASES.keys())


def parse_table_text(text: str) -> list[dict[str, Any]]:
    """把 CSV/TSV 表格文本解析为规范化行；行号取来源文件的物理行号。"""
    raw_lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    header_index: int | None = None
    header_cells: list[str] = []
    for idx, line in enumerate(raw_lines):
        if not line.strip():
            continue
        cells = next(csv.reader(io.StringIO(line), delimiter="\t" if "\t" in line else ","))
        stripped = [c.strip().lstrip("﻿") for c in cells]
        joined = "".join(stripped)
        has_sample = any(alias in joined for alias in ("样品编号", "样品号", "样本编号"))
        has_tube = any(alias in joined for alias in ("管号", "留样", "试管"))
        if has_sample and has_tube:
            header_index = idx
            header_cells = stripped
            break
    if header_index is None:
        # 兜底：第一个非空行即表头。
        for idx, line in enumerate(raw_lines):
            if line.strip():
                header_index = idx
                header_cells = [
                    c.strip().lstrip("﻿")
                    for c in next(csv.reader(io.StringIO(line), delimiter="\t" if "\t" in line else ","))
                ]
                break
    if header_index is None:
        return []

    column_index: dict[str, int] = {}
    for canonical, aliases in COLUMN_ALIASES.items():
        for alias in aliases:
            if alias in header_cells:
                column_index[canonical] = header_cells.index(alias)
                break

    delimiter = "\t" if "\t" in raw_lines[header_index] else ","
    reader = csv.reader(
        io.StringIO("\n".join(raw_lines[header_index:])), delimiter=delimiter
    )
    rows: list[dict[str, Any]] = []
    header = next(reader, [])
    for record in reader:
        if not any(cell.strip() for cell in record):
            continue
        physical_line = header_index + reader.line_num
        row: dict[str, Any] = {}
        for field in ROW_FIELDS:
            pos = column_index.get(field)
            value = record[pos].strip() if pos is not None and pos < len(record) else ""
            row[field] = value
        if not row.get("行号"):
            row["行号"] = physical_line
        else:
            try:
                row["行号"] = int(str(row["行号"]).strip())
            except ValueError:
                row["行号"] = physical_line
        rows.append(row)
    return rows


def normalize_row(raw: dict[str, Any], detection_no: str) -> dict[str, Any]:
    row: dict[str, Any] = {field: str(raw.get(field, "") or "").strip() for field in ROW_FIELDS}
    try:
        row["行号"] = int(row["行号"]) if str(row["行号"]).strip() else 0
    except (TypeError, ValueError):
        row["行号"] = 0
    missing: list[str] = []
    if not row["单位"]:
        missing.append("单位缺失")
    for field, label in (
        ("样品编号", "样品编号缺失"),
        ("管号", "管号缺失"),
        ("检测项目", "检测项目缺失"),
        ("检出值", "检出值缺失"),
    ):
        if not row[field]:
            missing.append(label)
    row["拦截原因"] = missing
    row["可签发"] = not missing
    row["身份键"] = f"{detection_no}#{row['管号'] or row['样品编号']}"
    return row


# ---------------------------------------------------------------------------
# 领域引擎
# ---------------------------------------------------------------------------

class ImportFlowEngine:
    """检测导入回单的全部工作流操作；路由层只调用本类。"""

    # ----- 查询 -----------------------------------------------------------------

    def stats(self) -> dict[str, Any]:
        receipts = _rows(MODULE_RECEIPT)
        cases = _rows(MODULE_CASE)
        tubes = _rows(MODULE_TUBE)
        signings = _rows(MODULE_SIGNING)
        consumptions = _rows(MODULE_CONSUMPTION)
        qcs = _rows(MODULE_QC)
        blocked_rows = sum(
            1 for r in receipts for row in r.get("行明细", []) if not row.get("可签发", True)
        )
        pending_cases = [c for c in cases if not c.get("签发单号")]
        return {
            "ok": True,
            "回单总数": len(receipts),
            "检测编号案件数": len(cases),
            "待签案件数": len(pending_cases),
            "签发笔数": len(signings),
            "留样管数": len(tubes),
            "已消耗管数": sum(1 for t in tubes if t.get("管状态") == TUBE_STATUS_CONSUMED),
            "交回待办数": sum(
                1 for t in tubes
                if t.get("管状态") not in (TUBE_STATUS_CONSUMED, TUBE_STATUS_RETURNED)
            ),
            "耗样事实数": len(consumptions),
            "复检登记数": len(qcs),
            "缺单位等拦截行数": blocked_rows,
        }

    def list_receipts(
        self,
        *,
        detection_no: str | None = None,
        batch_no: str | None = None,
        status: str | None = None,
        keyword: str | None = None,
        page: int = 1,
        size: int = 20,
    ) -> dict[str, Any]:
        rows = _rows(MODULE_RECEIPT)
        if detection_no:
            rows = [r for r in rows if str(r.get("检测编号", "")).casefold() == detection_no.strip().casefold()]
        if batch_no:
            rows = [r for r in rows if batch_no.strip() in str(r.get("批次号", ""))]
        if status:
            rows = [r for r in rows if r.get("状态") == status]
        if keyword:
            kw = keyword.strip().casefold()
            rows = [
                r for r in rows
                if kw in str(r.get("回单号", "")).casefold()
                or kw in str(r.get("来源文件", "")).casefold()
                or kw in str(r.get("检测编号", "")).casefold()
            ]
        rows.sort(key=lambda r: (r.get("版次号", 0), r.get("id", 0)))
        total = len(rows)
        start = (page - 1) * size
        page_rows = rows[start:start + size]
        items = [self._receipt_summary(r) for r in page_rows]
        return {"items": items, "total": total, "page": page, "size": size}

    @staticmethod
    def _receipt_summary(r: dict[str, Any]) -> dict[str, Any]:
        detail = r.get("行明细", [])
        return {
            "id": r.get("id"),
            "回单号": r.get("回单号"),
            "批次号": r.get("批次号"),
            "检测编号": r.get("检测编号"),
            "来源文件": r.get("来源文件"),
            "文件指纹": r.get("文件指纹"),
            "版次号": r.get("版次号"),
            "版次名称": r.get("版次名称"),
            "方法名称": r.get("方法名称"),
            "方法版本": r.get("方法版本"),
            "导入人": r.get("导入人"),
            "导入时间": r.get("导入时间"),
            "状态": r.get("状态"),
            "parent_回单号": r.get("parent_回单号"),
            "行数": len(detail),
            "可签行数": sum(1 for row in detail if row.get("可签发")),
            "拦截行数": sum(1 for row in detail if not row.get("可签发", True)),
        }

    def get_receipt(self, key: str | int) -> dict[str, Any] | None:
        receipts = _rows(MODULE_RECEIPT)
        if isinstance(key, int) or str(key).isdigit():
            receipt = next((r for r in receipts if int(r.get("id", -1)) == int(key)), None)
        else:
            receipt = _find(receipts, "回单号", str(key))
        return receipt

    def receipt_detail(self, key: str | int) -> dict[str, Any] | None:
        receipt = self.get_receipt(key)
        if receipt is None:
            return None
        result = dict(receipt)
        result["统计"] = {
            "行数": len(receipt.get("行明细", [])),
            "可签行数": sum(1 for row in receipt.get("行明细", []) if row.get("可签发")),
            "拦截行数": sum(1 for row in receipt.get("行明细", []) if not row.get("可签发", True)),
        }
        return result

    def list_cases(self) -> list[dict[str, Any]]:
        return sorted(_rows(MODULE_CASE), key=lambda c: c.get("id", 0))

    def list_tubes(
        self,
        *,
        detection_no: str | None = None,
        status: str | None = None,
        kind: str | None = None,
        keyword: str | None = None,
    ) -> list[dict[str, Any]]:
        rows = _rows(MODULE_TUBE)
        if detection_no:
            rows = [r for r in rows if str(r.get("检测编号", "")).casefold() == detection_no.strip().casefold()]
        if status:
            rows = [r for r in rows if r.get("管状态") == status]
        if kind:
            rows = [r for r in rows if r.get("样别") == kind]
        if keyword:
            kw = keyword.strip().casefold()
            rows = [
                r for r in rows
                if kw in str(r.get("管号", "")).casefold()
                or kw in str(r.get("样品编号", "")).casefold()
                or kw in str(r.get("样品名称", "")).casefold()
            ]
        return sorted(rows, key=lambda t: (t.get("检测编号", ""), t.get("来源行号", 0), t.get("id", 0)))

    def list_consumptions(self, detection_no: str | None = None, tube_no: str | None = None) -> list[dict[str, Any]]:
        rows = _rows(MODULE_CONSUMPTION)
        if detection_no:
            rows = [r for r in rows if str(r.get("检测编号", "")).casefold() == detection_no.strip().casefold()]
        if tube_no:
            rows = [r for r in rows if str(r.get("管号", "")).casefold() == tube_no.strip().casefold()]
        return sorted(rows, key=lambda r: (r.get("登记时间", ""), r.get("id", 0)))

    def list_signings(self, detection_no: str | None = None) -> list[dict[str, Any]]:
        rows = _rows(MODULE_SIGNING)
        if detection_no:
            rows = [r for r in rows if str(r.get("检测编号", "")).casefold() == detection_no.strip().casefold()]
        return sorted(rows, key=lambda r: r.get("id", 0))

    def list_qc(self, detection_no: str | None = None, receipt_no: str | None = None) -> list[dict[str, Any]]:
        rows = _rows(MODULE_QC)
        if detection_no:
            rows = [r for r in rows if str(r.get("检测编号", "")).casefold() == detection_no.strip().casefold()]
        if receipt_no:
            rows = [r for r in rows if r.get("关联回单号") == receipt_no]
        return sorted(rows, key=lambda r: r.get("id", 0))

    def list_revisions(self, detection_no: str | None = None) -> list[dict[str, Any]]:
        rows = _rows(MODULE_REVISION)
        if detection_no:
            rows = [r for r in rows if str(r.get("检测编号", "")).casefold() == detection_no.strip().casefold()]
        return sorted(rows, key=lambda r: (r.get("版次号", 0), r.get("id", 0)))

    def list_confirmations(self, detection_no: str | None = None) -> list[dict[str, Any]]:
        rows = _rows(MODULE_CONFIRM)
        if detection_no:
            rows = [r for r in rows if str(r.get("检测编号", "")).casefold() == detection_no.strip().casefold()]
        return sorted(rows, key=lambda r: r.get("id", 0))

    # ----- 批量导入 -------------------------------------------------------------

    def import_table(self, payload: dict[str, Any]) -> dict[str, Any]:
        detection_no = str(payload.get("检测编号") or payload.get("detection_no") or "").strip()
        source_file = str(payload.get("来源文件") or payload.get("source_file") or "").strip()
        csv_text = str(payload.get("csv_text") or payload.get("content") or "")
        raw_rows = payload.get("rows") or payload.get("行明细") or []
        if not detection_no:
            return _fail("缺少原检测编号，无法登记检测导入回单")

        parsed: list[dict[str, Any]] = []
        if csv_text.strip():
            parsed.extend(parse_table_text(csv_text))
        if isinstance(raw_rows, list):
            for item in raw_rows:
                if isinstance(item, dict):
                    parsed.append(normalize_row(item, detection_no))
        if not parsed:
            return _fail("导入内容为空：请上传/粘贴表格文本（CSV/TSV）或提交行数据")

        detail_rows = [normalize_row(row, detection_no) for row in parsed]

        content_for_hash = csv_text if csv_text.strip() else json.dumps(
            raw_rows if raw_rows else detail_rows, ensure_ascii=False, sort_keys=True
        )
        file_hash = str(payload.get("文件指纹") or payload.get("file_hash") or fingerprint(content_for_hash))

        receipts = _rows(MODULE_RECEIPT)
        duplicate = next((r for r in receipts if r.get("文件指纹") == file_hash), None)
        if duplicate is not None:
            return {
                "ok": True,
                "duplicated": True,
                "rebuilt": False,
                "created": False,
                "message": (
                    f"相同文件「{duplicate.get('来源文件')}」已导入为回单 {duplicate.get('回单号')}，"
                    "按指纹去重，未重建报告"
                ),
                "receipt": self.receipt_detail(duplicate["id"]),
                "duplicate_of": duplicate.get("回单号"),
            }

        same_case_receipts = [r for r in receipts if r.get("检测编号") == detection_no]
        version_no = max((int(r.get("版次号", 1) or 1) for r in same_case_receipts), default=0) + 1
        first_receipt = min(same_case_receipts, key=lambda r: int(r.get("版次号", 1) or 1), default=None)
        version_name = str(
            payload.get("版次名称") or payload.get("version_kind")
            or ("原表（第一版）" if version_no == 1 else f"补报表（第{version_no}版·另一合格方法）")
        ).strip()
        method_name = str(payload.get("方法名称") or payload.get("方法") or "").strip()
        method_version = str(payload.get("方法版本") or "").strip()
        imported_at = str(payload.get("导入时间") or now_text()).strip()
        imported_by = str(payload.get("导入人") or "实验室录入员").strip()
        batch_no = str(payload.get("批次号") or (first_receipt or {}).get("批次号") or "").strip()
        if not source_file:
            source_file = f"{detection_no}_第{version_no}版.csv"

        seq = len(receipts) + 1
        receipt_no = f"HR-{today_text().replace('-', '')}-{seq:03d}"
        signable = [r for r in detail_rows if r.get("可签发")]
        blocked = [r for r in detail_rows if not r.get("可签发")]

        with _transaction(MODULE_RECEIPT) as (db, receipt_rows):
            receipt = {
                "id": _next_id(receipt_rows),
                "回单号": receipt_no,
                "批次号": batch_no,
                "检测编号": detection_no,
                "来源文件": source_file,
                "文件指纹": file_hash,
                "版次号": version_no,
                "版次名称": version_name,
                "方法名称": method_name or (detail_rows[0].get("分析方法") if detail_rows else ""),
                "方法版本": method_version,
                "导入人": imported_by,
                "导入时间": imported_at,
                "状态": "已载入",
                "file_content": csv_text,
                "行明细": detail_rows,
                "parent_回单号": (first_receipt or {}).get("回单号"),
                "质控启用记录": [],
                "交接记录": [],
                "备注说明": str(payload.get("备注说明") or payload.get("remark") or "").strip(),
            }
            receipt_rows.append(receipt)

            cases = store.rows(MODULE_CASE)
            case = _find(cases, "检测编号", detection_no)
            already_signed = any(
                s.get("检测编号") == detection_no for s in _rows(MODULE_SIGNING)
            )
            if case is None:
                case = {
                    "id": _next_id(cases),
                    "检测编号": detection_no,
                    "批次号": batch_no,
                    "案件状态": "已签发" if already_signed else ("待签发" if signable else "已载入"),
                    "质控状态": "未复核",
                    "首次回单号": receipt_no if version_no == 1 else (first_receipt or {}).get("回单号"),
                    "最新回单号": receipt_no,
                    "签发单号": None,
                    "当前签发id": None,
                    "已签发回单号": None,
                    "主样管号": next((r["管号"] for r in detail_rows if r.get("样别") == MAIN_KIND and r.get("管号")), None),
                    "平行样管号": next((r["管号"] for r in detail_rows if r.get("样别") == PARALLEL_KIND and r.get("管号")), None),
                    "建立时间": imported_at,
                    "更新时间": now_text(),
                    "备注说明": "",
                }
                cases.append(case)
            else:
                case["最新回单号"] = receipt_no
                case["更新时间"] = now_text()
                if not case.get("主样管号"):
                    case["主样管号"] = next((r["管号"] for r in detail_rows if r.get("样别") == MAIN_KIND and r.get("管号")), case.get("主样管号"))
                if not case.get("平行样管号"):
                    case["平行样管号"] = next((r["管号"] for r in detail_rows if r.get("样别") == PARALLEL_KIND and r.get("管号")), case.get("平行样管号"))
                if case.get("签发单号"):
                    # 已签发后到达的新版表：原签发版本冻结，新修订待处理。
                    case["案件状态"] = "有新修订"
                elif signable:
                    case["案件状态"] = "待签发"
            _put_module(db, MODULE_CASE, cases)

            # 留样管台账：按管号 upsert，绝不按名称/测值合并，也不覆盖消耗状态。
            tubes = store.rows(MODULE_TUBE)
            created_tubes: list[str] = []
            for row in detail_rows:
                tube_no = row.get("管号", "")
                if not tube_no:
                    continue
                tube = _find(tubes, "管号", tube_no)
                source_ref = {
                    "回单号": receipt_no, "来源文件": source_file,
                    "行号": row.get("行号"), "版次号": version_no,
                }
                if tube is None:
                    tube = {
                        "id": _next_id(tubes),
                        "管号": tube_no,
                        "检测编号": detection_no,
                        "批次号": batch_no,
                        "样品编号": row.get("样品编号", ""),
                        "样品名称": row.get("样品名称", ""),
                        "样别": row.get("样别", ""),
                        "来源回单号": receipt_no,
                        "来源文件": source_file,
                        "来源行号": row.get("行号"),
                        "管状态": TUBE_STATUS_IN_STOCK,
                        "留样资格": "单位缺失待补" if not row.get("可签发") else "合格留存",
                        "登记时间": imported_at,
                        "更新时间": now_text(),
                        "消耗时间": None,
                        "交回时间": None,
                        "历次来源": [source_ref],
                        "备注说明": "导入回单自动登记的独立留样管",
                    }
                    tubes.append(tube)
                    created_tubes.append(tube_no)
                else:
                    history = tube.setdefault("历次来源", [])
                    if source_ref not in history:
                        history.append(source_ref)
                    # 身份字段以首次登记为准，但补报带来的同名同值不得触发合并。
                    tube["检测编号"] = tube.get("检测编号") or detection_no
                    tube["更新时间"] = now_text()
            _put_module(db, MODULE_TUBE, tubes)

            # 修订记录：另外保留来源文件与行号。
            revisions = store.rows(MODULE_REVISION)
            revisions.append({
                "id": _next_id(revisions),
                "修订编号": f"REV-{detection_no}-V{version_no}",
                "检测编号": detection_no,
                "回单号": receipt_no,
                "版次号": version_no,
                "版次名称": version_name,
                "修订类型": "首次载入" if version_no == 1 else "补报修订（另一合格方法）",
                "来源文件": source_file,
                "来源行号清单": [row.get("行号") for row in detail_rows if row.get("行号")],
                "来源行明细": [
                    {"行号": row.get("行号"), "样品编号": row.get("样品编号"),
                     "管号": row.get("管号"), "样别": row.get("样别"),
                     "检出值": row.get("检出值"), "单位": row.get("单位")}
                    for row in detail_rows
                ],
                "方法名称": receipt["方法名称"],
                "方法版本": method_version,
                "导入人": imported_by,
                "导入时间": imported_at,
                "保留说明": "修订记录独立保留来源文件与行号；已签发版本仍按其签发时的原表和原方法查看",
            })
            _put_module(db, MODULE_REVISION, revisions)

        message = (
            f"导入成功，生成检测导入回单 {receipt_no}（第{version_no}版）："
            f"共 {len(detail_rows)} 行，可签 {len(signable)} 行，拦截 {len(blocked)} 行"
        )
        if blocked:
            message += "；单位/必填缺失行仅在回单中可查，不能进入签发"
        return {
            "ok": True,
            "duplicated": False,
            "rebuilt": True,
            "created": True,
            "message": message,
            "receipt": self.receipt_detail(receipt_no),
            "case": _find(_rows(MODULE_CASE), "检测编号", detection_no),
            "created_tubes": created_tubes,
            "blocked_rows": [
                {"行号": r.get("行号"), "管号": r.get("管号"), "拦截原因": r.get("拦截原因")}
                for r in blocked
            ],
        }

    # ----- 质控启用 / 交接 ------------------------------------------------------

    def qc_enable_row(self, receipt_key: str | int, body: dict[str, Any]) -> dict[str, Any]:
        receipt = self.get_receipt(receipt_key)
        if receipt is None:
            return _fail(f"检测导入回单 {receipt_key} 不存在")
        line_no = body.get("行号")
        try:
            line_no_int = int(str(line_no).strip())
        except (TypeError, ValueError):
            return _fail("请提供要启用留样的回单行号（如原表第 3 行）")
        row = next((r for r in receipt.get("行明细", []) if int(r.get("行号", 0) or 0) == line_no_int), None)
        if row is None:
            return _fail(f"回单 {receipt.get('回单号')} 中找不到第 {line_no_int} 行")
        qc_by = str(body.get("质控员") or body.get("qc_by") or "质控员").strip()
        tube_no = str(body.get("管号") or row.get("管号") or "").strip()
        event = {
            "时间": now_text(),
            "质控员": qc_by,
            "行号": line_no_int,
            "样品编号": row.get("样品编号", ""),
            "管号": tube_no,
            "动作": "登记启用留样",
            "说明": str(body.get("说明") or f"质控员在{receipt.get('来源文件')}第 {line_no_int} 行登记启用留样").strip(),
        }
        with _transaction(MODULE_RECEIPT) as (db, receipt_rows):
            target = next(r for r in receipt_rows if r["id"] == receipt["id"])
            target.setdefault("质控启用记录", []).append(event)
            if target.get("状态") == "已载入":
                target["状态"] = "已质控启用"
            # 管台账与流转事件
            tubes = store.rows(MODULE_TUBE)
            tube = _find(tubes, "管号", tube_no) if tube_no else None
            if tube is None and tube_no:
                tube = {
                    "id": _next_id(tubes), "管号": tube_no,
                    "检测编号": receipt.get("检测编号"), "批次号": receipt.get("批次号"),
                    "样品编号": row.get("样品编号", ""), "样品名称": row.get("样品名称", ""),
                    "样别": row.get("样别", ""), "来源回单号": receipt.get("回单号"),
                    "来源文件": receipt.get("来源文件"), "来源行号": line_no_int,
                    "管状态": TUBE_STATUS_IN_STOCK, "留样资格": "合格留存",
                    "登记时间": now_text(), "更新时间": now_text(),
                    "消耗时间": None, "交回时间": None, "历次来源": [], "备注说明": "质控第3行启用登记",
                }
                tubes.append(tube)
            elif tube is not None:
                tube["更新时间"] = now_text()
            _put_module(db, MODULE_TUBE, tubes)

            movements = store.rows(MODULE_MOVEMENT)
            movements.append({
                "id": _next_id(movements),
                "事件号": f"YD-{today_text().replace('-', '')}-{_next_id(movements):03d}",
                "管号": tube_no,
                "检测编号": receipt.get("检测编号"),
                "事件类型": "启用留样",
                "事件时间": event["时间"],
                "操作人": qc_by,
                "来源回单号": receipt.get("回单号"),
                "来源行号": line_no_int,
                "说明": event["说明"],
            })
            _put_module(db, MODULE_MOVEMENT, movements)

            cases = store.rows(MODULE_CASE)
            case = _find(cases, "检测编号", receipt.get("检测编号"))
            if case is not None and case.get("质控状态") in ("未复核",):
                case["质控状态"] = "已启用留样"
                case["更新时间"] = now_text()
            _put_module(db, MODULE_CASE, cases)

        return {"ok": True, "message": f"已在回单第 {line_no_int} 行登记启用留样 {tube_no}（{row.get('样别', '')}）",
                "receipt": self.receipt_detail(receipt["id"]), "event": event}

    def hand_to_bench(self, receipt_key: str | int, body: dict[str, Any]) -> dict[str, Any]:
        receipt = self.get_receipt(receipt_key)
        if receipt is None:
            return _fail(f"检测导入回单 {receipt_key} 不存在")
        operator = str(body.get("操作人") or body.get("by") or "质控员").strip()
        record = {
            "时间": now_text(),
            "交出方": str(body.get("交出方") or "质量控制").strip(),
            "接收方": str(body.get("接收方") or "检测台").strip(),
            "操作人": operator,
            "动作": "本次实验交检测台",
            "说明": str(body.get("说明") or "质控完成登记后把本次实验交给检测台，等待检测确认回执").strip(),
        }
        with store.edit(MODULE_RECEIPT):
            rows = store.rows(MODULE_RECEIPT)
            target = next(r for r in rows if r["id"] == receipt["id"])
            target.setdefault("交接记录", []).append(record)
            target["状态"] = "已交检测台"
        return {"ok": True, "message": f"回单 {receipt.get('回单号')} 对应实验已交给检测台",
                "receipt": self.receipt_detail(receipt["id"]), "handoff": record}

    # ----- 留样管：取走 / 按管号结清消耗 / 交回 ----------------------------------

    def take_tube(self, tube_no: str, body: dict[str, Any]) -> dict[str, Any]:
        tube = _find(_rows(MODULE_TUBE), "管号", tube_no)
        if tube is None:
            return _fail(f"留样管号 {tube_no} 不存在")
        if tube.get("管状态") == TUBE_STATUS_CONSUMED:
            return _fail(f"管号 {tube_no} 已实际消耗并结清，不能重复取走；旧耗样事实仍可查回")
        operator = str(body.get("操作人") or body.get("by") or "检测台").strip()
        event_time = str(body.get("时间") or body.get("taken_at") or now_text()).strip()
        with _transaction(MODULE_TUBE) as (db, tube_rows):
            target = next(r for r in tube_rows if r["id"] == tube["id"])
            target["管状态"] = TUBE_STATUS_TAKEN
            target["更新时间"] = now_text()
            movements = store.rows(MODULE_MOVEMENT)
            movements.append({
                "id": _next_id(movements),
                "事件号": f"YD-{today_text().replace('-', '')}-{_next_id(movements):03d}",
                "管号": tube_no, "检测编号": target.get("检测编号"),
                "事件类型": "取走留样", "事件时间": event_time, "操作人": operator,
                "来源回单号": target.get("来源回单号"), "来源行号": target.get("来源行号"),
                "说明": str(body.get("说明") or "检测台取走原留样开展实验，实验确认回执尚未到达").strip(),
            })
            _put_module(db, MODULE_MOVEMENT, movements)
        return {"ok": True, "message": f"留样管 {tube_no} 已登记取走，状态为「已取用待确认」",
                "tube": _find(_rows(MODULE_TUBE), "管号", tube_no)}

    def settle_consumption(
        self,
        tube_no: str,
        body: dict[str, Any],
        *,
        source: str = "实验室补发",
        confirmation_no: str = "",
        operator: str = "",
    ) -> dict[str, Any]:
        """按实际管号结清一笔耗样事实（检测台确认或实验室补发共用）。"""
        tube = _find(_rows(MODULE_TUBE), "管号", tube_no)
        if tube is None:
            return _fail(f"留样管号 {tube_no} 不存在，无法按管号结清消耗")
        consumptions = _rows(MODULE_CONSUMPTION)
        existing = next((c for c in consumptions if c.get("管号") == tube_no), None)
        if existing is not None:
            return {
                "ok": True,
                "duplicated": True,
                "message": f"管号 {tube_no} 已有耗样结清记录 {existing.get('耗样单号')}，不重复登记；旧耗样事实保留可查",
                "consumption": existing,
                "tube": _find(_rows(MODULE_TUBE), "管号", tube_no),
            }
        event_time = str(body.get("消耗时间") or body.get("consumed_at") or now_text()).strip()
        op = operator or str(body.get("登记人") or body.get("operator") or "实验室").strip()
        seq = len(consumptions) + 1
        consumption = {
            "id": _next_id(consumptions),
            "耗样单号": f"HY-{today_text().replace('-', '')}-{seq:03d}",
            "检测编号": tube.get("检测编号"),
            "批次号": tube.get("批次号"),
            "管号": tube_no,
            "样品编号": tube.get("样品编号"),
            "样品名称": tube.get("样品名称"),
            "样别": tube.get("样别"),
            "消耗数量": str(body.get("消耗数量") or body.get("quantity") or "1管"),
            "消耗时间": event_time,
            "来源": source,
            "确认回执号": confirmation_no or str(body.get("确认回执号") or ""),
            "关联回单号": tube.get("来源回单号"),
            "登记人": op,
            "登记时间": now_text(),
            "备注说明": str(body.get("备注说明") or body.get("note") or "").strip(),
        }
        with _transaction(MODULE_CONSUMPTION) as (db, consumption_rows):
            consumption["id"] = _next_id(consumption_rows)
            consumption_rows.append(consumption)
            tubes = store.rows(MODULE_TUBE)
            target_tube = next(r for r in tubes if r["id"] == tube["id"])
            target_tube["管状态"] = TUBE_STATUS_CONSUMED
            target_tube["消耗时间"] = event_time
            target_tube["更新时间"] = now_text()
            _put_module(db, MODULE_TUBE, tubes)
            movements = store.rows(MODULE_MOVEMENT)
            movements.append({
                "id": _next_id(movements),
                "事件号": f"YD-{today_text().replace('-', '')}-{_next_id(movements):03d}",
                "管号": tube_no, "检测编号": tube.get("检测编号"),
                "事件类型": "消耗结清", "事件时间": event_time, "操作人": op,
                "来源回单号": tube.get("来源回单号"), "来源行号": tube.get("来源行号"),
                "说明": f"按实际管号结清耗样（来源：{source}；耗样单 {consumption['耗样单号']}）",
            })
            _put_module(db, MODULE_MOVEMENT, movements)
        return {"ok": True, "duplicated": False,
                "message": f"已按实际管号 {tube_no} 结清耗样并登记事实 {consumption['耗样单号']}（{source}）",
                "consumption": consumption,
                "tube": _find(_rows(MODULE_TUBE), "管号", tube_no)}

    def return_tube(self, tube_no: str, body: dict[str, Any]) -> dict[str, Any]:
        tube = _find(_rows(MODULE_TUBE), "管号", tube_no)
        if tube is None:
            return _fail(f"留样管号 {tube_no} 不存在")
        if tube.get("管状态") == TUBE_STATUS_CONSUMED:
            return _fail(f"管号 {tube_no} 已实际消耗（耗样事实 {next((c.get('耗样单号') for c in _rows(MODULE_CONSUMPTION) if c.get('管号') == tube_no), '')}），不能交回")
        operator = str(body.get("操作人") or body.get("by") or "留样管理员").strip()
        event_time = now_text()
        with _transaction(MODULE_TUBE) as (db, tube_rows):
            target = next(r for r in tube_rows if r["id"] == tube["id"])
            target["管状态"] = TUBE_STATUS_RETURNED
            target["交回时间"] = event_time
            target["更新时间"] = event_time
            movements = store.rows(MODULE_MOVEMENT)
            movements.append({
                "id": _next_id(movements),
                "事件号": f"YD-{today_text().replace('-', '')}-{_next_id(movements):03d}",
                "管号": tube_no, "检测编号": target.get("检测编号"),
                "事件类型": "交回留样", "事件时间": event_time, "操作人": operator,
                "来源回单号": target.get("来源回单号"), "来源行号": target.get("来源行号"),
                "说明": str(body.get("说明") or "该管未发生消耗，按实际待办交回留样库").strip(),
            })
            _put_module(db, MODULE_MOVEMENT, movements)
        return {"ok": True, "message": f"未消耗留样管 {tube_no} 已按实际待办交回",
                "tube": _find(_rows(MODULE_TUBE), "管号", tube_no)}

    # ----- 检测台迟到确认回执 ----------------------------------------------------

    def create_bench_confirmation(self, payload: dict[str, Any]) -> dict[str, Any]:
        detection_no = str(payload.get("检测编号") or "").strip()
        if not detection_no:
            return _fail("检测台确认回执必须带原检测编号")
        items = payload.get("items") or payload.get("耗样明细") or []
        if not isinstance(items, list) or not items:
            return _fail("确认回执缺少逐管耗样明细 items（至少一支管）")
        confirmations = _rows(MODULE_CONFIRM)
        confirmation_no = str(payload.get("确认回执号") or f"QR-{today_text().replace('-', '')}-{len(confirmations)+1:03d}").strip()
        if _find(confirmations, "确认回执号", confirmation_no):
            return _fail(f"确认回执号 {confirmation_no} 已登记，请勿重复送达")
        confirmed_at = str(payload.get("确认时间") or payload.get("confirmed_at") or now_text()).strip()
        operator = str(payload.get("确认人") or payload.get("confirmed_by") or "检测台").strip()
        record = {
            "id": _next_id(confirmations),
            "确认回执号": confirmation_no,
            "检测编号": detection_no,
            "确认人": operator,
            "确认时间": confirmed_at,
            "送达时间": now_text(),
            "状态": "已收到并结清",
            "明细": items,
            "备注说明": str(payload.get("备注说明") or "检测台迟到的实验确认回执").strip(),
        }
        with store.edit(MODULE_CONFIRM):
            rows = store.rows(MODULE_CONFIRM)
            record["id"] = _next_id(rows)
            rows.append(record)

        settled: list[dict[str, Any]] = []
        for item in items:
            if not isinstance(item, dict):
                continue
            tube_no = str(item.get("管号") or "").strip()
            consumed = bool(item.get("consumed", item.get("已消耗", True)))
            if not tube_no:
                continue
            if consumed:
                result = self.settle_consumption(
                    tube_no,
                    {
                        "消耗时间": item.get("consumed_at") or item.get("消耗时间") or confirmed_at,
                        "消耗数量": item.get("quantity") or item.get("消耗数量") or "1管",
                        "备注说明": item.get("note") or item.get("说明") or "检测台确认回执逐管结清",
                    },
                    source="检测台确认回执",
                    confirmation_no=confirmation_no,
                    operator=operator,
                )
                if result.get("ok"):
                    settled.append(result.get("consumption") or {"管号": tube_no})
            else:
                tube = _find(_rows(MODULE_TUBE), "管号", tube_no)
                if tube and tube.get("管状态") == TUBE_STATUS_TAKEN:
                    # 确认未消耗但已取走：回到在库待交回，由办件人按待办交回。
                    with store.edit(MODULE_TUBE):
                        tube_rows = store.rows(MODULE_TUBE)
                        target = next(r for r in tube_rows if r["id"] == tube["id"])
                        target["管状态"] = TUBE_STATUS_IN_STOCK
                        target["更新时间"] = now_text()
        return {
            "ok": True,
            "message": f"检测台确认回执 {confirmation_no} 已送达，并按实际管号结清 {len(settled)} 支耗样",
            "confirmation": record,
            "settled_consumptions": settled,
            "trace": self.trace(detection_no),
        }

    # ----- 复检登记与方法版本核对 -----------------------------------------------

    def create_qc_recheck(self, payload: dict[str, Any]) -> dict[str, Any]:
        detection_no = str(payload.get("检测编号") or "").strip()
        if not detection_no:
            return _fail("复检登记必须关联原检测编号")
        receipt_no = str(payload.get("关联回单号") or payload.get("receipt_no") or "").strip()
        receipt = self.get_receipt(receipt_no) if receipt_no else None
        if receipt is None:
            same = [r for r in _rows(MODULE_RECEIPT) if r.get("检测编号") == detection_no]
            receipt = max(same, key=lambda r: int(r.get("版次号", 0) or 0), default=None)
        if receipt is None:
            return _fail(f"检测编号 {detection_no} 尚未导入任何检测导入回单，无法登记复检")
        qcs = _rows(MODULE_QC)
        seq = len(qcs) + 1
        reviews = payload.get("复核明细") or payload.get("reviews") or []
        review_detail = []
        if isinstance(reviews, list):
            for item in reviews:
                if isinstance(item, dict):
                    review_detail.append({
                        "管号": item.get("管号", ""), "样别": item.get("样别", ""),
                        "行号": item.get("行号", ""),
                        "复核结论": item.get("复核结论") or item.get("结论") or "待复核",
                    })
        if not review_detail:
            review_detail = [
                {"管号": row.get("管号"), "样别": row.get("样别"), "行号": row.get("行号"), "复核结论": "待复核"}
                for row in receipt.get("行明细", []) if row.get("样别") in (MAIN_KIND, PARALLEL_KIND)
            ]
        record = {
            "id": _next_id(qcs),
            "复检单号": f"FJ-{today_text().replace('-', '')}-{seq:03d}",
            "检测编号": detection_no,
            "关联回单号": receipt.get("回单号"),
            "关联版次号": receipt.get("版次号"),
            "复核对象": str(payload.get("复核对象") or "主样与平行样独立身份复核").strip(),
            "回单方法名称": receipt.get("方法名称"),
            "回单方法版本": receipt.get("方法版本"),
            "申报方法版本": str(payload.get("申报方法版本") or payload.get("method_version") or "").strip(),
            "实际方法版本": "",
            "核对结果": QC_STATUS_PENDING,
            "复核结论": "",
            "复核明细": review_detail,
            "质控员": str(payload.get("质控员") or payload.get("qc_by") or QC_NAME_DEFAULT).strip(),
            "登记时间": now_text(),
            "核对时间": None,
            "核准时间": None,
            "核准人": None,
            "状态": QC_STATUS_PENDING,
            "备注说明": str(payload.get("备注说明") or "复检登记页面按关联检测导入回单核对实际方法版本").strip(),
        }
        with store.edit(MODULE_QC):
            rows = store.rows(MODULE_QC)
            record["id"] = _next_id(rows)
            rows.append(record)
        return {"ok": True, "message": f"复检登记 {record['复检单号']} 已建立，关联回单 {record['关联回单号']}",
                "recheck": record}

    def get_qc(self, recheck_key: str | int) -> dict[str, Any] | None:
        qcs = _rows(MODULE_QC)
        if str(recheck_key).isdigit():
            return next((r for r in qcs if int(r.get("id", -1)) == int(recheck_key)), None)
        return _find(qcs, "复检单号", str(recheck_key))

    def verify_method(self, recheck_key: str | int, body: dict[str, Any]) -> dict[str, Any]:
        recheck = self.get_qc(recheck_key)
        if recheck is None:
            return _fail(f"复检登记 {recheck_key} 不存在")
        receipt = self.get_receipt(recheck.get("关联回单号") or "")
        if receipt is None:
            return _fail("关联的检测导入回单不存在，无法核对实际方法版本")
        declared = str(body.get("方法版本") or body.get("method_version") or recheck.get("申报方法版本") or "").strip()
        actual_version = str(receipt.get("方法版本") or "").strip()
        actual_method = str(receipt.get("方法名称") or "").strip()
        if declared:
            match = "一致" if declared.replace(" ", "") == actual_version.replace(" ", "") else "不一致"
            result_text = f"方法版本核对{match}"
        else:
            match = "已核对"
            result_text = "已按回单核对实际方法版本（未申报比对版本）"
        with store.edit(MODULE_QC):
            rows = store.rows(MODULE_QC)
            target = next(r for r in rows if r["id"] == recheck["id"])
            target["回单方法名称"] = actual_method
            target["回单方法版本"] = actual_version
            target["申报方法版本"] = declared or target.get("申报方法版本", "")
            target["实际方法版本"] = actual_version
            target["核对结果"] = result_text
            target["状态"] = QC_STATUS_CHECKED
            target["核对时间"] = now_text()
            if body.get("复核结论"):
                target["复核结论"] = str(body["复核结论"]).strip()
        updated = self.get_qc(recheck["id"])
        return {
            "ok": True,
            "message": f"已按回单 {receipt.get('回单号')} 核对实际方法：{actual_method} {actual_version}（{result_text}）",
            "recheck": updated,
            "实际方法": {"方法名称": actual_method, "方法版本": actual_version,
                       "来源文件": receipt.get("来源文件"), "版次号": receipt.get("版次号"),
                       "回单号": receipt.get("回单号")},
            "方法版本一致": match == "一致",
        }

    def approve_qc(self, recheck_key: str | int, body: dict[str, Any]) -> dict[str, Any]:
        recheck = self.get_qc(recheck_key)
        if recheck is None:
            return _fail(f"复检登记 {recheck_key} 不存在")
        # 未核对时先按关联回单快照实际方法版本，保证核准动作有核对依据。
        if recheck.get("状态") == QC_STATUS_PENDING:
            verify_result = self.verify_method(recheck["id"], {})
            if not verify_result.get("ok"):
                return verify_result
            recheck = self.get_qc(recheck["id"])
        approver = str(body.get("质控员") or body.get("qc_by") or recheck.get("质控员") or QC_NAME_DEFAULT).strip()
        approve_time = now_text()
        with _transaction(MODULE_QC) as (db, qc_rows):
            target = next(r for r in qc_rows if r["id"] == recheck["id"])
            target["状态"] = QC_STATUS_APPROVED
            target["核对结果"] = target.get("核对结果") or "已核对"
            target["核准时间"] = approve_time
            target["核准人"] = approver
            if body.get("复核结论"):
                target["复核结论"] = str(body["复核结论"]).strip()
            cases = store.rows(MODULE_CASE)
            case = _find(cases, "检测编号", target.get("检测编号"))
            if case is not None:
                case["质控状态"] = QC_STATUS_APPROVED
                case["更新时间"] = approve_time
            _put_module(db, MODULE_CASE, cases)
        return {"ok": True,
                "message": f"质控员 {approver} 已核准原检测编号 {recheck.get('检测编号')}（复检单 {recheck.get('复检单号')}）",
                "recheck": self.get_qc(recheck["id"])}

    def reject_qc(self, recheck_key: str | int, body: dict[str, Any]) -> dict[str, Any]:
        recheck = self.get_qc(recheck_key)
        if recheck is None:
            return _fail(f"复检登记 {recheck_key} 不存在")
        with store.edit(MODULE_QC):
            rows = store.rows(MODULE_QC)
            target = next(r for r in rows if r["id"] == recheck["id"])
            target["状态"] = QC_STATUS_REJECTED
            target["备注说明"] = f"{target.get('备注说明','')}；不通过原因：{body.get('说明') or body.get('note') or '方法版本/平行样复核异常'}".strip("；")
        return {"ok": True, "message": f"复检单 {recheck.get('复检单号')} 已判定不通过", "recheck": self.get_qc(recheck["id"])}

    # ----- 待签页面与唯一签发 ---------------------------------------------------

    def pending_signing(self) -> dict[str, Any]:
        cases = _rows(MODULE_CASE)
        signings = _rows(MODULE_SIGNING)
        receipts = _rows(MODULE_RECEIPT)
        qcs = _rows(MODULE_QC)
        items = []
        for case in cases:
            if case.get("签发单号") or any(s.get("检测编号") == case.get("检测编号") for s in signings):
                continue
            case_no = case.get("检测编号", "")
            case_receipts = [r for r in receipts if r.get("检测编号") == case_no]
            latest = max(case_receipts, key=lambda r: int(r.get("版次号", 0) or 0), default=None)
            if latest is None:
                continue
            signable = [r for r in latest.get("行明细", []) if r.get("可签发")]
            blocked = [r for r in latest.get("行明细", []) if not r.get("可签发", True)]
            case_qc = [q for q in qcs if q.get("检测编号") == case_no]
            items.append({
                "检测编号": case_no,
                "批次号": case.get("批次号"),
                "案件状态": case.get("案件状态"),
                "质控状态": case.get("质控状态"),
                "待签回单号": latest.get("回单号"),
                "待签版本号": latest.get("版次号"),
                "待签版本名称": latest.get("版次名称"),
                "来源文件": latest.get("来源文件"),
                "方法名称": latest.get("方法名称"),
                "方法版本": latest.get("方法版本"),
                "可签行数": len(signable),
                "拦截行数": len(blocked),
                "拦截明细": [{"行号": r.get("行号"), "管号": r.get("管号"), "拦截原因": r.get("拦截原因")} for r in blocked],
                "复检状态": (case_qc[-1].get("状态") if case_qc else "未登记"),
            })
        return {"items": items, "total": len(items)}

    def submit_signing(self, payload: dict[str, Any]) -> dict[str, Any]:
        detection_no = str(payload.get("检测编号") or "").strip()
        if not detection_no:
            return _fail("签发必须凭同一原检测编号提交")
        signings = _rows(MODULE_SIGNING)
        existing = next((s for s in signings if s.get("检测编号") == detection_no and s.get("状态") == SIGNING_STATUS_ISSUED), None)
        if existing is not None:
            return {
                "ok": True,
                "created": False,
                "duplicated": True,
                "message": (
                    f"原检测编号 {detection_no} 已有一笔签发结论 {existing.get('签发单号')}，"
                    "签发只有一笔，不重复建单；当前可签结论唯一"
                ),
                "signing": existing,
            }
        cases = _rows(MODULE_CASE)
        case = _find(cases, "检测编号", detection_no)
        if case is None:
            return _fail(f"原检测编号 {detection_no} 没有关联的检测导入回单，请先导入")
        receipts = [r for r in _rows(MODULE_RECEIPT) if r.get("检测编号") == detection_no]
        receipt_key = str(payload.get("回单号") or payload.get("receipt_no") or "").strip()
        if receipt_key:
            receipt = self.get_receipt(receipt_key)
            if receipt is None or receipt.get("检测编号") != detection_no:
                return _fail(f"指定回单 {receipt_key} 不属于原检测编号 {detection_no}")
        else:
            receipt = max(receipts, key=lambda r: int(r.get("版次号", 0) or 0), default=None)
        if receipt is None:
            return _fail(f"原检测编号 {detection_no} 没有可签发的回单版本")
        signable_rows = [dict(r) for r in receipt.get("行明细", []) if r.get("可签发")]
        blocked_rows = [
            {"行号": r.get("行号"), "样品编号": r.get("样品编号"), "管号": r.get("管号"),
             "样品名称": r.get("样品名称"), "拦截原因": r.get("拦截原因")}
            for r in receipt.get("行明细", []) if not r.get("可签发", True)
        ]
        if not signable_rows:
            return _fail(
                f"回单 {receipt.get('回单号')} 没有可签发的有效行（单位或身份字段缺失）；"
                "缺失行仅在回单中可查，不能进入签发"
            )
        signer = str(payload.get("签发人") or payload.get("signer") or "签发席").strip()
        issue_time = now_text()
        exceed = [r for r in signable_rows if str(r.get("判定结论", "")).strip() in ("超标", "不合格")]
        conclusion = str(payload.get("结论") or payload.get("conclusion") or (
            f"依据回单 {receipt.get('回单号')}（{receipt.get('版次名称')}，"
            f"方法 {receipt.get('方法名称')} {receipt.get('方法版本')}）签发有效结论："
            f"纳入 {len(signable_rows)} 行独立样品结果（主样/平行样分别计列，不合并），"
            f"其中超标 {len(exceed)} 行；{len(blocked_rows)} 行字段缺失已拦截，不进入本结论。"
        )).strip()

        with _transaction(MODULE_SIGNING) as (db, signing_rows):
            signing = {
                "id": _next_id(signing_rows),
                "签发单号": f"QF-{today_text().replace('-', '')}-{len(signing_rows)+1:03d}",
                "检测编号": detection_no,
                "批次号": receipt.get("批次号"),
                "回单号": receipt.get("回单号"),
                "版次号": receipt.get("版次号"),
                "版次名称": receipt.get("版次名称"),
                "来源文件": receipt.get("来源文件"),
                "文件指纹": receipt.get("文件指纹"),
                "方法名称": receipt.get("方法名称"),
                "方法版本": receipt.get("方法版本"),
                "结论": conclusion,
                "有效行数": len(signable_rows),
                "拦截行数": len(blocked_rows),
                "结论行明细": signable_rows,
                "排除行明细": blocked_rows,
                "签发人": signer,
                "签发时间": issue_time,
                "状态": SIGNING_STATUS_ISSUED,
                "幂等键": f"signing:{detection_no}",
            }
            signing_rows.append(signing)

            case_rows = store.rows(MODULE_CASE)
            target_case = next(c for c in case_rows if c["id"] == case["id"])
            target_case["案件状态"] = SIGNING_STATUS_ISSUED
            target_case["签发单号"] = signing["签发单号"]
            target_case["当前签发id"] = signing["id"]
            target_case["已签发回单号"] = signing["回单号"]
            target_case["更新时间"] = issue_time
            _put_module(db, MODULE_CASE, case_rows)

            receipt_rows = store.rows(MODULE_RECEIPT)
            target_receipt = next(r for r in receipt_rows if r["id"] == receipt["id"])
            target_receipt["状态"] = "已纳入签发"
            _put_module(db, MODULE_RECEIPT, receipt_rows)

        return {"ok": True, "created": True, "duplicated": False,
                "message": f"已凭原检测编号 {detection_no} 提交有效结论，签发唯一一笔 {signing['签发单号']}",
                "signing": signing}

    # ----- 原编号回查（办件人 / 签发回查相遇） -----------------------------------

    def trace(self, detection_no: str) -> dict[str, Any]:
        detection_no = detection_no.strip()
        case = _find(_rows(MODULE_CASE), "检测编号", detection_no)
        receipts = [r for r in _rows(MODULE_RECEIPT) if r.get("检测编号") == detection_no]
        receipts.sort(key=lambda r: int(r.get("版次号", 0) or 0))
        signings = [s for s in _rows(MODULE_SIGNING) if s.get("检测编号") == detection_no]
        tubes = self.list_tubes(detection_no=detection_no)
        consumptions = self.list_consumptions(detection_no=detection_no)
        movements = [m for m in _rows(MODULE_MOVEMENT) if m.get("检测编号") == detection_no]
        confirmations = self.list_confirmations(detection_no=detection_no)
        qcs = self.list_qc(detection_no=detection_no)
        revisions = self.list_revisions(detection_no=detection_no)

        consumed_tubes = [t for t in tubes if t.get("管状态") == TUBE_STATUS_CONSUMED]
        taken_pending = [t for t in tubes if t.get("管状态") == TUBE_STATUS_TAKEN]
        returned = [t for t in tubes if t.get("管状态") == TUBE_STATUS_RETURNED]
        return_todos = [
            {
                "管号": t.get("管号"), "样品编号": t.get("样品编号"), "样品名称": t.get("样品名称"),
                "样别": t.get("样别"), "管状态": t.get("管状态"),
                "建议": "交回留样库",
                "原因": "该管没有实际消耗事实，应按实际待办交回；原编号下身份独立保留",
            }
            for t in tubes if t.get("管状态") not in (TUBE_STATUS_CONSUMED, TUBE_STATUS_RETURNED)
        ]
        consumption_by_tube = {c.get("管号"): c for c in consumptions}

        current_issuance = signings[-1] if signings else None
        latest_receipt = receipts[-1] if receipts else None
        if current_issuance and taken_pending:
            next_step = (
                "签发结论已生成（唯一一笔）；但仍有已取走管号 "
                + "、".join(t.get("管号", "") for t in taken_pending)
                + " 缺少实验确认，需检测台迟到确认或实验室补发实际耗样记录后按管号结清，流程即可继续。"
            )
            can_continue = False
        elif current_issuance:
            next_step = (
                f"原检测编号 {detection_no} 已有唯一签发结论 {current_issuance.get('签发单号')}，"
                "实际耗样已按管号结清；未消耗留样可按交回待办办理，之后可继续复检/归档。"
            )
            can_continue = True
        elif latest_receipt and any(r.get("可签发") for r in latest_receipt.get("行明细", [])):
            next_step = (
                "原检测编号已有可签版本，可在待签页面提交原请求完成唯一签发；"
                "若原留样已取走而实验确认未到，可先导入同一检测编号的补报结果，再提交签发，"
                "随后由实验室补发实际耗样记录。"
            )
            can_continue = True
        else:
            next_step = "原检测编号尚无有效回单行，请先导入检测导入回单。"
            can_continue = False

        return {
            "ok": True,
            "检测编号": detection_no,
            "案件": case,
            "回单版本": [self._receipt_summary(r) for r in receipts],
            "修订记录": revisions,
            "当前签发": current_issuance,
            "签发记录": signings,
            "签发笔数": len(signings),
            "留样管": tubes,
            "耗样事实": consumptions,
            "流转事件": sorted(movements, key=lambda m: (m.get("事件时间", ""), m.get("id", 0))),
            "检测台确认": confirmations,
            "复检登记": qcs,
            "核对结论": {
                "实际消耗管号": [
                    {"管号": t.get("管号"), "样别": t.get("样别"),
                     "消耗时间": t.get("消耗时间") or (consumption_by_tube.get(t.get("管号", "")) or {}).get("消耗时间"),
                     "耗样单号": (consumption_by_tube.get(t.get("管号", "")) or {}).get("耗样单号")}
                    for t in consumed_tubes
                ],
                "已取用待确认管号": [t.get("管号") for t in taken_pending],
                "已交回管号": [t.get("管号") for t in returned],
                "交回待办": return_todos,
                "何时可继续": next_step,
                "可继续": can_continue,
                "唯一签发保证": len(signings) <= 1,
            },
        }


flow_engine = ImportFlowEngine()
