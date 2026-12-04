<template>
  <q-page class="business-page review-center">
    <header class="review-header">
      <div>
        <div class="page-eyebrow">AI BID REVIEW & DECISION CENTER</div>
        <h1>AI投标复盘与决策中心</h1>
      </div>
      <div class="header-actions">
        <button class="secondary" @click="dataSourceOpen = true"><q-icon name="database" />数据源中心</button>
        <button class="secondary" @click="newProjectOpen = true"><q-icon name="add" />新建复盘项目</button>
      </div>
    </header>

    <div v-if="message" class="notice" :class="{ error: messageType === 'error' }">{{ message }}</div>

    <section class="project-bar">
      <div class="project-select-block">
        <span>当前复盘项目</span>
        <button class="project-selector" @click="projectSelectorOpen = true">
          <q-icon name="search" />
          <div>
            <b>{{ currentReviewProject?.projectName || '搜索项目名称 / 项目编号 / 招标人' }}</b>
            <small v-if="currentReviewProject">{{ currentReviewProject.projectId }} · {{ currentReviewProject.province }}{{ currentReviewProject.city ? ` / ${currentReviewProject.city}` : '' }}</small>
          </div>
          <q-icon name="expand_more" />
        </button>
      </div>
      <div class="review-overview">
        <article><span>项目状态</span><b :class="`review-state ${reviewState.toLowerCase()}`">{{ reviewStateLabel(reviewState) }}</b></article>
        <article><span>项目数据完整度</span><b>{{ reviewProgress }}%</b><i><em :style="{ width: `${reviewProgress}%` }"></em></i></article>
        <article><span>统一项目ID</span><b>{{ currentReviewProject?.projectId || '尚未选择' }}</b></article>
      </div>
    </section>

    <div class="review-layout">
      <aside class="agent-nav tech-panel">
        <div class="panel-heading"><h2 class="panel-title"><q-icon name="hub" />AI智能体</h2></div>
        <button v-for="(agent, index) in agents" :key="agent.key" :class="{ active: activeAgent === agent.key }" @click="selectAgent(agent.key)">
          <i>{{ index + 1 }}</i><div><b>{{ agent.label }}</b><small>{{ agent.description }}</small></div>
          <span :class="`agent-status ${agent.status}`">{{ agentStatusLabel(agent.status) }}</span>
        </button>
        <div class="agent-help"><q-icon name="verified_user" /><p>所有AI结论必须关联项目事实或证据，计算指标由程序生成。</p></div>
      </aside>

      <main class="agent-workspace">
        <section v-if="!currentReviewProject" class="tech-panel empty-project">
          <q-icon name="folder_open" /><h2>请选择一个复盘项目</h2><p>项目选择器只展示已进入企业复盘项目库的项目，不直接罗列全部公告。</p>
          <button class="primary" @click="projectSelectorOpen = true">选择复盘项目</button>
        </section>

        <template v-else>
          <div v-if="activeAgentLimitations.length" class="agent-limitation"><q-icon name="warning" /><span>当前缺少{{ activeAgentLimitations.join('、') }}数据，本智能体只能进行部分分析。</span></div>
          <section v-if="activeAgent === 'project'" class="tech-panel agent-panel">
            <div class="panel-heading"><div><h2 class="panel-title"><q-icon name="fact_check" />项目解析智能体</h2><p>确认公告归并后的项目事实；确认后才进入正式复盘数据。</p></div><span class="panel-meta">{{ currentReviewProject.projectId }}</span></div>
            <div class="form-grid review-facts">
              <label><span>项目名称</span><input v-model="form.projectName" /></label>
              <label><span>项目编号</span><input v-model="projectCode" /></label>
              <label><span>标段编号</span><input v-model="form.scope.sectionCode" /></label>
              <label><span>招标人</span><input v-model="tenderer" /></label>
              <label><span>省份</span><input v-model="form.province" /></label>
              <label><span>城市</span><input v-model="form.city" /></label>
              <label><span>工程专业</span><input v-model="form.profession" /></label>
              <label><span>工程类型</span><input v-model="form.projectType" /></label>
              <label><span>项目等级</span><select v-model="form.projectGrade"><option>A</option><option>B</option><option>C</option></select></label>
              <label><span>评标办法</span><input v-model="evaluationMethod" /></label>
              <label><span>招标控制价（元）</span><input v-model.number="nullableControlPrice" type="number" placeholder="缺失时请留空" /></label>
              <label><span>开标日期</span><input v-model="form.openingDate" type="date" /></label>
            </div>
            <div v-if="!hasControlPrice" class="calculation-warning"><q-icon name="warning" />缺少招标控制价，无法计算下浮率。</div>
            <PanelTitle icon="groups" title="投标人、报价与候选排名" action="新增投标人" @action="addBid" />
            <div class="table-wrap compact-table"><table><thead><tr><th>投标人</th><th>报价</th><th>修正价</th><th>评标价</th><th>有效性</th><th>排名</th><th>我方</th><th>中标</th><th></th></tr></thead><tbody>
              <tr v-for="(bid, index) in form.bids" :key="bid.localId"><td><input v-model="bid.bidderName" /></td><td><input v-model.number="bid.quotedPrice" type="number" /></td><td><input v-model.number="bid.correctedPrice" type="number" /></td><td><input v-model.number="bid.evaluatedPrice" type="number" /></td><td><select v-model="bid.validity"><option value="valid">有效</option><option value="invalid">无效</option><option value="pending">待确认</option></select></td><td><input v-model.number="bid.candidateRank" type="number" /></td><td><input v-model="bid.isOurs" type="checkbox" @change="exclusive('isOurs', index)" /></td><td><input v-model="bid.isWinner" type="checkbox" @change="exclusive('isWinner', index)" /></td><td><button class="danger" @click="form.bids.splice(index, 1)"><q-icon name="delete" /></button></td></tr>
            </tbody></table></div>
            <div class="metrics"><article><span>我方下浮率</span><b>{{ percent(priceMetrics.discountRate) }}</b></article><article><span>中标下浮率</span><b>{{ percent(winnerDiscountRate) }}</b></article><article><span>我方与中标价差</span><b>{{ money(priceMetrics.winnerPriceDifference) }}</b></article><article><span>相对价差</span><b>{{ percent(priceMetrics.relativePriceDifference) }}</b></article><article><span>下浮率差</span><b>{{ percent(priceMetrics.discountRateDifference) }}</b></article></div>
            <div class="workspace-actions"><button class="secondary" @click="notify('已重新读取当前项目事实')">重新解析</button><button class="secondary" @click="notify('可直接修改字段，保存时将形成新事实版本')">人工修正</button><button class="primary" @click="saveFacts">确认项目事实并保存</button></div>
          </section>

          <section v-else-if="activeAgent === 'score'" class="tech-panel agent-panel">
            <div class="panel-heading"><div><h2 class="panel-title"><q-icon name="score" />评分差距智能体</h2><p>确定性计算总分与评分项差距，AI只解释已确认指标。</p></div></div>
            <div class="score-summary"><article><span>我方总分</span><b>{{ scoreTotals.ours.toFixed(2) }}</b></article><article><span>中标方总分</span><b>{{ scoreTotals.winner.toFixed(2) }}</b></article><article><span>总分差距</span><b>{{ scoreTotals.gap.toFixed(2) }}</b></article></div>
            <div class="analysis-callout">{{ scoreConclusion }}</div>
            <PanelTitle icon="table_chart" title="评分差距明细" action="新增评分项" @action="addScore" />
            <div class="table-wrap"><table><thead><tr><th>投标人</th><th>类别</th><th>评分项</th><th>满分</th><th>最终分</th><th>证据</th><th></th></tr></thead><tbody><tr v-for="(score,index) in form.scores" :key="score.localId"><td><select v-model="score.bidderName"><option v-for="bid in form.bids" :key="bid.localId" :value="bid.bidderName">{{ bid.bidderName || '未命名' }}</option></select></td><td><select v-model="score.category"><option v-for="item in scoreCategories" :key="item.value" :value="item.value">{{ item.label }}</option></select></td><td><input v-model="score.itemName" /></td><td><input v-model.number="score.maxScore" type="number" /></td><td><input v-model.number="score.finalScore" type="number" /></td><td><input v-model="score.evidence" /></td><td><button class="danger" @click="form.scores.splice(index,1)"><q-icon name="delete" /></button></td></tr></tbody></table></div>
            <div class="gap-list"><article v-for="gap in scoreGaps" :key="gap.itemName"><b>{{ categoryLabel(gap.category) }} · {{ gap.itemName }}</b><span>我方 {{ gap.ourFinalScore }} / 中标方 {{ gap.leaderFinalScore }} / 差距 {{ gap.scoreGap }}</span><p>{{ gap.materialDifference || '证据差异待确认' }}</p></article><div v-if="!scoreGaps.length" class="empty">录入我方与中标方同名评分项后自动对比</div></div>
          </section>

          <section v-else-if="activeAgent === 'cause'" class="tech-panel agent-panel">
            <div class="panel-heading"><div><h2 class="panel-title"><q-icon name="psychology" />原因诊断智能体</h2><p>每条诊断均保存类型、影响、证据、置信度和人工确认状态。</p></div><button class="link-button" @click="addCause">新增原因</button></div>
            <div class="cause-grid"><article v-for="(cause,index) in form.causes" :key="cause.localId"><div><select v-model="cause.category"><option v-for="item in causeCategories" :key="item.value" :value="item.value">{{ item.label }}</option></select><select v-model="cause.impactLevel"><option value="high">高影响</option><option value="medium">中影响</option><option value="low">低影响</option></select><button class="danger" @click="form.causes.splice(index,1)"><q-icon name="delete" /></button></div><label><span>原因描述</span><textarea v-model="cause.description" /></label><label><span>关联评分项</span><input v-model="cause.scoreItem" /></label><label><span>证据来源与内容</span><textarea v-model="cause.evidence" /></label><div class="cause-footer"><label>AI置信度 <input v-model.number="cause.confidence" type="number" min="0" max="100" /></label><select v-model="cause.reviewStatus"><option value="pending">待审核</option><option value="accepted">已接受</option><option value="rejected">已驳回</option></select></div></article><div v-if="!form.causes.length" class="empty">尚未形成原因诊断</div></div>
          </section>

          <section v-else-if="activeAgent === 'history'" class="tech-panel agent-panel">
            <div class="panel-heading"><div><h2 class="panel-title"><q-icon name="query_stats" />历史对标智能体</h2><p>历史统计只使用已完成复盘项目；相似项目检索条件与结果保持可追溯。</p></div></div>
            <div class="analytics-kpis"><article><span>已保存项目</span><b>{{ analytics.total }}</b></article><article><span>中标项目</span><b>{{ analytics.wins }}</b></article><article><span>整体中标率</span><b>{{ percent(analytics.winRate) }}</b></article><article><span>平均中标下浮率</span><b>{{ percent(analytics.averageDiscount) }}</b></article></div>
            <div class="analysis-callout">当前相似项目样本不足时，系统不会推断历史规律。完成更多复盘后，将按地区、专业、评标办法、规模和竞争对手检索。</div>
            <div class="analytics-grid"><div><h3>区域表现</h3><article v-for="row in analytics.regions" :key="row.name"><span>{{ row.name }}</span><b>{{ row.wins }}/{{ row.total }} · {{ percent(row.rate) }}</b></article></div><div><h3>专业表现</h3><article v-for="row in analytics.professions" :key="row.name"><span>{{ row.name }}</span><b>{{ row.wins }}/{{ row.total }} · {{ percent(row.rate) }}</b></article></div><div><h3>主要原因</h3><article v-for="row in analytics.causes" :key="row.name"><span>{{ categoryLabel(row.name) }}</span><b>{{ row.count }}次</b></article></div></div>
          </section>

          <section v-else class="tech-panel agent-panel">
            <div class="panel-heading"><div><h2 class="panel-title"><q-icon name="published_with_changes" />整改与知识智能体</h2><p>整改措施可执行、可验证；知识建议必须经过人工审核才能进入正式知识库。</p></div><button class="link-button" @click="addImprovement">新增整改措施</button></div>
            <div class="table-wrap"><table><thead><tr><th>问题类型</th><th>整改措施</th><th>优先级</th><th>责任人</th><th>截止日期</th><th>目标</th><th>验证指标/效果</th><th>状态</th></tr></thead><tbody><tr v-for="item in form.improvements" :key="item.localId"><td><select v-model="item.category"><option v-for="category in causeCategories" :key="category.value" :value="category.value">{{ category.label }}</option></select></td><td><input v-model="item.action" /></td><td><select v-model="item.priority"><option>高</option><option>中</option><option>低</option></select></td><td><input v-model="item.owner" /></td><td><input v-model="item.dueDate" type="date" /></td><td><input v-model="item.target" /></td><td><input v-model="item.effect" /></td><td><select v-model="item.status"><option value="todo">待执行</option><option value="doing">执行中</option><option value="done">已完成</option><option value="verified">已验证</option></select></td></tr></tbody></table></div>
            <div class="knowledge"><div><h3>知识更新建议</h3><label><span>知识类型</span><select v-model="knowledge.targetType"><option value="template">标书模板</option><option value="cost_parameter">成本参数</option><option value="experience_rule">经验规则</option></select></label><label><span>适用对象</span><input v-model="knowledge.targetName" /></label><label><span>建议内容</span><textarea v-model="knowledge.proposedChange" /></label><button class="primary" :disabled="!form.id" @click="submitKnowledge">提交人工审核</button></div><div><h3>审核记录</h3><article v-for="request in knowledgeRequests" :key="request.id"><b>{{ targetLabel(request.target_type) }} · {{ request.target_name }}</b><span :class="`status-${request.status}`">{{ statusLabel(request.status) }}</span><p>{{ request.proposed_change }}</p><div v-if="request.status==='pending'"><input v-model="reviewer" placeholder="审核人"/><button @click="reviewKnowledge(request.id,true)">通过</button><button @click="reviewKnowledge(request.id,false)">驳回</button></div></article><div v-if="!knowledgeRequests.length" class="empty">暂无知识更新审核记录</div></div></div>
          </section>

          <footer class="review-savebar"><span>只有“已完成复盘”项目才进入历史统计与对标。</span><div><button class="secondary" :disabled="saving" @click="saveReviewState('DRAFT')">暂存草稿</button><button class="secondary" :disabled="saving" @click="saveReviewState('SAVED')">保存当前复盘</button><button class="primary" :disabled="saving" @click="saveReviewState('COMPLETED')">完成复盘</button></div></footer>
        </template>
      </main>

      <aside class="project-context tech-panel">
        <div class="panel-heading"><h2 class="panel-title"><q-icon name="description" />当前项目上下文</h2></div>
        <dl><template v-for="item in contextItems" :key="item.label"><dt>{{ item.label }}</dt><dd>{{ item.value || '待补充' }}</dd></template></dl>
        <div class="context-evidence"><h3>证据与文件</h3><p class="evidence-total">项目关联公告 {{ projectContextData?.notices?.length || currentReviewProject?.noticeCount || 0 }} 条</p><article v-for="group in projectEvidence" :key="group.type" :class="{missing:!group.count}"><q-icon :name="group.count?'check_circle':'cancel'"/><div><b>{{ group.label }}</b><span>{{ group.count }} 条</span></div><span v-if="group.notices?.length" class="evidence-links"><a v-for="(notice,index) in group.notices" :key="notice.id" :href="notice.sourceUrl" target="_blank">原文{{ Number(index)+1 }}</a></span></article><article><q-icon name="history"/><div><b>事实版本</b><span>{{ versions.length }} 个</span></div></article><article><q-icon name="verified"/><div><b>待核验字段冲突</b><span>{{ projectContextData?.conflicts?.length || 0 }} 条</span></div></article></div>
      </aside>
    </div>

    <div v-if="projectSelectorOpen" class="modal-mask" @click.self="projectSelectorOpen=false"><section class="selector-modal"><header><div><span>REVIEW PROJECT LIBRARY</span><h2>选择复盘项目</h2></div><button @click="projectSelectorOpen=false"><q-icon name="close"/></button></header><div class="selector-filters"><input v-model="projectFilters.keyword" placeholder="搜索项目名称 / 项目编号 / 标段编号" @keyup.enter="loadReviewProjects"/><select v-model="projectFilters.province"><option value="">全部地区</option><option value="江苏省">江苏省</option><option value="山东省">山东省</option></select><input v-model="projectFilters.specialty" placeholder="工程专业"/><input v-model="projectFilters.evaluationMethod" placeholder="评标办法"/><select v-model="projectFilters.reviewStatus"><option value="">全部状态</option><option value="DRAFT">待复盘</option><option value="SAVED">复盘中</option><option value="COMPLETED">已完成复盘</option></select><select v-model="projectFilters.ourCompany"><option value="">是否我方参与</option><option value="yes">我方参与</option><option value="no">未标记我方</option></select><button class="primary" @click="loadReviewProjects">查询</button></div><div class="project-results"><article v-for="project in reviewProjects" :key="project.projectId" class="project-result-card" :class="{active:project.projectId===currentReviewProject?.projectId}" tabindex="0" @click="chooseReviewProject(project)" @keyup.enter="chooseReviewProject(project)"><div><b>{{ project.projectName }}</b><span>{{ project.projectCode || project.projectId }}</span><small>{{ project.province || '地区待补充' }} · {{ project.city || '城市待补充' }} · {{ project.specialty || '专业待补充' }}</small></div><div class="project-result-meta"><span>{{ project.dataCompleteness >= 70 ? '可复盘' : '资料不完整' }}</span><span>关联公告 {{ project.noticeCount }} 条</span><span>完整度 {{ project.dataCompleteness }}%</span><div class="project-result-actions"><em :class="project.reviewStatus.toLowerCase()">{{ reviewStateLabel(project.reviewStatus) }}</em><button class="project-delete" title="删除复盘项目" @click.stop="deleteReviewProject(project)"><q-icon name="delete_outline"/>删除</button></div></div></article><div v-if="!reviewProjects.length" class="empty">复盘项目库暂无匹配项目</div></div><footer><button class="link-button" @click="projectSelectorOpen=false;newProjectOpen=true"><q-icon name="add"/>新建复盘项目</button><span>共 {{ reviewProjects.length }} 个项目</span></footer></section></div>

    <div v-if="newProjectOpen" class="modal-mask" @click.self="newProjectOpen=false"><section class="new-project-modal"><header><h2>新建复盘项目</h2><button @click="newProjectOpen=false"><q-icon name="close"/></button></header><p>用于企业内部项目、历史项目、邀标项目或数据缺失项目。</p><div class="form-grid"><label class="wide"><span>项目名称 *</span><input v-model="newProject.projectName"/></label><label><span>项目编号</span><input v-model="newProject.projectCode"/></label><label><span>标段编号</span><input v-model="newProject.sectionCode"/></label><label><span>省份</span><input v-model="newProject.province"/></label><label><span>城市</span><input v-model="newProject.city"/></label><label><span>工程专业</span><input v-model="newProject.specialty"/></label><label><span>评标办法</span><input v-model="newProject.evaluationMethod"/></label><label><span>开标日期</span><input v-model="newProject.bidOpenDate" type="date"/></label><label><span>招标控制价</span><input v-model.number="newProject.controlPrice" type="number"/></label><label><span>是否我方参与</span><select v-model="newProject.ourCompanyInvolved"><option :value="true">是</option><option :value="false">否/未知</option></select></label></div><footer><button class="secondary" @click="newProjectOpen=false">取消</button><button class="primary" @click="createReviewProject">创建草稿</button></footer></section></div>

    <div v-if="dataSourceOpen" class="modal-mask" @click.self="dataSourceOpen=false"><section class="datasource-modal"><header><div><span>DATA SOURCE CENTER</span><h2>数据源中心</h2></div><button @click="dataSourceOpen=false"><q-icon name="close"/></button></header><div class="source-card"><i :class="{online:!intelligence.source?.last_error}"></i><div><b>{{ intelligence.source?.source_name || '江苏省公共资源交易平台' }}</b><span>最近同步：{{ intelligence.source?.last_success_at || '尚未同步' }}</span></div><strong>{{ intelligence.summary.total || 0 }} 条公告 / 今日 {{ intelligence.summary.today || 0 }} 条</strong><button class="primary" :disabled="scanning" @click="scanNotices">{{ scanning?'同步中':'同步最新' }}</button></div><div class="feed-toolbar"><input v-model="listKeyword" placeholder="筛选项目、地区或公告内容" @keyup.enter="applyNoticeFilter"/><button @click="applyNoticeFilter"><q-icon name="search"/>筛选</button></div><div class="notice-feed"><article v-for="item in intelligence.notices" :key="item.id"><div><span class="notice-tag">{{ noticeTypeLabel(item) }}</span><b>{{ item.title }}</b><small>{{ item.region || '江苏省' }} · {{ item.published_at }}</small></div><p>{{ item.content_excerpt || '等待读取公告详情' }}</p><div class="notice-actions"><a :href="item.source_url" target="_blank">查看原文</a><button @click="addNoticeToReview(item.id)">归并到项目</button></div></article></div><footer><button :disabled="intelligence.pagination.page<=1" @click="changeNoticePage(-1)">上一页</button><span>{{ intelligence.pagination.page }} / {{ intelligence.pagination.pages }} 页</span><button :disabled="intelligence.pagination.page>=intelligence.pagination.pages" @click="changeNoticePage(1)">下一页</button></footer></section></div>

    <button class="floating-ai" @click="toggleChat"><q-icon name="smart_toy"/><span>AI助手</span></button>
    <section v-if="chatOpen" class="floating-chat" :style="chatWindowStyle"><header @pointerdown="startChatDrag"><div><q-icon name="smart_toy"/><b>投标智能决策助手</b><small>{{ currentReviewProject?.projectName || '通用问答' }}</small></div><button @pointerdown.stop @click="chatOpen=false"><q-icon name="close"/></button></header><div ref="chatBody" class="chat-body"><div v-if="!chatMessages.length" class="chat-welcome"><b>可询问当前复盘项目</b><button @click="useQuestion('为什么这个项目没中？')">为什么没中？</button><button @click="useQuestion('分析主要失分项')">主要失分项</button><button @click="useQuestion('找相似历史项目')">相似项目</button></div><div v-for="(item,index) in chatMessages" :key="index" class="chat-message" :class="item.role"><span>{{ item.role==='user'?'我':'AI' }}</span><div><div v-if="item.role==='assistant'" class="assistant-content" v-html="renderMarkdown(item.content)"></div><p v-else>{{ item.content }}</p></div></div><div v-if="chatting" class="chat-message assistant"><span>AI</span><div>正在分析当前项目上下文…</div></div></div><div class="chat-input"><textarea v-model="chatQuestion" placeholder="询问当前项目或通用问题" @keydown.ctrl.enter.prevent="askIntelligence"></textarea><button :disabled="chatting||!chatQuestion.trim()" @click="askIntelligence"><q-icon name="arrow_upward"/></button></div></section>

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
  activeAgent = ref('project'),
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
const projectSelectorOpen = ref(false),
  newProjectOpen = ref(false),
  dataSourceOpen = ref(false),
  chatOpen = ref(false),
  projectContextData = ref<any | null>(null),
  reviewProjects = ref<any[]>([]),
  currentReviewProject = ref<any | null>(null),
  projectCode = ref(''),
  tenderer = ref(''),
  evaluationMethod = ref('');
