<template>
  <q-page class="business-page result-workbench">
    <div class="page-title-row">
      <div>
        <div class="page-eyebrow">Independent bid intelligence agent</div>
        <h1 class="page-title">投标结果情报与竞争决策智能体</h1>
        <p class="page-description">独立采集公开结果、确认情报、分析竞争对手并沉淀复盘经验</p>
      </div>
      <div class="header-actions">
        <label class="secondary"
          ><q-icon name="upload_file" />导入投标人 CSV<input
            type="file"
            accept=".csv"
            @change="importCsv" /></label
        ><button class="secondary" @click="resetCase"><q-icon name="add" />新建</button
        ><button class="primary" :disabled="saving" @click="saveCase">
          <q-icon name="save" />{{ saving ? '保存中' : '保存事实版本' }}
        </button>
      </div>
    </div>
    <div v-if="message" class="notice" :class="{ error: messageType === 'error' }">
      {{ message }}
    </div>
    <section class="tech-panel intelligence-panel">
      <div class="panel-heading">
        <h2 class="panel-title"><q-icon name="radar" />实时结果情报</h2>
      </div>
      <div class="intelligence-toolbar">
        <div class="source-state">
          <i :class="{ online: !intelligence.source?.last_error }"></i>
          <div>
            <b>{{ intelligence.source?.source_name || '江苏省公共资源交易平台' }}</b>
            <span>最近成功：{{ intelligence.source?.last_success_at || '尚未扫描' }}</span>
          </div>
        </div>
        <label><span>关键词（可选）</span><input v-model="scanKeyword" placeholder="项目、地区或单位" /></label>
        <label
          ><span>扫描范围</span
          ><select v-model.number="scanDays">
            <option :value="1">最近1天</option>
            <option :value="3">最近3天</option>
            <option :value="7">最近7天</option>
            <option :value="30">最近30天</option>
          </select></label
        >
        <button class="primary" :disabled="scanning" @click="scanNotices">
          <q-icon name="sync" />{{ scanning ? '同步中' : '同步最新' }}
        </button>
      </div>
      <div class="intelligence-summary">
        <span>公告总数 <b>{{ intelligence.summary.total || 0 }}</b></span>
        <span>今日更新 <b>{{ intelligence.summary.today || 0 }}</b></span>
        <span><q-icon name="schedule" /> 系统每小时自动同步当天最新公告</span>
      </div>
      <div class="agent-chat">
        <div class="chat-heading">
          <div><q-icon name="smart_toy" /><b>AI 投标情报助手</b></div>
          <span>DeepSeek 通用问答 · 专业工具自动调用 · 业务结论附证据</span>
        </div>
        <div ref="chatBody" class="chat-body">
          <div v-if="!chatMessages.length" class="chat-welcome">
            <div class="robot-logo"><q-icon name="smart_toy" /></div>
            <b>DeepSeek 投标决策助手</b>
            <p>普通问题直接回答，项目、企业和趋势问题自动查询专业数据库</p>
            <button @click="useQuestion('什么是EPC？它适合哪些工程项目？')">通用工程问答</button>
            <button @click="useQuestion('我想查询某某项目的中标结果')">查询某项目中标结果</button>
            <button @click="useQuestion('分析最近中标项目中主要竞争对手的表现和报价规律')">分析竞争对手</button>
            <button @click="useQuestion('总结最近江苏工程项目的中标趋势并给出投标建议')">总结中标趋势</button>
          </div>
          <div v-for="(item, index) in chatMessages" :key="index" class="chat-message" :class="item.role">
            <span>{{ item.role === 'user' ? '我' : 'AI' }}</span>
            <div>
              <div
                v-if="item.role === 'assistant'"
                class="assistant-content"
                v-html="renderMarkdown(item.content)"
              ></div>
              <p v-else>{{ item.content }}</p>
              <div v-if="item.usedTools?.length" class="tool-badges">
                <small>已调用专业工具</small>
                <span v-for="tool in item.usedTools" :key="tool">{{ toolLabel(tool) }}</span>
              </div>
              <div v-if="item.evidence?.length" class="chat-evidence">
                <small>参考公告</small>
                <a
                  v-for="evidence in item.evidence"
                  :key="evidence.id"
                  :href="evidence.source_url"
                  target="_blank"
                  rel="noreferrer"
                  >{{ evidence.title }}</a
                >
              </div>
              <button
                v-if="item.role === 'assistant'"
                class="copy-answer"
                @click="copyAnswer(item.content)"
              >
                <q-icon name="content_copy" />复制
              </button>
            </div>
          </div>
          <div v-if="chatting" class="chat-message assistant">
            <span>AI</span><div class="thinking"><i></i><i></i><i></i><small>DeepSeek 正在思考，必要时调用专业工具</small></div>
          </div>
        </div>
        <div class="chat-input">
          <textarea
            v-model="chatQuestion"
            placeholder="可以问通用问题，也可以查询项目、企业中标记录、竞争对手和趋势"
            @keydown.ctrl.enter.prevent="askIntelligence"
          ></textarea>
          <span class="input-hint">Ctrl + Enter 发送</span>
          <button class="chat-send" :disabled="chatting || !chatQuestion.trim()" @click="askIntelligence">
            <q-icon name="arrow_upward" />
          </button>
        </div>
      </div>
      <div class="feed-toolbar">
        <b>中标结果公告数据库</b>
        <input v-model="listKeyword" placeholder="筛选项目、地区或公告内容" @keyup.enter="applyNoticeFilter" />
        <button @click="applyNoticeFilter"><q-icon name="search" />筛选</button>
        <div v-if="intelligence.pagination.total" class="inline-pagination">
          <button :disabled="intelligence.pagination.page <= 1" @click="changeNoticePage(-1)">
            <q-icon name="chevron_left" />
          </button>
          <span>{{ intelligence.pagination.page }} / {{ intelligence.pagination.pages }} 页</span>
          <button
            :disabled="intelligence.pagination.page >= intelligence.pagination.pages"
            @click="changeNoticePage(1)"
          >
            <q-icon name="chevron_right" />
          </button>
        </div>
      </div>
      <div class="notice-feed">
        <article v-for="item in intelligence.notices" :key="item.id">
          <div>
            <span class="notice-tag">{{ item.notice_type === 'candidate' ? '候选人公示' : '中标结果' }}</span>
            <b>{{ item.title }}</b>
            <small>{{ item.region || '江苏省' }} · {{ item.published_at }}</small>
          </div>
          <p>{{ item.content_excerpt || '等待读取公告详情' }}</p>
          <div class="notice-actions">
            <a :href="item.source_url" target="_blank" rel="noreferrer">查看原文</a>
          </div>
        </article>
        <div v-if="!intelligence.notices.length" class="empty">正在等待自动同步最新公开结果</div>
      </div>
      <div v-if="intelligence.pagination.total" class="database-total">
        共 {{ intelligence.pagination.total }} 条公告，每页4条
      </div>
    </section>
    <div class="workspace-grid">
      <aside class="tech-panel case-list">
        <div class="panel-heading">
          <h2 class="panel-title"><q-icon name="history" />复盘项目</h2>
          <span class="panel-meta">{{ cases.length }} 项</span>
        </div>
        <button
          v-for="item in cases"
          :key="item.id"
          :class="{ active: item.id === form.id }"
          @click="loadCase(item.id)"
        >
          <strong>{{ item.projectName }}</strong
          ><span>{{ item.sectionCode }} · 第{{ item.bidRound }}轮</span
          ><small>V{{ item.version }} · {{ item.updatedAt }}</small>
        </button>
        <div v-if="!cases.length" class="empty">暂无复盘记录</div>
      </aside>
      <main class="main-column">
        <section class="tech-panel">
          <div class="panel-heading">
            <h2 class="panel-title"><q-icon name="fact_check" />项目与比较口径</h2>
            <span class="panel-meta">同标段 · 同轮次 · 同税费 · 同费用范围</span>
          </div>
          <div class="form-grid">
            <label><span>项目名称</span><input v-model="form.projectName" /></label
            ><label><span>省份</span><input v-model="form.province" /></label
            ><label><span>城市</span><input v-model="form.city" /></label
            ><label><span>工程专业</span><input v-model="form.profession" /></label
            ><label><span>工程类型</span><input v-model="form.projectType" /></label
            ><label
              ><span>项目等级</span
              ><select v-model="form.projectGrade">
                <option>A</option>
                <option>B</option>
                <option>C</option>
              </select></label
            ><label><span>标段编号</span><input v-model="form.scope.sectionCode" /></label
            ><label><span>招标轮次</span><input v-model="form.scope.bidRound" /></label
            ><label><span>税费口径</span><input v-model="form.scope.taxBasis" /></label
            ><label><span>费用范围</span><input v-model="form.scope.costBasis" /></label
            ><label
              ><span>招标控制价 元</span
              ><input v-model.number="form.controlPrice" type="number" /></label
            ><label><span>开标日期</span><input v-model="form.openingDate" type="date" /></label
            ><label><span>操作人</span><input v-model="form.operator" /></label
            ><label class="wide"
              ><span>版本说明</span
              ><input
                v-model="form.changeReason"
                placeholder="说明新增或修正依据；历史版本不会被覆盖"
            /></label>
          </div>
        </section>
        <nav class="tabs">
          <button
            v-for="tab in tabs"
            :key="tab.key"
            :class="{ active: activeTab === tab.key }"
            @click="activeTab = tab.key"
          >
            <q-icon :name="tab.icon" />{{ tab.label }}
          </button>
        </nav>

        <section v-if="activeTab === 'bids'" class="tech-panel data-panel">
          <PanelTitle
            icon="leaderboard"
            title="投标报价与候选排名"
            action="新增投标人"
            @action="addBid"
          />
          <div class="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>投标人</th>
                  <th>报价</th>
                  <th>修正价</th>
                  <th>评标价</th>
                  <th>有效性</th>
                  <th>候选排名</th>
                  <th>我方</th>
                  <th>中标</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="(bid, index) in form.bids" :key="bid.localId">
                  <td><input v-model="bid.bidderName" /></td>
                  <td><input v-model.number="bid.quotedPrice" type="number" /></td>
                  <td><input v-model.number="bid.correctedPrice" type="number" /></td>
                  <td><input v-model.number="bid.evaluatedPrice" type="number" /></td>
                  <td>
                    <select v-model="bid.validity">
                      <option value="valid">有效</option>
                      <option value="invalid">无效</option>
                      <option value="pending">待确认</option>
                    </select>
                  </td>
                  <td><input v-model.number="bid.candidateRank" type="number" /></td>
                  <td>
                    <input
                      v-model="bid.isOurs"
                      type="checkbox"
                      @change="exclusive('isOurs', index)"
                    />
                  </td>
                  <td>
                    <input
                      v-model="bid.isWinner"
                      type="checkbox"
                      @change="exclusive('isWinner', index)"
                    />
                  </td>
                  <td>
                    <button class="danger" @click="form.bids.splice(index, 1)">
                      <q-icon name="delete" />
                    </button>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
          <div class="metrics">
            <article>
              <span>我方下浮率</span><b>{{ percent(priceMetrics.discountRate) }}</b>
            </article>
            <article>
              <span>与中标价差</span><b>{{ money(priceMetrics.winnerPriceDifference) }}</b>
            </article>
            <article>
              <span>相对价差</span><b>{{ percent(priceMetrics.relativePriceDifference) }}</b>
            </article>
            <article>
              <span>下浮率差</span><b>{{ percent(priceMetrics.discountRateDifference) }}</b>
            </article>
          </div>
        </section>

        <section v-else-if="activeTab === 'scores'" class="tech-panel data-panel">
          <PanelTitle
            icon="score"
            title="分项评分与材料差异"
            action="新增评分项"
            @action="addScore"
          />
          <div class="table-wrap score-table">
            <table>
              <thead>
                <tr>
                  <th>投标人</th>
                  <th>类别</th>
                  <th>评分项</th>
                  <th>原始分</th>
                  <th>折算分</th>
                  <th>阶段分</th>
                  <th>最终分</th>
                  <th>满分</th>
                  <th>证据位置</th>
                  <th>材料差异</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="(score, index) in form.scores" :key="score.localId">
                  <td>
                    <select v-model="score.bidderName">
                      <option v-for="bid in form.bids" :key="bid.localId" :value="bid.bidderName">
                        {{ bid.bidderName || '未命名' }}
                      </option>
                    </select>
                  </td>
                  <td>
                    <select v-model="score.category">
                      <option v-for="item in scoreCategories" :key="item.value" :value="item.value">
                        {{ item.label }}
                      </option>
                    </select>
                  </td>
                  <td><input v-model="score.itemName" /></td>
                  <td><input v-model.number="score.rawScore" type="number" /></td>
                  <td><input v-model.number="score.convertedScore" type="number" /></td>
                  <td><input v-model.number="score.stageScore" type="number" /></td>
                  <td><input v-model.number="score.finalScore" type="number" /></td>
                  <td><input v-model.number="score.maxScore" type="number" /></td>
                  <td><input v-model="score.evidence" /></td>
                  <td><input v-model="score.materialDifference" /></td>
                  <td>
                    <button class="danger" @click="form.scores.splice(index, 1)">
                      <q-icon name="delete" />
                    </button>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
          <div class="gap-list">
            <h3>我方与领先单位差距</h3>
            <article v-for="gap in scoreGaps" :key="gap.itemName">
              <b>{{ categoryLabel(gap.category) }} · {{ gap.itemName }}</b
              ><span
                >我方 {{ gap.ourFinalScore }} / 领先方 {{ gap.leaderFinalScore }} / 差距
                {{ gap.scoreGap }}</span
              >
              <p>{{ gap.materialDifference || '暂无材料差异说明' }}</p>
            </article>
            <div v-if="!scoreGaps.length" class="empty">录入我方与中标方同名评分项后自动对比</div>
          </div>
        </section>

        <section v-else-if="activeTab === 'causes'" class="tech-panel data-panel">
          <PanelTitle
            icon="manage_search"
            title="原因归纳与证据来源"
            action="新增原因"
            @action="addCause"
          />
          <div class="card-list">
            <article v-for="(cause, index) in form.causes" :key="cause.localId">
              <div>
                <select v-model="cause.category">
                  <option v-for="item in causeCategories" :key="item.value" :value="item.value">
                    {{ item.label }}
                  </option></select
                ><select v-model="cause.sourceType">
                  <option value="official">官方记录</option>
                  <option value="internal">公司判断</option>
                  <option value="ai">AI建议</option></select
                ><button class="danger" @click="form.causes.splice(index, 1)">
                  <q-icon name="delete" />
                </button>
              </div>
              <textarea v-model="cause.description" placeholder="原因描述"></textarea
              ><input v-model="cause.evidence" placeholder="证据来源、页码或记录位置" />
            </article>
            <div v-if="!form.causes.length" class="empty">尚未归纳原因</div>
          </div>
        </section>

        <section v-else-if="activeTab === 'analytics'" class="tech-panel data-panel">
          <div class="panel-heading">
            <h2 class="panel-title"><q-icon name="analytics" />跨项目统计分析</h2>
            <span class="panel-meta">仅使用已保存事实版本</span>
          </div>
          <div class="analytics-kpis">
            <article>
              <span>累计投标</span><b>{{ analytics.total }}</b>
            </article>
            <article>
              <span>中标项目</span><b>{{ analytics.wins }}</b>
            </article>
            <article>
              <span>整体中标率</span><b>{{ percent(analytics.winRate) }}</b>
            </article>
            <article>
              <span>平均中标下浮率</span><b>{{ percent(analytics.averageDiscount) }}</b>
            </article>
          </div>
          <div class="analytics-grid">
            <div>
              <h3>区域中标表现</h3>
              <article v-for="row in analytics.regions" :key="row.name">
                <span>{{ row.name }}</span
                ><b>{{ row.wins }}/{{ row.total }} · {{ percent(row.rate) }}</b>
              </article>
            </div>
            <div>
              <h3>专业中标表现</h3>
              <article v-for="row in analytics.professions" :key="row.name">
                <span>{{ row.name }}</span
                ><b>{{ row.wins }}/{{ row.total }} · {{ percent(row.rate) }}</b>
              </article>
            </div>
            <div>
              <h3>未中标/废标原因</h3>
              <article v-for="row in analytics.causes" :key="row.name">
                <span>{{ categoryLabel(row.name) }}</span
                ><b>{{ row.count }} 次</b>
              </article>
            </div>
          </div>
        </section>

        <section v-else class="tech-panel data-panel">
          <PanelTitle
            icon="task_alt"
            title="改进措施与知识更新"
            action="新增改进措施"
            @action="addImprovement"
          />
          <div class="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>类别</th>
                  <th>改进措施</th>
                  <th>责任人</th>
                  <th>截止日期</th>
                  <th>状态</th>
                  <th>目标</th>
                  <th>实施效果</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="(item, index) in form.improvements" :key="item.localId">
                  <td>
                    <select v-model="item.category">
                      <option
                        v-for="category in causeCategories"
                        :key="category.value"
                        :value="category.value"
                      >
                        {{ category.label }}
                      </option>
                    </select>
                  </td>
                  <td><input v-model="item.action" /></td>
                  <td><input v-model="item.owner" /></td>
                  <td><input v-model="item.dueDate" type="date" /></td>
                  <td>
                    <select v-model="item.status">
                      <option value="todo">待执行</option>
                      <option value="doing">执行中</option>
                      <option value="done">已完成</option>
                      <option value="verified">已验证</option>
                    </select>
                  </td>
                  <td><input v-model="item.target" /></td>
                  <td><input v-model="item.effect" /></td>
                  <td>
                    <button class="danger" @click="form.improvements.splice(index, 1)">
                      <q-icon name="delete" />
                    </button>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
          <div class="knowledge">
            <div>
              <h3>提交知识更新申请</h3>
              <label
                ><span>更新对象</span
                ><select v-model="knowledge.targetType">
                  <option value="template">标书模板</option>
                  <option value="cost_parameter">成本参数</option>
                  <option value="experience_rule">经验规则</option>
                </select></label
              ><label><span>对象名称</span><input v-model="knowledge.targetName" /></label
              ><label><span>建议变更</span><textarea v-model="knowledge.proposedChange" /></label
              ><button class="primary" :disabled="!form.id" @click="submitKnowledge">
                提交审核
              </button>
            </div>
            <div>
              <h3>审核记录</h3>
              <article v-for="request in knowledgeRequests" :key="request.id">
                <b>{{ targetLabel(request.target_type) }} · {{ request.target_name }}</b
                ><span :class="`status-${request.status}`">{{ statusLabel(request.status) }}</span>
                <p>{{ request.proposed_change }}</p>
                <div v-if="request.status === 'pending'">
                  <input v-model="reviewer" placeholder="审核人" /><button
                    @click="reviewKnowledge(request.id, true)"
                  >
                    通过</button
                  ><button @click="reviewKnowledge(request.id, false)">驳回</button>
                </div>
              </article>
              <div v-if="!knowledgeRequests.length" class="empty">
                只有审核通过后，模板、成本参数和经验规则才进入受控更新流程。
              </div>
            </div>
          </div>
        </section>

        <section v-if="versions.length" class="tech-panel">
          <div class="panel-heading">
            <h2 class="panel-title"><q-icon name="lock_clock" />历史事实版本</h2>
            <span class="panel-meta">只追加，不覆盖</span>
          </div>
          <div class="versions">
            <article v-for="item in versions" :key="item.version">
              <b>V{{ item.version }}</b
              ><span>{{ item.reason }}</span
              ><small>{{ item.createdBy }} · {{ item.createdAt }}</small>
            </article>
          </div>
        </section>
      </main>
    </div>
  </q-page>
