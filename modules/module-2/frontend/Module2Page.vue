<template>
  <q-page class="business-page cost-page">
    <div class="page-title-row">
      <div>
        <div class="page-eyebrow">AI + QUOTA DUAL ENGINE</div>
        <h1 class="page-title">AI 成本测算</h1>
        <p class="page-description">大模型智能解析与语义匹配＋定额库确定性计价</p>
      </div>
      <div class="page-title-actions">
        <button class="status-pill price-library-trigger" type="button" @click="openQuotaLibrary"><q-icon name="library_books" />省级清单与定额库</button>
        <button
          class="status-pill ai-config-trigger"
          :class="{ offline: !aiStatus.enabled }"
          type="button"
          @click="openAiConfig"
        >
          <q-icon name="settings_suggest" />{{
            analyzing
              ? 'AI与定额引擎正在联合测算'
              : result
                ? result.ai.mode
                : aiStatus.enabled
                  ? `${aiStatus.model} 已接入`
                  : 'AI未配置 · 点击配置'
          }}
        </button>
      </div>
    </div>
    <section class="tech-panel controls">
      <label
        ><span>工程专业</span
        ><select v-model="form.profession" @change="handleCatalogChange">
          <option v-for="item in professions" :key="item">{{ item }}</option>
        </select></label
      >
      <label
        ><span>计税模式</span
        ><select v-model="form.taxMode">
          <option>一般计税</option>
          <option>简易计税</option>
        </select></label
      >
      <label
        ><span>管理费率（%）</span
        ><input v-model.number="form.manageRate" type="number" min="0" max="100" step="0.5"
      /></label>
      <label
        ><span>利润率（%）</span
        ><input v-model.number="form.profitRate" type="number" min="0" max="100" step="0.5"
      /></label>
      <label
        ><span>税率（%）</span
        ><input v-model.number="form.taxRate" type="number" min="0" max="100" step="0.5"
      /></label>
      <button :disabled="!selectedFile || analyzing" @click="analyze">
        <q-icon name="auto_awesome" />{{ analyzing ? '正在解析测算…' : '开始智能测算' }}
      </button>
    </section>
    <section class="engine-strip" :class="{ active: aiStatus.enabled }">
      <div class="engine-model-control">
        <q-icon name="psychology" /><span>AI解析引擎</span
        ><strong
          >{{ selectedAiModel
          }}<small>{{ aiStatus.enabled ? ' · 已启用' : ' · 未启用' }}</small></strong
        ><button
          type="button"
          aria-label="选择AI模型"
          :disabled="analyzing || savingConfig"
          @click="openModelPicker"
        >
          <q-icon name="add" />
        </button>
      </div>
      <div class="province-quota-control">
        <q-icon name="dataset" /><span>地区清单定额</span
        ><select
          v-model="form.province"
          aria-label="选择清单定额省份"
          :disabled="analyzing"
          @change="handleCatalogChange"
        >
          <option v-for="province in provinceOptions" :key="province" :value="province">
            {{ province }}{{ provinceOptionSuffix(province) }}
          </option></select
        ><strong :class="{ pending: !catalogHasQuota }">{{ catalogStatusText }}</strong>
      </div>
    </section>
    <section v-if="analyzing" class="analysis-progress" aria-live="polite">
      <div class="progress-copy">
        <div>
          <q-icon name="manage_search" /><strong>{{ progress.stage }}</strong
          ><span>{{ progress.detail }}</span>
        </div>
        <b>{{ progress.percent }}%</b>
      </div>
      <div class="progress-track"><i :style="{ width: `${progress.percent}%` }"></i></div>
      <div class="progress-steps">
        <span
          v-for="step in progressSteps"
          :key="step.label"
          :class="{ done: progress.percent >= step.at, active: progress.stage === step.label }"
          ><q-icon
            :name="progress.percent >= step.at ? 'check_circle' : 'radio_button_unchecked'"
          />{{ step.label }}</span
        >
      </div>
    </section>
    <div class="cost-layout">
      <aside class="tech-panel upload-panel">
        <div class="panel-heading">
          <h2 class="panel-title"><q-icon name="fact_check" />工程量清单</h2>
          <span v-if="result" class="panel-meta">{{ result.items.length }} 项</span>
        </div>
        <label class="upload-zone" :class="{ ready: selectedFile }"
          ><q-icon :name="selectedFile ? 'task_alt' : 'file_upload'" size="30px" /><strong>{{
            selectedFile?.name || '上传 Excel / PDF 清单'
          }}</strong
          ><span>{{
            selectedFile ? formatBytes(selectedFile.size) : 'xlsx、xlsm、csv、pdf，单文件不超过10MB'
          }}</span
          ><input type="file" accept=".xlsx,.xlsm,.csv,.pdf" @change="selectFile"
        /></label>
        <p v-if="errorMessage" class="error-message">{{ errorMessage }}</p>
        <div v-if="result" class="source-note">
          <strong>{{ result.source }}</strong
          ><span>清单库 {{ result.catalog.lists }} 条 · 定额库 {{ result.catalog.quotas }} 条</span
          ><span
            >{{ result.ai.mode }} · AI调用 {{ result.ai.calls }} 次<span v-if="result.ai.failures">
              · 失败 {{ result.ai.failures }} 次</span
            ></span
          ><small>{{ result.limitations }}</small>
        </div>
        <div v-if="result?.parsing.warnings.length" class="parse-warnings">
          <span v-for="warning in result.parsing.warnings" :key="warning">{{ warning }}</span>
        </div>
        <div class="mini-summary">
          <article>
            <span>匹配通过</span><strong>{{ result?.summary.matched ?? 0 }}</strong>
          </article>
          <article>
            <span>待人工复核</span
            ><strong class="warning">{{ result?.summary.review ?? 0 }}</strong>
          </article>
        </div>
      </aside>
      <main class="cost-main">
        <section class="tech-panel result-panel">
          <div class="panel-heading">
            <h2 class="panel-title"><q-icon name="calculate" />成本测算结果</h2>
            <div v-if="result" class="result-actions">
              <button
                class="text-action save-version-action"
                :disabled="savingVersion"
                @click="openVersionDialog"
              >
                <q-icon name="save" />保存计价版本</button
              ><button class="text-action" :disabled="exporting" @click="exportReport">
                {{ exporting ? '正在生成报表…' : '导出测算明细' }}
              </button>
            </div>
          </div>
          <div v-if="result" class="repricing-toolbar">
            <label><span>审核价格版本</span><select v-model.number="selectedPriceVersionId"><option :value="0">请选择</option><option v-for="item in approvedPriceVersions" :key="item.id" :value="item.id">{{ item.pricePeriod }} · V{{ item.version }} · {{ item.resourceCount }}条</option></select></label>
            <label><span>定额消耗量版本</span><input v-model.trim="quotaVersion" placeholder="例如：山东2016建筑定额"></label>
            <button type="button" :disabled="!selectedPriceVersionId||repricing" @click="repriceResult"><q-icon name="price_check" />{{ repricing?'正在重计价…':'按价格版本重计价' }}</button>
            <p v-if="repricingMessage" :class="repricingMessageType">{{ repricingMessage }}</p>
          </div>
          <div v-if="repricingAudit" class="repricing-audit">
            <article><span>重计价前</span><strong>{{ money(repricingAudit.originalTotal) }}</strong></article>
            <article><span>重计价后</span><strong>{{ money(repricingAudit.currentTotal) }}</strong></article>
            <article :class="{negative:repricingAudit.delta<0}"><span>总价差</span><strong>{{ repricingAudit.delta>0?'+':'' }}{{ money(repricingAudit.delta) }}</strong></article>
            <article><span>变化率</span><strong>{{ repricingAudit.changeRate>0?'+':'' }}{{ repricingAudit.changeRate.toFixed(2) }}%</strong></article>
            <details v-if="repricingAudit.issues.length"><summary>{{ repricingAudit.issues.length }} 项匹配问题（点击查看）</summary><ul><li v-for="(issue,index) in repricingAudit.issues" :key="index"><b>{{ issue.itemName||'未命名项目' }}</b><span>{{ issue.message }}</span></li></ul></details>
          </div>
          <div class="quote-grid">
            <article class="total-card">
              <span>测算总成本</span
              ><strong>{{ money(result?.summary.total) }}<small> 元</small></strong
              ><em>人材机＋管理费＋利润＋税金</em>
            </article>
            <article class="quote-card cyan">
              <span>保本成本价</span
              ><strong>{{ money(result?.quotes.breakEven) }}<small> 元</small></strong
              ><em>成本红线</em>
            </article>
            <article class="quote-card blue">
              <span>常规报价</span
              ><strong>{{ money(result?.quotes.regular) }}<small> 元</small></strong
              ><em>当前按成本上浮5%</em>
            </article>
            <article class="quote-card bright">
              <span>低价竞标价</span
              ><strong>{{ money(result?.quotes.competitive) }}<small> 元</small></strong
              ><em>当前按成本上浮2%</em>
            </article>
          </div>
          <div class="breakdown">
            <article v-for="item in breakdown" :key="item.key">
              <span>{{ item.label }}</span
              ><strong>{{ money(result?.summary[item.key]) }}</strong
              ><small>元</small>
            </article>
          </div>
        </section>
        <section class="tech-panel chart-panel">
          <div class="panel-heading">
            <h2 class="panel-title"><q-icon name="show_chart" />材料涨价敏感性分析</h2>
            <span class="panel-meta">其他费用不变</span>
          </div>
          <div v-if="result" class="sensitivity">
            <article v-for="point in result.sensitivity" :key="point.change">
              <strong>{{ money(point.total) }}</strong
              ><i :style="{ height: `${barHeight(point.total)}%` }"></i
              ><span>{{ point.change > 0 ? '+' : '' }}{{ point.change }}%</span>
            </article>
          </div>
          <div v-else class="chart-empty">完成测算后显示材料价格 -10% 至 +10% 的总成本变化</div>
        </section>
      </main>
    </div>
    <section v-if="result" class="tech-panel mapping-panel">
      <div class="panel-heading">
        <h2 class="panel-title"><q-icon name="account_tree" />智能字段映射</h2>
        <span class="panel-meta"
          >{{ result.parsing.mappedFields }} 个字段已映射 ·
          {{ result.parsing.lowConfidenceFields }} 个低置信字段</span
        >
      </div>
      <p class="mapping-help">
        系统结合表头语义和列内容自动判断字段。原文件中的其他列已作为扩展字段完整保留，不会因字段名称不同而丢失。
      </p>
      <div class="mapping-grid">
        <article
          v-for="mapping in fieldMappings"
          :key="`${mapping.sourceName}-${mapping.column}-${mapping.standardField}`"
        >
          <div>
            <small>{{ mapping.sourceName }} · 第 {{ mapping.column }} 列</small
            ><strong>{{ mapping.sourceHeader }}</strong>
          </div>
          <q-icon name="arrow_forward" />
          <div>
            <small>{{ mapping.method }}</small
            ><strong>{{ mapping.standardLabel }}</strong>
          </div>
          <span :class="{ low: mapping.confidence < 65 }">{{ mapping.confidence }}%</span>
        </article>
      </div>
      <details v-if="unmappedFields.length" class="unmapped">
        <summary>查看 {{ unmappedFields.length }} 个保留的扩展字段</summary>
        <span v-for="field in unmappedFields" :key="field">{{ field }}</span>
      </details>
    </section>
    <section class="tech-panel detail-panel">
      <div class="panel-heading">
        <h2 class="panel-title"><q-icon name="table_view" />清单与定额匹配明细</h2>
        <span class="panel-meta">点击项目查看详情并修改</span>
      </div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>序号</th>
              <th>项目名称</th>
              <th>工程量</th>
              <th>匹配清单</th>
              <th>匹配定额</th>
              <th>清单置信度</th>
              <th>定额置信度</th>
              <th>状态</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-if="!result">
              <td colspan="9" class="empty-row">请先上传清单并开始测算</td>
            </tr>
            <tr
              v-for="(item, index) in result?.items || []"
              :key="`${item.sourceSheet}-${item.sourceRow}`"
              class="clickable-row"
              @click="openItemEditor(item, index)"
            >
              <td>{{ index + 1 }}</td>
              <td>
                <strong>{{ item.name }}</strong
                ><small>{{ item.sourceSheet }} · 第 {{ item.sourceRow }} 行</small>
              </td>
              <td>{{ item.quantityRecognized ? `${item.quantity} ${item.unit}` : '待识别' }}</td>
              <td>
                <strong>{{ item.listCode || '—' }}</strong
                ><small>{{ item.listName || '未匹配' }}</small>
              </td>
              <td>
                <strong>{{ item.quotaCode || '—' }}</strong
                ><small>{{ item.quotaName || '未匹配' }}</small>
              </td>
              <td>
                {{ item.listConfidence ?? item.confidence }}%<small>{{ item.listStatus || item.matchMethod }}</small>
              </td>
              <td>
                <template v-if="item.quotaCode">
                  {{ item.quotaConfidence ?? item.confidence }}%<small>{{ item.quotaStatus || item.matchMethod }}</small>
                </template>
                <template v-else>—<small>未匹配定额</small></template>
              </td>
              <td>
                <span class="match-status" :class="item.status === '已匹配' ? 'ok' : 'review'">{{
                  item.status
                }}</span
                ><small
                  v-if="item.reviewReasons.length"
                  class="review-hint"
                  :title="item.reviewReasons.join('；')"
                  >{{ item.reviewReasons.join('；') }}</small
                >
              </td>
              <td>
                <button class="edit-row" type="button" @click.stop="openItemEditor(item, index)">
                  <q-icon name="edit" />查看/修改
                </button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
    <q-dialog v-model="showItemEditor">
      <form v-if="editItem" class="item-editor" @submit.prevent="saveItemEdit">
        <header>
          <div>
            <span>ITEM DETAILS</span>
            <h2>清单与定额详情</h2>
            <p>所有修改将立即用于页面汇总和导出报表</p>
          </div>
          <button type="button" @click="showItemEditor = false"><q-icon name="close" /></button>
        </header>
        <div class="edit-grid">
          <label class="wide"
            ><span>项目名称</span><input v-model="editItem.name" required
          /></label>
          <label class="wide readonly-field"
            ><span>项目特征（系统识别，不可修改）</span
            ><textarea :value="editItem.features" rows="4" readonly></textarea>
          </label>
          <label class="readonly-field"
            ><span>来源工作表（不可修改）</span
            ><input :value="editItem.sourceSheet" readonly /></label
          ><label class="readonly-field"
            ><span>原始行号（不可修改）</span><input :value="editItem.sourceRow" readonly
          /></label>
          <label
            ><span>计量单位</span
            ><select v-model="editItem.unit">
              <option v-for="unit in commonUnits" :key="unit.value" :value="unit.value">
                {{ unit.label }}
              </option>
            </select></label
          ><label
            ><span>工程量</span><input v-model.number="editItem.quantity" type="number" step="any"
          /></label>
          <div class="match-selector wide">
            <div>
              <span>匹配清单（单选）</span
              ><strong>{{ editItem.listCode || '尚未选择清单' }}</strong>
              <p>{{ editItem.listName || '请从清单库中选择' }}</p>
            </div>
            <button type="button" @click="openListPicker">
              <q-icon name="library_books" />从清单库选择
            </button>
          </div>
          <div class="match-selector wide">
            <div>
              <span>匹配定额（可多选）</span
              ><strong>已选择 {{ selectedQuotas.length }} 条定额</strong>
              <div class="selected-chips">
                <i v-for="entry in selectedQuotas" :key="entry.code"
                  >{{ entry.code }} · {{ entry.name }}</i
                >
                <p v-if="!selectedQuotas.length">请从定额库中选择一条或多条定额</p>
              </div>
            </div>
            <button type="button" @click="openQuotaPicker">
              <q-icon name="dataset" />从定额库选择
            </button>
          </div>
          <label
            ><span>人工单价（元）</span
            ><input v-model.number="editItem.unitLabour" type="number" step="any" /></label
          ><label
            ><span>材料单价（元）</span
            ><input v-model.number="editItem.unitMaterial" type="number" step="any"
          /></label>
          <label
            ><span>机械单价（元）</span
            ><input v-model.number="editItem.unitMachine" type="number" step="any" /></label
          ><label class="readonly-field"
            ><span>匹配置信度（系统计算，不可修改）</span
            ><input :value="`${editItem.confidence}%`" readonly
          /></label>
          <section class="resource-breakdown wide">
            <div class="resource-heading">
              <div><span>人材机资源组成</span><strong>当前价目表汇总</strong></div>
              <small
                >现有定额文件只有人材机汇总价；导入消耗量数据后，这里将显示资源名称、消耗量和地区价格。</small
              >
            </div>
            <table>
              <thead>
                <tr>
                  <th>定额</th>
                  <th>资源类别</th>
                  <th>当前单位金额</th>
                  <th>数据状态</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="row in quotaResourceRows" :key="`${row.quotaCode}-${row.type}`">
                  <td>{{ row.quotaCode }} · {{ row.quotaName }}</td>
                  <td>{{ row.label }}</td>
                  <td>{{ money(row.amount) }} 元</td>
                  <td><span class="aggregate-badge">汇总价</span></td>
                </tr>
                <tr v-if="!quotaResourceRows.length">
                  <td colspan="4">尚未选择定额，暂无资源组成</td>
                </tr>
              </tbody>
            </table>
          </section>
          <label
            ><span>状态</span
            ><select v-model="editItem.status">
              <option>已匹配</option>
              <option>待复核</option>
            </select></label
          ><label class="readonly-field"
            ><span>匹配方式（不可修改）</span><input :value="editItem.matchMethod" readonly
          /></label>
          <label class="wide readonly-field"
            ><span>AI匹配说明</span
            ><textarea :value="editItem.aiReason" rows="3" readonly></textarea>
          </label>
          <label class="wide readonly-field"
            ><span>复核原因（系统判断，不可修改）</span
            ><textarea :value="editReviewReasons" rows="3" readonly></textarea>
          </label>
        </div>
        <p v-if="editError" class="edit-error">{{ editError }}</p>
        <footer>
          <button type="button" class="secondary" @click="showItemEditor = false">取消</button
          ><button type="submit" class="primary"><q-icon name="save" />保存修改</button>
        </footer>
      </form>
    </q-dialog>
    <q-dialog v-model="showListPicker">
      <section class="catalog-modal list-picker-modal">
        <header>
          <div>
            <span>STANDARD BILL LIBRARY</span>
            <h2>选择匹配清单</h2>
            <p>按清单编码或名称检索。</p>
          </div>
          <b>共 {{ catalogLists.length }} 条</b
          ><button type="button" @click="showListPicker = false"><q-icon name="close" /></button>
        </header>
        <div class="catalog-search">
          <q-icon name="search" /><input
            v-model="listSearch"
            autofocus
            placeholder="输入清单编码或名称"
          /><button type="button" @click="listSearch = ''">清除</button>
        </div>
        <div class="catalog-table">
          <table>
            <thead>
              <tr>
                <th>选择</th>
                <th>编码</th>
                <th>名称</th>
                <th>单位</th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="entry in filteredLists"
                :key="entry.code"
                :class="{ selected: listPickerCode === entry.code }"
                @click="listPickerCode = entry.code"
                @dblclick="confirmListPicker"
              >
                <td><input v-model="listPickerCode" type="radio" :value="entry.code" /></td>
                <td>{{ entry.code }}</td>
                <td>{{ entry.name }}</td>
                <td>{{ entry.unit || '—' }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <footer>
          <span>当前显示 {{ filteredLists.length }} 条</span
          ><button type="button" class="secondary" @click="showListPicker = false">取消</button
          ><button
            type="button"
            class="primary"
            :disabled="!listPickerCode"
            @click="confirmListPicker"
          >
            确认选择
          </button>
        </footer>
      </section>
    </q-dialog>
    <q-dialog v-model="showQuotaPicker">
      <section class="catalog-modal quota-picker-modal">
        <header>
          <div>
            <span>QUOTA DATABASE</span>
            <h2>选择一条或多条定额</h2>
            <p>左侧检索候选，添加到右侧后统一确认；支持 Ctrl/Shift 多选。</p>
          </div>
          <b>共 {{ catalogQuotas.length }} 条</b
          ><button type="button" @click="showQuotaPicker = false"><q-icon name="close" /></button>
        </header>
        <div class="catalog-search">
          <q-icon name="search" /><input
            v-model="quotaSearch"
            autofocus
            placeholder="输入定额编号、名称或章节"
          /><button type="button" @click="quotaSearch = ''">清除</button>
        </div>
        <div class="quota-picker-body">
          <div class="picker-table">
            <h3>
              候选定额 <small>{{ filteredQuotas.length }} 条</small>
            </h3>
            <select v-model="quotaCandidateCodes" multiple size="16" @dblclick="addPickerQuotas">
              <option v-for="entry in filteredQuotas" :key="entry.code" :value="entry.code">
                {{ entry.code }}｜{{ entry.name }}｜{{ entry.unit || '无单位' }}｜{{
                  money(entry.unitLabour + entry.unitMaterial + entry.unitMachine)
                }}元
              </option>
            </select>
          </div>
          <div class="quota-picker-actions">
            <button type="button" class="primary" @click="addPickerQuotas">添加 →</button
            ><button
              type="button"
              class="secondary"
              :disabled="!quotaRemoveCodes.length"
              @click="removePickerQuotas"
            >
              ← 移除
            </button>
          </div>
          <div class="picker-table selected-quota-panel">
            <h3>
              已选定额 <small>{{ quotaPickerSelections.length }} 条</small>
            </h3>
            <div v-if="quotaPickerSelections.length" class="selected-quota-list">
              <button
                v-for="entry in quotaPickerSelections"
                :key="entry.code"
                type="button"
                :class="{ selected: quotaRemoveCodes.includes(entry.code) }"
                @click="toggleQuotaRemoval(entry.code)"
              >
                <span class="selected-quota-code">{{ entry.code }}</span
                ><strong>{{ entry.name }}</strong
                ><small>{{ entry.chapter || '定额库' }} · {{ entry.unit || '无单位' }}</small
                ><q-icon
                  :name="
                    quotaRemoveCodes.includes(entry.code)
                      ? 'check_circle'
                      : 'radio_button_unchecked'
                  "
                />
              </button>
            </div>
            <div v-else class="selected-quota-empty">
              <q-icon name="playlist_add" /><strong>尚未选择定额</strong
              ><span>从左侧选择后点击“添加”</span>
            </div>
          </div>
        </div>
        <footer>
          <span
            >候选 {{ filteredQuotas.length }} 条 · 已选 {{ quotaPickerSelections.length }} 条</span
          ><button type="button" class="secondary" @click="showQuotaPicker = false">取消</button
          ><button type="button" class="primary" @click="confirmQuotaPicker">确认添加</button>
        </footer>
      </section>
    </q-dialog>
    <q-dialog v-model="showAiConfig">
      <form class="ai-config-modal" @submit.prevent="saveAiConfig">
        <header>
          <div>
            <span>AI MODEL SETTINGS</span>
            <h2>AI 配置中心</h2>
            <p>配置模块2用于字段识别和定额语义匹配的大模型</p>
          </div>
          <button type="button" @click="showAiConfig = false"><q-icon name="close" /></button>
        </header>
        <div class="config-state" :class="{ online: aiStatus.enabled }">
          <q-icon :name="aiStatus.enabled ? 'check_circle' : 'info'" />
          <div>
            <strong>{{ aiStatus.enabled ? 'AI大模型已启用' : '当前使用本地规则降级' }}</strong
            ><span>{{
              aiStatus.enabled ? aiStatus.model : '填写并测试配置后即可启用AI+定额双驱动'
            }}</span>
          </div>
        </div>
        <label class="switch-row"
          ><input v-model="aiForm.enabled" type="checkbox" /><span
            ><strong>启用AI智能解析</strong
            ><small>关闭后保留配置，但测算只使用本地规则和定额库</small></span
          ></label
        >
        <div class="config-fields">
          <label
            ><span>模型名称</span><input :value="selectedAiModel" readonly /><small
              >请通过主界面 AI 解析引擎旁的“+”选择模型</small
            ></label
          >
          <label
            ><span>API密钥</span>
            <div class="secret-input">
              <input
                v-model="aiForm.apiKey"
                :type="showApiKey ? 'text' : 'password'"
                :placeholder="aiStatus.hasApiKey ? '已保存；留空表示不修改' : '请输入API Key'"
              /><button type="button" @click="showApiKey = !showApiKey">
                <q-icon :name="showApiKey ? 'visibility_off' : 'visibility'" />
              </button>
            </div>
            <small>密钥在服务器端加密保存，页面不会回显原密钥</small></label
          >
          <label
            ><span>请求超时（秒）</span
            ><input v-model.number="aiForm.timeout" type="number" min="10" max="120"
          /></label>
          <label
            ><span>单次AI复核上限</span
            ><input v-model.number="aiForm.matchLimit" type="number" min="0" max="500" /><small
              >编码精确匹配不消耗AI调用</small
            ></label
          >
        </div>
        <p v-if="configMessage" class="config-message" :class="configMessageType">
          {{ configMessage }}
        </p>
        <footer>
          <button
            class="secondary"
            type="button"
            :disabled="testingConfig || savingConfig"
            @click="testAiConfig"
          >
            <q-icon name="network_check" />{{ testingConfig ? '正在测试…' : '测试连接' }}</button
          ><span></span
          ><button class="secondary" type="button" @click="showAiConfig = false">取消</button
          ><button class="primary" type="submit" :disabled="savingConfig || testingConfig">
            <q-icon name="save" />{{ savingConfig ? '正在保存…' : '保存配置' }}
          </button>
        </footer>
      </form>
    </q-dialog>
    <q-dialog v-model="showModelPicker">
      <section class="model-picker-modal">
        <header>
          <div>
            <span>AI MODEL LIBRARY</span>
            <h2>选择大语言模型</h2>
            <p>模型清单来源于 DeepSeek 官方 API，单击一行选择模型。</p>
          </div>
          <button type="button" @click="showModelPicker = false"><q-icon name="close" /></button>
        </header>
        <div class="model-table-wrap">
          <table>
            <thead>
              <tr>
                <th>选择</th>
                <th>模型名称</th>
                <th>参数量</th>
                <th>上下文</th>
                <th>支持深度思考</th>
              </tr>
            </thead>
            <tbody>
              <tr
                v-for="model in aiModels"
                :key="model.value"
                :class="{ selected: modelDraft === model.value }"
                @click="modelDraft = model.value"
              >
                <td>
                  <input
                    v-model="modelDraft"
                    type="radio"
                    name="ai-model"
                    :value="model.value"
                    :aria-label="`选择${model.label}`"
                  />
                </td>
                <td>
                  <strong>{{ model.label }}</strong>
                </td>
                <td>{{ model.parameters }}</td>
                <td>{{ model.context }}</td>
                <td>{{ model.deepThinking ? '是' : '否' }}</td>
              </tr>
            </tbody>
          </table>
        </div>
        <footer>
          <span
            >当前选择：<b>{{ modelDraft }}</b></span
          ><button type="button" class="secondary" @click="showModelPicker = false">取消</button
          ><button
            type="button"
            class="primary"
            :disabled="!modelDraft"
            @click="confirmModelPicker"
          >
            确认选择
          </button>
        </footer>
      </section>
    </q-dialog>
    <q-dialog v-model="showQuotaLibrary">
      <section class="quota-library-modal">
        <header>
          <div><span>PROVINCIAL BILL &amp; QUOTA LIBRARY</span><h2>省级清单与定额库</h2><p>分页查看已导入 MySQL 的省级清单、定额子目及对应人材机消耗量。</p></div>
          <button type="button" @click="showQuotaLibrary=false"><q-icon name="close" /></button>
        </header>
        <div class="quota-library-body">
          <aside class="quota-datasets">
            <div class="quota-panel-title"><h3>已导入省份</h3><button type="button" @click="loadQuotaDatasets">刷新</button></div>
            <p v-if="quotaLibraryLoading" class="quota-empty">正在读取数据库…</p>
            <button v-for="province in quotaProvinceGroups" :key="province.name" type="button" class="dataset-card" :class="{active:province.name===selectedQuotaProvince}" @click="selectQuotaProvince(province.name)">
              <strong>{{ province.name }}</strong>
              <span>{{ province.datasetCount }} 个数据库</span><small>{{ province.billCount }} 条清单 · {{ province.quotaCount }} 条定额</small>
            </button>
            <p v-if="!quotaLibraryLoading&&!quotaDatasets.length" class="quota-empty">数据库中暂无已导入的省级定额库</p>
          </aside>
          <main class="quota-browser">
            <div class="quota-toolbar">
              <div class="quota-library-heading"><h3>{{ selectedQuotaDataset?.datasetName || '请选择省级数据库' }}</h3><span v-if="selectedQuotaDataset">版本 {{ selectedQuotaDataset.version||selectedQuotaDataset.quotaYear }} · 数据只读 · 当前每页 {{ quotaPagination.pageSize }} 条</span><select :value="selectedQuotaDatasetId" @change="changeQuotaDataset"><option v-for="dataset in quotaDatasetsForProvince" :key="dataset.id" :value="dataset.id">{{ dataset.catalogType==='bill'?'清单库':'定额库' }} · {{ dataset.profession }} · {{ dataset.quotaYear }}</option></select></div>
              <form @submit.prevent="searchQuotaItems"><input v-model.trim="quotaKeyword" placeholder="搜索编码、项目名称或工作内容"><button type="submit"><q-icon name="search" />查询</button></form>
            </div>
            <p v-if="quotaLibraryError" class="config-message error">{{ quotaLibraryError }}</p>
            <div class="quota-table-wrap"><table><thead><tr><th>{{ selectedQuotaDataset?.catalogType==='bill'?'清单编码':'定额编码' }}</th><th>项目名称</th><th>单位</th><th v-if="selectedQuotaDataset?.catalogType!=='bill'">人材机</th><th>操作</th></tr></thead><tbody>
              <tr v-for="item in quotaItems" :key="item.id" :class="{selected:item.id===selectedQuotaItem?.id}"><td><b>{{ item.quotaCode }}</b></td><td><strong>{{ item.projectName }}</strong><small v-if="item.workContent&&item.workContent!==item.projectName">{{ item.workContent }}</small></td><td>{{ item.unit||'—' }}</td><td v-if="selectedQuotaDataset?.catalogType!=='bill'">{{ item.resourceCount }} 项</td><td><button type="button" @click="loadQuotaResources(item)">{{ selectedQuotaDataset?.catalogType==='bill'?'查看':'查看明细' }}</button></td></tr>
            </tbody></table><p v-if="!quotaItems.length&&!quotaLibraryLoading" class="quota-empty">暂无符合条件的记录</p></div>
            <div class="quota-pagination"><span>共 {{ quotaPagination.total }} 条，第 {{ quotaPagination.page }}/{{ quotaPagination.pages }} 页</span><label>每页<select v-model.number="quotaPagination.pageSize" @change="loadQuotaItems(1)"><option :value="20">20</option><option :value="50">50</option><option :value="100">100</option></select>条</label><button type="button" :disabled="quotaPagination.page<=1" @click="loadQuotaItems(1)">首页</button><button type="button" :disabled="quotaPagination.page<=1" @click="changeQuotaPage(-1)">上一页</button><button type="button" :disabled="quotaPagination.page>=quotaPagination.pages" @click="changeQuotaPage(1)">下一页</button><button type="button" :disabled="quotaPagination.page>=quotaPagination.pages" @click="loadQuotaItems(quotaPagination.pages)">末页</button></div>
          </main>
          <aside class="quota-resource-detail">
            <h3>人材机消耗量</h3>
            <template v-if="selectedQuotaItem"><strong>{{ selectedQuotaItem.quotaCode }} {{ selectedQuotaItem.projectName }}</strong><p>{{ selectedQuotaItem.workContent }}</p></template>
            <div class="resource-list"><article v-for="resource in quotaResources" :key="resource.id"><b>{{ resourceTypeLabel(resource.resourceType) }}</b><div><strong>{{ resource.resourceName }}</strong><span>{{ resource.resourceCode||'无编码' }} · {{ resource.unit }}</span></div><em>{{ resource.consumptionRaw }}</em></article></div>
            <p v-if="!selectedQuotaItem" class="quota-empty">点击定额记录查看对应的人工、材料和机械消耗量</p>
          </aside>
        </div>
      </section>
    </q-dialog>
    <q-dialog v-model="showVersionDialog">
      <form class="ai-config-modal version-modal" @submit.prevent="saveEstimateVersion">
        <header>
          <div>
            <span>COST VERSION</span>
            <h2>保存计价方案版本</h2>
            <p>每次保存都会生成新版本，历史测算事实不会被覆盖。</p>
          </div>
          <button type="button" @click="showVersionDialog = false"><q-icon name="close" /></button>
        </header>
        <div class="config-fields">
          <label class="wide"
            ><span>项目名称</span
            ><input v-model.trim="versionForm.projectName" required placeholder="请输入项目名称"
          /></label>
          <label
            ><span>标段编号</span
            ><input v-model.trim="versionForm.sectionCode" required placeholder="例如：一标段"
          /></label>
          <label><span>招标轮次</span><input v-model.trim="versionForm.bidRound" required /></label>
          <label
            ><span>方案类型</span
            ><select v-model="versionForm.scenarioType">
              <option value="baseline">基础测算</option>
              <option value="break_even">保本方案</option>
              <option value="regular">常规报价</option>
              <option value="competitive">竞争报价</option>
              <option value="final">最终审核报价</option>
            </select></label
          >
          <label><span>操作人</span><input v-model.trim="versionForm.createdBy" required /></label>
          <label class="wide"
            ><span>版本说明</span
            ><textarea
              v-model.trim="versionForm.changeReason"
              rows="3"
              required
              placeholder="说明本版本的价格来源、调整内容或保存原因"
            ></textarea>
          </label>
        </div>
        <p v-if="versionMessage" class="config-message" :class="versionMessageType">
          {{ versionMessage }}
        </p>
        <footer>
          <span></span><span></span
          ><button class="secondary" type="button" @click="showVersionDialog = false">取消</button
          ><button class="primary" type="submit" :disabled="savingVersion">
            {{ savingVersion ? '正在保存…' : '保存新版本' }}
          </button>
        </footer>
      </form>
    </q-dialog>
  </q-page>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue';
type SummaryKey =
  | 'labour'
  | 'material'
  | 'machine'
  | 'management'
  | 'profit'
  | 'tax'
  | 'total'
  | 'matched'
  | 'review';
interface FieldMapping {
  standardField: string;
  standardLabel: string;
  sourceHeader: string;
  column: number;
  confidence: number;
  method: string;
}
interface ParsingSheet {
  sourceName: string;
  headerRow: number;
  mappings: FieldMapping[];
  unmappedHeaders: string[];
}
interface CostItem {
  sourceRow: number;
  sourceSheet: string;
  name: string;
  features: string;
  unit: string;
  quantity: number;
  quantityRecognized: boolean;
  rawFields: Record<string, string>;
  reviewReasons: string[];
  matchMethod: string;
  aiReason: string;
  listCode: string;
  listName: string;
  quotaCode: string;
  quotaName: string;
  quotaSelections?: CatalogQuota[];
  confidence: number;
  listConfidence?: number;
  quotaConfidence?: number;
  listStatus?: '已匹配' | '待复核';
  quotaStatus?: '已匹配' | '待复核' | '未匹配';
  status: string;
  unitLabour: number;
  unitMaterial: number;
  unitMachine: number;
  subtotal: number;
  repricing?: {applied:boolean;originalUnitCost?:number;detail:unknown[]};
}
interface AIState {
  enabled: boolean;
  mode: string;
  provider: string;
  model: string;
  calls: number;
  failures: number;
  errors: string[];
}
interface AIConfigPublic {
  enabled: boolean;
  configured: boolean;
  hasApiKey: boolean;
  baseUrl: string;
  provider: string;
  model: string;
  timeout: number;
  matchLimit: number;
  fallback: string;
}
interface CostResult {
  source: string;
  catalog: { lists: number; quotas: number };
  ai: AIState;
  parsing: {
    sheets: ParsingSheet[];
    mappedFields: number;
    lowConfidenceFields: number;
    warnings: string[];
  };
  items: CostItem[];
  summary: Record<SummaryKey, number>;
  quotes: { breakEven: number; regular: number; competitive: number };
  sensitivity: { change: number; total: number }[];
  limitations: string;
}
interface CatalogList {
  code: string;
  name: string;
  unit: string;
}
interface CatalogQuota {
  code: string;
  name: string;
  unit: string;
  chapter: string;
  unitLabour: number;
  unitMaterial: number;
  unitMachine: number;
}
interface QuotaDataset {
  id:number;province:string;quotaYear:number;profession:string;datasetName:string;version:string|null;
  catalogType:'bill'|'quota';sourceType:string|null;sourceFile:string|null;status:string;itemCount:number;resourceCount:number;
}
interface ProvincialQuotaItem {
  id:number;quotaCode:string;chapterNo:number;sectionName:string;projectName:string;
  workContent:string;unit:string;project:string;specialType:string;resourceCount:number;
}
interface ProvincialQuotaResource {
  id:number;resourceType:string;sortOrder:number;resourceCode:string|null;resourceName:string;
  unit:string;consumptionRaw:string;consumptionValue:number|null;consumptionKind:string;
  isQuotaReference:boolean;referenceQuotaCode:string|null;referenceMultiplier:number|null;
}
interface ResourcePriceRow{resourceCode:string;resourceName:string;resourceType:'labour'|'material'|'machine';specification:string;unit:string;unitPrice:number;taxIncluded:boolean;taxRate:number;evidenceReference:string}
interface ResourcePriceVersion{id:number;province:string;city:string;pricePeriod:string;version:number;sourceType:string;sourceReference:string;taxBasis:string;status:string;resourceCount:number;createdBy:string;createdAt:string}
interface QuotaConsumptionRow{quotaCode:string;resourceCode:string;resourceName:string;resourceType:'labour'|'material'|'machine';unit:string;consumption:number;sourceReference:string}
interface RepricingIssue{itemName?:string;message:string;type?:string;quotaCode?:string;resourceCode?:string}
interface RepricingAudit{priceVersionId:number;pricePeriod:string;version:number;sourceReference:string;quotaVersion:string;originalTotal:number;currentTotal:number;delta:number;changeRate:number;repricedCount:number;totalCount:number;issues:RepricingIssue[]}
const professions = ['建筑工程', '安装工程', '市政工程', '矿山工程', '园林绿化工程'];
const form = reactive({
  profession: '建筑工程',
  taxMode: '一般计税',
  manageRate: 15,
  profitRate: 10,
  taxRate: 9,
  province: '江苏省',
});
const provinceOptions = [
  '北京市',
  '天津市',
  '河北省',
  '山西省',
  '内蒙古自治区',
  '辽宁省',
  '吉林省',
  '黑龙江省',
  '上海市',
  '江苏省',
  '浙江省',
  '安徽省',
  '福建省',
  '江西省',
  '山东省',
  '河南省',
  '湖北省',
  '湖南省',
  '广东省',
  '广西壮族自治区',
  '海南省',
  '重庆市',
  '四川省',
  '贵州省',
  '云南省',
  '西藏自治区',
  '陕西省',
  '甘肃省',
  '青海省',
  '宁夏回族自治区',
  '新疆维吾尔自治区',
  '香港特别行政区',
  '澳门特别行政区',
  '台湾省',
];
const supportedCatalogs: Record<string, string[]> = {
  山东省: ['建筑工程', '安装工程', '市政工程', '矿山工程', '园林绿化工程'],
  江苏省: ['建筑工程'],
};
const catalogAvailable = computed(
  () => supportedCatalogs[form.province]?.includes(form.profession) ?? false,
);
const catalogHasQuota = computed(
  () =>
    form.profession === '建筑工程' &&
    (form.province === '山东省' || form.province === '江苏省'),
);
const catalogStatusText = computed(() =>
  !catalogAvailable.value
    ? `${form.province}${form.profession}清单 · 待补充`
    : catalogHasQuota.value
      ? `${form.province}${form.profession}清单定额 · 已配置`
      : `${form.province}${form.profession}清单 · 已配置，定额待补充`,
);
function provinceOptionSuffix(province: string) {
  return supportedCatalogs[province]?.length ? '' : '（待补充）';
}
const selectedFile = ref<File | null>(null),
  analyzing = ref(false),
  errorMessage = ref(''),
  result = ref<CostResult | null>(null);
const exporting = ref(false);
const showQuotaLibrary=ref(false),quotaLibraryLoading=ref(false),quotaLibraryError=ref('');
const quotaDatasets=ref<QuotaDataset[]>([]),selectedQuotaDatasetId=ref(0),quotaKeyword=ref('');
const quotaItems=ref<ProvincialQuotaItem[]>([]),selectedQuotaItem=ref<ProvincialQuotaItem|null>(null),quotaResources=ref<ProvincialQuotaResource[]>([]);
const quotaPagination=reactive({page:1,pageSize:20,total:0,pages:1});
const selectedQuotaDataset=computed(()=>quotaDatasets.value.find(item=>item.id===selectedQuotaDatasetId.value)||null);
const selectedQuotaProvince=computed(()=>selectedQuotaDataset.value?.province||'');
const quotaDatasetsForProvince=computed(()=>quotaDatasets.value.filter(item=>item.province===selectedQuotaProvince.value));
const quotaProvinceGroups=computed(()=>Array.from(new Set(quotaDatasets.value.map(item=>item.province))).map(name=>{
  const datasets=quotaDatasets.value.filter(item=>item.province===name);
  return {name,datasetCount:datasets.length,billCount:datasets.filter(item=>item.catalogType==='bill').reduce((sum,item)=>sum+item.itemCount,0),quotaCount:datasets.filter(item=>item.catalogType==='quota').reduce((sum,item)=>sum+item.itemCount,0)};
}));
const showPriceManager=ref(false),priceFile=ref<File|null>(null),previewingPrices=ref(false),submittingPrices=ref(false),pricePreview=ref<ResourcePriceRow[]>([]),priceWarnings=ref<string[]>([]),priceVersions=ref<ResourcePriceVersion[]>([]),priceReviewer=ref(''),priceMessage=ref(''),priceMessageType=ref<'success'|'error'|''>('');
const priceForm=reactive({province:'山东省',city:'',pricePeriod:new Date().toISOString().slice(0,7),sourceType:'official',sourceReference:'',taxBasis:'一般计税',createdBy:''});
const selectedPriceVersionId=ref(0),quotaVersion=ref(''),repricing=ref(false),repricingMessage=ref(''),repricingMessageType=ref<'success'|'error'|''>('');
const repricingAudit=ref<RepricingAudit|null>(null);
const approvedPriceVersions=computed(()=>priceVersions.value.filter(item=>item.status==='approved'&&item.province===form.province&&item.taxBasis===form.taxMode));
const consumptionFile=ref<File|null>(null),consumptionPreview=ref<QuotaConsumptionRow[]>([]),previewingConsumptions=ref(false),submittingConsumptions=ref(false),consumptionMessage=ref(''),consumptionMessageType=ref<'success'|'error'|''>('');
const consumptionForm=reactive({quotaVersion:'',sourceReference:''});
const showVersionDialog = ref(false),
  savingVersion = ref(false),
  versionMessage = ref(''),
  versionMessageType = ref<'success' | 'error' | ''>('');
const versionForm = reactive({
  projectName: '',
  sectionCode: '',
  bidRound: '1',
  scenarioType: 'baseline',
  createdBy: '',
  changeReason: '首次保存计价测算结果',
});
const progress = reactive({ percent: 0, stage: '准备任务', detail: '正在准备清单文件' });
const progressSteps = [
  { label: '读取清单文件', at: 8 },
  { label: '字段智能识别', at: 24 },
  { label: '加载定额数据库', at: 32 },
  { label: '本地清单与定额初筛', at: 40 },
  { label: 'AI全库检索扩展', at: 60 },
  { label: 'AI语义复核', at: 68 },
  { label: '汇总人材机成本', at: 83 },
  { label: '生成测算结果', at: 98 },
];
const aiStatus = reactive<AIConfigPublic>({
  enabled: false,
  configured: false,
  hasApiKey: false,
  baseUrl: '',
  provider: '',
  model: '',
  timeout: 45,
  matchLimit: 150,
  fallback: '',
});
const defaultAiModel = 'deepseek-flash';
const deepSeekBaseUrl = 'https://api.deepseek.com';
const aiForm = reactive({
  enabled: true,
  baseUrl: deepSeekBaseUrl,
  model: defaultAiModel,
  apiKey: '',
  timeout: 45,
  matchLimit: 150,
});
const aiModels = [
  {
    value: 'deepseek-flash',
    label: 'deepseek-flash',
    parameters: 'V4.1 Flash',
    context: '1M',
    deepThinking: true,
  },
  {
    value: 'deepseek-v4-pro',
    label: 'deepseek-v4-pro',
    parameters: 'V4 Pro',
    context: '1M',
    deepThinking: true,
  },
] as const;
const selectedAiModel = ref(defaultAiModel);
const showModelPicker = ref(false),
  modelDraft = ref(defaultAiModel);
const showAiConfig = ref(false),
  showApiKey = ref(false),
  testingConfig = ref(false),
  savingConfig = ref(false),
  configMessage = ref(''),
  configMessageType = ref<'success' | 'error' | ''>('');
const showItemEditor = ref(false),
  editItem = ref<CostItem | null>(null),
  editItemIndex = ref(-1),
  editReviewReasons = ref(''),
  editError = ref('');
const catalogLists = ref<CatalogList[]>([]),
  catalogQuotas = ref<CatalogQuota[]>([]),
  catalogContext = ref(''),
  catalogLoading = ref(false),
  listSearch = ref(''),
  quotaSearch = ref('');
const selectedQuotas = ref<CatalogQuota[]>([]),
  quotaCandidateCodes = ref<string[]>([]),
  quotaRemoveCodes = ref<string[]>([]);
const showListPicker = ref(false),
  showQuotaPicker = ref(false),
  listPickerCode = ref(''),
  quotaPickerSelections = ref<CatalogQuota[]>([]);
const commonUnits = [
  { value: 'm', label: '米（m）' },
  { value: 'km', label: '千米（km）' },
  { value: 'm²', label: '平方米（m²）' },
  { value: 'm³', label: '立方米（m³）' },
  { value: 'kg', label: '千克（kg）' },
  { value: 't', label: '吨（t）' },
  { value: '10m³', label: '10立方米（10m³）' },
  { value: '100m²', label: '100平方米（100m²）' },
  { value: '1000m²', label: '1000平方米（1000m²）' },
  { value: '10m', label: '10米（10m）' },
  { value: '100m', label: '100米（100m）' },
  { value: '个', label: '个' },
  { value: '套', label: '套' },
  { value: '台', label: '台' },
  { value: '组', label: '组' },
  { value: '项', label: '项' },
  { value: '樘', label: '樘' },
  { value: '榀', label: '榀' },
  { value: '块', label: '块' },
  { value: '根', label: '根' },
  { value: '处', label: '处' },
  { value: '工日', label: '工日' },
  { value: '台班', label: '台班' },
];
const filteredLists = computed(() =>
  filterCatalog(catalogLists.value, listSearch.value).slice(0, 200),
);
const filteredQuotas = computed(() =>
  filterCatalog(catalogQuotas.value, quotaSearch.value).slice(0, 200),
);
const quotaResourceRows = computed(() =>
  selectedQuotas.value
    .flatMap((quota) => [
      {
        quotaCode: quota.code,
        quotaName: quota.name,
        type: 'labour',
        label: '人工',
        amount: Number(quota.unitLabour || 0),
      },
      {
        quotaCode: quota.code,
        quotaName: quota.name,
        type: 'material',
        label: '材料',
        amount: Number(quota.unitMaterial || 0),
      },
      {
        quotaCode: quota.code,
        quotaName: quota.name,
        type: 'machine',
        label: '机械',
        amount: Number(quota.unitMachine || 0),
      },
    ])
    .filter((row) => row.amount !== 0),
);
const fieldMappings = computed(() =>
  (result.value?.parsing.sheets || []).flatMap((sheet) =>
    sheet.mappings.map((mapping) => ({ ...mapping, sourceName: sheet.sourceName })),
  ),
);
const unmappedFields = computed(() => [
  ...new Set(
    (result.value?.parsing.sheets || []).flatMap((sheet) =>
      sheet.unmappedHeaders.map((header) => `${sheet.sourceName}：${header}`),
    ),
  ),
]);
const breakdown: { key: SummaryKey; label: string }[] = [
  { key: 'labour', label: '人工费' },
  { key: 'material', label: '材料费' },
  { key: 'machine', label: '机械费' },
  { key: 'management', label: '管理费' },
  { key: 'profit', label: '利润' },
  { key: 'tax', label: '税金' },
];
async function loadAiStatus() {
  try {
    const response = await fetch('/api/cost/ai-config');
    if (!response.ok) throw new Error();
    Object.assign(aiStatus, await response.json());
    selectedAiModel.value = aiModels.some((item) => item.value === aiStatus.model)
      ? aiStatus.model
      : defaultAiModel;
  } catch {
    aiStatus.enabled = false;
  }
}
onMounted(()=>{void loadAiStatus();void loadPriceVersions()});
function openAiConfig() {
  Object.assign(aiForm, {
    enabled: aiStatus.enabled || !aiStatus.configured,
    baseUrl: deepSeekBaseUrl,
    model: selectedAiModel.value,
    apiKey: '',
    timeout: aiStatus.timeout || 45,
    matchLimit: aiStatus.matchLimit ?? 150,
  });
  configMessage.value = '';
  configMessageType.value = '';
  showApiKey.value = false;
  showAiConfig.value = true;
}
function openModelPicker() {
  modelDraft.value = selectedAiModel.value;
  showModelPicker.value = true;
}
async function confirmModelPicker() {
  selectedAiModel.value = modelDraft.value;
  showModelPicker.value = false;
  await changeAiModel();
}
async function postAiConfig(path: string) {
  const response = await fetch(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(aiForm),
  });
  const payload = (await response.json()) as {
    success?: boolean;
    message?: string;
  } & Partial<AIConfigPublic>;
  if (!response.ok || !payload.success) throw new Error(payload.message || '操作失败');
  return payload;
}
async function changeAiModel() {
  aiForm.model = selectedAiModel.value;
  if (!aiStatus.configured) {
    openAiConfig();
    return;
  }
  savingConfig.value = true;
  try {
    Object.assign(aiForm, {
      enabled: aiStatus.enabled,
      baseUrl: deepSeekBaseUrl,
      model: selectedAiModel.value,
      apiKey: '',
      timeout: aiStatus.timeout,
      matchLimit: aiStatus.matchLimit,
    });
    const payload = await postAiConfig('/api/cost/ai-config');
    Object.assign(aiStatus, payload);
  } catch {
    selectedAiModel.value = aiModels.some((item) => item.value === aiStatus.model)
      ? aiStatus.model
      : defaultAiModel;
  } finally {
    savingConfig.value = false;
  }
}
async function testAiConfig() {
  testingConfig.value = true;
  configMessage.value = '';
  aiForm.model = selectedAiModel.value;
  try {
    const payload = await postAiConfig('/api/cost/ai-config/test');
    configMessage.value = payload.message || '连接成功';
    configMessageType.value = 'success';
  } catch (e) {
    configMessage.value = e instanceof Error ? e.message : '连接测试失败';
    configMessageType.value = 'error';
  } finally {
    testingConfig.value = false;
  }
}
async function saveAiConfig() {
  savingConfig.value = true;
  configMessage.value = '';
  aiForm.model = selectedAiModel.value;
  try {
    const payload = await postAiConfig('/api/cost/ai-config');
    Object.assign(aiStatus, payload);
    aiForm.apiKey = '';
    configMessage.value = '配置已保存，下一次测算立即生效';
    configMessageType.value = 'success';
  } catch (e) {
    configMessage.value = e instanceof Error ? e.message : '配置保存失败';
    configMessageType.value = 'error';
  } finally {
    savingConfig.value = false;
  }
}
function selectFile(e: Event) {
  selectedFile.value = (e.target as HTMLInputElement).files?.[0] || null;
  result.value = null;
  repricingAudit.value = null;
  errorMessage.value = '';
}
function handleCatalogChange() {
  result.value = null;
  repricingAudit.value = null;
  catalogLists.value = [];
  catalogQuotas.value = [];
  errorMessage.value = catalogAvailable.value
    ? ''
    : `${form.province}${form.profession}清单库待补充，当前暂不能进行测算`;
}
function formatBytes(n: number) {
  return n >= 1048576 ? `${(n / 1048576).toFixed(2)} MB` : `${(n / 1024).toFixed(1)} KB`;
}
function money(n?: number) {
  return n == null
    ? '—'
    : Number(n).toLocaleString('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}
function encode(file: File) {
  return new Promise<string>((resolve, reject) => {
    const r = new FileReader();
    r.onload = () => resolve((typeof r.result === 'string' ? r.result : '').split(',')[1] || '');
    r.onerror = () => reject(new Error('文件读取失败'));
    r.readAsDataURL(file);
  });
}
function resourceTypeLabel(value:string){return ({labour:'人工',material:'材料',machine:'机械'} as Record<string,string>)[value]||value}
function sourceTypeLabel(value:string){return ({official:'官方信息价',supplier_quote:'供应商询价',purchase:'公司采购价',historical_cost:'历史实际成本',ai_suggestion:'AI建议',manual:'人工录入'} as Record<string,string>)[value]||value}
function statusLabel(value:string){return ({pending:'待审核',approved:'已通过',rejected:'已驳回'} as Record<string,string>)[value]||value}
async function openQuotaLibrary(){showQuotaLibrary.value=true;quotaLibraryError.value='';await loadQuotaDatasets()}
async function loadQuotaDatasets(){
  quotaLibraryLoading.value=true;quotaLibraryError.value='';
  try{
    const response=await fetch('/api/cost/quota-library/datasets');
    const payload=await response.json() as {success?:boolean;data?:QuotaDataset[];message?:string};
    if(!response.ok||!payload.success)throw new Error(payload.message||'省级定额库读取失败');
    quotaDatasets.value=payload.data||[];
    if(!quotaDatasets.value.some(item=>item.id===selectedQuotaDatasetId.value))selectedQuotaDatasetId.value=quotaDatasets.value[0]?.id||0;
    if(selectedQuotaDatasetId.value)await loadQuotaItems(1);else{quotaItems.value=[];quotaResources.value=[];selectedQuotaItem.value=null}
  }catch(error){quotaLibraryError.value=error instanceof Error?error.message:'省级定额库读取失败'}finally{quotaLibraryLoading.value=false}
}
async function selectQuotaDataset(id:number){selectedQuotaDatasetId.value=id;quotaKeyword.value='';selectedQuotaItem.value=null;quotaResources.value=[];await loadQuotaItems(1)}
async function changeQuotaDataset(event:Event){await selectQuotaDataset(Number((event.target as HTMLSelectElement).value))}
async function selectQuotaProvince(province:string){const dataset=quotaDatasets.value.find(item=>item.province===province);if(dataset)await selectQuotaDataset(dataset.id)}
async function searchQuotaItems(){await loadQuotaItems(1)}
async function loadQuotaItems(page=quotaPagination.page){
  if(!selectedQuotaDatasetId.value)return;
  quotaLibraryLoading.value=true;quotaLibraryError.value='';
  try{
    const query=new URLSearchParams({datasetId:String(selectedQuotaDatasetId.value),page:String(page),pageSize:String(quotaPagination.pageSize),keyword:quotaKeyword.value});
    const response=await fetch(`/api/cost/quota-library/items?${query}`);
    const payload=await response.json() as {success?:boolean;data?:ProvincialQuotaItem[];pagination?:typeof quotaPagination;message?:string};
    if(!response.ok||!payload.success)throw new Error(payload.message||'定额记录读取失败');
    quotaItems.value=payload.data||[];Object.assign(quotaPagination,payload.pagination||{page:1,pageSize:20,total:0,pages:1});
    selectedQuotaItem.value=null;quotaResources.value=[];
  }catch(error){quotaLibraryError.value=error instanceof Error?error.message:'定额记录读取失败'}finally{quotaLibraryLoading.value=false}
}
async function changeQuotaPage(offset:number){const page=Math.min(quotaPagination.pages,Math.max(1,quotaPagination.page+offset));if(page!==quotaPagination.page)await loadQuotaItems(page)}
async function loadQuotaResources(item:ProvincialQuotaItem){
  selectedQuotaItem.value=item;quotaResources.value=[];quotaLibraryError.value='';
  try{
    const response=await fetch(`/api/cost/quota-library/items/${item.id}/resources`);
    const payload=await response.json() as {success?:boolean;data?:{resources:ProvincialQuotaResource[]};message?:string};
    if(!response.ok||!payload.success)throw new Error(payload.message||'人材机消耗量读取失败');
    quotaResources.value=payload.data?.resources||[];
  }catch(error){quotaLibraryError.value=error instanceof Error?error.message:'人材机消耗量读取失败'}
}
async function openPriceManager(){priceForm.province=form.province;priceForm.taxBasis=form.taxMode;priceMessage.value='';priceMessageType.value='';showPriceManager.value=true;await loadPriceVersions()}
function selectPriceFile(event:Event){priceFile.value=(event.target as HTMLInputElement).files?.[0]||null;pricePreview.value=[];priceWarnings.value=[];priceMessage.value=''}
async function previewResourcePrices(){if(!priceFile.value||previewingPrices.value)return;previewingPrices.value=true;priceMessage.value='';try{const response=await fetch('/api/cost/resource-prices/preview',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({fileName:priceFile.value.name,fileBase64:await encode(priceFile.value)})});const payload=await response.json() as {success?:boolean;message?:string;data?:{resources:ResourcePriceRow[];warnings:string[]}};if(!response.ok||!payload.success||!payload.data)throw new Error(payload.message||'价格文件解析失败');pricePreview.value=payload.data.resources;priceWarnings.value=payload.data.warnings||[];priceMessage.value=`已识别 ${pricePreview.value.length} 条资源价格，请核对后提交审核`;priceMessageType.value='success'}catch(error){pricePreview.value=[];priceMessage.value=error instanceof Error?error.message:'价格文件解析失败';priceMessageType.value='error'}finally{previewingPrices.value=false}}
async function submitResourcePrices(){if(!pricePreview.value.length||submittingPrices.value)return;submittingPrices.value=true;priceMessage.value='';try{const response=await fetch('/api/cost/resource-price-versions',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({...priceForm,resources:pricePreview.value})});const payload=await response.json() as {success?:boolean;message?:string};if(!response.ok||!payload.success)throw new Error(payload.message||'价格版本提交失败');priceMessage.value=payload.message||'价格版本已提交审核';priceMessageType.value='success';pricePreview.value=[];priceFile.value=null;await loadPriceVersions()}catch(error){priceMessage.value=error instanceof Error?error.message:'价格版本提交失败';priceMessageType.value='error'}finally{submittingPrices.value=false}}
async function loadPriceVersions(){try{const query=new URLSearchParams({province:priceForm.province});const response=await fetch(`/api/cost/resource-price-versions?${query}`);const payload=await response.json() as {success?:boolean;data?:ResourcePriceVersion[];message?:string};if(!response.ok||!payload.success)throw new Error(payload.message||'价格版本加载失败');priceVersions.value=payload.data||[]}catch(error){priceMessage.value=error instanceof Error?error.message:'价格版本加载失败';priceMessageType.value='error'}}
async function reviewPriceVersion(id:number,approved:boolean){if(!priceReviewer.value){priceMessage.value='请先填写审核人';priceMessageType.value='error';return}try{const response=await fetch(`/api/cost/resource-price-versions/${id}/review`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({approved,reviewer:priceReviewer.value,comment:approved?'审核通过':'审核驳回'})});const payload=await response.json() as {success?:boolean;message?:string};if(!response.ok||!payload.success)throw new Error(payload.message||'审核操作失败');priceMessage.value=approved?'价格版本已审核通过':'价格版本已驳回';priceMessageType.value='success';await loadPriceVersions()}catch(error){priceMessage.value=error instanceof Error?error.message:'审核操作失败';priceMessageType.value='error'}}
function selectConsumptionFile(event:Event){consumptionFile.value=(event.target as HTMLInputElement).files?.[0]||null;consumptionPreview.value=[];consumptionMessage.value=''}
async function previewConsumptions(){if(!consumptionFile.value||previewingConsumptions.value)return;previewingConsumptions.value=true;consumptionMessage.value='';try{const response=await fetch('/api/cost/quota-consumptions/preview',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({fileName:consumptionFile.value.name,fileBase64:await encode(consumptionFile.value)})});const payload=await response.json() as {success?:boolean;message?:string;data?:{consumptions:QuotaConsumptionRow[];warnings:string[]}};if(!response.ok||!payload.success||!payload.data)throw new Error(payload.message||'消耗量文件解析失败');consumptionPreview.value=payload.data.consumptions;consumptionMessage.value=`已识别 ${consumptionPreview.value.length} 条消耗量，确认定额版本和来源后导入`;consumptionMessageType.value='success'}catch(error){consumptionPreview.value=[];consumptionMessage.value=error instanceof Error?error.message:'消耗量文件解析失败';consumptionMessageType.value='error'}finally{previewingConsumptions.value=false}}
async function submitConsumptions(){if(!consumptionPreview.value.length||submittingConsumptions.value)return;if(!consumptionForm.quotaVersion||!consumptionForm.sourceReference){consumptionMessage.value='定额版本和来源依据不能为空';consumptionMessageType.value='error';return}submittingConsumptions.value=true;try{const response=await fetch('/api/cost/quota-consumptions',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({province:form.province,profession:form.profession,...consumptionForm,consumptions:consumptionPreview.value})});const payload=await response.json() as {success?:boolean;message?:string};if(!response.ok||!payload.success)throw new Error(payload.message||'消耗量导入失败');quotaVersion.value=consumptionForm.quotaVersion;consumptionMessage.value=payload.message||'消耗量导入成功';consumptionMessageType.value='success';consumptionPreview.value=[];consumptionFile.value=null}catch(error){consumptionMessage.value=error instanceof Error?error.message:'消耗量导入失败';consumptionMessageType.value='error'}finally{submittingConsumptions.value=false}}
async function repriceResult(){
  if(!result.value||!selectedPriceVersionId.value||repricing.value)return;
  repricing.value=true;repricingMessage.value='';
  const originalTotal=Number(result.value.summary.total||0);
  try{
    const response=await fetch('/api/cost/reprice',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({priceVersionId:selectedPriceVersionId.value,province:form.province,profession:form.profession,quotaVersion:quotaVersion.value,taxBasis:form.taxMode,rates:{manageRate:form.manageRate,profitRate:form.profitRate,taxRate:form.taxRate},items:result.value.items})});
    const payload=await response.json() as {success?:boolean;message?:string;data?:{items:CostItem[];summary:Record<string,number>;issues:RepricingIssue[];repricedCount:number;totalCount:number;priceVersion:{version:number;pricePeriod:string;sourceReference:string}}};
    if(!response.ok||!payload.success||!payload.data)throw new Error(payload.message||'重计价失败');
    result.value.items=payload.data.items;Object.assign(result.value.summary,payload.data.summary);
    result.value.quotes={breakEven:result.value.summary.total,regular:result.value.summary.total*1.05,competitive:result.value.summary.total*1.02};
    result.value.sensitivity=[-10,-5,0,5,10].map(change=>({change,total:result.value!.summary.total+result.value!.summary.material*change/100}));
    const currentTotal=Number(result.value.summary.total||0),delta=currentTotal-originalTotal;
    repricingAudit.value={priceVersionId:selectedPriceVersionId.value,pricePeriod:payload.data.priceVersion.pricePeriod,version:payload.data.priceVersion.version,sourceReference:payload.data.priceVersion.sourceReference,quotaVersion:quotaVersion.value,originalTotal,currentTotal,delta,changeRate:originalTotal?delta/originalTotal*100:0,repricedCount:payload.data.repricedCount,totalCount:payload.data.totalCount,issues:payload.data.issues};
    repricingMessage.value=`已按${payload.data.priceVersion.pricePeriod} V${payload.data.priceVersion.version}重计价：${payload.data.repricedCount}/${payload.data.totalCount}项成功，${payload.data.issues.length}项问题待复核`;
    repricingMessageType.value=payload.data.issues.length?'error':'success';
  }catch(error){repricingMessage.value=error instanceof Error?error.message:'重计价失败';repricingMessageType.value='error'}finally{repricing.value=false}
}
async function analyze() {
  if (!selectedFile.value) return;
  if (!catalogAvailable.value) {
    errorMessage.value = `${form.province}${form.profession}清单库待补充，当前暂不能进行测算`;
    return;
  }
  if (selectedFile.value.size > 10485760) {
    errorMessage.value = '文件超过10MB，请拆分后上传';
    return;
  }
  analyzing.value = true;
  errorMessage.value = '';
  Object.assign(progress, { percent: 2, stage: '准备任务', detail: '正在读取并上传清单文件' });
  try {
    const response = await fetch('/api/cost/analyze-stream', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'application/x-ndjson' },
      body: JSON.stringify({
        ...form,
        fileName: selectedFile.value.name,
        fileBase64: await encode(selectedFile.value),
      }),
    });
    const contentType = response.headers.get('content-type') || '';
    if (contentType.includes('text/html'))
      throw new Error('后台服务仍是旧版本，请停止当前服务并重新运行 npm run serve:lan');
    if (!response.ok || !response.body) throw new Error('无法启动成本测算任务');
    const reader = response.body.getReader(),
      decoder = new TextDecoder();
    let buffer = '',
      completed = false;
    while (true) {
      const { value, done } = await reader.read();
      buffer += decoder.decode(value || new Uint8Array(), { stream: !done });
      const lines = buffer.split(/\r?\n/);
      buffer = lines.pop() || '';
      for (const line of lines) {
        if (!line.trim()) continue;
        let message: {
          type: string;
          percent?: number;
          stage?: string;
          detail?: string;
          data?: CostResult;
          message?: string;
        };
        try {
          message = JSON.parse(line) as typeof message;
        } catch {
          throw new Error('后台返回的数据格式不正确，请重新启动软件服务后再试');
        }
        if (message.type === 'progress')
          Object.assign(progress, {
            percent: message.percent ?? progress.percent,
            stage: message.stage || progress.stage,
            detail: message.detail || '',
          });
        else if (message.type === 'result' && message.data) {
          result.value = message.data;
          Object.assign(progress, {
            percent: 100,
            stage: '测算完成',
            detail: `已完成 ${message.data.items.length} 条清单的匹配与计价`,
          });
          completed = true;
        } else if (message.type === 'error') throw new Error(message.message || '成本测算失败');
      }
      if (done) break;
    }
    if (!completed) throw new Error('测算任务未返回结果');
  } catch (e) {
    errorMessage.value = e instanceof Error ? e.message : '成本测算失败';
    result.value = null;
  } finally {
    analyzing.value = false;
  }
}
function barHeight(value: number) {
  if (!result.value) return 0;
  const a = result.value.sensitivity.map((x) => x.total),
    min = Math.min(...a) * 0.96,
    max = Math.max(...a);
  return 20 + ((value - min) / Math.max(1, max - min)) * 75;
}
function cloneItem(item: CostItem): CostItem {
  return JSON.parse(JSON.stringify(item)) as CostItem;
}
function filterCatalog<T extends { code: string; name: string; chapter?: string }>(
  entries: T[],
  query: string,
) {
  const keyword = query.trim().toLowerCase();
  if (!keyword) return entries;
  return entries.filter((entry) =>
    `${entry.code} ${entry.name} ${entry.chapter || ''}`.toLowerCase().includes(keyword),
  );
}
function hydrateSelectedQuotas() {
  if (!editItem.value) return;
  if (editItem.value.quotaSelections?.length) {
    selectedQuotas.value = editItem.value.quotaSelections.map((entry) => ({ ...entry }));
    return;
  }
  selectedQuotas.value = editItem.value.quotaCode
    .split('；')
    .map((code) => catalogQuotas.value.find((entry) => entry.code === code.trim()))
    .filter((entry): entry is CatalogQuota => Boolean(entry));
  if (!selectedQuotas.value.length && editItem.value.quotaCode) {
    selectedQuotas.value = [
      {
        code: editItem.value.quotaCode,
        name: editItem.value.quotaName,
        unit: editItem.value.unit,
        chapter: '',
        unitLabour: editItem.value.unitLabour,
        unitMaterial: editItem.value.unitMaterial,
        unitMachine: editItem.value.unitMachine,
      },
    ];
  }
}
async function loadCatalog() {
  const context = `${form.province}|${form.profession}|${form.taxMode}`;
  if (catalogLists.value.length && catalogQuotas.value.length && catalogContext.value === context) {
    hydrateSelectedQuotas();
    return;
  }
  if (catalogLoading.value) return;
  catalogLoading.value = true;
  try {
    const response = await fetch('/api/cost/analyze', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        action: 'catalog',
        province: form.province,
        profession: form.profession,
        taxMode: form.taxMode,
      }),
    });
    const payload = (await response.json()) as {
      success?: boolean;
      data?: { lists: CatalogList[]; quotas: CatalogQuota[] };
      message?: string;
    };
    if (!response.ok || !payload.success || !payload.data)
      throw new Error(payload.message || '清单库加载失败');
    catalogLists.value = payload.data.lists;
    catalogQuotas.value = payload.data.quotas;
    catalogContext.value = context;
    hydrateSelectedQuotas();
  } catch (e) {
    editError.value = e instanceof Error ? e.message : '清单库加载失败';
  } finally {
    catalogLoading.value = false;
  }
}
function openItemEditor(item: CostItem, index: number) {
  editItem.value = cloneItem(item);
  editItemIndex.value = index;
  editReviewReasons.value = item.reviewReasons.join('\n');
  editError.value = '';
  listSearch.value = '';
  quotaSearch.value = '';
  selectedQuotas.value = [];
  quotaCandidateCodes.value = [];
  quotaRemoveCodes.value = [];
  showItemEditor.value = true;
  void loadCatalog();
}
function openListPicker() {
  listPickerCode.value = editItem.value?.listCode || '';
  listSearch.value = '';
  showListPicker.value = true;
}
function confirmListPicker() {
  if (!editItem.value || !listPickerCode.value) return;
  const entry = catalogLists.value.find((item) => item.code === listPickerCode.value);
  if (!entry) return;
  editItem.value.listCode = entry.code;
  editItem.value.listName = entry.name;
  if (!editItem.value.unit && entry.unit) editItem.value.unit = entry.unit;
  showListPicker.value = false;
}
async function openQuotaPicker() {
  await loadCatalog();
  if (!catalogQuotas.value.length) {
    editError.value = '当前省份尚未读取到可选定额，请检查省级定额数据库连接';
    return;
  }
  quotaPickerSelections.value = selectedQuotas.value.map((entry) => ({ ...entry }));
  quotaCandidateCodes.value = [];
  quotaRemoveCodes.value = [];
  quotaSearch.value = '';
  showQuotaPicker.value = true;
}
function addPickerQuotas() {
  for (const code of quotaCandidateCodes.value) {
    const entry = catalogQuotas.value.find((item) => item.code === code);
    if (entry && !quotaPickerSelections.value.some((item) => item.code === code))
      quotaPickerSelections.value.push({ ...entry });
  }
  quotaCandidateCodes.value = [];
}
function toggleQuotaRemoval(code: string) {
  quotaRemoveCodes.value = quotaRemoveCodes.value.includes(code)
    ? quotaRemoveCodes.value.filter((item) => item !== code)
    : [...quotaRemoveCodes.value, code];
}
function removePickerQuotas() {
  quotaPickerSelections.value = quotaPickerSelections.value.filter(
    (entry) => !quotaRemoveCodes.value.includes(entry.code),
  );
  quotaRemoveCodes.value = [];
}
function confirmQuotaPicker() {
  selectedQuotas.value = quotaPickerSelections.value.map((entry) => ({ ...entry }));
  showQuotaPicker.value = false;
}
function recalculateResult() {
  if (!result.value) return;
  const summary = result.value.summary;
  summary.labour = result.value.items.reduce(
    (s, i) => s + Number(i.unitLabour || 0) * Number(i.quantity || 0),
    0,
  );
  summary.material = result.value.items.reduce(
    (s, i) => s + Number(i.unitMaterial || 0) * Number(i.quantity || 0),
    0,
  );
  summary.machine = result.value.items.reduce(
    (s, i) => s + Number(i.unitMachine || 0) * Number(i.quantity || 0),
    0,
  );
  summary.management =
    ((summary.labour + summary.material + summary.machine) * form.manageRate) / 100;
  summary.profit =
    ((summary.labour + summary.material + summary.machine + summary.management) * form.profitRate) /
    100;
  summary.tax =
    ((summary.labour + summary.material + summary.machine + summary.management + summary.profit) *
      form.taxRate) /
    100;
  summary.total =
    summary.labour +
    summary.material +
    summary.machine +
    summary.management +
    summary.profit +
    summary.tax;
  summary.matched = result.value.items.filter((i) => i.status === '已匹配').length;
  summary.review = result.value.items.length - summary.matched;
  result.value.quotes = {
    breakEven: summary.total,
    regular: summary.total * 1.05,
    competitive: summary.total * 1.02,
  };
}
function saveItemEdit() {
  if (!result.value || !editItem.value || editItemIndex.value < 0) return;
  if (selectedQuotas.value.length) {
    editItem.value.quotaSelections = selectedQuotas.value.map((entry) => ({ ...entry }));
    editItem.value.quotaCode = selectedQuotas.value.map((entry) => entry.code).join('；');
    editItem.value.quotaName = selectedQuotas.value.map((entry) => entry.name).join('；');
    editItem.value.unitLabour = selectedQuotas.value.reduce(
      (sum, entry) => sum + Number(entry.unitLabour || 0),
      0,
    );
    editItem.value.unitMaterial = selectedQuotas.value.reduce(
      (sum, entry) => sum + Number(entry.unitMaterial || 0),
      0,
    );
    editItem.value.unitMachine = selectedQuotas.value.reduce(
      (sum, entry) => sum + Number(entry.unitMachine || 0),
      0,
    );
    editItem.value.quotaConfidence = 100;
    editItem.value.quotaStatus = '已匹配';
  } else {
    editItem.value.quotaSelections = [];
    editItem.value.quotaCode = '';
    editItem.value.quotaName = '';
    editItem.value.unitLabour = 0;
    editItem.value.unitMaterial = 0;
    editItem.value.unitMachine = 0;
    editItem.value.quotaConfidence = 0;
    editItem.value.quotaStatus = '未匹配';
  }
  const listMatched = Boolean(editItem.value.listCode);
  const quotaMatched = Boolean(editItem.value.quotaCode);
  editItem.value.listConfidence = listMatched ? Math.max(72, Number(editItem.value.listConfidence || 0)) : 0;
  editItem.value.listStatus = listMatched ? '已匹配' : '待复核';
  editItem.value.confidence = quotaMatched
    ? Math.min(Number(editItem.value.listConfidence || 0), Number(editItem.value.quotaConfidence || 0))
    : 0;
  editItem.value.status = listMatched && quotaMatched ? '已匹配' : '待复核';
  editItem.value.reviewReasons = listMatched && quotaMatched ? [] : [!listMatched ? '未匹配清单' : '未匹配定额'];
  editItem.value.quantityRecognized = Number.isFinite(Number(editItem.value.quantity));
  editItem.value.subtotal =
    (Number(editItem.value.unitLabour || 0) +
      Number(editItem.value.unitMaterial || 0) +
      Number(editItem.value.unitMachine || 0)) *
    Number(editItem.value.quantity || 0);
  result.value.items.splice(editItemIndex.value, 1, cloneItem(editItem.value));
  recalculateResult();
  showItemEditor.value = false;
}
async function exportReport() {
  if (!result.value || exporting.value) return;
  exporting.value = true;
  errorMessage.value = '';
  try {
    const response = await fetch('/api/cost/export', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        result: result.value,
        manageRate: form.manageRate,
        profitRate: form.profitRate,
        taxRate: form.taxRate,
      }),
    });
    if (!response.ok) {
      let message = '报表生成失败';
      try {
        const payload = (await response.json()) as { message?: string };
        message = payload.message || message;
      } catch {
        /* 响应可能不是 JSON */
      }
      throw new Error(message);
    }
    const url = URL.createObjectURL(await response.blob()),
      a = document.createElement('a');
    a.href = url;
    a.download = `工程量清单与计价表-${new Date().toISOString().slice(0, 10)}.xlsx`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  } catch (e) {
    errorMessage.value = e instanceof Error ? e.message : '报表生成失败';
  } finally {
    exporting.value = false;
  }
}
function openVersionDialog() {
  versionMessage.value = '';
  versionMessageType.value = '';
  if (!versionForm.projectName && selectedFile.value)
    versionForm.projectName = selectedFile.value.name.replace(/\.[^.]+$/, '');
  showVersionDialog.value = true;
}
async function saveEstimateVersion() {
  if (!result.value || savingVersion.value) return;
  savingVersion.value = true;
  versionMessage.value = '';
  try {
    const response = await fetch('/api/cost/versions', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        ...versionForm,
        province: form.province,
        profession: form.profession,
        taxBasis: form.taxMode,
        sourceFileName: selectedFile.value?.name || result.value.source,
        aiModel: result.value.ai.model,
        rates: { manageRate: form.manageRate, profitRate: form.profitRate, taxRate: form.taxRate },
        savedContext: {
          catalog: result.value.catalog,
          ai: result.value.ai,
          limitations: result.value.limitations,
          repricing: repricingAudit.value,
        },
        result: result.value,
      }),
    });
    const payload = (await response.json()) as {
      success?: boolean;
      message?: string;
      version?: number;
    };
    if (!response.ok || !payload.success) throw new Error(payload.message || '计价版本保存失败');
    versionMessage.value = payload.message || `已保存版本 V${payload.version}`;
    versionMessageType.value = 'success';
    versionForm.changeReason = '基于上一版本形成新的计价测算结果';
  } catch (e) {
    versionMessage.value = e instanceof Error ? e.message : '计价版本保存失败';
    versionMessageType.value = 'error';
  } finally {
    savingVersion.value = false;
  }
}
</script>