const projectFilters = reactive({
  keyword: '', province: '', specialty: '', evaluationMethod: '', reviewStatus: '', ourCompany: '',
});
const newProject = reactive<any>({
  projectName: '', projectCode: '', sectionCode: '', province: '江苏省', city: '',
  specialty: '', evaluationMethod: '', bidOpenDate: '', controlPrice: null,
  ourCompanyInvolved: false, entrySource: 'manual_history',
});
const intelligence = reactive<any>({
  source: null,
  summary: { total: 0, today: 0 },
  notices: [],
  pagination: { page: 1, pageSize: 4, total: 0, pages: 1 },
});
const chatMessages = ref<any[]>([]);
const chatPosition = reactive({ x: 120, y: 90 });
const chatWindowStyle = computed(() => ({ left: `${chatPosition.x}px`, top: `${chatPosition.y}px` }));
let chatDragOffset = { x: 0, y: 0 };
const toggleChat = () => {
  chatOpen.value = !chatOpen.value;
  if (chatOpen.value) {
    chatPosition.x = Math.max(20, (window.innerWidth - Math.min(720, window.innerWidth - 40)) / 2);
    chatPosition.y = Math.max(20, (window.innerHeight - Math.min(720, window.innerHeight - 40)) / 2);
  }
};
const moveChatWindow = (event: PointerEvent) => {
  chatPosition.x = Math.max(0, Math.min(window.innerWidth - 280, event.clientX - chatDragOffset.x));
  chatPosition.y = Math.max(0, Math.min(window.innerHeight - 80, event.clientY - chatDragOffset.y));
};
const stopChatDrag = () => {
  window.removeEventListener('pointermove', moveChatWindow);
  window.removeEventListener('pointerup', stopChatDrag);
};
const startChatDrag = (event: PointerEvent) => {
  const panel = (event.currentTarget as HTMLElement).parentElement;
  if (!panel) return;
  const rect = panel.getBoundingClientRect();
  chatDragOffset = { x: event.clientX - rect.left, y: event.clientY - rect.top };
  window.addEventListener('pointermove', moveChatWindow);
  window.addEventListener('pointerup', stopChatDrag);
};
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
const nullableControlPrice = computed<number | null>({
  get: () => (Number(form.controlPrice) > 0 ? Number(form.controlPrice) : null),
  set: (value) => { form.controlPrice = Number(value) || 0; },
});
const hasControlPrice = computed(() => Number(form.controlPrice) > 0);
const winnerDiscountRate = computed(() => {
  const value = price(winner.value), control = Number(form.controlPrice || 0);
  return control > 0 && value > 0 ? ((control - value) / control) * 100 : null;
});
const reviewState = computed(() => currentReviewProject.value?.reviewStatus || 'DRAFT');
const reviewProgress = computed(() => Number(projectContextData.value?.completeness?.percentage ?? currentReviewProject.value?.dataCompleteness ?? 0));
const scoreTotals = computed(() => {
  const ourName = ours.value?.bidderName;
  const winnerName = winner.value?.bidderName;
  const total = (name?: string) => form.scores
    .filter((score) => score.bidderName === name)
    .reduce((sum, score) => sum + (Number(score.finalScore) || 0), 0);
  const ourTotal = total(ourName), winnerTotal = total(winnerName);
  return { ours: ourTotal, winner: winnerTotal, gap: winnerTotal - ourTotal };
});
const scoreConclusion = computed(() => {
  if (!scoreGaps.value.length) return '录入我方与中标方对应评分项后，系统将自动识别主要失分项。';
  const largest = [...scoreGaps.value].sort((a: any, b: any) => b.scoreGap - a.scoreGap)[0] as any;
  return `本项目总评分差距 ${scoreTotals.value.gap.toFixed(2)} 分，其中“${largest.itemName}”差距 ${Number(largest.scoreGap).toFixed(2)} 分，是当前已录入数据中的主要失分项。`;
});
const confirmedCauseCount = computed(() => form.causes.filter((cause) => cause.reviewStatus === 'accepted').length);
const agents = computed(() => [
  { key: 'project', label: '项目解析智能体', description: '公告归并与事实确认', status: form.projectName && form.bids.length > 1 ? 'completed' : 'doing' },
  { key: 'score', label: '评分差距智能体', description: '确定性评分差距计算', status: form.scores.length ? 'completed' : activeAgent.value === 'score' ? 'doing' : 'idle' },
  { key: 'cause', label: '原因诊断智能体', description: '结构化原因与证据', status: form.causes.some((x) => x.reviewStatus === 'pending') ? 'review' : form.causes.length ? 'completed' : activeAgent.value === 'cause' ? 'doing' : 'idle' },
  { key: 'history', label: '历史对标智能体', description: '相似项目与竞争画像', status: activeAgent.value === 'history' ? 'doing' : 'idle' },
  { key: 'action', label: '整改与知识智能体', description: '整改闭环与知识审核', status: knowledgeRequests.value.some((x) => x.status === 'pending') ? 'review' : form.improvements.length ? 'doing' : 'idle' },
]);
const activeAgentLimitations = computed(() => projectContextData.value?.agentLimitations?.[activeAgent.value] || []);
const projectEvidence = computed(() => projectContextData.value?.evidence || []);
const contextItems = computed(() => [
  { label: '项目名称', value: form.projectName || currentReviewProject.value?.projectName },
  { label: '招标人', value: tenderer.value },
  { label: '地区', value: [form.province, form.city].filter(Boolean).join(' · ') },
  { label: '工程专业', value: form.profession },
  { label: '评标办法', value: evaluationMethod.value },
  { label: '招标控制价', value: hasControlPrice.value ? money(Number(form.controlPrice)) : '缺失（不计算下浮率）' },
  { label: '开标日期', value: form.openingDate },
  { label: '中标单位', value: winner.value?.bidderName },
  { label: '我方排名', value: ours.value?.candidateRank ? `第 ${ours.value.candidateRank} 名` : '' },
  { label: '已解析文件', value: `${currentReviewProject.value?.sourceNoticeIds?.length || 0} 份` },
  { label: '证据数量', value: `${(form as any).evidence?.length || versions.value.length} 条` },
]);
const analytics = computed(() => {
  const records = reviewProjects.value
    .filter((project: any) => project.reviewStatus === 'COMPLETED')
    .map((project: any) => ({ ...project.reviewSnapshot, projectId: project.projectId }));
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
const reviewStateLabel = (value: string) =>
  ({ DRAFT: '待复盘', SAVED: '复盘中', COMPLETED: '已完成复盘' } as Record<string, string>)[value] || value;
const agentStatusLabel = (value: string) =>
  ({ completed: '已完成', doing: '进行中', idle: '未开始', review: '待审核' } as Record<string, string>)[value] || value;
function selectAgent(key: string) {
  activeAgent.value = key;
  if (currentReviewProject.value) currentReviewProject.value.activeAgent = key;
}
const noticeTypeLabel = (item: any) => ({
  tender: '招标公告', prequalification: '资格预审公告', tender_document: '招标文件',
  control_price: '最高限价公告', clarification: '答疑/澄清/更正公告', opening: '开标记录',
  evaluation: '评标结果', candidate: '中标候选人公示', result: '中标结果公告', other: '其他公告',
} as Record<string,string>)[item.notice_type] || (/候选人/.test(item.title || '') ? '中标候选人公示' : /招标公告/.test(item.title || '') ? '招标公告' : /开标/.test(item.title || '') ? '开标记录' : /限价|控制价/.test(item.title || '') ? '最高限价公告' : /澄清|更正|答疑/.test(item.title || '') ? '答疑/澄清/更正公告' : /中标/.test(item.title || '') ? '中标结果公告' : '其他公告');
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
    scoreItem: '',
    impactLevel: 'medium',
    confidence: 0,
    reviewStatus: 'pending',
  });
}
function addImprovement() {
  form.improvements.push({
    localId: id(),
    category: 'price',
    action: '',
    priority: '中',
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
async function loadReviewProjects() {
  const query = new URLSearchParams();
  Object.entries(projectFilters).forEach(([key, value]) => { if (value) query.set(key, String(value)); });
  const response = await fetch(`/api/results/review-projects?${query}`);
  const body = await response.json();
  if (!response.ok) throw Error(body.message || '读取复盘项目库失败');
  reviewProjects.value = body.data || [];
}
async function deleteReviewProject(project: any) {
  const confirmed = window.confirm(`确定删除复盘项目“${project.projectName}”吗？\n\n原始公告数据不会被删除。`);
  if (!confirmed) return;
  try {
    const response = await fetch(`/api/results/review-projects/${encodeURIComponent(project.projectId)}`, {
      method: 'DELETE',
    });
    const body = await response.json();
    if (!response.ok) throw Error(body.message || '删除复盘项目失败');
    if (currentReviewProject.value?.projectId === project.projectId) {
      currentReviewProject.value = null;
      projectContextData.value = null;
      resetCase();
    }
    await loadReviewProjects();
    notify(body.message || '复盘项目已删除');
  } catch (error) {
    notify(error instanceof Error ? error.message : '删除复盘项目失败', 'error');
  }
}
async function chooseReviewProject(project: any) {
  currentReviewProject.value = project;
  activeAgent.value = project.activeAgent || 'project';
  projectSelectorOpen.value = false;
  projectCode.value = project.projectCode || '';
  evaluationMethod.value = project.evaluationMethod || '';
  tenderer.value = project.tenderer || '';
  projectContextData.value = null;
  const contextResponse = await fetch(`/api/results/review-projects/${encodeURIComponent(project.projectId)}/context`);
  const context = await contextResponse.json();
  if (!contextResponse.ok) throw Error(context.message || '读取统一项目事实失败');
  projectContextData.value = context;
  if (project.resultCaseId) {
    await loadCase(project.resultCaseId);
  } else {
    resetCase();
    const snapshot = project.reviewSnapshot || {};
    hydrate({
      ...blank(),
      ...snapshot,
      id: snapshot.id || null,
      projectName: snapshot.projectName || project.projectName,
      province: snapshot.province || project.province,
      city: snapshot.city || project.city,
      profession: snapshot.profession || project.specialty,
      projectType: snapshot.projectType || project.projectType,
      controlPrice: snapshot.controlPrice ?? project.controlPrice ?? 0,
      openingDate: snapshot.openingDate || project.bidOpenDate || '',
      scope: { ...blank().scope, ...(snapshot.scope || {}), sectionCode: snapshot.scope?.sectionCode || project.sectionCode || '' },
      bids: snapshot.bids?.length ? snapshot.bids : blank().bids,
    });
  }
  const fact = context.fact || {};
  form.projectName = fact.projectName || form.projectName;
  projectCode.value = fact.projectCode || projectCode.value;
  form.scope.sectionCode = fact.sectionCode || form.scope.sectionCode;
  tenderer.value = fact.tenderer || tenderer.value;
  form.province = fact.region || form.province;
  form.city = fact.city || form.city;
  form.profession = fact.industry || form.profession;
  form.projectType = fact.projectType || form.projectType;
  evaluationMethod.value = fact.evaluationMethod || evaluationMethod.value;
  form.controlPrice = Number(fact.controlPrice || form.controlPrice || 0);
  form.openingDate = String(fact.bidOpeningDate || form.openingDate || '').slice(0, 10);
  if (Array.isArray(fact.candidates) && fact.candidates.length) {
    form.bids = fact.candidates.map((candidate: any) => ({
      localId: id(), bidderName: candidate.bidderName || '',
      quotedPrice: Number(candidate.quotedPrice || 0), correctedPrice: Number(candidate.correctedPrice || 0),
      evaluatedPrice: Number(candidate.evaluatedPrice || 0),
      validity: candidate.validity || 'valid', candidateRank: Number(candidate.rank || candidate.candidateRank || 0),
      isOurs: Boolean(candidate.isOurs),
      isWinner: Boolean(candidate.isWinner || (fact.winnerName && candidate.bidderName === fact.winnerName)),
    }));
  }
}
async function createReviewProject() {
  try {
    const response = await fetch('/api/results/review-projects', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(newProject),
    });
    const body = await response.json();
    if (!response.ok) throw Error(body.message || '创建失败');
    newProjectOpen.value = false;
    await loadReviewProjects();
    const created = reviewProjects.value.find((item) => item.projectId === body.projectId);
    if (created) await chooseReviewProject(created);
    notify(body.message);
  } catch (error) {
    notify(error instanceof Error ? error.message : '创建失败', 'error');
  }
}
async function addNoticeToReview(noticeId: number) {
  try {
    const response = await fetch(`/api/results/intelligence/notices/${noticeId}/add-to-review`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}',
    });
    const body = await response.json();
    if (!response.ok) throw Error(body.message || '加入复盘失败');
    await loadReviewProjects();
    notify(body.message);
  } catch (error) {
    notify(error instanceof Error ? error.message : '加入复盘失败', 'error');
  }
}
async function saveReviewState(status: 'DRAFT' | 'SAVED' | 'COMPLETED') {
  if (!currentReviewProject.value) return;
  if (status === 'COMPLETED' && (!form.projectName || form.bids.length < 2)) {
    notify('完成复盘前必须确认项目名称并至少录入两家投标人', 'error');
    return;
  }
  saving.value = true;
  try {
    const progressMap = { project: 20, score: 40, cause: 60, history: 80, action: 90 } as Record<string, number>;
    const response = await fetch(`/api/results/review-projects/${encodeURIComponent(currentReviewProject.value.projectId)}/state`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        reviewStatus: status, activeAgent: activeAgent.value,
        progress: status === 'COMPLETED' ? 100 : progressMap[activeAgent.value] || 0,
        resultCaseId: form.id,
        snapshot: { ...form, projectCode: projectCode.value, tenderer: tenderer.value, evaluationMethod: evaluationMethod.value },
      }),
    });
    const body = await response.json();
    if (!response.ok) throw Error(body.message || '保存复盘失败');
    currentReviewProject.value.reviewStatus = body.reviewStatus;
    currentReviewProject.value.progress = body.progress;
    currentReviewProject.value.reviewSnapshot = { ...form };
    await loadReviewProjects();
    const contextResponse = await fetch(`/api/results/review-projects/${encodeURIComponent(currentReviewProject.value.projectId)}/context`);
    if (contextResponse.ok) projectContextData.value = await contextResponse.json();
    notify(body.message);
  } catch (error) {
    notify(error instanceof Error ? error.message : '保存复盘失败', 'error');
  } finally { saving.value = false; }
}
async function saveFacts() {
  await saveCase();
  if (form.id && currentReviewProject.value) await saveReviewState('SAVED');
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
    const contextualQuestion = currentReviewProject.value
      ? `当前复盘项目：${form.projectName}（project_id: ${currentReviewProject.value.projectId}）。${question}`
      : question;
    const response = await fetch('/api/results/intelligence/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question: contextualQuestion, history }),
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
  Promise.all([refresh(), loadIntelligence(), loadReviewProjects()]).catch((e) =>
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
.review-center { padding: 16px 18px 88px; min-height: 100vh; color: #dceaff; font-size:14px; }
.review-header { display:flex; justify-content:space-between; align-items:flex-start; margin-bottom:14px; }
.review-header h1 { margin:6px 0 2px; font-size:34px; font-weight:650; line-height:1.25; color:#f3f8ff; }
.review-header p { margin:0; color:#73a6ce; }
.project-bar { display:grid; grid-template-columns:minmax(480px,1.2fr) 1fr; gap:18px; padding:14px 16px; margin-bottom:14px; border:1px solid #1e5f91; background:linear-gradient(120deg,#0b2c5c,#0c3973); }
.project-select-block>span { display:block; margin-bottom:7px; color:#70b6e8; font-size:12px; }
.project-selector { width:100%; min-height:58px; display:grid; grid-template-columns:auto 1fr auto; align-items:center; gap:12px; padding:9px 14px; text-align:left; color:#ddecff; border:1px solid #3a86c2; background:#071f45; }
.project-selector div { display:grid; gap:4px; }.project-selector b{font-size:15px}.project-selector small{color:#6f9fc4}
.review-overview { display:grid; grid-template-columns:1fr 1.4fr 1.2fr; gap:10px; align-items:stretch; }
.review-overview article { display:grid; gap:6px; padding:10px 12px; background:rgba(5,27,60,.65); border:1px solid #20557f; }
.review-overview span{font-size:12px;color:#6e9dc2}.review-overview b{font-size:14px}.review-overview i{height:5px;background:#082043}.review-overview em{display:block;height:100%;background:#35d0ff}
.review-state.draft{color:#f7bb53}.review-state.saved{color:#53c7ff}.review-state.completed{color:#55e9ae}
.review-layout { display:grid; grid-template-columns:250px minmax(760px,1fr) 286px; gap:14px; align-items:stretch; }
.agent-nav{position:relative;top:auto;max-height:none;min-height:650px;align-self:stretch;overflow:auto}
.project-context{position:sticky;top:12px;max-height:calc(100vh - 30px);align-self:start;overflow:auto;font-size:12px}
.agent-nav>button { width:100%; display:grid; grid-template-columns:30px 1fr auto; gap:9px; align-items:center; padding:15px 11px; text-align:left; color:#c8dcf5; border:0; border-bottom:1px solid #153f68; background:transparent; }
.agent-nav>button.active{background:#123e78;box-shadow:inset 3px 0 #43d5ff}.agent-nav>button>i{display:grid;place-items:center;width:27px;height:27px;border:1px solid #2f84bd;border-radius:50%;font-style:normal;color:#54d3fa}.agent-nav button div{display:grid;gap:3px}.agent-nav button b{font-size:14px}.agent-nav button small{color:#638dad;font-size:12px}
.agent-status{padding:3px 6px;font-size:11px;white-space:nowrap;border:1px solid}.agent-status.completed{color:#55e9ae}.agent-status.doing{color:#52d1ff}.agent-status.idle{color:#6988a2}.agent-status.review{color:#ffc65b}
.agent-help{margin:14px;padding:12px;border:1px dashed #245c86;color:#769fbe;display:flex;gap:8px}.agent-help p{margin:0;font-size:12px;line-height:1.65}
.agent-workspace{display:flex;min-width:0;min-height:650px;flex-direction:column}.agent-workspace>.tech-panel{flex:1;box-sizing:border-box}.agent-panel{min-height:650px}.agent-panel .panel-heading{align-items:flex-start}.agent-panel .panel-heading p{margin:5px 0 0;color:#6f9cc0;font-size:13px}
.agent-limitation{display:flex;align-items:center;gap:9px;padding:11px 14px;margin-bottom:10px;color:#ffd277;background:#4a340d;border:1px solid #8f671d;font-size:13px;line-height:1.5}.agent-limitation .q-icon{font-size:20px}
.empty-project{min-height:650px;display:grid;place-content:center;justify-items:center;text-align:center;gap:14px}.empty-project>.q-icon{font-size:68px;color:#397ab2}.empty-project h2{font-size:30px}.empty-project p{color:#7298b7;max-width:540px;font-size:14px}
.review-facts{padding-bottom:10px}.calculation-warning{margin:0 14px 14px;padding:10px 12px;color:#ffca62;background:#422e0c;border:1px solid #8a641a}.calculation-warning .q-icon{margin-right:6px}
.compact-table{max-height:340px}.metrics{grid-template-columns:repeat(5,1fr)}.workspace-actions{display:flex;justify-content:flex-end;gap:10px;padding:14px;border-top:1px solid #1a527e}
.score-summary{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;padding:14px}.score-summary article{padding:16px;background:#0a2b59;border:1px solid #23689b;display:grid;gap:6px}.score-summary span{color:#77a6c9}.score-summary b{font-size:25px;color:#61dcff}.analysis-callout{margin:0 14px 14px;padding:13px 15px;border-left:3px solid #42d3ff;background:#092956;color:#bcdcf5;line-height:1.7}
.cause-grid{display:grid;grid-template-columns:repeat(2,1fr);gap:12px;padding:14px}.cause-grid article{display:grid;gap:10px;padding:13px;background:#082650;border:1px solid #1e5b88}.cause-grid article>div{display:flex;gap:8px}.cause-grid label{display:grid;gap:5px}.cause-grid label span{font-size:11px;color:#6d9abc}.cause-footer{justify-content:space-between}.cause-footer label{display:flex;align-items:center;gap:7px}.cause-footer input{width:75px}
.review-savebar{position:sticky;bottom:0;z-index:4;display:flex;justify-content:space-between;align-items:center;margin-top:12px;padding:11px 14px;background:#061b3b;border:1px solid #2675aa;box-shadow:0 -8px 25px #03142dcc}.review-savebar>span{color:#729abb;font-size:12px}.review-savebar>div{display:flex;gap:8px}
.project-context .panel-title{font-size:16px;line-height:1.4}.project-context dl{margin:0;padding:7px 14px 14px}.project-context dt{margin-top:10px;color:#648fb1;font-size:12px;line-height:1.4}.project-context dd{margin:3px 0 0;padding-bottom:8px;border-bottom:1px solid #143d63;color:#d4e7fa;font-size:13px;font-weight:500;line-height:1.5}.context-evidence{padding:14px;border-top:1px solid #1c527e}.context-evidence h3{margin:0 0 6px;color:#dcefff;font-size:16px;font-weight:600;line-height:1.4}.context-evidence .evidence-total{margin:0 0 8px;color:#9fc4df;font-size:13px}.context-evidence article{display:flex;gap:9px;align-items:center;padding:9px;background:#092650;margin-top:7px}.context-evidence article.missing{opacity:.62}.context-evidence article>.q-icon{font-size:17px;color:#4ee4a5}.context-evidence article.missing>.q-icon{color:#e07a85}.context-evidence article div{display:grid;flex:1;gap:3px}.context-evidence article b{font-size:13px;font-weight:600}.context-evidence span{color:#729abd;font-size:12px}.context-evidence .evidence-links{display:flex;max-width:78px;gap:4px;overflow:auto}.context-evidence .evidence-links a{color:#67cdf5;font-size:11px;white-space:nowrap}
.modal-mask{position:fixed;inset:0;z-index:50;display:grid;place-items:center;padding:28px;background:rgba(1,12,29,.82);backdrop-filter:blur(3px)}.selector-modal,.new-project-modal,.datasource-modal{width:min(1180px,94vw);max-height:90vh;display:flex;flex-direction:column;background:#071f45;border:1px solid #3682b8;box-shadow:0 25px 80px #0009}.selector-modal>header,.new-project-modal>header,.datasource-modal>header{display:flex;justify-content:space-between;align-items:center;padding:18px 20px;background:#0d3972;border-bottom:1px solid #266c9e}.selector-modal header h2,.new-project-modal header h2,.datasource-modal header h2{margin:2px 0}.selector-modal header span,.datasource-modal header span{font-size:10px;letter-spacing:2px;color:#54d9ff}.selector-modal header button,.new-project-modal header button,.datasource-modal header button{border:0;background:transparent;color:#75bce8;font-size:20px}
.selector-filters{display:grid;grid-template-columns:2fr repeat(5,1fr) auto;gap:8px;padding:12px;border-bottom:1px solid #20557e}.project-results{padding:12px;overflow:auto;display:grid;gap:8px}.project-results>button{display:grid;grid-template-columns:1fr auto;gap:20px;padding:14px;text-align:left;color:#d8e8fb;background:#092957;border:1px solid #1f5a88}.project-results>button.active{border-color:#53d8ff;background:#103c73}.project-results button>div{display:grid;gap:5px}.project-results b{font-size:15px}.project-results span,.project-results small{color:#79a5c6}.project-results em{justify-self:end;padding:3px 7px;font-style:normal;border:1px solid #377eb0}.selector-modal>footer,.new-project-modal>footer,.datasource-modal>footer{display:flex;justify-content:space-between;align-items:center;padding:12px 18px;border-top:1px solid #225b86}
.new-project-modal{width:min(760px,94vw)}.new-project-modal>p{padding:0 18px;color:#759dbb}.new-project-modal .form-grid{padding:14px}
.selector-modal header h2,.new-project-modal header h2{font-size:30px;line-height:1.2;font-weight:500}
.project-result-card{display:grid;grid-template-columns:1fr auto;gap:20px;padding:14px;text-align:left;color:#d8e8fb;background:#092957;border:1px solid #1f5a88;cursor:pointer}.project-result-card:hover,.project-result-card:focus{border-color:#3ba4dc;outline:none}.project-result-card.active{border-color:#53d8ff;background:#103c73}.project-result-card>div{display:grid;gap:5px}.project-result-meta{justify-items:end}.project-result-actions{display:flex;align-items:center;gap:8px}.project-delete{display:inline-flex;align-items:center;gap:3px;padding:3px 8px;color:#ff9a9a;background:#3a1530;border:1px solid #a84b63;cursor:pointer}.project-delete:hover{color:#fff;background:#8b2f48}
.datasource-modal{width:min(1500px,97vw);height:min(900px,94vh);max-height:94vh;font-family:inherit;font-size:15px}.datasource-modal>header{padding:18px 22px}.datasource-modal header h2{margin:3px 0 0;color:#eef7ff;font-size:30px;font-weight:650;line-height:1.25}.datasource-modal header span{font-size:12px;font-weight:500}.source-card{display:grid;grid-template-columns:auto 1fr auto auto;gap:14px;align-items:center;margin:14px;padding:15px;background:#092957;border:1px solid #226592}.source-card>i{width:10px;height:10px;border-radius:50%;background:#ff6681}.source-card>i.online{background:#43eda5;box-shadow:0 0 10px #43eda5}.source-card>div{display:grid;gap:5px}.source-card b{font-size:17px;font-weight:600}.source-card span{color:#86b4d5;font-size:14px}.source-card strong{font-size:16px;font-weight:600}.source-card button{font-size:14px}.datasource-modal .feed-toolbar{grid-template-columns:1fr 190px;padding:0 14px 12px}.datasource-modal .feed-toolbar input,.datasource-modal .feed-toolbar button{height:40px;font-family:inherit;font-size:15px}.datasource-modal .notice-feed{padding:0 14px;overflow:auto}.datasource-modal .notice-feed article{padding:14px;font-size:15px;gap:16px}.datasource-modal .notice-feed article b{font-size:16px;line-height:1.55}.datasource-modal .notice-feed article small{font-size:13px}.datasource-modal .notice-feed article p{font-size:14px;line-height:1.65}.datasource-modal .notice-tag{font-size:12px}.datasource-modal .notice-actions a,.datasource-modal .notice-actions button{padding:8px 12px;font-family:inherit;font-size:13px}.datasource-modal>footer{min-height:56px;font-size:15px}.datasource-modal>footer button{min-width:82px;padding:9px 14px;color:#8ddfff;background:#092957;border:1px solid #286d9d;font-family:inherit;font-size:14px}.datasource-modal>footer button:hover:not(:disabled){background:#10447d}.datasource-modal>footer button:disabled{color:#58738b;background:#071a38;border-color:#173b5a;opacity:.7;cursor:not-allowed}.datasource-modal>footer span{color:#dbeaff;font-size:15px;font-weight:600}
.floating-ai{position:fixed;right:24px;bottom:24px;z-index:30;display:flex;align-items:center;gap:8px;padding:12px 16px;border-radius:24px;color:white;background:linear-gradient(135deg,#267eea,#665be9);border:1px solid #75bcff;box-shadow:0 10px 35px #0008}.floating-ai .q-icon{font-size:22px}.floating-chat{position:fixed;z-index:60;width:min(720px,calc(100vw - 40px));height:min(720px,calc(100vh - 40px));min-width:420px;min-height:460px;max-width:calc(100vw - 8px);max-height:calc(100vh - 8px);resize:both;overflow:hidden;display:grid;grid-template-rows:auto 1fr auto;background:#eef4ff;color:#17325b;border:1px solid #8baeee;box-shadow:0 20px 70px #0009}.floating-chat>header{display:flex;justify-content:space-between;align-items:center;padding:14px 16px;background:white;border-bottom:1px solid #ccd9ef;cursor:move;user-select:none;touch-action:none}.floating-chat header>div{display:grid;grid-template-columns:auto 1fr;column-gap:9px}.floating-chat header b{font-size:16px}.floating-chat header small{grid-column:2;color:#8191aa;font-size:12px}.floating-chat header button{border:0;background:transparent}.floating-chat .chat-body{min-height:0}.floating-chat .chat-input{background:white}
@media(max-width:1500px){.review-layout{grid-template-columns:220px minmax(650px,1fr) 240px}.review-overview{grid-template-columns:1fr 1fr}.review-overview article:last-child{display:none}.selector-filters{grid-template-columns:2fr repeat(3,1fr);}.selector-filters>*:nth-child(5),.selector-filters>*:nth-child(6){display:none}}
@media(max-width:1100px){.review-layout{grid-template-columns:210px 1fr}.project-context{display:none}.project-bar{grid-template-columns:1fr}.cause-grid{grid-template-columns:1fr}}
</style>
