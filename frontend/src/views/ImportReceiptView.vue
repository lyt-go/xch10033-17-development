<template>
  <section class="page flow-page" data-testid="import-receipt-page">
    <header class="page-head">
      <div>
        <h2>检测导入回单</h2>
        <p class="page-desc">
          实验室批量导入一批检测结果并生成回单；质量控制可对主样、平行样继续复核，
          签发席凭同一原检测编号提交唯一有效结论，留样按实际管号结清消耗与交回。
        </p>
      </div>
      <div class="page-actions">
        <a class="btn" href="/api/import-flow/template" download>下载导入模板</a>
      </div>
    </header>

    <div v-if="notice" class="flow-notice" :class="notice.ok ? 'ok' : 'err'" role="status" data-testid="flow-message">
      {{ notice.text }}
      <button class="link" type="button" @click="notice = null">关闭</button>
    </div>

    <div class="stat-row">
      <article class="stat-card"><span class="stat-label">检测导入回单</span><strong class="stat-value">{{ stats['回单总数'] ?? 0 }}</strong></article>
      <article class="stat-card"><span class="stat-label">待签案件</span><strong class="stat-value">{{ stats['待签案件数'] ?? 0 }}</strong></article>
      <article class="stat-card"><span class="stat-label">签发笔数（每编号唯一）</span><strong class="stat-value">{{ stats['签发笔数'] ?? 0 }}</strong></article>
      <article class="stat-card"><span class="stat-label">留样管 / 已消耗</span><strong class="stat-value">{{ stats['留样管数'] ?? 0 }} / {{ stats['已消耗管数'] ?? 0 }}</strong></article>
      <article class="stat-card"><span class="stat-label">交回待办</span><strong class="stat-value">{{ stats['交回待办数'] ?? 0 }}</strong></article>
      <article class="stat-card"><span class="stat-label">缺单位等拦截行</span><strong class="stat-value warn-num">{{ stats['缺单位等拦截行数'] ?? 0 }}</strong></article>
    </div>

    <nav class="flow-tabs" data-testid="flow-tabs">
      <button
        v-for="t in TABS" :key="t.key" type="button"
        class="flow-tab" :class="{ active: tab === t.key }"
        :data-testid="`flow-tab-${t.key}`"
        @click="switchTab(t.key)"
      >{{ t.label }}</button>
    </nav>

    <!-- ===================== 1. 导入回单 ===================== -->
    <div v-show="tab === 'receipts'" class="flow-panel" data-testid="panel-receipts">
      <form class="import-card" @submit.prevent="submitImport">
        <h3>批量导入检测结果（生成检测导入回单）</h3>
        <div class="import-grid">
          <label class="import-field">
            <span>原检测编号 *</span>
            <input v-model="importForm['检测编号']" data-testid="import-detection-no" placeholder="如 JC-AS-20261206-01" />
          </label>
          <label class="import-field">
            <span>批次号</span>
            <input v-model="importForm['批次号']" data-testid="import-batch-no" placeholder="同一批的批次号" />
          </label>
          <label class="import-field">
            <span>来源文件（表名）</span>
            <input v-model="importForm['来源文件']" data-testid="import-source-file" placeholder="如 砷测定批次_补报表_第2版.csv" />
          </label>
          <label class="import-field">
            <span>方法名称</span>
            <input v-model="importForm['方法名称']" data-testid="import-method" placeholder="如 电感耦合等离子体质谱法" />
          </label>
          <label class="import-field">
            <span>方法版本 / 标准号</span>
            <input v-model="importForm['方法版本']" data-testid="import-method-version" placeholder="如 HJ 803-2016" />
          </label>
          <label class="import-field">
            <span>导入人</span>
            <input v-model="importForm['导入人']" data-testid="import-by" />
          </label>
        </div>
        <label class="import-field">
          <span>表格内容（CSV/TSV，首行可为批次抬头；解析器自动识别表头并保留物理行号）</span>
          <textarea v-model="importForm['csv_text']" rows="7" data-testid="import-csv"
            placeholder="样品编号,样品名称,样别,管号,检测项目,分析方法,检出值,单位,标准限值,判定结论,检测日期&#10;SP-xxx-M,样品名,主样,LY-xx-M,总砷,方法,12.3,mg/kg,20,达标,2026-12-06"></textarea>
        </label>
        <div class="page-actions import-actions">
          <input ref="fileInput" type="file" accept=".csv,.txt,.tsv" hidden data-testid="import-file-input" @change="onFileChange" />
          <button class="btn" type="button" data-testid="import-pick-file" @click="pickFile">选择表格文件</button>
          <button class="btn primary" type="submit" data-testid="import-submit" :disabled="busy">{{ busy ? '处理中…' : '导入一批并生成回单' }}</button>
          <span class="hint">相同文件内容重送按指纹去重，不重建报告</span>
        </div>
      </form>

      <div class="table-scroll">
        <table class="data-table">
          <thead>
            <tr>
              <th>回单号</th><th>原检测编号</th><th>批次号</th><th>来源文件</th><th>版次</th>
              <th>方法 / 版本</th><th>行(可签/拦截)</th><th>状态</th><th>导入时间</th><th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="r in receipts" :key="String(r.id)" :data-testid="`receipt-row-${r['回单号']}`">
              <td><strong>{{ r['回单号'] }}</strong></td>
              <td>{{ r['检测编号'] }}</td>
              <td>{{ r['批次号'] || '—' }}</td>
              <td class="wrap-cell">{{ r['来源文件'] }}</td>
              <td>V{{ r['版次号'] }}<br /><small>{{ r['版次名称'] }}</small></td>
              <td class="wrap-cell">{{ r['方法名称'] || '—' }}<br /><small>{{ r['方法版本'] || '未登记版本' }}</small></td>
              <td>{{ r['行数'] }}（{{ r['可签行数'] }}/{{ r['拦截行数'] }}）</td>
              <td><span class="badge" :class="statusClass(r['状态'])">{{ r['状态'] }}</span></td>
              <td class="nowrap">{{ r['导入时间'] }}</td>
              <td class="row-actions">
                <button class="link" type="button" :data-testid="`receipt-detail-${r['回单号']}`" @click="openReceipt(r['回单号'])">查看回单</button>
              </td>
            </tr>
            <tr v-if="!receipts.length"><td colspan="10" class="empty-state">暂无检测导入回单</td></tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- ===================== 2. 待签与签发 ===================== -->
    <div v-show="tab === 'signing'" class="flow-panel" data-testid="panel-signing">
      <h3 class="panel-title">待签页面（凭原检测编号提交原请求）</h3>
      <div class="table-scroll">
        <table class="data-table">
          <thead>
            <tr><th>原检测编号</th><th>批次</th><th>待签回单版本</th><th>来源文件 / 方法版本</th><th>可签/拦截</th><th>质控/复检</th><th>操作</th></tr>
          </thead>
          <tbody>
            <tr v-for="p in pending" :key="p['检测编号']" :data-testid="`pending-row-${p['检测编号']}`">
              <td><strong>{{ p['检测编号'] }}</strong></td>
              <td>{{ p['批次号'] || '—' }}</td>
              <td>{{ p['待签回单号'] }} · V{{ p['待签版本号'] }}<br /><small>{{ p['待签版本名称'] }}</small></td>
              <td class="wrap-cell">{{ p['来源文件'] }}<br /><small>{{ p['方法名称'] }} {{ p['方法版本'] }}</small></td>
              <td>
                <span class="ok-text">{{ p['可签行数'] }} 行可签</span>
                <span v-if="p['拦截行数']" class="bad-text"> / {{ p['拦截行数'] }} 行拦截</span>
                <ul v-if="p['拦截明细'] && p['拦截明细'].length" class="mini-list">
                  <li v-for="b in p['拦截明细']" :key="b['行号']">{{ b['行号'] }}行 {{ b['管号'] }}：{{ (b['拦截原因'] || []).join('、') }}</li>
                </ul>
              </td>
              <td><span class="badge" :class="statusClass(p['复检状态'])">{{ p['质控状态'] }} / {{ p['复检状态'] }}</span></td>
              <td class="row-actions">
                <button class="btn primary small" type="button" :data-testid="`sign-${p['检测编号']}`"
                  :disabled="busy || !p['可签行数']" @click="signCase(p['检测编号'])">提交签发</button>
                <button class="link" type="button" @click="switchTab('trace'); traceNo = p['检测编号']; queryTrace()">回查</button>
              </td>
            </tr>
            <tr v-if="!pending.length"><td colspan="7" class="empty-state">没有待签案件：所有原检测编号均已有唯一签发结论</td></tr>
          </tbody>
        </table>
      </div>

      <h3 class="panel-title">签发记录（同一原检测编号只有一笔）</h3>
      <div class="table-scroll">
        <table class="data-table">
          <thead>
            <tr><th>签发单号</th><th>原检测编号</th><th>冻结版本</th><th>原来源文件 / 原方法</th><th>有效/排除</th><th>签发人 / 时间</th><th>状态</th><th>操作</th></tr>
          </thead>
          <tbody>
            <tr v-for="s in signings" :key="String(s.id)" :data-testid="`signing-row-${s.id}`">
              <td><strong>{{ s['签发单号'] }}</strong></td>
              <td>{{ s['检测编号'] }}</td>
              <td>{{ s['回单号'] }} · V{{ s['版次号'] }}</td>
              <td class="wrap-cell">{{ s['来源文件'] }}<br /><small>{{ s['方法名称'] }} {{ s['方法版本'] }}</small></td>
              <td>{{ s['有效行数'] }} / {{ s['拦截行数'] }}</td>
              <td class="nowrap">{{ s['签发人'] }}<br /><small>{{ s['签发时间'] }}</small></td>
              <td><span class="badge ok">{{ s['状态'] }}</span></td>
              <td class="row-actions">
                <button class="link" type="button" :data-testid="`view-signed-${s.id}`" @click="openSigning(s)">查看冻结版本</button>
              </td>
            </tr>
            <tr v-if="!signings.length"><td colspan="8" class="empty-state">尚无签发记录</td></tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- ===================== 3. 留样与耗样 ===================== -->
    <div v-show="tab === 'tubes'" class="flow-panel" data-testid="panel-tubes">
      <h3 class="panel-title">留样管台账（主样 / 平行样独立管号，按实际管号结清）</h3>
      <div class="table-scroll">
        <table class="data-table">
          <thead>
            <tr><th>管号</th><th>原检测编号</th><th>样品编号</th><th>样品名称</th><th>样别</th><th>来源行</th><th>管状态</th><th>资格</th><th>消耗时间</th><th>操作</th></tr>
          </thead>
          <tbody>
            <tr v-for="t in tubes" :key="String(t.id)" :data-testid="`tube-row-${t['管号']}`">
              <td><strong>{{ t['管号'] }}</strong></td>
              <td>{{ t['检测编号'] }}</td>
              <td>{{ t['样品编号'] }}</td>
              <td class="wrap-cell">{{ t['样品名称'] }}</td>
              <td><span class="kind-tag" :class="t['样别'] === '主样' ? 'main' : 'parallel'">{{ t['样别'] }}</span></td>
              <td>{{ t['来源行号'] }}</td>
              <td><span class="badge" :class="statusClass(t['管状态'])">{{ t['管状态'] }}</span></td>
              <td>{{ t['留样资格'] }}</td>
              <td class="nowrap">{{ t['消耗时间'] || '—' }}</td>
              <td class="row-actions">
                <button class="link" type="button" :data-testid="`tube-take-${t['管号']}`"
                  :disabled="t['管状态'] === '已消耗'" @click="openTube('take', t)">取走</button>
                <button class="link" type="button" :data-testid="`tube-consume-${t['管号']}`"
                  :disabled="t['管状态'] === '已消耗'" @click="openTube('consume', t)">登记消耗</button>
                <button class="link" type="button" :data-testid="`tube-return-${t['管号']}`"
                  :disabled="t['管状态'] === '已消耗' || t['管状态'] === '已交回'" @click="openTube('return', t)">交回</button>
              </td>
            </tr>
            <tr v-if="!tubes.length"><td colspan="10" class="empty-state">暂无留样管</td></tr>
          </tbody>
        </table>
      </div>

      <h3 class="panel-title">耗样事实流水（只增不改，旧事实随时可查）</h3>
      <div class="table-scroll">
        <table class="data-table" data-testid="consumption-list">
          <thead>
            <tr><th>耗样单号</th><th>检测编号</th><th>管号</th><th>样别</th><th>数量</th><th>消耗时间</th><th>来源</th><th>确认回执号</th><th>登记人</th><th>登记时间</th></tr>
          </thead>
          <tbody>
            <tr v-for="c in consumptions" :key="String(c.id)" :data-testid="`consumption-row-${c['耗样单号']}`">
              <td><strong>{{ c['耗样单号'] }}</strong></td>
              <td>{{ c['检测编号'] }}</td>
              <td>{{ c['管号'] }}</td>
              <td>{{ c['样别'] }}</td>
              <td>{{ c['消耗数量'] }}</td>
              <td class="nowrap">{{ c['消耗时间'] }}</td>
              <td><span class="badge" :class="c['来源'] === '检测台确认回执' ? 'info' : 'warn'">{{ c['来源'] }}</span></td>
              <td>{{ c['确认回执号'] || '—' }}</td>
              <td>{{ c['登记人'] }}</td>
              <td class="nowrap">{{ c['登记时间'] }}</td>
            </tr>
            <tr v-if="!consumptions.length"><td colspan="10" class="empty-state">尚无耗样事实（检测台确认或实验室补发后在此留痕）</td></tr>
          </tbody>
        </table>
      </div>

      <form class="import-card compact" @submit.prevent="submitConfirmation">
        <h3>检测台迟到的确认回执（逐管确认实际消耗）</h3>
        <div class="import-grid">
          <label class="import-field"><span>原检测编号 *</span><input v-model="confirmForm['检测编号']" data-testid="confirm-detection-no" /></label>
          <label class="import-field"><span>确认回执号（可空）</span><input v-model="confirmForm['确认回执号']" data-testid="confirm-no" placeholder="如 QR-LATE-0001" /></label>
          <label class="import-field"><span>确认人</span><input v-model="confirmForm['确认人']" /></label>
          <label class="import-field"><span>确认时间</span><input v-model="confirmForm['确认时间']" /></label>
        </div>
        <label class="import-field">
          <span>逐管明细 JSON 数组（consumed=true 的管号按实际管号结清）</span>
          <textarea v-model="confirmForm['itemsText']" rows="4" data-testid="confirm-items"></textarea>
        </label>
        <div class="page-actions">
          <button class="btn primary" type="submit" data-testid="confirm-submit" :disabled="busy">送达确认回执并结清</button>
        </div>
      </form>
    </div>

    <!-- ===================== 4. 复检登记 ===================== -->
    <div v-show="tab === 'recheck'" class="flow-panel" data-testid="panel-recheck">
      <form class="import-card compact" @submit.prevent="createQc">
        <h3>新建复检登记（按关联的检测导入回单核对实际方法版本）</h3>
        <div class="import-grid">
          <label class="import-field"><span>原检测编号 *</span><input v-model="qcForm['检测编号']" data-testid="qc-detection-no" /></label>
          <label class="import-field"><span>关联回单号（留空取最新版）</span><input v-model="qcForm['关联回单号']" data-testid="qc-receipt-no" placeholder="如 HR-20261206-002" /></label>
          <label class="import-field"><span>质控员</span><input v-model="qcForm['质控员']" data-testid="qc-by" /></label>
          <label class="import-field grow"><span>备注</span><input v-model="qcForm['备注']" /></label>
        </div>
        <div class="page-actions">
          <button class="btn primary" type="submit" data-testid="qc-create" :disabled="busy">登记复检</button>
        </div>
      </form>

      <div class="table-scroll">
        <table class="data-table">
          <thead>
            <tr><th>复检单号</th><th>原检测编号</th><th>关联回单 / 版次</th><th>回单实际方法版本</th><th>核对结果</th><th>复核对象</th><th>质控员</th><th>状态</th><th>操作</th></tr>
          </thead>
          <tbody>
            <tr v-for="q in qcList" :key="String(q.id)" :data-testid="`recheck-row-${q.id}`">
              <td><strong>{{ q['复检单号'] }}</strong></td>
              <td>{{ q['检测编号'] }}</td>
              <td>{{ q['关联回单号'] }} · V{{ q['关联版次号'] }}</td>
              <td class="wrap-cell">{{ q['回单方法名称'] }}<br /><small>{{ q['回单方法版本'] }}</small></td>
              <td><span class="badge" :class="q['核对结果'].includes('不一致') ? 'bad' : statusClass(q['核对结果'])">{{ q['核对结果'] }}</span></td>
              <td class="wrap-cell">{{ q['复核对象'] }}</td>
              <td>{{ q['质控员'] }}</td>
              <td><span class="badge" :class="statusClass(q['状态'])">{{ q['状态'] }}</span></td>
              <td class="row-actions">
                <button class="link" type="button" :data-testid="`recheck-open-${q.id}`" @click="openQc(q)">核对 / 核准</button>
              </td>
            </tr>
            <tr v-if="!qcList.length"><td colspan="9" class="empty-state">暂无复检登记</td></tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- ===================== 5. 原编号回查 ===================== -->
    <div v-show="tab === 'trace'" class="flow-panel" data-testid="panel-trace">
      <form class="trace-bar" @submit.prevent="queryTrace">
        <label class="trace-input"><span>办件人凭原检测编号回查</span>
          <input v-model="traceNo" data-testid="trace-input" placeholder="如 JC-AS-20261206-01" />
        </label>
        <button class="btn primary" type="submit" data-testid="trace-query" :disabled="traceLoading">回查</button>
        <button class="btn" type="button" @click="traceNo = 'JC-AS-20261206-01'; queryTrace()">示例：迟到确认批次</button>
      </form>

      <div v-if="traceData" class="trace-result" data-testid="trace-result">
        <div class="trace-head">
          <h3>{{ traceData['检测编号'] }}</h3>
          <span class="badge" :class="statusClass(traceData['案件']?.['案件状态'])">{{ traceData['案件']?.['案件状态'] || '无案件' }}</span>
          <span class="badge" :class="statusClass(traceData['案件']?.['质控状态'])">质控：{{ traceData['案件']?.['质控状态'] || '—' }}</span>
          <span class="badge" :class="traceData['签发笔数'] === 1 ? 'ok' : 'bad'">签发 {{ traceData['签发笔数'] }} 笔</span>
        </div>

        <div class="trace-grid">
          <section class="trace-card">
            <h4>核对结论（哪支实际消耗 / 何时可继续 / 另一支是否交回）</h4>
            <p class="next-step" :class="traceData['核对结论']?.['可继续'] ? 'ok' : 'warn'">
              {{ traceData['核对结论']?.['何时可继续'] }}
            </p>
            <h5>实际消耗管号</h5>
            <ul v-if="traceData['核对结论']?.['实际消耗管号']?.length" class="trace-list">
              <li v-for="c in traceData['核对结论']['实际消耗管号']" :key="c['管号']">
                <span class="kind-tag main">{{ c['样别'] }}</span> <strong>{{ c['管号'] }}</strong>
                消耗于 {{ c['消耗时间'] || '—' }}，耗样单 {{ c['耗样单号'] || '—' }}
              </li>
            </ul>
            <p v-else class="hint">尚无实际消耗记录（检测台确认迟到或待实验室补发）。</p>
            <h5>已取用待确认</h5>
            <p v-if="traceData['核对结论']?.['已取用待确认管号']?.length" class="warn-text">
              {{ traceData['核对结论']['已取用待确认管号'].join('、') }}
            </p>
            <p v-else class="hint">无</p>
            <h5>交回待办（未消耗留样）</h5>
            <ul v-if="traceData['核对结论']?.['交回待办']?.length" class="trace-list">
              <li v-for="r in traceData['核对结论']['交回待办']" :key="r['管号']">
                <span class="kind-tag" :class="r['样别'] === '主样' ? 'main' : 'parallel'">{{ r['样别'] }}</span>
                <strong>{{ r['管号'] }}</strong>（{{ r['样品编号'] }}，当前 {{ r['管状态'] }}）→ {{ r['建议'] }}
              </li>
            </ul>
            <p v-else class="hint">没有待交回管号。</p>
            <h5>已交回管号</h5>
            <p>{{ traceData['核对结论']?.['已交回管号']?.join('、') || '无' }}</p>
          </section>

          <section class="trace-card">
            <h4>回单版本与修订（来源文件 + 行号留痕）</h4>
            <table class="data-table compact-table">
              <thead><tr><th>版次</th><th>回单号</th><th>来源文件</th><th>方法版本</th><th>行</th></tr></thead>
              <tbody>
                <tr v-for="v in traceData['回单版本']" :key="v['回单号']">
                  <td>V{{ v['版次号'] }}</td><td>{{ v['回单号'] }}</td><td class="wrap-cell">{{ v['来源文件'] }}</td>
                  <td class="wrap-cell">{{ v['方法版本'] || '—' }}</td><td>{{ v['行数'] }}（拦{{ v['拦截行数'] }}）</td>
                </tr>
              </tbody>
            </table>
            <h5>修订记录</h5>
            <ul class="trace-list small">
              <li v-for="rv in traceData['修订记录']" :key="String(rv['id'])">
                {{ rv['修订编号'] }} · {{ rv['修订类型'] }} · 文件《{{ rv['来源文件'] }}》· 行号 {{ (rv['来源行号清单'] || []).join(',') }} · {{ rv['方法名称'] }} {{ rv['方法版本'] }}
              </li>
            </ul>
            <h5>当前唯一签发</h5>
            <div v-if="traceData['当前签发']" class="sign-snapshot">
              <p><strong>{{ traceData['当前签发']['签发单号'] }}</strong>（{{ traceData['当前签发']['签发人'] }}，{{ traceData['当前签发']['签发时间'] }}）</p>
              <p>冻结版本：{{ traceData['当前签发']['回单号'] }} V{{ traceData['当前签发']['版次号'] }} · 《{{ traceData['当前签发']['来源文件'] }}》· {{ traceData['当前签发']['方法名称'] }} {{ traceData['当前签发']['方法版本'] }}</p>
              <p class="wrap-cell">{{ traceData['当前签发']['结论'] }}</p>
            </div>
            <p v-else class="hint">尚未签发，可在「待签与签发」页提交原请求。</p>
          </section>
        </div>

        <section class="trace-card full">
          <h4>留样管与耗样事实明细</h4>
          <div class="table-scroll">
            <table class="data-table">
              <thead><tr><th>管号</th><th>样品编号</th><th>样别</th><th>状态</th><th>来源行</th><th>消耗时间</th></tr></thead>
              <tbody>
                <tr v-for="t in traceData['留样管']" :key="String(t.id)">
                  <td><strong>{{ t['管号'] }}</strong></td><td>{{ t['样品编号'] }}</td>
                  <td>{{ t['样别'] }}</td><td><span class="badge" :class="statusClass(t['管状态'])">{{ t['管状态'] }}</span></td>
                  <td>{{ t['来源行号'] }}</td><td>{{ t['消耗时间'] || '—' }}</td>
                </tr>
              </tbody>
            </table>
          </div>
          <div class="table-scroll">
            <table class="data-table">
              <thead><tr><th>耗样单号</th><th>管号</th><th>消耗时间</th><th>来源</th><th>回执号</th><th>登记人</th></tr></thead>
              <tbody>
                <tr v-for="c in traceData['耗样事实']" :key="String(c.id)">
                  <td>{{ c['耗样单号'] }}</td><td>{{ c['管号'] }}</td><td>{{ c['消耗时间'] }}</td>
                  <td>{{ c['来源'] }}</td><td>{{ c['确认回执号'] || '—' }}</td><td>{{ c['登记人'] }}</td>
                </tr>
                <tr v-if="!traceData['耗样事实']"><td colspan="6" class="empty-state">暂无耗样事实</td></tr>
              </tbody>
            </table>
          </div>
        </section>
      </div>
      <p v-else-if="traceLoading" class="hint">正在回查…</p>
    </div>

    <!-- ===================== 回单详情弹窗 ===================== -->
    <div v-if="receiptModal.open && receiptModal.receipt" class="modal-backdrop" data-testid="receipt-detail-modal" @click.self="closeReceipt">
      <div class="modal wide">
        <h3>检测导入回单 {{ receiptModal.receipt['回单号'] }}</h3>
        <div class="modal-meta">
          <span>原检测编号：<strong>{{ receiptModal.receipt['检测编号'] }}</strong></span>
          <span>批次：{{ receiptModal.receipt['批次号'] || '—' }}</span>
          <span>版次：V{{ receiptModal.receipt['版次号'] }} {{ receiptModal.receipt['版次名称'] }}</span>
          <span>来源文件：{{ receiptModal.receipt['来源文件'] }}</span>
          <span>方法：{{ receiptModal.receipt['方法名称'] }} {{ receiptModal.receipt['方法版本'] }}</span>
          <span>状态：<span class="badge" :class="statusClass(receiptModal.receipt['状态'])">{{ receiptModal.receipt['状态'] }}</span></span>
        </div>
        <div class="table-scroll modal-table">
          <table class="data-table">
            <thead>
              <tr><th>行号</th><th>样品编号</th><th>样品名称</th><th>样别</th><th>管号</th><th>检测项目</th><th>分析方法</th><th>检出值</th><th>单位</th><th>判定</th><th>签发资格</th><th>操作</th></tr>
            </thead>
            <tbody>
              <tr v-for="row in receiptModal.receipt['行明细']" :key="`${row['行号']}-${row['管号']}`"
                :data-testid="`receipt-line-${row['行号']}`" :class="{ 'anchor-line': row['行号'] === 3 }">
                <td><strong>{{ row['行号'] }}</strong></td>
                <td>{{ row['样品编号'] }}</td>
                <td class="wrap-cell">{{ row['样品名称'] }}</td>
                <td><span class="kind-tag" :class="row['样别'] === '主样' ? 'main' : 'parallel'">{{ row['样别'] }}</span></td>
                <td>{{ row['管号'] }}</td>
                <td>{{ row['检测项目'] }}</td>
                <td class="wrap-cell">{{ row['分析方法'] }}</td>
                <td>{{ row['检出值'] }}</td>
                <td :class="{ 'bad-text': !row['单位'] }">{{ row['单位'] || '缺失' }}</td>
                <td>{{ row['判定结论'] }}</td>
                <td>
                  <span v-if="row['可签发']" class="badge ok">可签发</span>
                  <span v-else class="badge bad" :title="(row['拦截原因'] || []).join('、')">拦截：{{ (row['拦截原因'] || []).join('、') }}</span>
                </td>
                <td class="row-actions">
                  <button class="link" type="button" :data-testid="`enable-line-${row['行号']}`" @click="enableLine(row['行号'], row['管号'])">启用该行留样</button>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <div v-if="receiptModal.receipt['质控启用记录']?.length" class="timeline-box">
          <h4>质控启用记录</h4>
          <p v-for="(e, i) in receiptModal.receipt['质控启用记录']" :key="i" class="timeline-line">
            {{ e['时间'] }} · {{ e['质控员'] }} · 第 {{ e['行号'] }} 行 {{ e['管号'] }} · {{ e['动作'] }}（{{ e['说明'] }}）
          </p>
        </div>
        <div v-if="receiptModal.receipt['交接记录']?.length" class="timeline-box">
          <h4>交接记录</h4>
          <p v-for="(h, i) in receiptModal.receipt['交接记录']" :key="i" class="timeline-line">
            {{ h['时间'] }} · {{ h['交出方'] }} → {{ h['接收方'] }} · {{ h['动作'] }}（{{ h['说明'] }}）
          </p>
        </div>
        <div class="page-actions modal-actions">
          <button class="btn" type="button" data-testid="receipt-hand-bench" @click="handBench">交检测台</button>
          <button class="btn primary" type="button" data-testid="receipt-close" @click="closeReceipt">关闭</button>
        </div>
      </div>
    </div>

    <!-- ===================== 签发冻结版本弹窗 ===================== -->
    <div v-if="signingModal.open && signingModal.signing" class="modal-backdrop" data-testid="signing-detail-modal" @click.self="signingModal.open = false">
      <div class="modal wide">
        <h3>签发结论 {{ signingModal.signing['签发单号'] }}</h3>
        <div class="modal-meta">
          <span>原检测编号：<strong>{{ signingModal.signing['检测编号'] }}</strong></span>
          <span>签发人：{{ signingModal.signing['签发人'] }}</span>
          <span>签发时间：{{ signingModal.signing['签发时间'] }}</span>
          <span>状态：<span class="badge ok">{{ signingModal.signing['状态'] }}</span></span>
        </div>
        <div class="sign-snapshot">
          <p><strong>冻结查看版本（仍用原表和原方法）：</strong>{{ signingModal.signing['回单号'] }} V{{ signingModal.signing['版次号'] }} · 《{{ signingModal.signing['来源文件'] }}》 · {{ signingModal.signing['方法名称'] }} {{ signingModal.signing['方法版本'] }}</p>
          <p class="wrap-cell">{{ signingModal.signing['结论'] }}</p>
        </div>
        <h4>纳入签发的独立结果行（{{ signingModal.signing['有效行数'] }}）</h4>
        <div class="table-scroll modal-table">
          <table class="data-table">
            <thead><tr><th>行号</th><th>样品编号</th><th>样别</th><th>管号</th><th>项目</th><th>检出值</th><th>单位</th><th>判定</th></tr></thead>
            <tbody>
              <tr v-for="row in signingModal.signing['结论行明细']" :key="`${row['行号']}-${row['管号']}`">
                <td>{{ row['行号'] }}</td><td>{{ row['样品编号'] }}</td><td>{{ row['样别'] }}</td><td>{{ row['管号'] }}</td>
                <td>{{ row['检测项目'] }}</td><td>{{ row['检出值'] }}</td><td>{{ row['单位'] }}</td><td>{{ row['判定结论'] }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <h4 v-if="signingModal.signing['排除行明细']?.length">被拦截、未进入签发的行（{{ signingModal.signing['拦截行数'] }}）</h4>
        <ul v-if="signingModal.signing['排除行明细']?.length" class="trace-list">
          <li v-for="b in signingModal.signing['排除行明细']" :key="`${b['行号']}-${b['管号']}`">
            第 {{ b['行号'] }} 行 {{ b['样品编号'] }} / {{ b['管号'] }}：{{ (b['拦截原因'] || []).join('、') }}
          </li>
        </ul>
        <h4>该检测编号的修订留痕</h4>
        <ul class="trace-list small">
          <li v-for="rv in signingRevisions" :key="String(rv.id)">
            {{ rv['修订编号'] }} · {{ rv['修订类型'] }} · 《{{ rv['来源文件'] }}》· 行号 {{ (rv['来源行号清单'] || []).join(',') }} · {{ rv['方法版本'] }}
          </li>
        </ul>
        <div class="page-actions modal-actions">
          <button class="btn primary" type="button" @click="signingModal.open = false">关闭</button>
        </div>
      </div>
    </div>

    <!-- ===================== 留样操作弹窗 ===================== -->
    <div v-if="tubeModal.open && tubeModal.tube" class="modal-backdrop" data-testid="tube-action-modal" @click.self="tubeModal.open = false">
      <form class="modal" @submit.prevent="submitTubeModal">
        <h3>{{ tubeModal.mode === 'consume' ? '按实际管号登记耗样结清' : tubeModal.mode === 'return' ? '未消耗留样交回' : '登记取走原留样' }}：{{ tubeModal.tube['管号'] }}</h3>
        <p class="hint">{{ tubeModal.tube['检测编号'] }} · {{ tubeModal.tube['样别'] }} · {{ tubeModal.tube['样品名称'] }}（{{ tubeModal.tube['样品编号'] }}）</p>
        <label v-if="tubeModal.mode === 'consume'" class="create-field"><span>实际消耗时间</span>
          <input v-model="tubeModal['时间']" data-testid="tube-consume-time" /></label>
        <label class="create-field"><span>操作/登记人</span>
          <input v-model="tubeModal['登记人']" data-testid="tube-operator" /></label>
        <label class="create-field"><span>备注</span>
          <input v-model="tubeModal['备注']" data-testid="tube-note" /></label>
        <div class="page-actions">
          <button class="btn" type="button" @click="tubeModal.open = false">取消</button>
          <button class="btn primary" type="submit" data-testid="tube-modal-submit" :disabled="busy">确认</button>
        </div>
      </form>
    </div>

    <!-- ===================== 复检核对弹窗 ===================== -->
    <div v-if="qcModal.open && qcModal.recheck" class="modal-backdrop" data-testid="qc-detail-modal" @click.self="qcModal.open = false">
      <div class="modal">
        <h3>复检登记 {{ qcModal.recheck['复检单号'] }}</h3>
        <div class="modal-meta">
          <span>原检测编号：<strong>{{ qcModal.recheck['检测编号'] }}</strong></span>
          <span>关联回单：{{ qcModal.recheck['关联回单号'] }} · V{{ qcModal.recheck['关联版次号'] }}</span>
        </div>
        <div class="sign-snapshot">
          <p>回单实际方法版本：<strong>{{ qcModal.recheck['回单方法名称'] }} {{ qcModal.recheck['回单方法版本'] || '（未登记版本）' }}</strong></p>
          <p>核对结果：<span class="badge" :class="qcModal.recheck['核对结果'].includes('不一致') ? 'bad' : 'ok'">{{ qcModal.recheck['核对结果'] }}</span></p>
        </div>
        <label class="create-field"><span>待核对的方法版本（留空则以回单实际版本为准）</span>
          <input v-model="qcModal.declared" data-testid="qc-declared-version" :placeholder="qcModal.recheck['回单方法版本'] || '如 HJ 803-2016'" /></label>
        <label class="create-field"><span>复核结论 / 核准备注</span>
          <input v-model="qcModal.note" data-testid="qc-note" placeholder="主样、平行样独立复核情况" /></label>
        <div v-if="qcModal.recheck['复核明细']?.length" class="timeline-box">
          <h4>主样 / 平行样复核明细</h4>
          <p v-for="d in qcModal.recheck['复核明细']" :key="`${d['管号']}-${d['行号']}`" class="timeline-line">
            第 {{ d['行号'] }} 行 · <span class="kind-tag" :class="d['样别'] === '主样' ? 'main' : 'parallel'">{{ d['样别'] }}</span>
            {{ d['管号'] }}：{{ d['复核结论'] }}
          </p>
        </div>
        <div class="page-actions modal-actions">
          <button class="btn" type="button" data-testid="qc-verify" :disabled="busy" @click="verifyInModal">核对实际方法版本</button>
          <button class="btn" type="button" data-testid="qc-reject" :disabled="busy" @click="rejectInModal">判定不通过</button>
          <button class="btn primary" type="button" data-testid="qc-approve" :disabled="busy" @click="approveInModal">核准原检测编号</button>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { flowApi, type FlowData } from '@/api/import-flow'

const D1 = 'JC-AS-20261206-01'

const TABS = [
  { key: 'receipts', label: '检测导入回单' },
  { key: 'signing', label: '待签与签发' },
  { key: 'tubes', label: '留样与耗样' },
  { key: 'recheck', label: '复检登记' },
  { key: 'trace', label: '原编号回查' },
] as const
type TabKey = (typeof TABS)[number]['key']

const route = useRoute()
const router = useRouter()
const initialTab = TABS.some((t) => t.key === route.query.tab) ? (route.query.tab as TabKey) : 'receipts'
const tab = ref<TabKey>(initialTab)
watch(
  () => route.query.tab,
  (value) => {
    if (typeof value === 'string' && TABS.some((t) => t.key === value)) tab.value = value as TabKey
  },
)
function switchTab(key: TabKey) {
  tab.value = key
  void router.replace({ query: { tab: key } })
}

const busy = ref(false)
const notice = ref<{ ok: boolean; text: string } | null>(null)
function setNotice(ok: boolean, text: string) {
  notice.value = { ok, text }
}
function errorText(error: unknown): string {
  return error instanceof Error ? error.message : '操作失败'
}

const stats = ref<FlowData>({})
const receipts = ref<FlowData[]>([])
const pending = ref<FlowData[]>([])
const signings = ref<FlowData[]>([])
const tubes = ref<FlowData[]>([])
const consumptions = ref<FlowData[]>([])
const qcList = ref<FlowData[]>([])
const revisions = ref<FlowData[]>([])

async function loadAll() {
  const [s, r, p, sg, t, c, q, rv] = await Promise.all([
    flowApi.stats(),
    flowApi.listReceipts({ size: 200 }),
    flowApi.pendingSigning(),
    flowApi.listSignings(),
    flowApi.listTubes(),
    flowApi.listConsumptions(),
    flowApi.listQc(),
    flowApi.listRevisions(),
  ])
  stats.value = s
  receipts.value = r.items
  pending.value = p.items
  signings.value = sg.items
  tubes.value = t.items
  consumptions.value = c.items
  qcList.value = q.items
  revisions.value = rv.items
}

async function runAction(fn: () => Promise<FlowData>): Promise<FlowData | null> {
  busy.value = true
  try {
    const data = await fn()
    if (data && data.ok === false) {
      setNotice(false, data.message || '操作被业务规则拒绝')
      return data
    }
    setNotice(true, data?.message || '操作完成')
    await loadAll()
    return data
  } catch (error) {
    setNotice(false, errorText(error))
    return null
  } finally {
    busy.value = false
  }
}

function statusClass(status: unknown): string {
  const s = String(status ?? '')
  if (['已签发', '已核准', '已消耗', '已交回', '合格', '一致', '已收到并结清', '已纳入签发', '可继续'].includes(s)) return 'ok'
  if (['待核对', '已核对', '待签发', '已载入', '已质控启用', '已交检测台', '已取用待确认', '待交回', '有新修订', '待质控', '待复核'].includes(s)) return 'warn'
  if (['不通过', '已退回'].includes(s)) return 'bad'
  return 'neutral'
}

function nowText(): string {
  const d = new Date()
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`
}

// ----- 导入 -----
const importForm = ref<FlowData>({
  检测编号: D1,
  批次号: 'PC-AS-20261206-01',
  来源文件: '',
  方法名称: '',
  方法版本: '',
  导入人: '实验室录入员-周岚',
  csv_text: '',
})
const fileInput = ref<HTMLInputElement | null>(null)
function pickFile() {
  fileInput.value?.click()
}
async function onFileChange(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  importForm.value['csv_text'] = await file.text()
  if (!importForm.value['来源文件']) importForm.value['来源文件'] = file.name
}
async function submitImport() {
  const form = importForm.value
  if (!String(form['检测编号'] || '').trim()) {
    setNotice(false, '请填写原检测编号')
    return
  }
  if (!String(form['csv_text'] || '').trim()) {
    setNotice(false, '请粘贴表格文本或选择 CSV 文件')
    return
  }
  const data = await runAction(() => flowApi.importReceipt({ ...form }))
  if (data && data.ok !== false && data.receipt) {
    await openReceipt(data.receipt['回单号'])
  }
}

// ----- 回单详情 -----
const receiptModal = ref<{ open: boolean; receipt: FlowData | null }>({ open: false, receipt: null })
async function openReceipt(key: string | number) {
  try {
    const res = await flowApi.getReceipt(key)
    receiptModal.value = { open: true, receipt: res.receipt }
  } catch (error) {
    setNotice(false, errorText(error))
  }
}
function closeReceipt() {
  receiptModal.value.open = false
}
async function enableLine(lineNo: number, tubeNo?: string) {
  const receipt = receiptModal.value.receipt
  if (!receipt) return
  const data = await runAction(() =>
    flowApi.qcEnableRow(receipt['回单号'], { 行号: lineNo, 管号: tubeNo || '', 质控员: '王丽华' }),
  )
  if (data?.ok) await openReceipt(receipt['回单号'])
}
async function handBench() {
  const receipt = receiptModal.value.receipt
  if (!receipt) return
  const data = await runAction(() => flowApi.handToBench(receipt['回单号'], { 操作人: '王丽华' }))
  if (data?.ok) await openReceipt(receipt['回单号'])
}

// ----- 签发 -----
async function signCase(detectionNo: string, receiptNo?: string) {
  await runAction(() =>
    flowApi.submitSigning({
      检测编号: detectionNo,
      ...(receiptNo ? { 回单号: receiptNo } : {}),
      签发人: '签发席-陈静',
    }),
  )
}
const signingModal = ref<{ open: boolean; signing: FlowData | null }>({ open: false, signing: null })
function openSigning(signing: FlowData) {
  signingModal.value = { open: true, signing }
}
const signingRevisions = computed<FlowData[]>(() => {
  const detectionNo = signingModal.value.signing?.['检测编号']
  return detectionNo ? revisions.value.filter((item) => item['检测编号'] === detectionNo) : []
})

// ----- 留样操作 -----
type TubeMode = 'take' | 'consume' | 'return'
const tubeModal = ref<{ open: boolean; mode: TubeMode; tube: FlowData | null; 时间: string; 登记人: string; 备注: string }>({
  open: false, mode: 'consume', tube: null, 时间: nowText(), 登记人: '实验室-周岚', 备注: '',
})
function openTube(mode: TubeMode, tube: FlowData) {
  tubeModal.value = {
    open: true, mode, tube,
    时间: nowText(),
    登记人: mode === 'consume' ? '实验室-周岚' : '留样管理员-小秦',
    备注: '',
  }
}
async function submitTubeModal() {
  const modal = tubeModal.value
  const tube = modal.tube
  if (!tube) return
  const tubeNo = String(tube['管号'])
  let data: FlowData | null = null
  if (modal.mode === 'take') {
    data = await runAction(() => flowApi.takeTube(tubeNo, { 操作人: modal['登记人'], 说明: modal['备注'] }))
  } else if (modal.mode === 'return') {
    data = await runAction(() => flowApi.returnTube(tubeNo, { 操作人: modal['登记人'], 说明: modal['备注'] }))
  } else {
    data = await runAction(() =>
      flowApi.consumeTube(tubeNo, { 消耗时间: modal['时间'], 登记人: modal['登记人'], 备注说明: modal['备注'] }),
    )
  }
  if (data?.ok) modal.open = false
}

// ----- 检测台确认回执 -----
const confirmForm = ref<FlowData>({
  检测编号: D1,
  确认回执号: '',
  确认人: '检测台-吴磊',
  确认时间: nowText(),
  itemsText: JSON.stringify(
    [
      { 管号: 'LY-AS-01-M', consumed: true, consumed_at: nowText(), quantity: '1管' },
      { 管号: 'LY-AS-01-P', consumed: false, note: '平行样未动用' },
    ],
    null,
    2,
  ),
})
async function submitConfirmation() {
  let items: unknown
  try {
    items = JSON.parse(String(confirmForm.value['itemsText'] || '[]'))
  } catch {
    setNotice(false, '逐管明细不是合法 JSON，请检查后再送达')
    return
  }
  await runAction(() =>
    flowApi.createBenchConfirmation({
      检测编号: confirmForm.value['检测编号'],
      确认回执号: confirmForm.value['确认回执号'],
      确认人: confirmForm.value['确认人'],
      确认时间: confirmForm.value['确认时间'],
      items,
    }),
  )
}

// ----- 复检登记 -----
const qcForm = ref<FlowData>({ 检测编号: D1, 关联回单号: '', 质控员: '王丽华', 备注: '' })
async function createQc() {
  if (!String(qcForm.value['检测编号'] || '').trim()) {
    setNotice(false, '请填写原检测编号')
    return
  }
  await runAction(() =>
    flowApi.createQc({
      检测编号: qcForm.value['检测编号'],
      ...(qcForm.value['关联回单号'] ? { 关联回单号: qcForm.value['关联回单号'] } : {}),
      质控员: qcForm.value['质控员'],
      备注: qcForm.value['备注'],
    }),
  )
}
const qcModal = ref<{ open: boolean; recheck: FlowData | null; declared: string; note: string }>({
  open: false, recheck: null, declared: '', note: '',
})
function openQc(recheck: FlowData) {
  qcModal.value = {
    open: true,
    recheck,
    declared: String(recheck['申报方法版本'] || recheck['回单方法版本'] || ''),
    note: '',
  }
}
async function verifyInModal() {
  const recheck = qcModal.value.recheck
  if (!recheck) return
  const data = await runAction(() =>
    flowApi.verifyQcMethod(recheck['id'], { 方法版本: qcModal.value.declared }),
  )
  if (data?.ok && data.recheck) qcModal.value.recheck = data.recheck
}
async function approveInModal() {
  const recheck = qcModal.value.recheck
  if (!recheck) return
  const data = await runAction(() =>
    flowApi.approveQc(recheck['id'], { 质控员: qcList.value.find((q) => q['id'] === recheck['id'])?.['质控员'] || '王丽华', 复核结论: qcModal.value.note }),
  )
  if (data?.ok && data.recheck) qcModal.value.recheck = data.recheck
}
async function rejectInModal() {
  const recheck = qcModal.value.recheck
  if (!recheck) return
  const data = await runAction(() => flowApi.rejectQc(recheck['id'], { 说明: qcModal.value.note || '方法版本或平行样复核异常' }))
  if (data?.ok && data.recheck) qcModal.value.recheck = data.recheck
}

// ----- 原编号回查 -----
const traceNo = ref(D1)
const traceData = ref<FlowData | null>(null)
const traceLoading = ref(false)
async function queryTrace() {
  const no = traceNo.value.trim()
  if (!no) {
    setNotice(false, '请输入原检测编号')
    return
  }
  traceLoading.value = true
  try {
    traceData.value = await flowApi.trace(no)
  } catch (error) {
    traceData.value = null
    setNotice(false, errorText(error))
  } finally {
    traceLoading.value = false
  }
}

onMounted(async () => {
  try {
    await loadAll()
    await queryTrace()
  } catch (error) {
    setNotice(false, errorText(error))
  }
})
</script>

<style scoped>
.flow-notice {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  border-radius: 8px;
  padding: 10px 14px;
  margin: 10px 0 14px;
  font-size: 13px;
  border: 1px solid var(--border);
}
.flow-notice.ok { background: #eef7ee; border-color: #b9d8b9; color: #1d5c2a; }
.flow-notice.err { background: #fdeeee; border-color: #f0c2c2; color: #b42318; }
.warn-num { color: #b45309; }
.flow-tabs { display: flex; flex-wrap: wrap; gap: 8px; margin: 16px 0; }
.flow-tab {
  border: 1px solid var(--border);
  background: #fff;
  border-radius: 999px;
  padding: 8px 18px;
  font-size: 14px;
  cursor: pointer;
  color: #344e40;
}
.flow-tab.active { background: #175849; border-color: #175849; color: #fff; font-weight: 700; }
.flow-panel { margin-bottom: 28px; }
.panel-title { font-size: 17px; margin: 22px 0 10px; color: #192e27; }
.import-card {
  background: #fff;
  border: 1px solid var(--border);
  border-radius: 12px;
  padding: 18px;
  margin-bottom: 16px;
}
.import-card.compact { padding: 14px 18px; }
.import-card h3 { margin: 0 0 12px; font-size: 16px; }
.import-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 12px; margin-bottom: 12px; }
.import-field { display: flex; flex-direction: column; gap: 5px; font-size: 12px; color: var(--muted); }
.import-field.grow { grid-column: span 2; }
.import-field input, .import-field textarea {
  font: inherit;
  border: 1px solid #9eafa4;
  border-radius: 6px;
  padding: 8px;
  color: #192e27;
  background: #fff;
}
.import-field textarea { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12px; }
.import-actions { align-items: center; }
.hint { font-size: 12px; color: var(--muted); }
.btn.small { min-height: 32px; padding: 4px 12px; font-size: 13px; }
.badge {
  display: inline-block;
  border-radius: 999px;
  padding: 2px 10px;
  font-size: 12px;
  white-space: nowrap;
  background: #eef2f0;
  color: #50665e;
  border: 1px solid var(--border);
}
.badge.ok { background: #e7f4e8; color: #1d5c2a; border-color: #b9d8b9; }
.badge.warn { background: #fdf3e2; color: #9a5b06; border-color: #ecd3a3; }
.badge.bad { background: #fdeeee; color: #b42318; border-color: #f0c2c2; }
.badge.info { background: #e8f0fe; color: #1f4fa8; border-color: #bcd0f5; }
.kind-tag { display: inline-block; border-radius: 4px; padding: 1px 8px; font-size: 12px; border: 1px solid var(--border); background: #f1f5f3; }
.kind-tag.main { background: #e6ede7; color: #173c32; font-weight: 700; }
.kind-tag.parallel { background: #eef2ff; color: #3730a3; border-color: #c7d2fe; }
.ok-text { color: #1d5c2a; font-weight: 600; }
.bad-text { color: #b42318; font-weight: 600; }
.warn-text { color: #9a5b06; }
.wrap-cell { min-width: 11em; max-width: 26em; white-space: normal; word-break: break-all; }
.nowrap { white-space: nowrap; }
.mini-list { margin: 4px 0 0; padding-left: 16px; font-size: 12px; color: #b42318; }
.modal.wide { width: min(1180px, 100%); }
.modal-meta { display: flex; flex-wrap: wrap; gap: 8px 18px; font-size: 13px; color: #50665e; margin: 8px 0 12px; }
.modal-table { max-height: 46vh; }
.anchor-line { background: #fff8e6; }
.anchor-line td:first-child { box-shadow: inset 3px 0 0 #ab6e29; }
.timeline-box { background: #f6f8f5; border: 1px solid var(--border); border-radius: 8px; padding: 10px 14px; margin-top: 12px; }
.timeline-box h4 { margin: 0 0 6px; font-size: 13px; color: #344e40; }
.timeline-line { margin: 4px 0; font-size: 12.5px; line-height: 1.6; color: #33473e; }
.modal-actions { margin-top: 14px; }
.trace-bar { display: flex; flex-wrap: wrap; gap: 10px; align-items: flex-end; background: #fff; border: 1px solid var(--border); border-radius: 10px; padding: 14px; margin-bottom: 14px; }
.trace-input { display: flex; flex-direction: column; gap: 4px; font-size: 12px; color: var(--muted); flex: 1; min-width: 240px; }
.trace-input input { border: 1px solid #9eafa4; border-radius: 6px; padding: 8px; font: inherit; }
.trace-result { display: flex; flex-direction: column; gap: 14px; }
.trace-head { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; }
.trace-head h3 { margin: 0; font-size: 20px; }
.trace-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(360px, 1fr)); gap: 14px; }
.trace-card { background: #fff; border: 1px solid var(--border); border-radius: 10px; padding: 16px; }
.trace-card.full { grid-column: 1 / -1; }
.trace-card h4 { margin: 0 0 10px; font-size: 15px; color: #173c32; }
.trace-card h5 { margin: 14px 0 6px; font-size: 13px; color: #344e40; }
.next-step { border-radius: 8px; padding: 10px 12px; font-size: 13px; line-height: 1.6; margin: 0 0 8px; }
.next-step.ok { background: #e7f4e8; color: #1d5c2a; border: 1px solid #b9d8b9; }
.next-step.warn { background: #fdf3e2; color: #8a5206; border: 1px solid #ecd3a3; }
.trace-list { margin: 0; padding-left: 18px; font-size: 13px; line-height: 1.9; }
.trace-list.small { font-size: 12px; line-height: 1.7; }
.sign-snapshot { background: #f6f8f5; border: 1px solid var(--border); border-radius: 8px; padding: 10px 14px; font-size: 13px; line-height: 1.7; margin: 8px 0; }
.compact-table th, .compact-table td { padding: 7px 8px; font-size: 12px; }
@media (max-width: 720px) {
  .import-field.grow { grid-column: span 1; }
  .trace-grid { grid-template-columns: 1fr; }
}
</style>