</template>

<script setup lang="ts">
import { computed, defineComponent, h, nextTick, onMounted, reactive, ref } from 'vue';
const PanelTitle = defineComponent({
  props: { icon: String, title: String, action: String },
  emits: ['action'],
  setup(props, { emit }) {
    return () =>
      h('div', { class: 'panel-heading' }, [
        h('h2', { class: 'panel-title' }, [
          h('i', { class: `q-icon material-icons` }, props.icon),
          props.title,
        ]),
        h('button', { class: 'link-button', onClick: () => emit('action') }, props.action),
      ]);
  },
});
type Bid = {
  localId: number;
  bidderName: string;
  quotedPrice: number;
  correctedPrice: number;
  evaluatedPrice: number;
  validity: string;
  candidateRank: number;
  isOurs: boolean;
  isWinner: boolean;
};
type Form = {
  id: number | null;
  projectName: string;
  province: string;
  city: string;
  profession: string;
  projectType: string;
  projectGrade: string;
  controlPrice: number;
  openingDate: string;
  operator: string;
  changeReason: string;
  scope: { sectionCode: string; bidRound: string; taxBasis: string; costBasis: string };
  bids: Bid[];
  scores: any[];
  causes: any[];
  improvements: any[];
};
const tabs = [
  { key: 'bids', label: '报价与排名', icon: 'leaderboard' },
  { key: 'scores', label: '评分与差距', icon: 'score' },
  { key: 'causes', label: '原因与证据', icon: 'psychology' },
  { key: 'analytics', label: '大数据分析', icon: 'analytics' },
  { key: 'actions', label: '整改与更新', icon: 'published_with_changes' },
];
const scoreCategories = [
  { value: 'price', label: '报价' },
  { value: 'technical', label: '技术' },
  { value: 'commercial', label: '商务' },
  { value: 'personnel', label: '人员' },
  { value: 'performance', label: '业绩' },
  { value: 'credit', label: '信用' },
  { value: 'qualification', label: '资格' },
];
const causeCategories = [
  { value: 'price', label: '价格' },
  { value: 'technical', label: '技术' },
  { value: 'qualification', label: '资格' },
  { value: 'commercial', label: '商务' },
  { value: 'process', label: '流程' },
];
const activeTab = ref('bids'),
  saving = ref(false),
  scanning = ref(false),
  scanDays = ref(3),
  scanKeyword = ref(''),
  listKeyword = ref(''),
  noticePage = ref(1),
  chatQuestion = ref(''),
  chatting = ref(false),
  chatBody = ref<HTMLElement | null>(null),
  message = ref(''),
  messageType = ref('success'),
  cases = ref<any[]>([]),
  versions = ref<any[]>([]),
  knowledgeRequests = ref<any[]>([]),
  reviewer = ref('');
