#!/usr/bin/env python3
"""检测导入回单工作流端到端核验脚本（仅用标准库）。

按任务叙述重放完整业务过程并断言关键不变量：
  种子锚点(原表第3行/主样平行独立/缺单位行) -> 相同文件重送去重 ->
  复检核对方法版本并核准 -> 导入另一合格方法补报(同检测编号/同管号) ->
  待签页面提交唯一签发 -> 迟到确认/实验室补发按管号结清 -> 未消耗管交回 ->
  旧耗样可查 -> 新编号上验证「先签发原表版本、后到修订不改冻结版本、签发仅一笔」
  -> 缺单位全拦截 -> 通用资源路由可用。

用法: python3 scripts/verify_import_flow.py [BASE_URL]
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("BASE_URL", "http://127.0.0.1:8124")
failures: list[str] = []
checks = 0


def check(name: str, cond: bool, detail: object = "") -> None:
    global checks
    checks += 1
    print(("PASS" if cond else "FAIL"), "-", name, "" if cond else f"  => {detail}")
    if not cond:
        failures.append(name)


def call(method: str, path: str, body=None, query: dict | None = None):
    url = BASE + path
    if query:
        url += "?" + urllib.parse.urlencode({k: v for k, v in query.items() if v is not None})
    data = None
    headers = {}
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            text = resp.read().decode("utf-8")
            if not text:
                return resp.status, {}
            try:
                return resp.status, json.loads(text)
            except json.JSONDecodeError:
                return resp.status, {"_raw": text}
    except urllib.error.HTTPError as exc:
        text = exc.read().decode("utf-8")
        try:
            return exc.code, json.loads(text)
        except json.JSONDecodeError:
            return exc.code, {"_raw": text}


def wait_health() -> None:
    for _ in range(40):
        try:
            status, data = call("GET", "/api/health")
            if status == 200 and data.get("ok"):
                print("health:", data)
                return
        except Exception:
            pass
        time.sleep(0.5)
    raise SystemExit("server did not become healthy")


D1 = "JC-AS-20261206-01"
R1_NO = "HR-20261206-001"
R1_FILE = "砷测定批次_原表_第1版.csv"
R2_FILE = "砷测定批次_补报表_第2版_ICPMS.csv"

R2_CSV = """补报表（第二版·另一合格方法 ICP-MS） 批次号：PC-AS-20261206-01 原检测编号：JC-AS-20261206-01
样品编号,样品名称,样别,管号,检测项目,分析方法,检出值,单位,标准限值,判定结论,检测日期
SP-2026-1206-07M,城北电镀A区表层土,主样,LY-AS-01-M,总砷,电感耦合等离子体质谱法（HJ 803-2016）,172.4,mg/kg,60,超标,2026-12-06
SP-2026-1206-07P,城北电镀A区表层土,平行样,LY-AS-01-P,总砷,电感耦合等离子体质谱法（HJ 803-2016）,171.9,mg/kg,60,超标,2026-12-06
"""

FREEZE_V1 = """冻结验证批次原表
样品编号,样品名称,样别,管号,检测项目,分析方法,检出值,单位,标准限值,判定结论,检测日期
SP-FZ-02-M,冻结验证土样,主样,FZ-02-M1,总铅,原子吸收分光光度法（GB/T 17141-1997）,410.0,mg/kg,400,超标,2026-12-06
SP-FZ-02-P,冻结验证土样,平行样,FZ-02-P1,总铅,原子吸收分光光度法（GB/T 17141-1997）,410.0,mg/kg,400,超标,2026-12-06
"""

FREEZE_V2 = """冻结验证批次补报（另一方法）
样品编号,样品名称,样别,管号,检测项目,分析方法,检出值,单位,标准限值,判定结论,检测日期
SP-FZ-02-M,冻结验证土样,主样,FZ-02-M1,总铅,电感耦合等离子体发射光谱法（HJ 776-2015）,405.2,mg/kg,400,超标,2026-12-06
SP-FZ-02-P,冻结验证土样,平行样,FZ-02-P1,总铅,电感耦合等离子体发射光谱法（HJ 776-2015）,404.8,mg/kg,400,超标,2026-12-06
"""

BLOCK_CSV = """缺单位拦截批次
样品编号,样品名称,样别,管号,检测项目,分析方法,检出值,单位,标准限值,判定结论,检测日期
SP-BL-03-M,缺单位土样,主样,BL-03-M1,总镉,原子荧光法,0.66,,0.3,超标,2026-12-06
"""


def main() -> int:
    wait_health()

    # 0. 健康检查与新模块注册
    _, health = call("GET", "/api/health")
    check("健康检查且模块数>=27", health.get("modules", 0) >= 27, health)

    # 1. 种子原表回单锚点
    st, detail = call("GET", f"/api/import-flow/receipts/{R1_NO}")
    check("种子回单 R1 可查", st == 200 and detail.get("ok"), detail)
    r1 = detail["receipt"]
    rows = {r["行号"]: r for r in r1["行明细"]}
    check("原表第3行=主样 LY-AS-01-M", rows.get(3, {}).get("管号") == "LY-AS-01-M" and rows[3]["样别"] == "主样", rows.get(3))
    check("第4行=平行样 LY-AS-01-P", rows.get(4, {}).get("管号") == "LY-AS-01-P" and rows[4]["样别"] == "平行样", rows.get(4))
    check("主样平行同名同值但身份独立",
          rows[3]["样品名称"] == rows[4]["样品名称"] == "城北电镀A区表层土"
          and rows[3]["检出值"] == rows[4]["检出值"] == "168.0"
          and rows[3]["样品编号"] != rows[4]["样品编号"]
          and rows[3]["身份键"] != rows[4]["身份键"],
          (rows[3], rows[4]))
    check("第5行缺单位被标记拦截且仍在回单中",
          rows[5]["单位"] == "" and rows[5]["可签发"] is False and "单位缺失" in rows[5]["拦截原因"], rows.get(5))
    check("第3行主样可签发", rows[3]["可签发"] is True)
    check("第3行已有质控启用记录", any(e.get("行号") == 3 and "第一份留样" in e.get("动作", "") + e.get("说明", "") for e in r1.get("质控启用记录", [])), r1.get("质控启用记录"))
    check("R1 已交接检测台", any(h.get("接收方") == "检测台" for h in r1.get("交接记录", [])), r1.get("交接记录"))

    _, tubes_resp = call("GET", "/api/import-flow/tubes", query={"检测编号": D1})
    tubes = {t["管号"]: t for t in tubes_resp["items"]}
    check("主样管状态=已取用待确认（确认迟到）", tubes["LY-AS-01-M"]["管状态"] == "已取用待确认", tubes.get("LY-AS-01-M"))
    check("平行样管在库且未消耗", tubes["LY-AS-01-P"]["管状态"] == "在库", tubes.get("LY-AS-01-P"))
    check("种子阶段尚无耗样事实", call("GET", "/api/import-flow/consumptions", query={"检测编号": D1})[1]["total"] == 0)

    # 2. 重送相同文件 -> 去重不重建（规范路径 + 短别名各一次）
    st, dup = call("POST", "/api/import-flow/receipts/import", {
        "检测编号": D1, "来源文件": R1_FILE, "csv_text": r1["file_content"]})
    check("相同文件重送返回 duplicated", st == 200 and dup.get("duplicated") is True and dup.get("created") is False, dup)
    check("重送仍指向原回单", dup.get("receipt", {}).get("回单号") == R1_NO, dup)
    st, dup2 = call("POST", "/api/import-receipts", {
        "检测编号": D1, "来源文件": R1_FILE, "csv_text": r1["file_content"]})
    check("短路径别名同样去重", dup2.get("duplicated") is True and dup2.get("receipt", {}).get("回单号") == R1_NO, dup2)
    _, rlist = call("GET", "/api/import-flow/receipts", query={"检测编号": D1})
    check("去重后该编号仍只有1版回单", rlist["total"] == 1, rlist["total"])

    # 3. 种子复检单：核对原方法版本并核准
    _, qclist = call("GET", "/api/import-flow/qc-rechecks", query={"检测编号": D1})
    fj1 = qclist["items"][0]
    check("种子复检单 FJ-20261206-001 待核对", fj1["复检单号"] == "FJ-20261206-001" and fj1["状态"] == "待核对", fj1)
    st, vm = call("POST", f"/api/import-flow/qc-rechecks/{fj1['id']}/verify-method",
                  {"方法版本": "GB/T 22105.2-2008"})
    check("按回单核对原方法版本一致", vm.get("ok") and vm.get("方法版本一致") is True
          and "原子荧光" in vm["实际方法"]["方法名称"], vm)
    st, ap = call("POST", f"/api/import-flow/qc-rechecks/{fj1['id']}/approve", {"质控员": "王丽华"})
    check("质控员核准原检测编号", ap.get("ok") and ap["recheck"]["状态"] == "已核准", ap)
    _, case_resp = call("GET", "/api/import-flow/cases")
    case_d1 = next(c for c in case_resp["items"] if c["检测编号"] == D1)
    check("案件质控状态=已核准", case_d1["质控状态"] == "已核准", case_d1)

    # 4. 导入第二版补报（另一合格方法，同编号同管号）
    st, imp2 = call("POST", "/api/import-flow/receipts/import", {
        "检测编号": D1, "批次号": "PC-AS-20261206-01",
        "来源文件": R2_FILE, "csv_text": R2_CSV,
        "方法名称": "电感耦合等离子体质谱法", "方法版本": "HJ 803-2016",
        "导入人": "实验室录入员-周岚"})
    check("第二版补报导入成功", imp2.get("ok") and imp2.get("created") and imp2["receipt"]["版次号"] == 2, imp2)
    r2 = imp2["receipt"]
    R2_NO = r2["回单号"]
    check("第二版使用另一合格方法",
          ("ICP" in r2["方法名称"] or "等离子体质谱" in r2["方法名称"]) and r2["方法版本"] == "HJ 803-2016",
          {"方法名称": r2.get("方法名称"), "方法版本": r2.get("方法版本")})
    check("补报不新建留样管（沿用原管号身份）", imp2.get("created_tubes") == [], imp2.get("created_tubes"))
    r2_rows = {r["行号"]: r for r in r2["行明细"]}
    check("补报中主/平行仍为两支独立管且采用新测值",
          r2_rows[3]["管号"] == "LY-AS-01-M" and r2_rows[4]["管号"] == "LY-AS-01-P"
          and r2_rows[3]["检出值"] == "172.4" and r2_rows[4]["检出值"] == "171.9"
          and r2_rows[3]["样品编号"] != r2_rows[4]["样品编号"], r2_rows)
    _, revs = call("GET", "/api/import-flow/revisions", query={"检测编号": D1})
    rev_v2 = next((x for x in revs["items"] if x["版次号"] == 2), None)
    check("修订记录保留第二版来源文件与行号",
          rev_v2 and rev_v2["来源文件"] == R2_FILE and rev_v2["来源行号清单"] == [3, 4], rev_v2)
    _, tubes2 = call("GET", "/api/import-flow/tubes", query={"检测编号": D1})
    check("管台账仍为4支（未因补报合并/重建）", tubes2["total"] == 4, tubes2["total"])

    # 5. 第二版复检：先核对出方法版本不一致，再按实际版本核对并核准
    st, qc2 = call("POST", "/api/import-flow/qc-rechecks",
                    {"检测编号": D1, "关联回单号": R2_NO, "质控员": "王丽华"})
    check("为第二版建立复检登记", qc2.get("ok") and qc2["recheck"]["关联回单号"] == R2_NO, qc2)
    fj2_id = qc2["recheck"]["id"]
    st, vm_bad = call("POST", f"/api/import-flow/qc-rechecks/{fj2_id}/verify-method",
                      {"方法版本": "GB/T 22105.2-2008"})
    check("用旧方法版本核对新回单 -> 不一致", vm_bad.get("方法版本一致") is False and "不一致" in vm_bad["message"], vm_bad)
    st, vm_ok = call("POST", f"/api/import-flow/qc-rechecks/{fj2_id}/verify-method",
                     {"方法版本": "HJ 803-2016"})
    check("按第二版实际方法版本核对一致", vm_ok.get("方法版本一致") is True, vm_ok)
    st, ap2 = call("POST", f"/api/import-flow/qc-rechecks/{fj2_id}/approve", {})
    check("第二版复检核准", ap2.get("ok") and ap2["recheck"]["状态"] == "已核准", ap2)

    # 6. 待签页面
    st, pend = call("GET", "/api/import-flow/pending-signing")
    p1 = next((x for x in pend["items"] if x["检测编号"] == D1), None)
    check("待签页面列出原请求且指向最新第二版",
          p1 and p1["待签回单号"] == R2_NO and p1["可签行数"] == 2 and p1["拦截行数"] == 0
          and p1["复检状态"] == "已核准", p1)
    st, pend_alias = call("GET", "/api/pending-signing")
    check("待签短路径可用", pend_alias.get("total", 0) >= 1)

    # 7. 提交唯一签发（默认最新版 R2）
    st, sign = call("POST", "/api/import-flow/signings", {"检测编号": D1, "签发人": "签发席-陈静"})
    check("首次提交签发成功", sign.get("ok") and sign.get("created") is True and sign["signing"]["状态"] == "已签发", sign)
    qf1 = sign["signing"]["签发单号"]
    check("签发结论绑定第二版实际方法与文件",
          sign["signing"]["回单号"] == R2_NO and sign["signing"]["来源文件"] == R2_FILE
          and sign["signing"]["方法版本"] == "HJ 803-2016" and sign["signing"]["有效行数"] == 2,
          sign.get("signing"))
    st, sign_again = call("POST", "/api/import-flow/signings", {"检测编号": D1})
    check("重复提交签发不新建第二笔", sign_again.get("created") is False and sign_again["signing"]["签发单号"] == qf1, sign_again)
    st, sign_alias = call("POST", "/api/signings", {"检测编号": D1})
    check("短路径签发同样幂等", sign_alias.get("created") is False and sign_alias["signing"]["签发单号"] == qf1, sign_alias)
    _, slist = call("GET", "/api/import-flow/signings", query={"检测编号": D1})
    check("该原编号签发记录只有一笔", slist["total"] == 1 and slist["items"][0]["签发单号"] == qf1, slist["total"])
    st, generic_sign = call("GET", "/api/signing_record", query={"size": 200})
    check("通用资源路由可查签发模块", st == 200 and any(x.get("签发单号") == qf1 for x in generic_sign["items"]), generic_sign)

    # 8. 签发后、耗样补发前的原编号回查
    st, tr = call("GET", f"/api/import-flow/cases/{D1}/trace")
    t = tr
    recon = t["核对结论"]
    check("回查：签发笔数=1 且唯一保证为真", t["签发笔数"] == 1 and recon["唯一签发保证"] is True, t["签发笔数"])
    check("回查：当前签发为 QF1", t["当前签发"]["签发单号"] == qf1, t.get("当前签发"))
    check("回查：主样管在已取用待确认清单", "LY-AS-01-M" in recon["已取用待确认管号"], recon)
    check("回查：平行样在交回待办（另一支需要交回）",
          any(x["管号"] == "LY-AS-01-P" for x in recon["交回待办"]), recon["交回待办"])
    check("回查：尚无实际消耗管", recon["实际消耗管号"] == [], recon)
    check("回查：提示需补发/确认后继续且暂不可继续", recon["可继续"] is False and "耗样" in recon["何时可继续"], recon["何时可继续"])
    st, tr_alias = call("GET", f"/api/trace/{D1}")
    check("trace 短别名可用", tr_alias.get("检测编号") == D1)

    # 9. 实验室补发实际耗样记录（按实际管号结清主样）
    st, cons = call("POST", "/api/import-flow/tubes/LY-AS-01-M/consume", {
        "消耗时间": "2026-12-06 11:20:00", "登记人": "实验室-周岚",
        "备注说明": "补报提交签发后，实验室补发主样实际耗样记录"})
    check("补发耗样登记成功", cons.get("ok") and cons["consumption"]["来源"] == "实验室补发"
          and cons["consumption"]["管号"] == "LY-AS-01-M", cons)
    hy1 = cons["consumption"]["耗样单号"]
    _, tubes3 = call("GET", "/api/import-flow/tubes", query={"检测编号": D1})
    tm = next(x for x in tubes3["items"] if x["管号"] == "LY-AS-01-M")
    check("主样管状态=已消耗并记录消耗时间", tm["管状态"] == "已消耗" and tm["消耗时间"] == "2026-12-06 11:20:00", tm)
    st, cons_dup = call("POST", "/api/import-flow/tubes/LY-AS-01-M/consume", {"登记人": "实验室-周岚"})
    check("同一管重复结清不新增事实", cons_dup.get("duplicated") is True, cons_dup)
    _, clist = call("GET", "/api/import-flow/consumptions", query={"检测编号": D1})
    check("耗样事实只有1条且旧事实可查", clist["total"] == 1 and clist["items"][0]["耗样单号"] == hy1, clist)

    # 10. 平行样交回；已消耗管不可交回
    st, ret = call("POST", "/api/import-flow/tubes/LY-AS-01-P/return", {"操作人": "留样管理员-小秦"})
    check("未消耗平行样按待办交回", ret.get("ok") and ret["tube"]["管状态"] == "已交回", ret)
    st, ret_bad = call("POST", "/api/import-flow/tubes/LY-AS-01-M/return", {})
    check("已消耗主样不能交回", ret_bad.get("ok") is False and "消耗" in ret_bad.get("message", ""), ret_bad)

    # 11. 回查终态
    _, tr2 = call("GET", f"/api/import-flow/cases/{D1}/trace")
    r2c = tr2["核对结论"]
    check("终态回查：实际消耗=主样 M（带耗样单号）",
          len(r2c["实际消耗管号"]) == 1 and r2c["实际消耗管号"][0]["管号"] == "LY-AS-01-M"
          and r2c["实际消耗管号"][0]["耗样单号"] == hy1, r2c["实际消耗管号"])
    check("终态回查：平行样已交回", "LY-AS-01-P" in r2c["已交回管号"], r2c["已交回管号"])
    check("终态回查：签发仍只有一笔且仍绑定 R2",
          tr2["签发笔数"] == 1 and tr2["当前签发"]["签发单号"] == qf1, tr2["签发笔数"])
    check("终态回查：可继续（结清+交回后）", r2c["可继续"] is True, r2c["何时可继续"])
    check("终态回查：耗样事实仍可查回", len(tr2["耗样事实"]) == 1 and tr2["耗样事实"][0]["来源"] == "实验室补发")
    # 其余在库合格管仍在交回待办中（准确处理）
    check("其余未消耗管仍列交回待办（LY-AS-02-M/03-M）",
          {x["管号"] for x in r2c["交回待办"]} >= {"LY-AS-02-M", "LY-AS-03-M"}, r2c["交回待办"])

    # 12. 冻结版本不变量 + 检测台迟到确认路径（新编号 D2）
    D2 = "JC-FREEZE-02"
    st, f1 = call("POST", "/api/import-flow/receipts/import", {
        "检测编号": D2, "批次号": "PC-FZ-02", "来源文件": "freeze_v1_原表.csv",
        "csv_text": FREEZE_V1, "方法名称": "原子吸收分光光度法", "方法版本": "GB/T 17141-1997"})
    check("D2 第一版导入", f1.get("ok") and f1["receipt"]["版次号"] == 1, f1)
    f1_no = f1["receipt"]["回单号"]
    st, s2 = call("POST", "/api/import-flow/signings", {"检测编号": D2, "回单号": f1_no, "签发人": "签发席-陈静"})
    check("D2 先对原表版本签发", s2.get("created") is True and s2["signing"]["来源文件"] == "freeze_v1_原表.csv", s2)
    qf2 = s2["signing"]["签发单号"]
    st, f1_resend = call("POST", "/api/import-flow/receipts/import", {
        "检测编号": D2, "来源文件": "freeze_v1_原表.csv", "csv_text": FREEZE_V1})
    check("D2 原文件重送去重", f1_resend.get("duplicated") is True, f1_resend)
    st, f2 = call("POST", "/api/import-flow/receipts/import", {
        "检测编号": D2, "来源文件": "freeze_v2_补报.csv", "csv_text": FREEZE_V2,
        "方法名称": "电感耦合等离子体发射光谱法", "方法版本": "HJ 776-2015"})
    check("D2 第二版修订到达", f2.get("ok") and f2["receipt"]["版次号"] == 2, f2)
    _, s2list = call("GET", "/api/import-flow/signings", query={"检测编号": D2})
    check("D2 签发仍只有一笔且冻结在原表/原方法",
          s2list["total"] == 1 and s2list["items"][0]["签发单号"] == qf2
          and s2list["items"][0]["来源文件"] == "freeze_v1_原表.csv"
          and s2list["items"][0]["方法版本"] == "GB/T 17141-1997"
          and s2list["items"][0]["回单号"] == f1_no, s2list["items"])
    _, rev2 = call("GET", "/api/import-flow/revisions", query={"检测编号": D2})
    v2rev = next(x for x in rev2["items"] if x["版次号"] == 2)
    check("D2 修订记录保留新来源文件与行号", v2rev["来源文件"] == "freeze_v2_补报.csv" and v2rev["来源行号清单"] == [3, 4], v2rev)
    _, trf = call("GET", f"/api/import-flow/cases/{D2}/trace")
    check("D2 回查两版+唯一签发+案件有新修订状态",
          len(trf["回单版本"]) == 2 and trf["签发笔数"] == 1 and trf["案件"]["案件状态"] == "有新修订", trf.get("案件"))

    # 13. 检测台迟到确认回执（逐管：M 消耗、P 未消耗）
    st, conf = call("POST", "/api/import-flow/bench-confirmations", {
        "检测编号": D2, "确认回执号": "QR-LATE-0001", "确认人": "检测台-吴磊",
        "确认时间": "2026-12-06 13:05:00",
        "items": [
            {"管号": "FZ-02-M1", "consumed": True, "consumed_at": "2026-12-06 13:00:00", "quantity": "1管"},
            {"管号": "FZ-02-P1", "consumed": False, "note": "平行样未动用"},
        ]})
    check("迟到确认回执送达并结清 M 管", conf.get("ok") and len(conf.get("settled_consumptions", [])) == 1, conf)
    _, confs = call("GET", "/api/import-flow/bench-confirmations", query={"检测编号": D2})
    check("确认回执可查", confs["total"] == 1 and confs["items"][0]["确认回执号"] == "QR-LATE-0001", confs)
    st, retp = call("POST", "/api/import-flow/tubes/FZ-02-P1/return", {})
    check("D2 未消耗平行样交回", retp.get("ok") and retp["tube"]["管状态"] == "已交回", retp)
    _, trf2 = call("GET", f"/api/import-flow/cases/{D2}/trace")
    check("D2 终态：M 经检测台确认消耗、P 已交回、签发仍一笔",
          [x["管号"] for x in trf2["核对结论"]["实际消耗管号"]] == ["FZ-02-M1"]
          and "FZ-02-P1" in trf2["核对结论"]["已交回管号"]
          and trf2["签发笔数"] == 1
          and trf2["耗样事实"][0]["来源"] == "检测台确认回执", trf2["核对结论"])
    st, conf_dup = call("POST", "/api/import-flow/bench-confirmations", {
        "检测编号": D2, "确认回执号": "QR-LATE-0001", "items": [{"管号": "FZ-02-M1", "consumed": True}]})
    check("重复回执号被拒绝", conf_dup.get("ok") is False, conf_dup)

    # 14. 全部行缺单位 -> 回单可查但签发被拒
    D3 = "JC-BLOCK-03"
    st, b3 = call("POST", "/api/import-flow/receipts/import", {
        "检测编号": D3, "来源文件": "block_missing_unit.csv", "csv_text": BLOCK_CSV})
    check("缺单位批次可导入回单",
          b3.get("ok") and b3["receipt"]["统计"]["拦截行数"] == 1, b3)
    st, bs = call("POST", "/api/import-flow/signings", {"检测编号": D3})
    check("全缺单位时签发被业务拒绝", bs.get("ok") is False and "没有可签发" in bs.get("message", ""), bs)
    _, bslist = call("GET", "/api/import-flow/signings", query={"检测编号": D3})
    check("被拒后不产生签发记录", bslist["total"] == 0, bslist)
    _, pend3 = call("GET", "/api/import-flow/pending-signing")
    p3 = next(x for x in pend3["items"] if x["检测编号"] == D3)
    check("待签页如实展示拦截行", p3["拦截行数"] == 1 and p3["可签行数"] == 0, p3)

    # 15. 通用资源路由与统计
    st, gr = call("GET", "/api/import_receipt", query={"size": 200})
    check("通用模块路由 GET /api/import_receipt", st == 200 and gr["total"] >= 2 and any(x["回单号"] == R1_NO for x in gr["items"]), gr)
    st, ga = call("POST", f"/api/import_receipt/{r1['id']}/actions", {"action": "交检测台"})
    check("通用动作接口可驱动回单状态", st == 200 and ga.get("ok"), ga)
    st, gt = call("GET", "/api/retention_tube", query={"size": 200})
    check("通用留样管模块可查", st == 200 and gt["total"] >= 6, gt.get("total"))
    st, stats = call("GET", "/api/import-flow/stats")
    check("工作流统计返回关键计数", stats.get("ok") and stats["签发笔数"] == 2 and stats["回单总数"] >= 5, stats)
    st, tpl = call("GET", "/api/import-flow/template")
    tpl_text = tpl.get("_raw", "") if isinstance(tpl, dict) else str(tpl)
    check("CSV 模板可下载", st == 200 and "样品编号" in tpl_text and "管号" in tpl_text, tpl_text[:100])

    print(f"\n==== {checks - len(failures)}/{checks} 项通过 ====")
    if failures:
        print("失败项：")
        for name in failures:
            print(" -", name)
        return 1
    print("全部业务不变量核验通过。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
