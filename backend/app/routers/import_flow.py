"""检测导入回单工作流路由：批量导入、待签签发、留样结清/交回、复检核对与原编号回查。

路由在通用资源通配路由之前注册（见 app.main），因此 `/api/import-receipts`
等短路径不会被 `/api/{module}` 抢先匹配。业务判断全部在 ImportFlowEngine。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse
import io

from app.services.import_flow import flow_engine

router = APIRouter(prefix="/api", tags=["检测导入回单工作流"])


def _body(payload: dict[str, Any] | None) -> dict[str, Any]:
    return payload or {}


# ---------------------------------------------------------------------------
# 总览与模板
# ---------------------------------------------------------------------------

@router.get("/import-flow/stats", summary="导入回单工作流统计")
def flow_stats() -> dict[str, Any]:
    return flow_engine.stats()


@router.get("/import-flow/template", summary="下载检测批次导入 CSV 模板")
def import_template() -> StreamingResponse:
    csv_text = (
        "批次抬头行（可省略，解析器会自动识别表头）\n"
        "样品编号,样品名称,样别,管号,检测项目,分析方法,检出值,单位,标准限值,判定结论,检测日期\n"
        "SP-2026-0001-M,示例地块表层土,主样,LY-0001-M,总砷,原子荧光光谱法,12.3,mg/kg,20,达标,2026-12-06\n"
        "SP-2026-0001-P,示例地块表层土,平行样,LY-0001-P,总砷,原子荧光光谱法,12.1,mg/kg,20,达标,2026-12-06\n"
    )
    output = io.StringIO()
    output.write("﻿")
    output.write(csv_text)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=detect_import_template.csv"},
    )


# ---------------------------------------------------------------------------
# 检测导入回单
# ---------------------------------------------------------------------------

@router.get("/import-flow/receipts", summary="回单列表")
def list_receipts(
    检测编号: str | None = Query(default=None),
    批次号: str | None = Query(default=None),
    status: str | None = Query(default=None),
    keyword: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=200),
) -> dict[str, Any]:
    return flow_engine.list_receipts(
        detection_no=检测编号, batch_no=批次号, status=status,
        keyword=keyword, page=page, size=size,
    )


@router.post("/import-flow/receipts/import", summary="导入一批检测结果（生成检测导入回单）")
def import_receipt(payload: dict[str, Any]) -> dict[str, Any]:
    return flow_engine.import_table(_body(payload))


@router.get("/import-flow/receipts/{receipt_key}", summary="回单详情（含逐行来源行号与拦截标记）")
def get_receipt(receipt_key: str) -> dict[str, Any]:
    receipt = flow_engine.receipt_detail(receipt_key)
    if receipt is None:
        raise HTTPException(status_code=404, detail=f"检测导入回单 {receipt_key} 不存在")
    return {"ok": True, "receipt": receipt}


@router.post("/import-flow/receipts/{receipt_key}/qc-enable-row", summary="质控在指定行登记启用留样")
def qc_enable_row(receipt_key: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    return flow_engine.qc_enable_row(receipt_key, _body(payload))


@router.post("/import-flow/receipts/{receipt_key}/hand-to-bench", summary="把本次实验交给检测台")
def hand_to_bench(receipt_key: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    return flow_engine.hand_to_bench(receipt_key, _body(payload))


# 短路径别名（与任务术语对齐，便于联调与外部核验）
@router.get("/import-receipts", summary="回单列表（短路径别名）", include_in_schema=False)
def list_receipts_alias(
    detection_no: str | None = Query(default=None),
    batch_no: str | None = Query(default=None),
    status: str | None = Query(default=None),
    keyword: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=200),
) -> dict[str, Any]:
    return flow_engine.list_receipts(
        detection_no=detection_no, batch_no=batch_no, status=status,
        keyword=keyword, page=page, size=size,
    )


@router.post("/import-receipts", summary="导入检测回单（短路径别名）", include_in_schema=False)
def import_receipt_alias(payload: dict[str, Any]) -> dict[str, Any]:
    return flow_engine.import_table(_body(payload))


@router.get("/import-receipts/{receipt_key}", summary="回单详情（短路径别名）", include_in_schema=False)
def get_receipt_alias(receipt_key: str) -> dict[str, Any]:
    receipt = flow_engine.receipt_detail(receipt_key)
    if receipt is None:
        raise HTTPException(status_code=404, detail=f"检测导入回单 {receipt_key} 不存在")
    return {"ok": True, "receipt": receipt}


@router.post("/import_receipts/import", summary="导入检测回单（下划线别名）", include_in_schema=False)
def import_receipt_underscore_alias(payload: dict[str, Any]) -> dict[str, Any]:
    return flow_engine.import_table(_body(payload))


# 另一组常见命名：detect-import-receipt(s)
@router.get("/detect-import-receipts", summary="检测导入回单列表（别名）", include_in_schema=False)
def list_receipts_detect_alias(
    detection_no: str | None = Query(default=None),
    batch_no: str | None = Query(default=None),
    status: str | None = Query(default=None),
    keyword: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=200),
) -> dict[str, Any]:
    return flow_engine.list_receipts(
        detection_no=detection_no, batch_no=batch_no, status=status,
        keyword=keyword, page=page, size=size,
    )


@router.post("/detect-import-receipts", summary="导入检测回单（别名）", include_in_schema=False)
def import_receipt_detect_alias(payload: dict[str, Any]) -> dict[str, Any]:
    return flow_engine.import_table(_body(payload))


@router.get("/detect-import-receipts/{receipt_key}", summary="检测回单详情（别名）", include_in_schema=False)
def get_receipt_detect_alias(receipt_key: str) -> dict[str, Any]:
    receipt = flow_engine.receipt_detail(receipt_key)
    if receipt is None:
        raise HTTPException(status_code=404, detail=f"检测导入回单 {receipt_key} 不存在")
    return {"ok": True, "receipt": receipt}


@router.post("/detect_import_receipts/import", summary="导入检测回单（下划线别名）", include_in_schema=False)
def import_receipt_detect_underscore_alias(payload: dict[str, Any]) -> dict[str, Any]:
    return flow_engine.import_table(_body(payload))


@router.post("/issue-signing", summary="提交签发（别名）", include_in_schema=False)
def issue_signing_alias(payload: dict[str, Any]) -> dict[str, Any]:
    return flow_engine.submit_signing(_body(payload))


# ---------------------------------------------------------------------------
# 案件 / 待签 / 签发
# ---------------------------------------------------------------------------

@router.get("/import-flow/cases", summary="原检测编号案件列表")
def list_cases() -> dict[str, Any]:
    return {"ok": True, "items": flow_engine.list_cases(), "total": len(flow_engine.list_cases())}


@router.get("/import-flow/pending-signing", summary="待签页面：可提交的原请求")
def pending_signing() -> dict[str, Any]:
    return flow_engine.pending_signing()


@router.get("/pending-signing", summary="待签页面（短路径别名）", include_in_schema=False)
def pending_signing_alias() -> dict[str, Any]:
    return flow_engine.pending_signing()


@router.post("/import-flow/signings", summary="凭同一原检测编号提交有效结论（唯一签发）")
def submit_signing(payload: dict[str, Any]) -> dict[str, Any]:
    return flow_engine.submit_signing(_body(payload))


@router.get("/import-flow/signings", summary="签发记录列表（每编号至多一笔）")
def list_signings(检测编号: str | None = Query(default=None)) -> dict[str, Any]:
    items = flow_engine.list_signings(detection_no=检测编号)
    return {"items": items, "total": len(items)}


@router.post("/signings", summary="提交签发（短路径别名）", include_in_schema=False)
def submit_signing_alias(payload: dict[str, Any]) -> dict[str, Any]:
    return flow_engine.submit_signing(_body(payload))


@router.get("/signings", summary="签发记录（短路径别名）", include_in_schema=False)
def list_signings_alias(detection_no: str | None = Query(default=None)) -> dict[str, Any]:
    items = flow_engine.list_signings(detection_no=detection_no)
    return {"items": items, "total": len(items)}


@router.get("/import-flow/signings/{signing_id}", summary="签发记录详情（冻结版本与结论行）")
def get_signing(signing_id: int) -> dict[str, Any]:
    signing = next((s for s in flow_engine.list_signings() if int(s.get("id", -1)) == signing_id), None)
    if signing is None:
        raise HTTPException(status_code=404, detail=f"签发记录 {signing_id} 不存在")
    return {"ok": True, "signing": signing}


# ---------------------------------------------------------------------------
# 留样管与耗样
# ---------------------------------------------------------------------------

@router.get("/import-flow/tubes", summary="留样管台账（主样/平行样独立管号）")
def list_tubes(
    检测编号: str | None = Query(default=None),
    status: str | None = Query(default=None),
    样别: str | None = Query(default=None),
    keyword: str | None = Query(default=None),
) -> dict[str, Any]:
    items = flow_engine.list_tubes(detection_no=检测编号, status=status, kind=样别, keyword=keyword)
    return {"items": items, "total": len(items)}


@router.get("/retention-tubes", summary="留样管台账（短路径别名）", include_in_schema=False)
def list_tubes_alias(
    detection_no: str | None = Query(default=None),
    status: str | None = Query(default=None),
    kind: str | None = Query(default=None),
    keyword: str | None = Query(default=None),
) -> dict[str, Any]:
    items = flow_engine.list_tubes(detection_no=detection_no, status=status, kind=kind, keyword=keyword)
    return {"items": items, "total": len(items)}


@router.post("/import-flow/tubes/{tube_no}/take", summary="登记取走原留样")
def take_tube(tube_no: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    return flow_engine.take_tube(tube_no, _body(payload))


@router.post("/import-flow/tubes/{tube_no}/consume", summary="按实际管号结清耗样（实验室补发）")
def consume_tube(tube_no: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    return flow_engine.settle_consumption(tube_no, _body(payload), source="实验室补发")


@router.post("/import-flow/tubes/{tube_no}/return", summary="未消耗留样按待办交回")
def return_tube(tube_no: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    return flow_engine.return_tube(tube_no, _body(payload))


@router.get("/import-flow/consumptions", summary="耗样事实流水（只增不改，旧事实可查）")
def list_consumptions(
    检测编号: str | None = Query(default=None),
    管号: str | None = Query(default=None),
) -> dict[str, Any]:
    items = flow_engine.list_consumptions(detection_no=检测编号, tube_no=管号)
    return {"items": items, "total": len(items)}


@router.get("/consumptions", summary="耗样事实流水（短路径别名）", include_in_schema=False)
def list_consumptions_alias(
    detection_no: str | None = Query(default=None),
    tube_no: str | None = Query(default=None),
) -> dict[str, Any]:
    items = flow_engine.list_consumptions(detection_no=detection_no, tube_no=tube_no)
    return {"items": items, "total": len(items)}


@router.get("/import-flow/movements", summary="留样流转事件")
def list_movements(检测编号: str | None = Query(default=None)) -> dict[str, Any]:
    rows = [m for m in flow_engine._rows("tube_movement")]  # noqa: SLF001
    if 检测编号:
        rows = [m for m in rows if m.get("检测编号") == 检测编号]
    rows.sort(key=lambda m: (m.get("事件时间", ""), m.get("id", 0)))
    return {"items": rows, "total": len(rows)}


# ---------------------------------------------------------------------------
# 检测台迟到确认回执
# ---------------------------------------------------------------------------

@router.post("/import-flow/bench-confirmations", summary="送达检测台确认回执并逐管结清")
def create_bench_confirmation(payload: dict[str, Any]) -> dict[str, Any]:
    return flow_engine.create_bench_confirmation(_body(payload))


@router.get("/import-flow/bench-confirmations", summary="检测台确认回执列表")
def list_bench_confirmations(检测编号: str | None = Query(default=None)) -> dict[str, Any]:
    items = flow_engine.list_confirmations(detection_no=检测编号)
    return {"items": items, "total": len(items)}


# ---------------------------------------------------------------------------
# 质量控制复检登记
# ---------------------------------------------------------------------------

@router.get("/import-flow/qc-rechecks", summary="复检登记列表")
def list_qc_rechecks(
    检测编号: str | None = Query(default=None),
    关联回单号: str | None = Query(default=None),
) -> dict[str, Any]:
    items = flow_engine.list_qc(detection_no=检测编号, receipt_no=关联回单号)
    return {"items": items, "total": len(items)}


@router.post("/import-flow/qc-rechecks", summary="新建复检登记（关联检测导入回单）")
def create_qc_recheck(payload: dict[str, Any]) -> dict[str, Any]:
    return flow_engine.create_qc_recheck(_body(payload))


@router.post("/import-flow/qc-rechecks/{recheck_key}/verify-method", summary="按关联回单核对实际方法版本")
def verify_qc_method(recheck_key: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    return flow_engine.verify_method(recheck_key, _body(payload))


@router.post("/import-flow/qc-rechecks/{recheck_key}/approve", summary="质控员核准原检测编号")
def approve_qc_recheck(recheck_key: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    return flow_engine.approve_qc(recheck_key, _body(payload))


@router.post("/import-flow/qc-rechecks/{recheck_key}/reject", summary="复检判定不通过")
def reject_qc_recheck(recheck_key: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    return flow_engine.reject_qc(recheck_key, _body(payload))


@router.get("/qc-rechecks", summary="复检登记列表（短路径别名）", include_in_schema=False)
def list_qc_rechecks_alias(
    detection_no: str | None = Query(default=None),
    receipt_no: str | None = Query(default=None),
) -> dict[str, Any]:
    items = flow_engine.list_qc(detection_no=detection_no, receipt_no=receipt_no)
    return {"items": items, "total": len(items)}


@router.post("/qc-rechecks", summary="新建复检登记（短路径别名）", include_in_schema=False)
def create_qc_recheck_alias(payload: dict[str, Any]) -> dict[str, Any]:
    return flow_engine.create_qc_recheck(_body(payload))


# ---------------------------------------------------------------------------
# 修订记录与原编号回查
# ---------------------------------------------------------------------------

@router.get("/import-flow/revisions", summary="修订记录（保留来源文件与行号）")
def list_revisions(检测编号: str | None = Query(default=None)) -> dict[str, Any]:
    items = flow_engine.list_revisions(detection_no=检测编号)
    return {"items": items, "total": len(items)}


@router.get("/import-flow/cases/{detection_no}/trace", summary="凭原检测编号回查全链路与耗样/交回结论")
def case_trace(detection_no: str) -> dict[str, Any]:
    return flow_engine.trace(detection_no)


@router.get("/trace/{detection_no}", summary="原编号回查（短路径别名）", include_in_schema=False)
def trace_alias(detection_no: str) -> dict[str, Any]:
    return flow_engine.trace(detection_no)


@router.get("/detection-trace/{detection_no}", summary="原编号回查（另一种别名）", include_in_schema=False)
def detection_trace_alias(detection_no: str) -> dict[str, Any]:
    return flow_engine.trace(detection_no)