const intelligence = reactive<any>({
  source: null,
  summary: { total: 0, today: 0 },
  notices: [],
  pagination: { page: 1, pageSize: 4, total: 0, pages: 1 },
});
const chatMessages = ref<any[]>([]);
let serial = 1;
const id = () => serial++;
const blankBid = (name = ''): Bid => ({
  localId: id(),
  bidderName: name,
  quotedPrice: 0,
  correctedPrice: 0,
  evaluatedPrice: 0,
  validity: 'valid',
  candidateRank: 0,
  isOurs: false,
  isWinner: false,
});
const blank = (): Form => ({
  id: null,
  projectName: '',
  province: '',
  city: '',
  profession: '',
  projectType: '',
  projectGrade: 'C',
  controlPrice: 0,
  openingDate: '',
  operator: '',
  changeReason: '首次录入开标与评标事实',
  scope: { sectionCode: '', bidRound: '1', taxBasis: '含税', costBasis: '全费用口径' },
  bids: [blankBid('我方'), blankBid('中标单位')],
  scores: [],
  causes: [],
  improvements: [],
});
const form = reactive<Form>(blank());
form.bids[0]!.isOurs = true;
form.bids[1]!.isWinner = true;
form.bids[1]!.candidateRank = 1;
const knowledge = reactive({ targetType: 'template', targetName: '', proposedChange: '' });
const ours = computed(() => form.bids.find((x) => x.isOurs)),
  winner = computed(
    () => form.bids.find((x) => x.isWinner) || form.bids.find((x) => x.candidateRank === 1),
  );