<style scoped lang="scss">
.ai-config-modal {
  pointer-events: auto;
}
.repricing-toolbar {
  display: grid;
  grid-template-columns: minmax(220px, 1fr) minmax(190px, 0.8fr) auto minmax(220px, 1.2fr);
  gap: 10px;
  align-items: end;
  padding: 12px 16px;
  border-top: 1px solid rgb(50 126 180 / 35%);
  border-bottom: 1px solid rgb(50 126 180 / 35%);
  background: rgb(5 35 72 / 52%);
}
.repricing-toolbar label { display: grid; gap: 5px; color: #7198b9; font-size: 10px; }
.repricing-toolbar select,
.repricing-toolbar input { height: 32px; padding: 0 9px; color: #d9f3ff; background: #061f42; border: 1px solid #235f8b; }
.repricing-toolbar button { height: 32px; padding: 0 14px; color: #fff; background: #1976c9; border: 1px solid #4eb9ef; cursor: pointer; }
.repricing-toolbar button:disabled { opacity: .45; cursor: not-allowed; }
.repricing-toolbar p { margin: 0; padding: 6px 9px; color: #58e0b7; font-size: 10px; line-height: 1.5; }
.repricing-toolbar p.error { color: #ffc169; }
.repricing-audit { display: grid; grid-template-columns: repeat(4,minmax(120px,1fr)); gap: 1px; padding: 1px; background: rgb(44 112 164 / 32%); }
.repricing-audit article { display: grid; gap: 4px; padding: 10px 14px; background: #0a2855; }
.repricing-audit article span { color: #769cbb; font-size: 9px; }
.repricing-audit article strong { color: #70e0ff; font-size: 15px; }
.repricing-audit article.negative strong { color: #58e0b7; }
.repricing-audit details { grid-column: 1/-1; padding: 9px 14px; color: #ffc169; background: #092348; font-size: 10px; }
.repricing-audit summary { cursor: pointer; }
.repricing-audit ul { display: grid; gap: 6px; max-height: 160px; margin: 10px 0 0; padding: 0; overflow: auto; list-style: none; }
.repricing-audit li { display: flex; gap: 12px; padding: 6px 8px; color: #aac8df; background: rgb(255 178 70 / 7%); }
.repricing-audit li b { min-width: 160px; color: #d9efff; }
.consumption-import { margin-top: 20px; padding-top: 18px; border-top: 1px solid rgb(55 132 187 / 38%); }
.consumption-import > p { margin: -3px 0 12px; color: #789bb7; font-size: 10px; }
.status-pill.offline {
  color: #ffbd66;
  border-color: rgb(255 181 72/35%);
}
.ai-config-trigger {
  display: flex;
  gap: 7px;
  align-items: center;
  cursor: pointer;
}
.ai-config-trigger:hover {
  color: #fff;
  border-color: #48cdf5;
  background: rgb(18 102 156/22%);
}
.engine-strip {
  display: grid;
  grid-template-columns: minmax(250px, 1fr) 28px minmax(260px, 1fr) minmax(300px, 1.5fr);
  gap: 12px;
  align-items: center;
  margin: 0 0 16px;
  padding: 12px 16px;
  background: rgb(67 48 12/18%);
  border: 1px solid rgb(226 161 53/25%);
}
.engine-strip.active {
  background: rgb(5 83 91/18%);
  border-color: rgb(43 213 192/25%);
}
.engine-strip > div {
  display: grid;
  grid-template-columns: 28px 1fr;
  column-gap: 6px;
  align-items: center;
}
.engine-strip > div > .q-icon {
  grid-row: 1/3;
  color: #43cef4;
  font-size: 22px;
}
.engine-strip span {
  color: #7198b9;
  font-size: 9px;
}
.engine-strip strong {
  color: #d1ecff;
  font-size: 11px;
}
.engine-strip > p {
  margin: 0;
  color: #829fba;
  font-size: 10px;
  line-height: 1.7;
}
.engine-strip > .q-icon {
  color: #4d789c;
}
.engine-model-control select {
  min-width: 0;
  height: 28px;
  padding: 0 26px 0 7px;
  color: #d9f3ff;
  background: #08284b;
  border: 1px solid #1c5c84;
  border-radius: 2px;
  font-size: 11px;
  cursor: pointer;
  outline: none;
}
.engine-model-control select:hover,
.engine-model-control select:focus {
  border-color: #42c9ee;
}
.engine-model-control select:disabled {
  opacity: 0.6;
  cursor: wait;
}
.ai-config-modal {
  width: min(720px, 92vw);
  max-height: 90vh;
  overflow: auto;
  color: #d7eeff;
  background: #071e43;
  border: 1px solid #2471aa;
  box-shadow: 0 22px 80px rgb(0 0 0/55%);
}
.ai-config-modal header {
  display: flex;
  padding: 22px 24px;
  align-items: flex-start;
  justify-content: space-between;
  background: linear-gradient(120deg, #0b3970, #092653);
  border-bottom: 1px solid #1c5685;
}
.ai-config-modal header span {
  color: #49c9f4;
  font-size: 9px;
  letter-spacing: 2px;
}
.ai-config-modal h2 {
  margin: 5px 0;
  color: #fff;
  font-size: 22px;
}
.ai-config-modal header p {
  margin: 0;
  color: #7fa4c3;
  font-size: 10px;
}
.ai-config-modal header button {
  color: #7fa9c9;
  background: none;
  border: 0;
  font-size: 20px;
}
.config-state {
  display: flex;
  gap: 12px;
  margin: 18px 24px 0;
  padding: 13px;
  color: #ffc063;
  background: rgb(151 91 17/16%);
  border: 1px solid rgb(255 186 80/24%);
}
.config-state.online {
  color: #40ddb3;
  background: rgb(18 145 111/13%);
  border-color: rgb(43 221 173/25%);
}
.config-state > .q-icon {
  font-size: 24px;
}
.config-state div {
  display: grid;
  gap: 3px;
}
.config-state strong {
  color: #d9efff;
  font-size: 12px;
}
.config-state span {
  color: #7d9fbd;
  font-size: 9px;
}
.switch-row {
  display: flex;
  gap: 10px;
  margin: 15px 24px;
  padding: 12px;
  background: #082751;
  border: 1px solid #184e7b;
}
.switch-row input {
  accent-color: #1bcfa6;
}
.switch-row span {
  display: grid;
}
.switch-row strong {
  font-size: 11px;
}
.switch-row small {
  color: #6e95b6;
  font-size: 9px;
}
.config-fields {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 14px;
  padding: 0 24px;
}
.config-fields label {
  display: grid;
  gap: 6px;
}
.config-fields label.wide {
  grid-column: 1/-1;
}
.config-fields label > span {
  color: #86abc9;
  font-size: 10px;
}
.config-fields input,
.config-fields select {
  width: 100%;
  height: 40px;
  padding: 0 11px;
  color: #e0f2ff;
  background: #051a39;
  border: 1px solid #205886;
  border-radius: 3px;
  outline: none;
}
.config-fields input:focus,
.config-fields select:focus {
  border-color: #39c9f2;
  box-shadow: 0 0 0 2px rgb(49 190 233/10%);
}
.config-fields small {
  color: #6388a7;
  font-size: 9px;
}
.secret-input {
  display: flex;
}
.secret-input input {
  border-radius: 3px 0 0 3px;
}
.secret-input button {
  width: 42px;
  color: #7fb1d1;
  background: #0b315e;
  border: 1px solid #205886;
  border-left: 0;
}
.config-message {
  margin: 16px 24px 0;
  padding: 10px 12px;
  font-size: 10px;
}
.config-message.success {
  color: #43e0b5;
  background: rgb(19 155 116/13%);
  border: 1px solid rgb(39 219 168/25%);
}
.config-message.error {
  color: #ff8a9e;
  background: rgb(165 25 60/14%);
  border: 1px solid rgb(255 85 119/25%);
}
.ai-config-modal footer {
  display: grid;
  grid-template-columns: auto 1fr auto auto;
  gap: 10px;
  margin-top: 18px;
  padding: 16px 24px;
  background: #061a39;
  border-top: 1px solid #17476f;
}
.ai-config-modal footer button {
  height: 36px;
  padding: 0 14px;
  border-radius: 3px;
}
.ai-config-modal footer .secondary {
  color: #8cc5e7;
  background: #092b54;
  border: 1px solid #225d88;
}
.ai-config-modal footer .primary {
  color: #fff;
  background: linear-gradient(90deg, #087fc7, #12a9db);
  border: 1px solid #30bceb;
}
.ai-config-modal footer button:disabled {
  opacity: 0.55;
}
.cost-page {
  padding-bottom: 28px;
}
.controls {
  display: grid;
  grid-template-columns: repeat(5, minmax(105px, 1fr)) minmax(150px, 1.2fr);
  gap: 12px;
  align-items: end;
  margin-bottom: 16px;
  padding: 16px;
}
.controls label {
  display: grid;
  gap: 7px;
}
.controls span {
  color: #82a7c9;
  font-size: 11px;
}
.controls select,
.controls input {
  height: 38px;
  padding: 0 10px;
  color: #d9efff;
  background: #071f48;
  border: 1px solid #1f5585;
  border-radius: 4px;
}
.controls button {
  height: 38px;
  color: #fff;
  background: linear-gradient(90deg, #087bc6, #11a9df);
  border: 1px solid #24b9f0;
  border-radius: 4px;
}
.controls button:disabled {
  opacity: 0.5;
}
.analysis-progress {
  margin: -2px 0 16px;
  padding: 14px 16px;
  background: linear-gradient(90deg, rgb(5 74 111/42%), rgb(6 38 82/70%));
  border: 1px solid rgb(54 191 231/38%);
}
.progress-copy,
.progress-copy > div {
  display: flex;
  align-items: center;
}
.progress-copy {
  justify-content: space-between;
}
.progress-copy > div {
  gap: 8px;
}
.progress-copy .q-icon {
  color: #42daf2;
  font-size: 20px;
}
.progress-copy strong {
  color: #e6f7ff;
  font-size: 13px;
}
.progress-copy span {
  color: #8bb2cd;
  font-size: 11px;
}
.progress-copy b {
  color: #48dcf6;
  font-size: 17px;
}
.progress-track {
  height: 8px;
  margin: 11px 0;
  background: #061b3c;
  border: 1px solid #174e79;
  overflow: hidden;
}
.progress-track i {
  display: block;
  height: 100%;
  background: linear-gradient(90deg, #087bd0, #25d5ea, #38e1ac);
  box-shadow: 0 0 14px rgb(43 215 238/65%);
  transition: width 0.35s ease;
}
.progress-steps {
  display: flex;
  gap: 16px;
  flex-wrap: wrap;
}
.progress-steps span {
  display: flex;
  gap: 4px;
  align-items: center;
  color: #557d9e;
  font-size: 10px;
}
.progress-steps span.done {
  color: #68b9d5;
}
.progress-steps span.active {
  color: #4ce1b6;
}
.cost-layout {
  display: grid;
  grid-template-columns: minmax(270px, 30%) 1fr;
  gap: 16px;
}
.upload-panel {
  min-height: 555px;
}
.panel-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.upload-zone {
  display: grid;
  margin: 18px;
  padding: 28px 15px;
  justify-items: center;
  gap: 8px;
  color: #69ccff;
  background: rgb(4 29 66/38%);
  border: 1px dashed rgb(76 181 248/32%);
  border-radius: 5px;
  cursor: pointer;
}
.upload-zone.ready {
  color: #35e1af;
  border-color: #20b991;
}
.upload-zone input {
  display: none;
}
.upload-zone strong {
  color: #cfeaff;
  font-size: 13px;
}
.upload-zone span {
  color: #668eaf;
  font-size: 10px;
}
.error-message {
  margin: 0 18px 14px;
  padding: 10px;
  color: #ff879d;
  background: rgb(130 22 51/20%);
  border: 1px solid rgb(255 73 112/25%);
  font-size: 11px;
}
.source-note {
  display: grid;
  margin: 0 18px;
  padding: 14px;
  gap: 7px;
  background: #071f47;
  border: 1px solid #164b79;
}
.source-note strong {
  color: #9fdcff;
  font-size: 11px;
}
.source-note span,
.source-note small {
  color: #6e96b7;
  font-size: 10px;
}
.parse-warnings {
  display: grid;
  gap: 5px;
  margin: 10px 18px;
  padding: 10px;
  color: #ffca73;
  background: rgb(158 95 16/15%);
  border-left: 2px solid #e7a63d;
  font-size: 10px;
}
.mini-summary {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 10px;
  margin: 14px 18px;
}
.mini-summary article {
  padding: 13px;
  background: #082550;
  border: 1px solid #164c7c;
}
.mini-summary span {
  display: block;
  color: #7195b6;
  font-size: 10px;
}
.mini-summary strong {
  display: block;
  color: #43e2b5;
  font-size: 24px;
}
.mini-summary .warning {
  color: #ffbd5a;
}
.cost-main {
  display: grid;
  gap: 16px;
}
.text-action {
  color: #58cfff;
  background: none;
  border: 0;
}
.quote-grid {
  display: grid;
  grid-template-columns: 1.35fr repeat(3, 1fr);
  gap: 10px;
  padding: 16px;
}
.total-card,
.quote-card {
  display: flex;
  min-height: 145px;
  padding: 18px;
  flex-direction: column;
  justify-content: center;
  background: rgb(5 29 67/38%);
  border: 1px solid rgb(71 159 234/20%);
}
.quote-card {
  justify-content: space-between;
}
.total-card > span,
.quote-card > span {
  color: #91afcb;
  font-size: 11px;
}
.total-card strong,
.quote-card strong {
  margin: 11px 0;
  color: #fff;
  font-size: 25px;
  font-weight: 500;
}
.total-card small,
.quote-card small {
  color: #abc9e5;
  font-size: 10px;
}
.total-card em,
.quote-card em {
  color: #6084a4;
  font-size: 9px;
  font-style: normal;
}
.cyan {
  background: linear-gradient(145deg, rgb(7 120 151/56%), rgb(5 53 93/55%));
}
.blue {
  background: linear-gradient(145deg, rgb(28 75 157/57%), rgb(5 45 91/54%));
}
.bright {
  background: linear-gradient(145deg, rgb(17 93 196/64%), rgb(7 47 106/58%));
}
.breakdown {
  display: grid;
  grid-template-columns: repeat(6, 1fr);
  gap: 1px;
  margin: 0 16px 16px;
  background: #164a78;
}
.breakdown article {
  padding: 12px;
  background: #082650;
}
.breakdown span,
.breakdown small {
  display: block;
  color: #7298b9;
  font-size: 9px;
}
.breakdown strong {
  color: #cce9ff;
  font-size: 12px;
}
.chart-panel {
  min-height: 210px;
}
.sensitivity {
  display: flex;
  height: 165px;
  padding: 18px 30px 14px;
  align-items: flex-end;
  justify-content: space-around;
  background: repeating-linear-gradient(to bottom, transparent 0 31px, rgb(70 141 208/12%) 32px);
}
.sensitivity article {
  display: grid;
  width: 17%;
  height: 100%;
  grid-template-rows: 22px 1fr 18px;
  justify-items: center;
  align-items: end;
}
.sensitivity strong {
  color: #8eb7d7;
  font-size: 9px;
}
.sensitivity i {
  width: 34px;
  min-height: 12%;
  background: linear-gradient(to top, #176bd4, #30dbef);
}
.sensitivity span {
  color: #76a0c2;
  font-size: 10px;
}
.chart-empty {
  display: grid;
  height: 165px;
  place-items: center;
  color: #5f84a4;
  font-size: 11px;
}
.mapping-panel,
.detail-panel {
  margin-top: 16px;
}
.mapping-help {
  margin: 0;
  padding: 0 18px 12px;
  color: #7498b7;
  font-size: 10px;
}
.mapping-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(310px, 1fr));
  gap: 8px;
  padding: 0 16px 16px;
}
.mapping-grid article {
  display: grid;
  grid-template-columns: 1fr 24px 1fr 48px;
  gap: 8px;
  align-items: center;
  padding: 11px;
  background: #07244c;
  border: 1px solid #174c78;
}
.mapping-grid div {
  display: grid;
  gap: 3px;
}
.mapping-grid small {
  color: #668bab;
  font-size: 9px;
}
.mapping-grid strong {
  color: #cce9ff;
  font-size: 11px;
}
.mapping-grid .q-icon {
  color: #3fc8ed;
}
.mapping-grid > article > span {
  color: #4be1b7;
  text-align: right;
  font-size: 11px;
}
.mapping-grid > article > span.low {
  color: #ffba5f;
}
.unmapped {
  margin: 0 16px 16px;
  padding: 10px;
  color: #7da2c0;
  background: #061f43;
  font-size: 10px;
}
.unmapped span {
  display: inline-block;
  margin: 7px 7px 0 0;
  padding: 4px 6px;
  background: #0a315f;
}
.detail-panel .panel-title {
  font-size: 18px;
}
.detail-panel .panel-meta {
  font-size: 12px;
}
.detail-panel .table-wrap {
  overflow: auto;
  max-height: 620px;
}
.detail-panel table {
  width: 100%;
  min-width: 1540px;
  border-collapse: collapse;
  table-layout: auto;
}
.detail-panel th,
.detail-panel td {
  padding: 15px 14px;
  text-align: left;
  vertical-align: top;
  border-bottom: 1px solid rgb(53 119 177/24%);
  font-size: 14px;
  line-height: 1.65;
}
.detail-panel th {
  position: sticky;
  z-index: 2;
  top: 0;
  color: #b6d9f3;
  background: #0a2b59;
  font-size: 13px;
  white-space: nowrap;
}
.detail-panel td {
  color: #b5d0e4;
}
.detail-panel td strong,
.detail-panel td small {
  display: block;
}
.detail-panel td strong {
  color: #ecf8ff;
  font-size: 15px;
}
.detail-panel td small {
  margin-top: 6px;
  color: #8cb0cb;
  font-size: 12px;
  line-height: 1.65;
}
.detail-panel th:nth-child(1) {
  min-width: 105px;
}
.detail-panel th:nth-child(2) {
  min-width: 390px;
}
.detail-panel th:nth-child(3) {
  min-width: 105px;
}
.detail-panel th:nth-child(4),
.detail-panel th:nth-child(5) {
  min-width: 180px;
}
.detail-panel th:nth-child(6) {
  min-width: 150px;
}
.detail-panel th:nth-child(7) {
  min-width: 260px;
}
.detail-panel th:nth-child(8) {
  min-width: 150px;
}
.empty-row {
  height: 150px;
  text-align: center;
}
.match-status {
  display: inline-block;
  padding: 5px 9px;
  font-size: 13px;
  font-weight: 600;
}
.match-status.ok {
  color: #48e0b2;
  background: rgb(30 176 132/13%);
}
.match-status.review {
  color: #ffbd62;
  background: rgb(211 135 32/14%);
}
@media (max-width: 1200px) {
  .engine-strip {
    grid-template-columns: 1fr 24px 1fr;
  }
  .engine-strip p {
    grid-column: 1/-1;
  }
  .controls {
    grid-template-columns: repeat(3, 1fr);
  }
  .quote-grid {
    grid-template-columns: repeat(2, 1fr);
  }
  .breakdown {
    grid-template-columns: repeat(3, 1fr);
  }
}
@media (max-width: 850px) {
  .cost-layout {
    grid-template-columns: 1fr;
  }
  .controls {
    grid-template-columns: repeat(2, 1fr);
  }
}
@media (max-width: 560px) {
  .engine-strip {
    grid-template-columns: 1fr;
  }
  .engine-strip > .q-icon {
    display: none;
  }
  .controls,
  .quote-grid,
  .breakdown,
  .config-fields {
    grid-template-columns: 1fr;
  }
  .config-fields label.wide {
    grid-column: auto;
  }
  .ai-config-modal footer {
    grid-template-columns: 1fr 1fr;
  }
  .ai-config-modal footer span {
    display: none;
  }
}
.detail-panel table {
  min-width: 1180px;
}
.detail-panel th,
.detail-panel td {
  padding: 13px 12px;
  font-size: 13px;
  vertical-align: middle;
}
.detail-panel td strong {
  font-size: 14px;
}
.detail-panel td small {
  max-width: 300px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 11px;
}
.detail-panel th:nth-child(1) {
  min-width: 65px;
}
.detail-panel th:nth-child(2) {
  min-width: 270px;
}
.detail-panel th:nth-child(3) {
  min-width: 105px;
}
.detail-panel th:nth-child(4),
.detail-panel th:nth-child(5) {
  min-width: 190px;
}
.detail-panel th:nth-child(6) {
  min-width: 90px;
}
.detail-panel th:nth-child(7) {
  min-width: 105px;
}
.detail-panel th:nth-child(8) {
  min-width: 120px;
}
.clickable-row {
  cursor: pointer;
  transition: background 0.16s ease;
}
.clickable-row:hover {
  background: rgb(23 111 171/16%);
}
.edit-row {
  display: inline-flex;
  gap: 5px;
  align-items: center;
  padding: 7px 9px;
  color: #63d8fb;
  background: #0a315e;
  border: 1px solid #22628f;
  border-radius: 3px;
  cursor: pointer;
}
.edit-row:hover {
  color: #fff;
  border-color: #43cbed;
}
.item-editor {
  pointer-events: auto;
  width: min(920px, 94vw);
  max-height: 92vh;
  overflow: auto;
  color: #d7eeff;
  background: #071e43;
  border: 1px solid #2471aa;
  box-shadow: 0 22px 80px rgb(0 0 0/55%);
}
.item-editor header {
  display: flex;
  padding: 20px 24px;
  align-items: flex-start;
  justify-content: space-between;
  background: linear-gradient(120deg, #0b3970, #092653);
  border-bottom: 1px solid #1c5685;
}
.item-editor header span {
  color: #49c9f4;
  font-size: 9px;
  letter-spacing: 2px;
}
.item-editor h2 {
  margin: 5px 0;
  color: #fff;
  font-size: 22px;
}
.item-editor header p {
  margin: 0;
  color: #7fa4c3;
  font-size: 11px;
}
.item-editor header button {
  color: #7fa9c9;
  background: none;
  border: 0;
  font-size: 20px;
}
.edit-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 14px;
  padding: 20px 24px;
}
.edit-grid label {
  display: grid;
  gap: 6px;
}
.edit-grid label.wide {
  grid-column: 1/-1;
}
.edit-grid label > span {
  color: #93b7d2;
  font-size: 11px;
}
.edit-grid input,
.edit-grid textarea,
.edit-grid select {
  width: 100%;
  padding: 10px 11px;
  color: #e1f3ff;
  background: #051a39;
  border: 1px solid #205886;
  border-radius: 3px;
  outline: none;
}
.edit-grid input,
.edit-grid select {
  height: 40px;
}
.edit-grid textarea {
  resize: vertical;
  line-height: 1.55;
}
.edit-grid input:focus,
.edit-grid textarea:focus,
.edit-grid select:focus {
  border-color: #39c9f2;
  box-shadow: 0 0 0 2px rgb(49 190 233/10%);
}
.edit-grid .code-field {
  font-family: Consolas, monospace;
  font-size: 12px;
}
.edit-error {
  margin: 0 24px 15px;
  padding: 10px;
  color: #ff8b9f;
  background: rgb(150 23 55/17%);
  border: 1px solid rgb(255 77 112/25%);
}
.item-editor footer {
  display: flex;
  gap: 10px;
  padding: 15px 24px;
  justify-content: flex-end;
  background: #061a39;
  border-top: 1px solid #17476f;
}
.item-editor footer button {
  height: 38px;
  padding: 0 16px;
  border-radius: 3px;
}
.item-editor footer .secondary {
  color: #8cc5e7;
  background: #092b54;
  border: 1px solid #225d88;
}
.item-editor footer .primary {
  color: #fff;
  background: linear-gradient(90deg, #087fc7, #12a9db);
  border: 1px solid #30bceb;
}
@media (max-width: 650px) {
  .edit-grid {
    grid-template-columns: 1fr;
  }
  .edit-grid label.wide {
    grid-column: auto;
  }
}
.readonly-field input,
.readonly-field textarea {
  color: #7f9eb8;
  background: #07172f;
  border-color: #193b5a;
  cursor: not-allowed;
}
.library-picker,
.readonly-json {
  display: grid;
  gap: 7px;
}
.library-picker > span,
.readonly-json > span {
  color: #93b7d2;
  font-size: 11px;
}
.library-picker input {
  height: 40px;
}
.library-picker select {
  height: auto;
  min-height: 145px;
  padding: 5px;
}
.library-picker option {
  padding: 7px 8px;
}
.library-picker small {
  color: #55cfee;
  font-size: 11px;
}
.readonly-json pre {
  max-height: 220px;
  margin: 0;
  padding: 13px;
  overflow: auto;
  color: #88a8c1;
  background: #06162f;
  border: 1px solid #193b5a;
  white-space: pre-wrap;
  font:
    11px/1.6 Consolas,
    monospace;
}
.edit-grid > .wide {
  grid-column: 1/-1;
}
.picker-title {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.picker-title > span {
  color: #93b7d2;
  font-size: 11px;
}
.picker-title b {
  color: #57cee9;
  font-size: 11px;
  font-weight: 500;
}
.dual-body {
  display: grid;
  grid-template-columns: 1fr 90px 1fr;
  gap: 10px;
  align-items: center;
}
.dual-body > div:not(.dual-actions) {
  display: grid;
  gap: 6px;
}
.dual-body strong {
  color: #aacbe1;
  font-size: 11px;
}
.dual-body select {
  width: 100%;
  min-height: 230px;
  color: #d4edff;
  background: #051a39;
  border: 1px solid #205886;
}
.dual-actions {
  display: grid;
  gap: 10px;
}
.dual-actions button {
  height: 38px;
  color: #d7efff;
  background: #0a3e79;
  border: 1px solid #2476ac;
  border-radius: 3px;
  cursor: pointer;
}
.dual-actions button:hover {
  background: #0b579d;
}
.quota-dual > small {
  color: #7fa5c1;
}
@media (max-width: 720px) {
  .dual-body {
    grid-template-columns: 1fr;
  }
  .dual-actions {
    grid-template-columns: 1fr 1fr;
  }
  .dual-actions button:first-child {
    order: 1;
  }
  .dual-actions button:last-child {
    order: 2;
  }
}
.match-selector {
  display: flex;
  min-height: 86px;
  padding: 14px;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  background: #071d40;
  border: 1px solid #1a4c77;
}
.match-selector > div {
  display: grid;
  gap: 5px;
  min-width: 0;
}
.match-selector span {
  color: #82a8c7;
  font-size: 11px;
}
.match-selector strong {
  color: #dff3ff;
  font-size: 14px;
}
.match-selector p {
  margin: 0;
  color: #789bb8;
  font-size: 11px;
}
.match-selector > button {
  display: flex;
  min-width: 150px;
  height: 40px;
  padding: 0 13px;
  align-items: center;
  justify-content: center;
  gap: 6px;
  color: #fff;
  background: #0b66a5;
  border: 1px solid #27aada;
  border-radius: 3px;
  cursor: pointer;
}
.selected-chips {
  display: flex !important;
  gap: 5px !important;
  flex-wrap: wrap;
}
.selected-chips i {
  padding: 4px 7px;
  color: #78d8f1;
  background: #0a315f;
  border: 1px solid #1b5684;
  font-size: 10px;
  font-style: normal;
}
.catalog-modal {
  pointer-events: auto;
  display: flex;
  width: min(1160px, 95vw);
  height: min(760px, 92vh);
  overflow: hidden;
  flex-direction: column;
  color: #d7eeff;
  background: #071d3f;
  border: 1px solid #2874a9;
  box-shadow: 0 25px 90px rgb(0 0 0/65%);
}
.catalog-modal header {
  display: grid;
  grid-template-columns: 1fr auto auto;
  gap: 16px;
  padding: 18px 22px;
  align-items: center;
  flex: 0 0 auto;
  background: linear-gradient(120deg, #0b3970, #092653);
  border-bottom: 1px solid #1c5685;
}
.catalog-modal header span {
  color: #49c9f4;
  font-size: 9px;
  letter-spacing: 2px;
}
.catalog-modal h2 {
  margin: 4px 0;
  color: #fff;
  font-size: 22px;
}
.catalog-modal header p {
  margin: 0;
  color: #89abc5;
  font-size: 11px;
}
.catalog-modal header > b {
  padding: 7px 10px;
  color: #8edcf3;
  background: #092b55;
  border: 1px solid #205b86;
  font-size: 11px;
}
.catalog-modal header > button {
  color: #80a8c7;
  background: none;
  border: 0;
  font-size: 20px;
}
.catalog-search {
  display: grid;
  grid-template-columns: 28px 1fr 70px;
  gap: 8px;
  margin: 14px 18px;
  padding: 10px;
  align-items: center;
  flex: 0 0 auto;
  background: #092750;
  border: 1px solid #1c527e;
}
.catalog-search > .q-icon {
  color: #48c9ee;
  font-size: 20px;
}
.catalog-search input {
  height: 38px;
  padding: 0 11px;
  color: #eefaff;
  background: #061a37;
  border: 1px solid #28618d;
}
.catalog-search button {
  height: 38px;
  color: #a9c9df;
  background: #0b345f;
  border: 1px solid #255b83;
}
.catalog-table {
  margin: 0 18px;
  overflow: auto;
  flex: 1;
  min-height: 0;
  border: 1px solid #1c4e78;
}
.catalog-table table {
  width: 100%;
  border-collapse: collapse;
}
.catalog-table th,
.catalog-table td {
  padding: 11px 12px;
  border-bottom: 1px solid rgb(51 116 169/22%);
  font-size: 12px;
}
.catalog-table th {
  position: sticky;
  top: 0;
  background: #0b315f;
  color: #a9cee6;
}
.catalog-table tr {
  cursor: pointer;
}
.catalog-table tbody tr:hover,
.catalog-table tr.selected {
  background: rgb(25 120 182/22%);
}
.catalog-table th:first-child,
.catalog-table td:first-child {
  width: 65px;
  text-align: center;
}
.catalog-modal footer {
  display: grid;
  grid-template-columns: 1fr auto auto;
  gap: 10px;
  padding: 14px 18px;
  align-items: center;
  flex: 0 0 auto;
  background: #061831;
  border-top: 1px solid #184a72;
}
.catalog-modal footer span {
  color: #7fa5c1;
  font-size: 11px;
}
.catalog-modal footer button,
.quota-picker-actions button {
  height: 38px;
  padding: 0 16px;
  border-radius: 3px;
}
.catalog-modal .primary {
  color: #fff;
  background: #087fc7;
  border: 1px solid #29b6e7;
}
.catalog-modal .secondary {
  color: #9bc6df;
  background: #092b54;
  border: 1px solid #225d88;
}
.catalog-modal button:disabled {
  opacity: 0.45;
}
.quota-picker-body {
  display: grid;
  grid-template-columns: minmax(0, 3fr) 100px minmax(0, 2fr);
  gap: 12px;
  padding: 0 18px 14px;
  overflow: hidden;
  flex: 1 1 auto;
  min-height: 0;
}
.picker-table {
  display: flex;
  min-width: 0;
  min-height: 0;
  overflow: hidden;
  flex-direction: column;
  background: #071a37;
  border: 1px solid #1c4e78;
}
.picker-table h3 {
  display: flex;
  margin: 0;
  padding: 11px 12px;
  justify-content: space-between;
  flex: 0 0 auto;
  color: #d8eeff;
  background: #0b315f;
  font-size: 12px;
}
.picker-table h3 small {
  color: #70bfdc;
}
.picker-table select {
  width: 100%;
  height: auto;
  min-height: 0;
  padding: 5px;
  overflow: auto;
  flex: 1 1 0;
  color: #cce7f8;
  background: #071a37;
  border: 0;
  outline: 0;
  font-size: 12px;
}
.picker-table option {
  padding: 9px;
}
.quota-picker-actions {
  display: grid;
  align-content: center;
  gap: 12px;
}
.quota-picker-actions button {
  width: 100%;
  cursor: pointer;
}
@media (max-width: 760px) {
  .match-selector {
    align-items: stretch;
    flex-direction: column;
  }
  .quota-picker-body {
    grid-template-columns: 1fr;
    overflow: auto;
  }
  .quota-picker-actions {
    grid-template-columns: 1fr 1fr;
  }
  .catalog-modal {
    height: 94vh;
  }
}
.quota-picker-body {
  grid-template-columns: minmax(0, 1.15fr) 104px minmax(0, 1fr);
  gap: 14px;
}
.picker-table h3 {
  padding: 13px 14px;
}
.selected-quota-panel {
  background: linear-gradient(160deg, #071a37, #08244a);
}
.selected-quota-list {
  display: grid;
  padding: 12px;
  overflow-y: auto;
  align-content: start;
  gap: 9px;
}
.selected-quota-list button {
  position: relative;
  display: grid;
  width: 100%;
  padding: 12px 38px 12px 13px;
  text-align: left;
  gap: 5px;
  color: #d9efff;
  background: #092750;
  border: 1px solid #205781;
  border-radius: 4px;
  cursor: pointer;
  transition: 160ms ease;
}
.selected-quota-list button:hover {
  background: #0b315f;
  border-color: #3184b7;
}
.selected-quota-list button.selected {
  background: #0a3966;
  border-color: #36b9df;
  box-shadow: inset 3px 0 #37d4ef;
}
.selected-quota-list button > .q-icon {
  position: absolute;
  top: 12px;
  right: 12px;
  color: #4fc8e9;
  font-size: 18px;
}
.selected-quota-code {
  width: max-content;
  padding: 2px 6px;
  color: #61d8f5;
  background: #071d3d;
  border: 1px solid #1d628e;
  font-size: 10px;
}
.selected-quota-list strong {
  line-height: 1.45;
  font-size: 12px;
  font-weight: 600;
  white-space: normal;
  overflow-wrap: anywhere;
}
.selected-quota-list small {
  color: #83a9c5;
  font-size: 10px;
}
.selected-quota-empty {
  display: grid;
  min-height: 240px;
  padding: 30px;
  place-content: center;
  text-align: center;
  gap: 8px;
  color: #648ba9;
}
.selected-quota-empty > .q-icon {
  margin: auto;
  color: #3f9dca;
  font-size: 34px;
}
.selected-quota-empty strong {
  color: #9bc7df;
  font-size: 13px;
}
.selected-quota-empty span {
  font-size: 11px;
}
.engine-strip {
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: 20px;
}
.engine-strip > .engine-model-control {
  grid-template-columns: 28px minmax(0, 1fr) 30px;
}
.engine-model-control strong {
  grid-column: 2;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.engine-model-control strong small {
  color: #59ccb7;
  font-size: 9px;
  font-weight: 400;
}
.engine-model-control > button {
  display: grid;
  width: 28px;
  height: 28px;
  grid-column: 3;
  grid-row: 1/3;
  place-items: center;
  color: #56d6f4;
  background: #082c50;
  border: 1px solid #1d668d;
  border-radius: 2px;
  cursor: pointer;
}
.engine-model-control > button:hover {
  color: #fff;
  background: #0b5e8d;
  border-color: #43d6f5;
}
.engine-model-control > button:disabled {
  opacity: 0.5;
  cursor: wait;
}
.engine-strip > .province-quota-control {
  grid-template-columns: 28px minmax(0, 1fr);
  row-gap: 4px;
}
.province-quota-control > .q-icon {
  grid-row: 1/4;
}
.province-quota-control select {
  grid-column: 2;
  min-width: 0;
  height: 30px;
  padding: 0 28px 0 8px;
  color: #d9f3ff;
  background: #08284b;
  border: 1px solid #1c5c84;
  border-radius: 2px;
  font-size: 11px;
  outline: none;
  cursor: pointer;
}
.province-quota-control select:hover,
.province-quota-control select:focus {
  border-color: #42c9ee;
}
.province-quota-control strong {
  grid-column: 2;
}
.province-quota-control strong.pending {
  color: #ffb865;
}
.config-fields input[readonly] {
  color: #a9c9dd;
  background: #07192f;
  cursor: not-allowed;
}
.model-picker-modal {
  pointer-events: auto;
  width: min(820px, 94vw);
  max-height: 90vh;
  overflow: hidden;
  color: #d7eeff;
  background: #071d3f;
  border: 1px solid #2874a9;
  box-shadow: 0 25px 90px rgb(0 0 0/65%);
}
.model-picker-modal header {
  display: flex;
  padding: 20px 24px;
  align-items: flex-start;
  justify-content: space-between;
  background: linear-gradient(120deg, #0b3970, #092653);
  border-bottom: 1px solid #1c5685;
}
.model-picker-modal header span {
  color: #49c9f4;
  font-size: 9px;
  letter-spacing: 2px;
}
.model-picker-modal h2 {
  margin: 5px 0;
  color: #fff;
  font-size: 22px;
}
.model-picker-modal header p {
  margin: 0;
  color: #89abc5;
  font-size: 11px;
}
.model-picker-modal header button {
  color: #80a8c7;
  background: none;
  border: 0;
  font-size: 20px;
  cursor: pointer;
}
.model-table-wrap {
  max-height: 58vh;
  margin: 18px;
  overflow: auto;
  border: 1px solid #1c527e;
}
.model-picker-modal table {
  width: 100%;
  border-collapse: collapse;
}
.model-picker-modal th,
.model-picker-modal td {
  padding: 11px 14px;
  text-align: left;
  border-right: 1px solid rgb(49 99 142/30%);
  border-bottom: 1px solid rgb(49 99 142/30%);
  font-size: 12px;
}
.model-picker-modal th {
  position: sticky;
  top: 0;
  z-index: 1;
  color: #a9cee6;
  background: #0b315f;
}
.model-picker-modal th:first-child,
.model-picker-modal td:first-child {
  width: 64px;
  text-align: center;
}
.model-picker-modal tbody tr {
  cursor: pointer;
  transition: background 0.15s ease;
}
.model-picker-modal tbody tr:hover {
  background: rgb(29 103 158/22%);
}
.model-picker-modal tbody tr.selected {
  background: rgb(23 142 184/25%);
  box-shadow: inset 3px 0 #3bd6ed;
}
.model-picker-modal input[type='radio'] {
  width: 16px;
  height: 16px;
  accent-color: #26cbed;
  cursor: pointer;
}
.model-picker-modal td strong {
  color: #e5f5ff;
  font-weight: 600;
}
.model-picker-modal footer {
  display: grid;
  grid-template-columns: 1fr auto auto;
  gap: 10px;
  padding: 14px 18px;
  align-items: center;
  background: #061831;
  border-top: 1px solid #184a72;
}
.model-picker-modal footer span {
  color: #7fa5c1;
  font-size: 11px;
}
.model-picker-modal footer b {
  color: #67d8f3;
}
.model-picker-modal footer button {
  height: 38px;
  padding: 0 17px;
  border-radius: 3px;
}
.model-picker-modal .primary {
  color: #fff;
  background: #087fc7;
  border: 1px solid #29b6e7;
}
.model-picker-modal .secondary {
  color: #9bc6df;
  background: #092b54;
  border: 1px solid #225d88;
}
@media (max-width: 760px) {
  .quota-picker-body {
    grid-template-columns: 1fr;
  }
  .model-picker-modal th,
  .model-picker-modal td {
    padding: 9px 8px;
    font-size: 10px;
  }
  .engine-strip {
    grid-template-columns: 1fr;
  }
}
.engine-strip {
  padding: 0;
  align-items: stretch;
  background: transparent !important;
  border: 0 !important;
  gap: 16px;
}
.engine-strip > div {
  box-sizing: border-box;
  height: 100%;
  min-height: 94px;
  padding: 12px 14px;
  align-content: center;
  column-gap: 11px;
  background: linear-gradient(120deg, rgb(7 45 88/78%), rgb(5 65 94/44%));
  border: 1px solid rgb(43 171 205/28%);
}
.engine-strip > div > .q-icon {
  align-self: center;
  justify-self: center;
  font-size: 24px;
}
.engine-strip span {
  line-height: 1.25;
}
.engine-strip strong {
  line-height: 1.4;
}
.engine-strip > .engine-model-control {
  grid-template-rows: auto auto;
  row-gap: 5px;
}
.engine-model-control > .q-icon {
  grid-row: 1/3;
}
.engine-strip > .province-quota-control {
  grid-template-rows: auto 30px auto;
  row-gap: 4px;
}
.province-quota-control > .q-icon {
  grid-row: 1/4;
}
.engine-model-control > button {
  align-self: center;
}
@media (max-width: 760px) {
  .engine-strip {
    gap: 10px;
  }
}
.breakdown article {
  padding: 16px 14px;
}
.breakdown span {
  color: #8eb6d5;
  font-size: 13px;
}
.breakdown strong {
  display: block;
  margin: 6px 0 2px;
  color: #e5f5ff;
  font-size: 20px;
  line-height: 1.25;
}
.breakdown small {
  color: #8eb6d5;
  font-size: 12px;
}
.upload-zone strong {
  font-size: 17px;
}
.upload-zone span {
  font-size: 13px;
}
.mini-summary span {
  font-size: 13px;
}
.mini-summary strong {
  margin-top: 4px;
  font-size: 29px;
}
.total-card > span,
.quote-card > span {
  font-size: 14px;
}
.total-card strong,
.quote-card strong {
  font-size: 30px;
}
.total-card small,
.quote-card small {
  font-size: 13px;
}
.total-card em,
.quote-card em {
  font-size: 12px;
  line-height: 1.5;
}
.result-actions {
  display: flex;
  align-items: center;
  gap: 14px;
}
.result-actions button {
  display: inline-flex;
  align-items: center;
  gap: 5px;
}
.save-version-action {
  color: #60e2b7;
}
.version-modal select {
  height: 40px;
  padding: 0 10px;
  color: #d9efff;
  background: #071f48;
  border: 1px solid #1f5585;
  border-radius: 3px;
}
.resource-breakdown {
  padding: 14px;
  background: #061a38;
  border: 1px solid #1b4f77;
}
.resource-heading {
  display: flex;
  margin-bottom: 10px;
  align-items: flex-start;
  justify-content: space-between;
  gap: 18px;
}
.resource-heading > div {
  display: grid;
  gap: 4px;
}
.resource-heading span {
  color: #93b7d2;
  font-size: 11px;
}
.resource-heading strong {
  color: #e2f5ff;
  font-size: 14px;
}
.resource-heading small {
  max-width: 500px;
  color: #6f96b4;
  font-size: 10px;
  line-height: 1.5;
}
.resource-breakdown table {
  width: 100%;
  border-collapse: collapse;
}
.resource-breakdown th,
.resource-breakdown td {
  padding: 8px 9px;
  text-align: left;
  border-bottom: 1px solid rgb(48 104 148/25%);
  font-size: 11px;
}
.resource-breakdown th {
  color: #87adca;
  background: #08264c;
}
.resource-breakdown td {
  color: #bed9eb;
}
.aggregate-badge {
  display: inline-block;
  padding: 3px 6px;
  color: #ffca73;
  background: rgb(180 112 22/15%);
  border: 1px solid rgb(230 164 56/25%);
  font-size: 9px;
}
.page-title-actions{display:flex;align-items:center;gap:10px}.price-library-trigger{color:#8ce5fa;background:rgb(7 61 101/75%);border-color:#237da7}.price-manager-modal{pointer-events:auto;width:min(1500px,96vw);height:min(900px,94vh);overflow:hidden;color:#d7eeff;background:#071d3f;border:1px solid #2874a9;box-shadow:0 25px 90px rgb(0 0 0/65%)}.price-manager-modal>header{display:flex;padding:18px 22px;align-items:flex-start;justify-content:space-between;background:linear-gradient(120deg,#0b3970,#092653);border-bottom:1px solid #1c5685}.price-manager-modal header span{color:#49c9f4;font-size:9px;letter-spacing:2px}.price-manager-modal h2{margin:5px 0;color:#fff;font-size:22px}.price-manager-modal header p{margin:0;color:#89abc5;font-size:11px}.price-manager-modal header button{color:#80a8c7;background:none;border:0;font-size:20px}.price-manager-body{display:grid;height:calc(100% - 91px);grid-template-columns:minmax(0,1.35fr) minmax(360px,.65fr);overflow:hidden}.price-import-panel,.price-history-panel{padding:18px;overflow:auto}.price-import-panel{border-right:1px solid #194a73}.price-manager-modal h3{margin:0 0 14px;color:#dff4ff;font-size:15px}.price-form-grid{display:grid;grid-template-columns:1fr 1fr;gap:10px}.price-form-grid label,.reviewer-field{display:grid;gap:5px}.price-form-grid label.wide{grid-column:1/-1}.price-form-grid label>span,.reviewer-field span{color:#91b4ce;font-size:10px}.price-form-grid input,.price-form-grid select,.reviewer-field input{height:36px;padding:0 9px;color:#e3f4ff;background:#061a38;border:1px solid #20547d}.price-file{padding:10px;background:#08254a;border:1px dashed #286c98}.price-file input{padding:6px}.price-file small{color:#6f99b7;font-size:10px}.price-import-actions{display:flex;margin:12px 0;justify-content:flex-end;gap:9px}.price-import-actions button,.price-history-heading button,.review-actions button{height:34px;padding:0 12px;border-radius:3px}.price-import-actions .primary{color:#fff;background:#087fc7;border:1px solid #29b6e7}.price-import-actions .secondary,.price-history-heading button{color:#9bc6df;background:#092b54;border:1px solid #225d88}.price-import-actions button:disabled{opacity:.45}.price-warnings{display:grid;max-height:90px;padding:8px;overflow:auto;gap:3px;color:#ffc56d;background:rgb(126 80 13/15%);font-size:9px}.price-preview{margin-top:12px;overflow:auto;border:1px solid #1b4e77}.price-preview table{width:100%;min-width:760px;border-collapse:collapse}.price-preview th,.price-preview td{padding:8px;text-align:left;border-bottom:1px solid rgb(45 104 151/25%);font-size:10px}.price-preview th{position:sticky;top:0;color:#9dcbe5;background:#0a315f}.price-preview small{display:block;padding:7px;color:#6d96b3}.price-history-heading{display:flex;align-items:center;justify-content:space-between}.reviewer-field{margin-bottom:12px}.price-version-list{display:grid;gap:8px}.price-version-list article{display:grid;padding:11px;grid-template-columns:1fr auto;gap:7px;background:#08254a;border:1px solid #194f79}.price-version-list article>div:first-child{display:grid;gap:4px}.price-version-list strong{font-size:12px}.price-version-list span,.price-version-list small{color:#7da4c1;font-size:9px}.price-version-list b{height:max-content;padding:4px 7px;font-size:9px}.price-version-list b.pending{color:#ffc566;background:rgb(181 108 15/18%)}.price-version-list b.approved{color:#5ce2b8;background:rgb(22 146 108/18%)}.price-version-list b.rejected{color:#ff8298;background:rgb(166 31 63/18%)}.review-actions{display:flex;grid-column:1/-1;justify-content:flex-end;gap:7px}.review-actions .approve{color:#6ae2bd;background:#0b4b42;border:1px solid #258b74}.review-actions .reject{color:#ff9bad;background:#552039;border:1px solid #963755}@media(max-width:900px){.page-title-actions{align-items:flex-end;flex-direction:column}.price-manager-body{grid-template-columns:1fr;overflow:auto}.price-import-panel,.price-history-panel{overflow:visible}.price-import-panel{border-right:0;border-bottom:1px solid #194a73}.price-form-grid{grid-template-columns:1fr}.price-form-grid label.wide{grid-column:auto}}
.quota-library-modal{display:grid;pointer-events:auto;width:min(1840px,98vw);height:min(960px,96vh);grid-template-rows:auto minmax(0,1fr);overflow:hidden;color:#d7eeff;background:#071d3f;border:1px solid #2874a9;box-shadow:0 25px 90px rgb(0 0 0/65%)}
.quota-library-modal>header{display:flex;padding:18px 22px;align-items:flex-start;justify-content:space-between;background:linear-gradient(120deg,#0b3970,#092653);border-bottom:1px solid #1c5685}.quota-library-modal>header span{color:#49c9f4;font-size:9px;letter-spacing:2px}.quota-library-modal h2{margin:5px 0;color:#fff;font-size:22px}.quota-library-modal>header p{margin:0;color:#89abc5;font-size:11px}.quota-library-modal>header button{color:#80a8c7;background:none;border:0;font-size:20px;cursor:pointer}
.quota-library-body{display:grid;min-height:0;grid-template-columns:260px minmax(680px,1fr) 380px;overflow:hidden}.quota-datasets,.quota-resource-detail{padding:18px;overflow:auto}.quota-browser{display:grid;min-height:0;padding:18px;grid-template-rows:auto auto minmax(0,1fr) auto;overflow:hidden}.quota-datasets{border-right:1px solid #194a73}.quota-resource-detail{border-left:1px solid #194a73}.quota-panel-title,.quota-toolbar{display:flex;align-items:center;justify-content:space-between;gap:12px}.quota-panel-title h3,.quota-browser h3,.quota-resource-detail h3{margin:0;color:#e6f6ff;font-size:17px}.quota-panel-title button,.quota-toolbar button,.quota-table-wrap button,.quota-pagination button{height:36px;padding:0 13px;color:#b7e8fb;background:#092b54;border:1px solid #27658f;font-size:13px;cursor:pointer}.dataset-card{display:grid;width:100%;margin-top:11px;padding:15px;text-align:left;gap:7px;color:#cce9f8;background:#08254a;border:1px solid #194f79;font-size:14px;cursor:pointer}.dataset-card.active{background:#0c3d72;border-color:#36b9ea;box-shadow:inset 3px 0 #45d2f4}.dataset-card span,.dataset-card small{color:#8eb6cf;font-size:12px}.quota-toolbar{margin-bottom:12px}.quota-toolbar>div{display:grid;gap:5px}.quota-toolbar>div span{color:#86abc5;font-size:12px}.quota-toolbar form{display:flex;gap:7px}.quota-toolbar input{width:330px;height:38px;padding:0 12px;color:#e2f4ff;background:#061a38;border:1px solid #20547d;font-size:13px}.quota-toolbar button{display:flex;align-items:center;gap:4px}.quota-table-wrap{min-height:0;overflow:auto;border:1px solid #1b4e77}.quota-table-wrap table{width:100%;min-width:860px;border-collapse:collapse}.quota-table-wrap th,.quota-table-wrap td{padding:12px 11px;text-align:left;border-bottom:1px solid rgb(45 104 151/25%);font-size:13px;line-height:1.45;vertical-align:top}.quota-table-wrap th{position:sticky;top:0;z-index:1;color:#b7dcf0;background:#0a315f}.quota-table-wrap tr.selected{background:rgb(24 100 154/22%)}.quota-table-wrap td:nth-child(2){min-width:280px}.quota-table-wrap td strong,.quota-table-wrap td small{display:block}.quota-table-wrap td small{max-width:460px;margin-top:6px;overflow:hidden;color:#88aac2;font-size:12px;text-overflow:ellipsis;white-space:nowrap}.quota-pagination{display:flex;min-height:52px;padding-top:10px;align-items:center;justify-content:flex-end;gap:9px;background:#071d3f}.quota-pagination span{margin-right:auto;color:#9abbd0;font-size:13px}.quota-pagination label{display:flex;align-items:center;gap:5px;color:#9abbd0;font-size:12px}.quota-pagination select{height:32px;color:#dff4ff;background:#08254a;border:1px solid #27658f}.quota-pagination button:disabled{cursor:not-allowed;opacity:.35}.quota-resource-detail>strong{display:block;margin-top:14px;color:#e9f7ff;font-size:14px}.quota-resource-detail>p{color:#89abc2;font-size:12px;line-height:1.7}.resource-list{display:grid;margin-top:12px;gap:8px}.resource-list article{display:grid;padding:11px;grid-template-columns:42px minmax(0,1fr) auto;align-items:center;gap:9px;background:#08254a;border:1px solid #194f79}.resource-list article>b{padding:4px;text-align:center;color:#55d4f3;background:#0a3965;font-size:11px}.resource-list article>div{display:grid;min-width:0;gap:3px}.resource-list article strong{overflow:hidden;color:#d9effa;font-size:12px;text-overflow:ellipsis;white-space:nowrap}.resource-list article span{color:#80a4be;font-size:11px}.resource-list article em{color:#ffd07a;font-size:12px;font-style:normal}.quota-empty{padding:22px 8px;text-align:center;color:#7fa2bc;font-size:13px}
.quota-table-wrap th,.quota-table-wrap td{padding:14px 12px;text-align:center;font-size:15px;line-height:1.5;vertical-align:middle}.quota-table-wrap th{font-size:15px}.quota-table-wrap td:nth-child(2){min-width:300px}.quota-table-wrap td small{margin:6px auto 0;font-size:13px}.quota-panel-title button,.quota-toolbar button,.quota-table-wrap button,.quota-pagination button{font-size:14px}.quota-pagination{min-height:58px}.quota-pagination span,.quota-pagination label,.quota-pagination select{font-size:14px}.dataset-card{font-size:15px}.dataset-card span,.dataset-card small{font-size:13px}
.quota-library-heading select{min-width:300px;height:36px;margin-top:7px;padding:0 10px;color:#dff4ff;background:#08254a;border:1px solid #27658f;font-size:14px}
.quota-browser{position:relative;grid-template-rows:auto minmax(0,1fr) auto}.quota-browser>.quota-toolbar{grid-row:1}.quota-browser>.quota-table-wrap{grid-row:2}.quota-browser>.quota-pagination{grid-row:3}.quota-browser>.config-message{position:absolute;top:96px;right:18px;left:18px;z-index:3;margin:0}
@media(max-width:1200px){.quota-library-body{grid-template-columns:210px 1fr}.quota-resource-detail{display:none}}@media(max-width:760px){.quota-library-body{display:block;overflow:auto}.quota-datasets,.quota-browser{overflow:visible}.quota-toolbar{align-items:stretch;flex-direction:column}.quota-toolbar input{width:100%}}
</style>