const price = (x?: Bid) => Number(x?.evaluatedPrice || x?.correctedPrice || x?.quotedPrice || 0);
const priceMetrics = computed(() => {
  const a = price(ours.value),
    b = price(winner.value),
    c = Number(form.controlPrice || 0),
    d = c && a ? ((c - a) / c) * 100 : null,
    w = c && b ? ((c - b) / c) * 100 : null;
  return {
    discountRate: d,
    winnerPriceDifference: a && b ? a - b : null,
    relativePriceDifference: a && b ? ((a - b) / b) * 100 : null,
    discountRateDifference: d !== null && w !== null ? d - w : null,
  };
});
const analytics = computed(() => {
  const records = cases.value;
  const won = (item: any) => {
    const our = item.bids?.find((bid: any) => bid.isOurs);
    const winner =
      item.bids?.find((bid: any) => bid.isWinner) ||
      item.bids?.find((bid: any) => +bid.candidateRank === 1);
    return Boolean(our && winner && our.bidderName === winner.bidderName);
  };
  const group = (field: string) => {
    const map = new Map<string, { name: string; total: number; wins: number; rate: number }>();
    records.forEach((item: any) => {
      const name = String(item[field] || '未分类');
      const row = map.get(name) || { name, total: 0, wins: 0, rate: 0 };
      row.total++;
      if (won(item)) row.wins++;
      row.rate = row.total ? (row.wins / row.total) * 100 : 0;
      map.set(name, row);
    });
    return [...map.values()].sort((a, b) => b.total - a.total);
  };
  const discounts = records
    .map((item: any) => {
      const winner =
        item.bids?.find((bid: any) => bid.isWinner) ||
        item.bids?.find((bid: any) => +bid.candidateRank === 1);
      const value = Number(
          winner?.evaluatedPrice || winner?.correctedPrice || winner?.quotedPrice || 0,
        ),
        control = Number(item.controlPrice || 0);
      return control && value ? ((control - value) / control) * 100 : null;
    })
    .filter((value: any): value is number => value !== null);
  const causeMap = new Map<string, number>();
  records
    .filter((item: any) => !won(item))
    .flatMap((item: any) => item.causes || [])
    .forEach((cause: any) => causeMap.set(cause.category, (causeMap.get(cause.category) || 0) + 1));
  const wins = records.filter(won).length;
  return {
    total: records.length,
    wins,
    winRate: records.length ? (wins / records.length) * 100 : null,
    averageDiscount: discounts.length
      ? discounts.reduce((a: number, b: number) => a + b, 0) / discounts.length
      : null,
    regions: group('province'),
    professions: group('profession'),
    causes: [...causeMap]
      .map(([name, count]) => ({ name, count }))
      .sort((a, b) => b.count - a.count),
  };
});
const scoreGaps = computed(() =>
  form.scores
    .filter((x) => x.bidderName === ours.value?.bidderName)
    .map((x) => {
      const y = form.scores.find(
        (z) =>
          z.bidderName === winner.value?.bidderName &&
          z.category === x.category &&
          z.itemName === x.itemName,
      );
      return y
        ? {
            ...x,
            ourFinalScore: +x.finalScore || 0,
            leaderFinalScore: +y.finalScore || 0,
            scoreGap: (+y.finalScore || 0) - (+x.finalScore || 0),
            materialDifference: x.materialDifference || y.materialDifference,
          }
        : null;
    })
    .filter(Boolean),
);
const notify = (text: string, type = 'success') => {
  message.value = text;
  messageType.value = type;
  setTimeout(() => {
    if (message.value === text) message.value = '';
  }, 6000);
};
const money = (v: number | null) =>
  v === null
    ? '—'
    : new Intl.NumberFormat('zh-CN', { style: 'currency', currency: 'CNY' }).format(v);
const percent = (v: number | null) => (v === null ? '—' : `${v.toFixed(2)}%`);
const categoryLabel = (v: string) => scoreCategories.find((x) => x.value === v)?.label || v;
const targetLabel = (v: string) =>
  (({ template: '标书模板', cost_parameter: '成本参数', experience_rule: '经验规则' }) as any)[v] ||
  v;
const statusLabel = (v: string) =>
  (({ pending: '待审核', approved: '已通过', rejected: '已驳回', applied: '已应用' }) as any)[v] ||
  v;
function addBid() {
  form.bids.push(blankBid());
}
function addScore() {
  form.scores.push({
    localId: id(),
    bidderName: ours.value?.bidderName || '',
    category: 'technical',
    itemName: '',
    rawScore: 0,
    convertedScore: 0,
    stageScore: 0,
    finalScore: 0,
    maxScore: 0,
    evidence: '',
    materialDifference: '',
  });
}
function addCause() {
  form.causes.push({
    localId: id(),
    category: 'price',
    sourceType: 'official',
    description: '',
    evidence: '',
  });
}
function addImprovement() {
  form.improvements.push({
    localId: id(),
    category: 'price',
    action: '',
    owner: '',
    dueDate: '',
    status: 'todo',
    target: '',
    effect: '',
  });
}
function exclusive(field: 'isOurs' | 'isWinner', index: number) {
  if (!form.bids[index]?.[field]) return;
  form.bids.forEach((x, i) => {
    if (i !== index) x[field] = false;
  });
}
function resetCase() {
  Object.assign(form, blank());
  form.bids[0]!.isOurs = true;
  form.bids[1]!.isWinner = true;
  form.bids[1]!.candidateRank = 1;
  versions.value = [];
  knowledgeRequests.value = [];
  activeTab.value = 'bids';
}
function hydrate(data: any) {
  const fresh = blank();
  Object.assign(form, fresh, data, {
    id: +data.id,
    scope: { ...fresh.scope, ...data.scope },
    bids: (data.bids || []).map((x: any) => ({ ...x, localId: id() })),
    scores: (data.scores || []).map((x: any) => ({ ...x, localId: id() })),
    causes: (data.causes || []).map((x: any) => ({ ...x, localId: id() })),
    improvements: (data.improvements || []).map((x: any) => ({ ...x, localId: id() })),
  });
}
async function refresh() {
  const r = await fetch('/api/results/cases'),
    b = await r.json();
  if (!r.ok) throw Error(b.message || '读取失败');
  cases.value = b.data || [];
}
async function loadIntelligence() {
  const query = new URLSearchParams({
    page: String(noticePage.value),
    pageSize: '4',
    keyword: listKeyword.value,
  });
  const response = await fetch(`/api/results/intelligence/status?${query}`);
  const body = await response.json();
  if (!response.ok) throw Error(body.message || '读取实时情报失败');
  intelligence.source = body.sources?.[0] || null;
  intelligence.summary = body.summary || intelligence.summary;
  intelligence.notices = body.notices || [];
  intelligence.pagination = body.pagination || intelligence.pagination;
}
function applyNoticeFilter() {
  noticePage.value = 1;
  loadIntelligence().catch((error) =>
    notify(error instanceof Error ? error.message : '筛选失败', 'error'),
  );
}
function changeNoticePage(step: number) {
  noticePage.value = Math.min(
    intelligence.pagination.pages,
    Math.max(1, noticePage.value + step),
  );
  loadIntelligence().catch((error) =>
    notify(error instanceof Error ? error.message : '翻页失败', 'error'),
  );
}
function useQuestion(question: string) {
  chatQuestion.value = question;
}
function renderMarkdown(content: string) {
  const escaped = String(content || '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#039;');
  const lines = escaped.split(/\r?\n/);
  const output: string[] = [];
  const inline = (value: string) => value.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>');
  const tableCells = (line: string) => line
    .replace(/^\s*\||\|\s*$/g, '')
    .split('|')
    .map((cell) => inline(cell.trim()));
  for (let index = 0; index < lines.length; index += 1) {
    const line = lines[index] || '';
    const next = lines[index + 1] || '';
    if (/^\s*\|/.test(line) && /^\s*\|?(?:\s*:?-{3,}:?\s*\|)+\s*$/.test(next)) {
      const headers = tableCells(line);
      const rows: string[][] = [];
      index += 2;
      while (index < lines.length && /^\s*\|/.test(lines[index] || '')) {
        rows.push(tableCells(lines[index] || ''));
        index += 1;
      }
      index -= 1;
      output.push(`<div class="answer-table-wrap"><table class="answer-table"><thead><tr>${headers
        .map((cell) => `<th>${cell}</th>`).join('')}</tr></thead><tbody>${rows
        .map((row) => `<tr>${headers.map((_, cellIndex) => `<td>${row[cellIndex] || '—'}</td>`).join('')}</tr>`)
        .join('')}</tbody></table></div>`);
      continue;
    }
    const text = inline(line);
    if (/^#{1,4}\s+/.test(text)) output.push(`<h4>${text.replace(/^#{1,4}\s+/, '')}</h4>`);
    else if (/^\d+[.、]\s*/.test(text)) output.push(`<div class="answer-list numbered">${text}</div>`);
    else if (/^[-•]\s+/.test(text)) output.push(`<div class="answer-list">${text.replace(/^[-•]\s+/, '')}</div>`);
    else output.push(text.trim() ? `<p>${text}</p>` : '<div class="answer-space"></div>');
  }
  return output.join('');
}
async function copyAnswer(content: string) {
  try {
    await navigator.clipboard.writeText(content);
    notify('回答已复制');
  } catch {
    notify('复制失败，请手动选择文本', 'error');
  }
}
function toolLabel(tool: string) {
  return ({
    search_tender_project: '项目查询',
    search_company_bids: '企业中标查询',
    analyze_competitors: '竞争对手分析',
    analyze_bid_trends: '中标趋势统计',
    get_original_notice: '公告原文核验',
  } as Record<string, string>)[tool] || tool;
}
async function askIntelligence() {
  const question = chatQuestion.value.trim();
  if (!question || chatting.value) return;
  const history = chatMessages.value.slice(-8).map((item) => ({
    role: item.role,
    content: item.content,
  }));
  chatMessages.value.push({ role: 'user', content: question });
  chatQuestion.value = '';
  chatting.value = true;
  await nextTick();
  chatBody.value?.scrollTo({ top: chatBody.value.scrollHeight, behavior: 'smooth' });
  try {
    const response = await fetch('/api/results/intelligence/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question, history }),
    });
    const body = await response.json();
    if (!response.ok) throw Error(body.message || 'AI分析失败');
    chatMessages.value.push({
      role: 'assistant',
      content: body.answer,
      evidence: body.evidence || [],
      usedTools: body.usedTools || [],
      model: body.model,
    });
  } catch (error) {
    chatMessages.value.push({
      role: 'assistant',
      content: `暂时无法完成分析：${error instanceof Error ? error.message : 'AI调用失败'}`,
    });
  } finally {
    chatting.value = false;
    await nextTick();
    chatBody.value?.scrollTo({ top: chatBody.value.scrollHeight, behavior: 'smooth' });
  }
}
async function scanNotices() {
  scanning.value = true;
  try {
    const response = await fetch('/api/results/intelligence/scan', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ days: scanDays.value, keyword: scanKeyword.value }),
    });
    const body = await response.json();
    if (!response.ok) throw Error(body.message || '扫描失败');
    await loadIntelligence();
    notify(body.message);
  } catch (error) {
    notify(error instanceof Error ? error.message : '扫描失败', 'error');
    await loadIntelligence().catch(() => undefined);
  } finally {
    scanning.value = false;
  }
}
async function loadCase(caseId: number) {
  try {
    const r = await fetch(`/api/results/cases/${caseId}`),
      b = await r.json();
    if (!r.ok) throw Error(b.message || '读取失败');
    hydrate(b.data);
    versions.value = b.versions || [];
    knowledgeRequests.value = b.knowledgeRequests || [];
  } catch (e) {
    notify(e instanceof Error ? e.message : '读取失败', 'error');
  }
}
async function saveCase() {
  saving.value = true;
  try {
    const r = await fetch('/api/results/cases', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(form),
      }),
      b = await r.json();
    if (!r.ok) throw Error(b.message || '保存失败');
    notify(b.message);
    await refresh();
    await loadCase(b.id);
  } catch (e) {
    notify(e instanceof Error ? e.message : '保存失败', 'error');
  } finally {
    saving.value = false;
  }
}
const csv = (line: string) => {
  const out: string[] = [],
    chars = [...line];
  let value = '',
    quoted = false;
  for (let i = 0; i < chars.length; i++) {
    const c = chars[i];
    if (c === '"' && chars[i + 1] === '"') {
      value += '"';
      i++;
    } else if (c === '"') quoted = !quoted;
    else if (c === ',' && !quoted) {
      out.push(value.trim());
      value = '';
    } else value += c;
  }
  out.push(value.trim());
  return out;
};
async function importCsv(event: Event) {
  const input = event.target as HTMLInputElement,
    file = input.files?.[0];
  if (!file) return;
  try {
    const lines = (await file.text())
        .replace(/^\uFEFF/, '')
        .split(/\r?\n/)
        .filter(Boolean),
      headers = csv(lines.shift() || ''),
      aliases: any = {
        投标人: 'bidderName',
        报价: 'quotedPrice',
        修正价: 'correctedPrice',
        评标价: 'evaluatedPrice',
        有效性: 'validity',
        候选排名: 'candidateRank',
        我方: 'isOurs',
        中标: 'isWinner',
      };
    form.bids = lines.map((line) => {
      const bid: any = blankBid();
      csv(line).forEach((v, i) => {
        const key = aliases[headers[i] || ''] || headers[i];
        if (['quotedPrice', 'correctedPrice', 'evaluatedPrice', 'candidateRank'].includes(key))
          bid[key] = +v || 0;
        else if (['isOurs', 'isWinner'].includes(key)) bid[key] = ['1', '是', 'true'].includes(v);
        else if (key === 'validity')
          bid[key] = v === '无效' ? 'invalid' : v === '待确认' ? 'pending' : 'valid';
        else if (key) bid[key] = v;
      });
      return bid;
    });
    notify(`已导入 ${form.bids.length} 家投标人`);
  } catch {
    notify('CSV解析失败，请检查标准表头', 'error');
  } finally {
    input.value = '';
  }
}
async function submitKnowledge() {
  try {
    const r = await fetch(`/api/results/cases/${form.id}/knowledge-requests`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ...knowledge, requestedBy: form.operator }),
      }),
      b = await r.json();
    if (!r.ok) throw Error(b.message || '提交失败');
    knowledge.targetName = '';
    knowledge.proposedChange = '';
    await loadCase(form.id!);
    notify('已提交审核');
  } catch (e) {
    notify(e instanceof Error ? e.message : '提交失败', 'error');
  }
}
async function reviewKnowledge(requestId: number, approved: boolean) {
  try {
    const r = await fetch(`/api/results/knowledge-requests/${requestId}/review`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ approved, reviewer: reviewer.value }),
      }),
      b = await r.json();
    if (!r.ok) throw Error(b.message || '审核失败');
    await loadCase(form.id!);
    notify(approved ? '已审核通过' : '已驳回');
  } catch (e) {
    notify(e instanceof Error ? e.message : '审核失败', 'error');
  }
}
onMounted(() => {
  Promise.all([refresh(), loadIntelligence()]).catch((e) =>
    notify(e instanceof Error ? e.message : '数据库不可用', 'error'),
  );
});
</script>

<style scoped lang="scss">
.result-workbench {
  padding-bottom: 28px;
}
.header-actions {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}
.primary,
.secondary,
.link-button {
  display: inline-flex;
  height: 36px;
  padding: 0 14px;
  align-items: center;
  justify-content: center;
  gap: 6px;
  color: #effaff;
  background: linear-gradient(180deg, #168fea, #0d5fbd);
  border: 1px solid rgb(71 194 255/50%);
  border-radius: 4px;
  cursor: pointer;
}
.secondary {
  color: #a8d6ef;
  background: #092e59;
  border-color: #256590;
}
.secondary input {
  display: none;
}
.primary:disabled {
  opacity: 0.4;
}
.notice {
  margin-bottom: 12px;
  padding: 10px;
  color: #86e8c3;
  background: #0b493e;
  border: 1px solid #257d69;
}
.notice.error {
  color: #ff9caf;
  background: #4b1830;
  border-color: #8c304c;
}
.intelligence-panel {
  margin-bottom: 14px;
}
.intelligence-toolbar {
  display: grid;
  grid-template-columns: minmax(260px, 1fr) 260px 150px auto;
  gap: 12px;
  align-items: end;
  padding: 15px 16px;
}
.intelligence-toolbar label {
  display: grid;
  gap: 5px;
}
.intelligence-toolbar label span,
.source-state span {
  color: #799fbd;
  font-size: 10px;
}
.source-state {
  display: flex;
  gap: 10px;
  align-items: center;
}
.source-state i {
  width: 9px;
  height: 9px;
  background: #ff7f91;
  border-radius: 50%;
  box-shadow: 0 0 10px currentcolor;
}
.source-state i.online {
  color: #4ee5ae;
  background: #4ee5ae;
}
.source-state div {
  display: grid;
  gap: 4px;
}
.source-state b {
  color: #e6f5ff;
}
.intelligence-summary {
  display: flex;
  gap: 24px;
  padding: 0 16px 12px;
  color: #799fbd;
}
.intelligence-summary b {
  margin-left: 4px;
  color: #5fd6f7;
}
.agent-chat {
  position: relative;
  margin: 0 16px 16px;
  overflow: hidden;
  background:
    radial-gradient(circle at 18% 28%, rgb(111 151 244 / 28%), transparent 34%),
    radial-gradient(circle at 78% 18%, rgb(130 165 242 / 25%), transparent 38%),
    linear-gradient(180deg, #eef4ff 0%, #f7f9fe 72%, #edf3ff 100%);
  border: 1px solid #b9c9ec;
  border-radius: 12px;
  box-shadow: inset 0 1px rgb(255 255 255 / 85%);
}
.agent-chat::before {
  position: absolute;
  inset: 0;
  pointer-events: none;
  background-image:
    linear-gradient(rgb(113 143 199 / 7%) 1px, transparent 1px),
    linear-gradient(90deg, rgb(113 143 199 / 7%) 1px, transparent 1px);
  background-size: 74px 74px;
  content: '';
}
.chat-heading {
  position: relative;
  z-index: 1;
  display: flex;
  justify-content: space-between;
  padding: 14px 20px;
  color: #263b68;
  background: rgb(255 255 255 / 55%);
  border-bottom: 1px solid #c8d5ef;
  backdrop-filter: blur(10px);
}
.chat-heading > div {
  display: flex;
  gap: 7px;
  align-items: center;
  font-size: 16px;
}
.chat-heading span {
  color: #7787a8;
  font-size: 12px;
}
.chat-body {
  position: relative;
  z-index: 1;
  display: block;
  max-height: 650px;
  min-height: 460px;
  padding: 34px 28px 48px;
  overflow: auto;
  scrollbar-color: #b2bfda transparent;
  scrollbar-width: thin;
}
.chat-welcome {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-content: center;
  justify-content: center;
  min-height: 330px;
  color: #586b94;
}
.robot-logo {
  display: grid;
  width: 92px;
  height: 92px;
  margin: 0 calc(50% - 46px) 6px;
  place-items: center;
  color: #fff;
  background: linear-gradient(145deg, #6e96f7, #426de2);
  border: 7px solid rgb(255 255 255 / 70%);
  border-radius: 28px;
  box-shadow: 0 18px 45px rgb(70 105 205 / 30%);
}
.robot-logo .q-icon {
  font-size: 54px;
}
.chat-welcome b {
  width: 100%;
  color: #26385f;
  text-align: center;
  font-size: 20px;
}
.chat-welcome p {
  width: 100%;
  margin: -2px 0 12px;
  color: #7b89a7;
  text-align: center;
}
.chat-welcome button,
.feed-toolbar button,
.feed-pagination button {
  padding: 7px 10px;
  color: #8edfff;
  background: #0a315d;
  border: 1px solid #286c98;
  cursor: pointer;
}
.chat-welcome button {
  padding: 9px 16px;
  color: #405c9d;
  background: rgb(255 255 255 / 68%);
  border: 1px solid #bdccef;
  border-radius: 18px;
  box-shadow: 0 4px 14px rgb(82 112 178 / 8%);
}
.chat-welcome button:hover {
  color: #fff;
  background: #557ee7;
  border-color: #557ee7;
}
.chat-message {
  display: grid;
  grid-template-columns: 30px minmax(0, 1fr);
  width: min(100%, 1120px);
  gap: 18px;
  align-items: start;
  margin: 0 auto 26px;
}
.chat-message > span {
  display: grid;
  width: 30px;
  height: 30px;
  place-items: center;
  color: #fff;
  background: #557ee7;
  border-radius: 50%;
  font-weight: 700;
}
.chat-message.user {
  grid-template-columns: minmax(0, 1fr) 30px;
}
.chat-message.user > span {
  grid-column: 2;
  grid-row: 1;
  color: #fff;
  background: #6d88d7;
}
.chat-message.user > div {
  justify-self: end;
  width: fit-content;
  max-width: 78%;
  color: #fff;
  background: #557ee7;
  border-color: #557ee7;
  font-size: 15px;
}
.chat-message > div {
  max-width: 100%;
  padding: 3px 0;
  color: #283b65;
  white-space: pre-wrap;
  background: transparent;
  border: 0;
  border-radius: 5px;
}
.chat-message.user > div {
  padding: 11px 15px;
}
.chat-message p {
  margin: 0;
  line-height: 1.85;
}
.assistant-content {
  color: #273858;
  font-size: 16px;
  line-height: 1.9;
  letter-spacing: 0.01em;
  white-space: normal;
}
.assistant-content :deep(p) {
  margin: 0 0 15px;
}
.assistant-content :deep(h4) {
  margin: 28px 0 12px;
  color: #162b55;
  font-size: 20px;
  line-height: 1.45;
  letter-spacing: 0;
}
.assistant-content :deep(strong) {
  color: #1d315e;
  font-weight: 650;
}
.assistant-content :deep(.answer-list) {
  position: relative;
  margin: 8px 0;
  padding-left: 22px;
}
.assistant-content :deep(.answer-list:not(.numbered)::before) {
  position: absolute;
  left: 3px;
  color: #557ee7;
  content: '•';
}
.assistant-content :deep(.answer-space) {
  height: 9px;
}
.assistant-content :deep(.answer-table-wrap) {
  overflow-x: auto;
  margin: 12px 0 18px;
  border: 1px solid #cbd6ec;
  border-radius: 8px;
}
.assistant-content :deep(.answer-table) {
  width: 100%;
  min-width: 760px;
  border-collapse: collapse;
  font-size: 14px;
}
.assistant-content :deep(.answer-table th),
.assistant-content :deep(.answer-table td) {
  padding: 10px 12px;
  text-align: left;
  white-space: nowrap;
  border-right: 1px solid #d7e0f1;
  border-bottom: 1px solid #d7e0f1;
}
.assistant-content :deep(.answer-table th) {
  color: #1d3567;
  font-weight: 700;
  background: #edf3ff;
}
.assistant-content :deep(.answer-table tr:last-child td) {
  border-bottom: 0;
}
.tool-badges {
  display: flex;
  flex-wrap: wrap;
  gap: 7px;
  align-items: center;
  margin-top: 12px;
}
.tool-badges small {
  color: #7382a1;
  font-weight: 600;
}
.tool-badges span {
  padding: 4px 9px;
  color: #315bc8;
  font-size: 12px;
  background: #edf2ff;
  border: 1px solid #c8d5f6;
  border-radius: 999px;
}
.chat-evidence {
  display: grid;
  gap: 5px;
  margin-top: 10px;
  padding-top: 8px;
  border-top: 1px solid #cbd5ea;
}
.chat-evidence small {
  color: #7382a1;
  font-weight: 600;
}
.chat-evidence a {
  color: #426bd8;
  font-size: 12px;
  line-height: 1.6;
}
.chat-input {
  position: relative;
  z-index: 1;
  display: grid;
  grid-template-columns: 1fr auto;
  width: min(calc(100% - 48px), 1100px);
  gap: 10px;
  align-items: end;
  margin: 0 auto 18px;
  padding: 14px 14px 12px 20px;
  background: rgb(255 255 255 / 76%);
  border: 1px solid #bdcbee;
  border-radius: 24px;
  box-shadow: 0 16px 40px rgb(76 106 174 / 18%);
  backdrop-filter: blur(12px);
}
.chat-input textarea {
  min-height: 66px;
  max-height: 190px;
  padding: 8px 0 3px;
  color: #263a66;
  font-size: 15px;
  line-height: 1.65;
  background: transparent;
  border: 0;
  outline: none;
  resize: vertical;
}
.chat-send {
  display: grid;
  width: 42px;
  height: 42px;
  place-items: center;
  color: #fff;
  background: #557ee7;
  border: 0;
  border-radius: 50%;
  cursor: pointer;
}
.chat-send:disabled {
  opacity: 0.35;
}
.input-hint {
  grid-column: 1;
  color: #8996b1;
  font-size: 11px;
}
.copy-answer {
  display: inline-flex;
  gap: 4px;
  align-items: center;
  margin-top: 12px;
  padding: 4px 7px;
  color: #7987a5;
  background: transparent;
  border: 0;
  cursor: pointer;
  font-size: 12px;
}
.copy-answer:hover {
  color: #426bd8;
}
.thinking {
  display: flex;
  gap: 5px;
  align-items: center;
}
.thinking i {
  width: 6px;
  height: 6px;
  background: #557ee7;
  border-radius: 50%;
  animation: thinking 1.1s infinite ease-in-out;
}
.thinking i:nth-child(2) {
  animation-delay: 0.15s;
}
.thinking i:nth-child(3) {
  animation-delay: 0.3s;
}
.thinking small {
  margin-left: 5px;
  color: #72809e;
}
@keyframes thinking {
  0%,
  60%,
  100% {
    opacity: 0.35;
    transform: translateY(0);
  }
  30% {
    opacity: 1;
    transform: translateY(-4px);
  }
}
.feed-toolbar {
  display: grid;
  grid-template-columns: 1fr 320px auto auto;
  gap: 8px;
  align-items: center;
  padding: 0 16px 10px;
}
.feed-toolbar b {
  color: #dff5ff;
  font-size: 14px;
}
.feed-toolbar input,
.feed-toolbar select {
  height: 32px;
}
.inline-pagination {
  display: flex;
  gap: 6px;
  align-items: center;
  color: #789fbc;
  white-space: nowrap;
}
.inline-pagination button {
  display: grid;
  width: 32px;
  height: 32px;
  padding: 0;
  place-items: center;
}
.inline-pagination button:disabled {
  opacity: 0.35;
  cursor: not-allowed;
}
.database-total {
  padding: 0 16px 14px;
  color: #648ba8;
  font-size: 10px;
  text-align: right;
}
.notice-feed {
  display: grid;
  grid-template-columns: 1fr;
  gap: 7px;
  padding: 0 16px 16px;
}
.notice-feed article {
  display: grid;
  grid-template-columns: minmax(300px, 0.8fr) minmax(320px, 1.2fr) auto;
  gap: 8px 12px;
  align-items: center;
  padding: 12px;
  background: #071f45;
  border: 1px solid #1b527d;
}
.notice-feed article > div:first-child {
  display: grid;
  gap: 5px;
}
.notice-feed article b {
  color: #e2f3ff;
}
.notice-feed article small {
  color: #688da9;
}
.notice-feed article p {
  grid-column: auto;
  max-height: 38px;
  margin: 0;
  overflow: hidden;
  color: #7fa5c1;
  font-size: 11px;
  line-height: 19px;
}
.notice-tag {
  width: max-content;
  padding: 2px 6px;
  color: #68dcff;
  background: #0a3c6a;
  font-size: 10px;
}
.notice-actions {
  display: flex;
  gap: 6px;
  align-items: start;
}
.notice-actions a,
.notice-actions button {
  padding: 5px 8px;
  color: #7de3ff;
  white-space: nowrap;
  text-decoration: none;
  background: #0a3c6a;
  border: 1px solid #246b96;
  cursor: pointer;
}
.notice-actions .muted {
  color: #829eb4;
  background: transparent;
}
.workspace-grid {
  display: grid;
  grid-template-columns: 245px minmax(0, 1fr);
  gap: 14px;
}
.main-column {
  display: grid;
  gap: 14px;
  min-width: 0;
}
.case-list {
  align-self: start;
  overflow: hidden;
}
.case-list > button {
  display: grid;
  width: 100%;
  gap: 4px;
  padding: 13px 15px;
  color: #8eafc8;
  text-align: left;
  background: transparent;
  border: 0;
  border-bottom: 1px solid rgb(56 119 170/18%);
  cursor: pointer;
}
.case-list > button.active {
  background: #0b3b69;
  box-shadow: inset 3px 0 #38c9ef;
}
.case-list strong {
  color: #dcefff;
}
.case-list small {
  color: #557b9b;
}
.form-grid {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 12px;
  padding: 16px;
}
.form-grid label,
.knowledge label {
  display: grid;
  gap: 5px;
}
.form-grid span,
.knowledge label span {
  color: #7fa5c1;
  font-size: 10px;
}
.form-grid .wide {
  grid-column: span 2;
}
.tabs {
  display: flex;
  gap: 6px;
  padding: 8px;
  background: #071f45;
  border: 1px solid #1b527d;
}
.tabs button {
  display: flex;
  gap: 6px;
  padding: 9px 15px;
  color: #799fbd;
  background: transparent;
  border: 1px solid transparent;
}
.tabs button.active {
  color: #fff;
  background: #0a4c82;
  border-color: #2c7fae;
}
.data-panel {
  min-width: 0;
}
:deep(.link-button) {
  display: inline-flex;
  height: 30px;
  padding: 0 12px;
  align-items: center;
  justify-content: center;
  color: #5ddcff;
  background: transparent;
  border: 1px solid #26729e;
  border-radius: 4px;
  cursor: pointer;
}
.table-wrap {
  margin: 16px;
  overflow: auto;
  border: 1px solid #194f7a;
}
.table-wrap table {
  width: 100%;
  min-width: 1050px;
  border-collapse: collapse;
}
.score-table table {
  min-width: 1450px;
}
.table-wrap th,
.table-wrap td {
  padding: 8px;
  text-align: left;
  border-bottom: 1px solid rgb(56 119 170/24%);
  font-size: 10px;
}
.table-wrap th {
  color: #9cc4df;
  background: #0a2d58;
}
.table-wrap td input:not([type='checkbox']),
.table-wrap td select {
  width: 100%;
}
input,
select,
textarea {
  min-width: 0;
  color: #e6f5ff;
  background: #061d40;
  border: 1px solid #205786;
  border-radius: 3px;
}
input,
select {
  height: 34px;
  padding: 0 8px;
}
textarea {
  min-height: 78px;
  padding: 8px;
}
.danger {
  width: 30px;
  height: 30px;
  color: #ff8097;
  background: transparent;
  border: 1px solid #71324b;
}
.metrics {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 10px;
  padding: 0 16px 16px;
}
.metrics article {
  display: grid;
  gap: 6px;
  padding: 14px;
  background: #082650;
  border: 1px solid #1b527d;
}
.metrics span {
  color: #799fbd;
}
.metrics b {
  color: #f0faff;
  font-size: 17px;
}
.analytics-kpis {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 10px;
  padding: 16px;
}
.analytics-kpis article {
  display: grid;
  gap: 7px;
  padding: 15px;
  background: #082650;
  border: 1px solid #1b527d;
}
.analytics-kpis span,
.analytics-grid span {
  color: #799fbd;
  font-size: 11px;
}
.analytics-kpis b {
  color: #64dcff;
  font-size: 20px;
}
.analytics-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 12px;
  padding: 0 16px 16px;
}
.analytics-grid > div {
  min-height: 180px;
  padding: 14px;
  background: #071f45;
  border: 1px solid #1b527d;
}
.analytics-grid h3 {
  margin: 0 0 10px;
  color: #dcefff;
  font-size: 14px;
}
.analytics-grid article {
  display: flex;
  justify-content: space-between;
  gap: 10px;
  padding: 8px 0;
  border-bottom: 1px solid rgb(50 111 160/25%);
}
.analytics-grid b {
  color: #e3f4ff;
  font-size: 11px;
}
.gap-list {
  display: grid;
  gap: 8px;
  padding: 0 16px 16px;
}
.gap-list h3,
.knowledge h3 {
  margin: 0;
  color: #dcefff;
  font-size: 16px;
  font-weight: 600;
  line-height: 1.4;
}
.gap-list article {
  display: grid;
  grid-template-columns: 1fr auto;
  gap: 5px;
  padding: 12px;
  background: #071f45;
  border: 1px solid #1b527d;
}
.gap-list p {
  grid-column: 1/-1;
  margin: 0;
}
.card-list {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 12px;
  padding: 16px;
}
.card-list article {
  display: grid;
  gap: 8px;
  padding: 12px;
  background: #071f45;
  border: 1px solid #1b527d;
}
.card-list article > div {
  display: grid;
  grid-template-columns: 1fr 1fr auto;
  gap: 8px;
}
.knowledge {
  display: grid;
  grid-template-columns: 1fr 1.2fr;
  gap: 16px;
  padding: 0 16px 16px;
}
.knowledge > div {
  display: grid;
  align-content: start;
  gap: 10px;
  padding: 14px;
  background: #071f45;
  border: 1px solid #1b527d;
}
.knowledge article {
  display: grid;
  grid-template-columns: 1fr auto;
  gap: 6px;
  padding: 10px;
  border-bottom: 1px solid #1b527d;
}
.knowledge article p,
.knowledge article div {
  grid-column: 1/-1;
}
.knowledge article div {
  display: flex;
  gap: 7px;
}
.status-pending {
  color: #ffbd63;
}
.status-approved {
  color: #5ee2b3;
}
.status-rejected {
  color: #ff8499;
}
.versions {
  display: flex;
  gap: 10px;
  padding: 14px;
  overflow: auto;
}
.versions article {
  display: grid;
  min-width: 220px;
  gap: 4px;
  padding: 11px;
  background: #071f45;
  border: 1px solid #1b527d;
}
.versions b {
  color: #5fd6f7;
}
.empty {
  padding: 18px;
  color: #577d9d;
  text-align: center;
}
@media (max-width: 1100px) {
  .intelligence-toolbar {
    grid-template-columns: 1fr 1fr;
  }
  .notice-feed {
    grid-template-columns: 1fr;
  }
  .notice-feed article {
    grid-template-columns: 1fr auto;
  }
  .notice-feed article p {
    grid-column: 1/-1;
  }
  .workspace-grid {
    grid-template-columns: 1fr;
  }
  .case-list {
    display: none;
  }
  .form-grid {
    grid-template-columns: repeat(2, 1fr);
  }
  .knowledge {
    grid-template-columns: 1fr;
  }
}
@media (max-width: 700px) {
  .intelligence-toolbar {
    grid-template-columns: 1fr;
  }
  .feed-toolbar {
    grid-template-columns: 1fr;
  }
  .chat-heading {
    display: grid;
    gap: 4px;
  }
  .chat-input {
    grid-template-columns: 1fr;
  }
  .form-grid,
  .metrics,
  .card-list {
    grid-template-columns: 1fr;
  }
  .form-grid .wide {
    grid-column: auto;
  }
  .tabs {
    overflow: auto;
  }
  .tabs button {
    white-space: nowrap;
  }
}
</style>
