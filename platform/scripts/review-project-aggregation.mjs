import { createHash } from 'node:crypto';

export const noticeTypeLabels = {
  tender: '招标公告', prequalification: '资格预审公告', tender_document: '招标文件',
  control_price: '最高限价公告', clarification: '答疑/澄清/更正公告', opening: '开标记录',
  evaluation: '评标结果', candidate: '中标候选人公示', result: '中标结果公告', other: '其他公告',
};

const typePriority = {
  tender: 100, prequalification: 92, tender_document: 96, control_price: 110,
  clarification: 70, opening: 108, evaluation: 106, candidate: 102, result: 104, other: 30,
};
const fieldNoticePriority = {
  projectName: ['tender','prequalification','candidate','result','control_price'],
  projectCode: ['tender','prequalification','candidate','result'], sectionCode: ['tender','candidate','evaluation','result'],
  tenderer: ['tender','prequalification','tender_document','candidate'], region: ['tender','prequalification'],
  city: ['tender','prequalification'], industry: ['tender','tender_document'], projectType: ['tender','tender_document'],
  tenderMethod: ['tender','tender_document'], projectLocation: ['tender','tender_document'], projectScale: ['tender','tender_document'],
  controlPrice: ['control_price','tender_document','clarification','tender'],
  evaluationMethod: ['tender_document','candidate','evaluation','tender'], bidOpeningDate: ['opening','tender','clarification'],
  winnerName: ['result','candidate'], winnerPrice: ['result','candidate'],
};

const parseJson = (value, fallback = {}) => {
  if (value == null) return fallback;
  if (typeof value === 'object') return value;
  try { return JSON.parse(value); } catch { return fallback; }
};
const text = (value) => String(value ?? '').replace(/\s+/g, ' ').trim();
const normalize = (value) => text(value)
  .replace(/[（(].*?[）)]/g, '').replace(/(?:招标公告|资格预审公告|最高限价公告|控制价公告|开标记录|评标结果公示|中标候选人公示|中标结果公告|澄清公告|更正公告)$/g, '')
  .replace(/[^\p{L}\p{N}]/gu, '').toLowerCase();
const bigrams = (value) => {
  const source = normalize(value);
  if (source.length < 2) return new Set(source ? [source] : []);
  return new Set(Array.from({ length: source.length - 1 }, (_, index) => source.slice(index, index + 2)));
};
const similarity = (left, right) => {
  const a = bigrams(left); const b = bigrams(right);
  if (!a.size || !b.size) return 0;
  let common = 0; for (const item of a) if (b.has(item)) common += 1;
  return (2 * common) / (a.size + b.size);
};

export function classifyNotice(record = {}) {
  const declared = text(record.notice_type).toLowerCase();
  if (Object.hasOwn(noticeTypeLabels, declared) && declared !== 'other') return declared;
  const title = text(`${record.title} ${record.content_excerpt}`).slice(0, 2000);
  if (/资格预审/.test(title)) return 'prequalification';
  if (/最高限价|招标控制价|最高投标限价/.test(title)) return 'control_price';
  if (/开标记录|开标情况|开标一览/.test(title)) return 'opening';
  if (/中标候选人/.test(title)) return 'candidate';
  if (/评标结果|评审结果/.test(title)) return 'evaluation';
  if (/中标结果|中标公告|定标结果/.test(title)) return 'result';
  if (/答疑|澄清|更正|变更|补充通知/.test(title)) return 'clarification';
  if (/招标文件/.test(title)) return 'tender_document';
  if (/招标公告|采购公告/.test(title)) return 'tender';
  return 'other';
}

async function addColumns(pool, table, definitions) {
  const [rows] = await pool.query(`SHOW COLUMNS FROM \`${table}\``);
  const existing = new Set(rows.map((row) => row.Field));
  for (const [name, definition] of definitions) {
    if (!existing.has(name)) await pool.query(`ALTER TABLE \`${table}\` ADD COLUMN \`${name}\` ${definition}`);
  }
}

export async function ensureReviewAggregationSchema(pool) {
  await addColumns(pool, 'tender_project_master', [
    ['tenderer', "VARCHAR(300) NOT NULL DEFAULT ''"], ['industry', "VARCHAR(120) NOT NULL DEFAULT ''"],
    ['tender_method', "VARCHAR(120) NOT NULL DEFAULT ''"], ['project_location', "VARCHAR(500) NOT NULL DEFAULT ''"],
    ['project_scale', 'TEXT NULL'], ['data_completeness', 'DECIMAL(5,2) NOT NULL DEFAULT 0'],
  ]);
  await pool.query("ALTER TABLE bid_intelligence_notices MODIFY notice_type VARCHAR(50) NOT NULL DEFAULT 'other'");
  await pool.query(`CREATE TABLE IF NOT EXISTS tender_project_notice_relation (
    id BIGINT NOT NULL AUTO_INCREMENT, project_id VARCHAR(50) NOT NULL, notice_id BIGINT NOT NULL,
    notice_type VARCHAR(50) NOT NULL DEFAULT 'other', relation_confidence DECIMAL(5,4) NOT NULL DEFAULT 0,
    relation_method VARCHAR(80) NOT NULL, created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (id), UNIQUE KEY uq_project_notice (project_id, notice_id),
    INDEX idx_relation_notice (notice_id), INDEX idx_relation_project_type (project_id, notice_type),
    CONSTRAINT fk_relation_project FOREIGN KEY (project_id) REFERENCES tender_project_master(project_id) ON DELETE CASCADE,
    CONSTRAINT fk_relation_notice FOREIGN KEY (notice_id) REFERENCES bid_intelligence_notices(id) ON DELETE CASCADE
  ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci`);
  await pool.query(`CREATE TABLE IF NOT EXISTS tender_project_fact (
    project_id VARCHAR(50) NOT NULL, fact_payload JSON NULL, field_sources JSON NULL,
    conflicts JSON NULL, completeness_payload JSON NULL, agent_limitations JSON NULL,
    aggregated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (project_id), CONSTRAINT fk_fact_project FOREIGN KEY (project_id)
      REFERENCES tender_project_master(project_id) ON DELETE CASCADE
  ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci`);
  await pool.query(`CREATE TABLE IF NOT EXISTS tender_project_manual_fact (
    project_id VARCHAR(50) NOT NULL, field_name VARCHAR(100) NOT NULL, field_value JSON NULL,
    source_type VARCHAR(30) NOT NULL DEFAULT 'manual', updated_by VARCHAR(100) NOT NULL DEFAULT '当前用户',
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (project_id, field_name), CONSTRAINT fk_manual_fact_project FOREIGN KEY (project_id)
      REFERENCES tender_project_master(project_id) ON DELETE CASCADE
  ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci`);

  const [legacy] = await pool.query('SELECT project_id, source_notice_ids FROM tender_project_master WHERE source_notice_ids IS NOT NULL');
  for (const project of legacy) {
    const ids = parseJson(project.source_notice_ids, []);
    for (const noticeId of Array.isArray(ids) ? ids : []) {
      const [[notice]] = await pool.query('SELECT * FROM bid_intelligence_notices WHERE id=?', [Number(noticeId)]);
      if (!notice) continue;
      await pool.query(`INSERT IGNORE INTO tender_project_notice_relation
        (project_id, notice_id, notice_type, relation_confidence, relation_method) VALUES (?, ?, ?, 1, 'legacy_source_ids')`,
      [project.project_id, Number(noticeId), classifyNotice(notice)]);
    }
  }
}

function noticeIdentity(notice) {
  const structured = parseJson(notice.structured_payload, {});
  const raw = parseJson(notice.raw_payload, {});
  const sourceText = text(`${raw.content || ''} ${notice.content_excerpt || ''} ${notice.title || ''}`);
  const sectionCodeFromText = sourceText.match(/(?:标段编号|标段编码|标段号|标段名称及编号|标段名称及标号)\s*[：:]?\s*\[?([A-Z]\d{15,})\]?/i)?.[1] || '';
  const projectCodeFromText = sourceText.match(/(?:项目编号|工程编号|项目编码)\s*[：:]?\s*\[?([A-Z]\d{12,})\]?/i)?.[1] || '';
  return {
    structured, raw,
    projectName: text(structured.projectName || raw.projectName || raw.project_name || notice.title),
    projectCode: text(structured.projectCode || raw.projectCode || raw.project_code || projectCodeFromText),
    sectionCode: text(structured.sectionCode || raw.sectionCode || raw.section_code || raw.bidSectionCode || sectionCodeFromText),
    tenderer: text(structured.tenderer || raw.tenderer || raw.tender_unit || raw.purchaser),
    region: text(structured.city || raw.city || notice.region),
  };
}

export async function relateNoticeToProject(pool, notice, preferredProjectId = '') {
  const identity = noticeIdentity(notice);
  const [projects] = await pool.query(`SELECT project_id, project_name, project_code, section_code, tenderer, city
    FROM tender_project_master ORDER BY updated_at DESC LIMIT 2000`);
  let best = null;
  for (const project of projects) {
    let confidence = 0; let method = '';
    if (preferredProjectId && project.project_id === preferredProjectId) { confidence = 1; method = 'user_confirmed'; }
    else if (identity.projectCode && project.project_code && normalize(identity.projectCode) === normalize(project.project_code)) { confidence = .995; method = 'project_code_exact'; }
    else if (identity.sectionCode && project.section_code && normalize(identity.sectionCode) === normalize(project.section_code)) { confidence = .99; method = 'section_code_exact'; }
    else {
      const nameScore = similarity(identity.projectName, project.project_name);
      const tendererScore = identity.tenderer && project.tenderer ? similarity(identity.tenderer, project.tenderer) : 0;
      const regionScore = identity.region && project.city && normalize(identity.region).includes(normalize(project.city)) ? 1 : 0;
      confidence = nameScore * .78 + tendererScore * .14 + regionScore * .08;
      method = 'multi_field_similarity';
    }
    if (!best || confidence > best.confidence) best = { projectId: project.project_id, confidence, method };
  }
  if (!best || best.confidence < .72) {
    const seed = identity.projectCode || identity.sectionCode || identity.projectName || String(notice.id);
    const projectId = `JS-P-${createHash('sha256').update(seed).digest('hex').slice(0, 12).toUpperCase()}`;
    await pool.query(`INSERT IGNORE INTO tender_project_master
      (project_id, project_name, project_code, section_code, tenderer, province, city, project_status, source_notice_ids)
      VALUES (?, ?, ?, ?, ?, '江苏省', ?, 'data_incomplete', JSON_ARRAY(?))`,
    [projectId, identity.projectName || notice.title, identity.projectCode, identity.sectionCode, identity.tenderer, identity.region, Number(notice.id)]);
    best = { projectId, confidence: 1, method: 'new_project_from_notice' };
  }
  const noticeType = classifyNotice(notice);
  await pool.query(`INSERT INTO tender_project_notice_relation
    (project_id, notice_id, notice_type, relation_confidence, relation_method) VALUES (?, ?, ?, ?, ?)
    ON DUPLICATE KEY UPDATE notice_type=VALUES(notice_type), relation_confidence=GREATEST(relation_confidence, VALUES(relation_confidence)), relation_method=VALUES(relation_method)`,
  [best.projectId, Number(notice.id), noticeType, best.confidence, best.method]);
  return { ...best, noticeType };
}

export async function autoLinkRelatedNotices(pool, projectId) {
  const [[project]] = await pool.query(`SELECT project_id, project_name, project_code, section_code, tenderer, city
    FROM tender_project_master WHERE project_id=?`, [projectId]);
  if (!project) return 0;
  const [notices] = await pool.query(`SELECT n.*, a.structured_payload FROM bid_intelligence_notices n
    LEFT JOIN bid_intelligence_notice_analysis a ON a.notice_id=n.id
    LEFT JOIN tender_project_notice_relation r ON r.notice_id=n.id AND r.project_id=?
    WHERE r.id IS NULL ORDER BY n.published_at DESC LIMIT 3000`, [projectId]);
  let linked = 0;
  for (const notice of notices) {
    const identity = noticeIdentity(notice); let confidence = 0; let method = '';
    if (identity.projectCode && project.project_code && normalize(identity.projectCode) === normalize(project.project_code)) {
      confidence=.995; method='project_code_exact';
    } else if (identity.sectionCode && project.section_code && normalize(identity.sectionCode) === normalize(project.section_code)) {
      confidence=.99; method='section_code_exact';
    } else {
      const nameScore=similarity(identity.projectName, project.project_name);
      const tendererScore=identity.tenderer && project.tenderer ? similarity(identity.tenderer, project.tenderer) : 0;
      const regionScore=identity.region && project.city && normalize(identity.region).includes(normalize(project.city)) ? 1 : 0;
      confidence=nameScore*.78+tendererScore*.14+regionScore*.08; method='multi_field_similarity';
    }
    if (confidence < .78) continue;
    await pool.query(`INSERT IGNORE INTO tender_project_notice_relation
      (project_id, notice_id, notice_type, relation_confidence, relation_method) VALUES (?, ?, ?, ?, ?)`,
    [projectId, Number(notice.id), classifyNotice(notice), confidence, method]);
    linked += 1;
  }
  return linked;
}

const valueAt = (payload, names) => {
  for (const name of names) {
    const value = payload?.[name];
    if (value !== undefined && value !== null && text(value) !== '') return value;
  }
  return null;
};

export async function aggregateProjectContext(pool, projectId) {
  const [[master]] = await pool.query('SELECT * FROM tender_project_master WHERE project_id=?', [projectId]);
  if (!master) return null;
  const [rows] = await pool.query(`SELECT r.notice_type AS relation_type, r.relation_confidence, r.relation_method,
      n.id, n.notice_type, n.title, n.region, n.source_url, n.published_at, n.content_excerpt, n.raw_payload,
      a.structured_payload, a.full_text, a.extraction_status
    FROM tender_project_notice_relation r JOIN bid_intelligence_notices n ON n.id=r.notice_id
    LEFT JOIN bid_intelligence_notice_analysis a ON a.notice_id=n.id
    WHERE r.project_id=? ORDER BY n.published_at, n.id`, [projectId]);
  const [manualRows] = await pool.query('SELECT field_name, field_value FROM tender_project_manual_fact WHERE project_id=?', [projectId]);
  const manual = Object.fromEntries(manualRows.map((row) => [row.field_name, parseJson(row.field_value, row.field_value)]));
  const fields = {}; const fieldSources = {}; const fieldScores = {}; const conflicts = [];
  const definitions = {
    projectName: ['projectName','project_name'], projectCode: ['projectCode','project_code'],
    sectionCode: ['sectionCode','section_code','bidSectionCode'], tenderer: ['tenderer','tender_unit','purchaser'],
    region: ['region','province'], city: ['city'], industry: ['industry','specialty','profession'],
    projectType: ['projectType','project_type'], tenderMethod: ['tenderMethod','tender_method'],
    evaluationMethod: ['evaluationMethod','evaluation_method'], controlPrice: ['controlPrice','control_price','maxPrice'],
    bidOpeningDate: ['bidOpenDate','bidOpeningDate','openingDate'], projectLocation: ['projectLocation','location','constructionLocation'],
    projectScale: ['projectScale','scale','constructionScale'], winnerName: ['winnerName','winner_name'],
    winnerPrice: ['winnerPrice','winner_price','winningAmount'],
  };
  const candidatesByName = new Map(); const rejections = [];
  for (const row of rows) {
    const structured = parseJson(row.structured_payload, {}); const raw = parseJson(row.raw_payload, {});
    const identity = noticeIdentity({ ...row, structured_payload: structured, raw_payload: raw });
    // Identifiers are often present only in the announcement body rather than
    // the search API's structured fields. Feed the body-derived identifiers
    // into aggregation as a fallback so legacy UUIDs do not appear as project
    // codes in the review form.
    const payload = {
      ...raw,
      projectCode: raw.projectCode || raw.project_code || identity.projectCode,
      sectionCode: raw.sectionCode || raw.section_code || raw.bidSectionCode || identity.sectionCode,
      ...structured,
    }; const noticeType = classifyNotice({ ...row, notice_type: row.relation_type });
    for (const [field, names] of Object.entries(definitions)) {
      const value = valueAt(payload, names); if (value == null) continue;
      const preferred = fieldNoticePriority[field] || [];
      const index = preferred.indexOf(noticeType);
      const sourceScore = index >= 0 ? 1000 - index * 100 : (typePriority[noticeType] || 0);
      if (fields[field] == null || sourceScore > (fieldScores[field] || 0)) {
        if (fields[field] != null && normalize(fields[field]) !== normalize(value)) {
          conflicts.push({ field, selectedValue: value, conflictingValue: fields[field], noticeId: Number(fieldSources[field]?.noticeId), noticeType: fieldSources[field]?.noticeType, sourceUrl: fieldSources[field]?.sourceUrl, status: 'pending_verification' });
        }
        fields[field] = value;
        fieldScores[field] = sourceScore;
        fieldSources[field] = { sourceType: 'notice', noticeId: Number(row.id), noticeType, title: row.title, sourceUrl: row.source_url };
      } else if (normalize(fields[field]) !== normalize(value)) {
        conflicts.push({ field, selectedValue: fields[field], conflictingValue: value, noticeId: Number(row.id), noticeType, sourceUrl: row.source_url, status: 'pending_verification' });
      }
    }
    for (const candidate of Array.isArray(payload.candidates) ? payload.candidates : []) {
      const name = text(candidate.bidderName || candidate.name); if (!name) continue;
      candidatesByName.set(name, { ...(candidatesByName.get(name) || {}), ...candidate, bidderName: name, sourceNoticeId: Number(row.id) });
    }
    for (const rejection of Array.isArray(payload.rejectionReasons) ? payload.rejectionReasons : []) {
      const item = typeof rejection === 'string' ? { reason: rejection } : rejection;
      rejections.push({ ...item, sourceNoticeId: Number(row.id) });
    }
  }
  const masterFallback = {
    projectName: master.project_name, projectCode: master.project_code, sectionCode: master.section_code,
    tenderer: master.tenderer, region: master.province, city: master.city, industry: master.industry || master.specialty,
    projectType: master.project_type, tenderMethod: master.tender_method, evaluationMethod: master.evaluation_method,
    controlPrice: master.control_price, bidOpeningDate: master.bid_open_date,
    projectLocation: master.project_location, projectScale: master.project_scale,
  };
  for (const [field, value] of Object.entries({ ...masterFallback, ...manual })) {
    if (fields[field] == null && value !== null && text(value) !== '') {
      fields[field] = value; fieldSources[field] = { sourceType: Object.hasOwn(manual, field) ? 'manual' : 'legacy', noticeId: null };
    }
  }
  fields.candidates = candidatesByName.size
    ? [...candidatesByName.values()]
    : (Array.isArray(manual.candidates) ? manual.candidates : []);
  fields.rejections = rejections.length
    ? rejections
    : (Array.isArray(manual.rejections) ? manual.rejections : []);
  const types = new Set(rows.map((row) => classifyNotice({ ...row, notice_type: row.relation_type })));
  const baseFields = ['projectName','tenderer','projectCode','region','industry'];
  const baseScore = baseFields.filter((field) => text(fields[field])).length / baseFields.length * 20;
  const biddingScore = Math.min(20, (types.has('opening') ? 10 : 0) + (fields.candidates.length >= 2 ? 10 : 0));
  const evaluationScore = Math.min(20, ((types.has('evaluation') || types.has('candidate')) ? 10 : 0) +
    (fields.candidates.some((item) => item.rank || item.score) || rejections.length ? 10 : 0));
  const categories = {
    basic: Number(baseScore.toFixed(1)), controlPrice: Number(fields.controlPrice) > 0 ? 15 : 0,
    evaluationMethod: text(fields.evaluationMethod) ? 15 : 0, bidding: biddingScore,
    evaluationResult: evaluationScore, finalResult: types.has('result') && text(fields.winnerName) ? 10 : 0,
  };
  const percentage = Number(Object.values(categories).reduce((sum, value) => sum + value, 0).toFixed(1));
  const expectedTypes = ['tender','control_price','opening','candidate','result','clarification'];
  const evidence = expectedTypes.map((type) => ({ type, label: noticeTypeLabels[type], count: rows.filter((row) => classifyNotice({ ...row, notice_type: row.relation_type }) === type).length,
    notices: rows.filter((row) => classifyNotice({ ...row, notice_type: row.relation_type }) === type).map((row) => ({ id:Number(row.id), title:row.title, sourceUrl:row.source_url, publishedAt:row.published_at, relationConfidence:Number(row.relation_confidence) })) }));
  const missing = [];
  if (!types.has('opening')) missing.push('开标记录');
  if (fields.candidates.length < 2) missing.push('完整投标人名单及报价');
  if (!text(fields.evaluationMethod)) missing.push('评标办法');
  if (!Number(fields.controlPrice)) missing.push('招标控制价');
  if (!types.has('candidate') && !types.has('evaluation')) missing.push('评标/候选人结果');
  if (!types.has('result')) missing.push('最终中标结果');
  const agentLimitations = {
    project: ['tender','tender_document','control_price'].some((type) => types.has(type)) ? [] : ['招标公告、招标文件或最高限价公告'],
    score: [...(!types.has('opening') ? ['开标记录'] : []), ...(!types.has('candidate') && !types.has('evaluation') ? ['评标结果/候选人公示'] : []), ...(!text(fields.evaluationMethod) ? ['评标办法'] : [])],
    cause: [...(fields.candidates.length < 2 ? ['投标报价与排名'] : []), ...(!rejections.length ? ['废标原因'] : [])],
    history: percentage < 50 ? ['较完整的当前项目统一事实'] : [],
    action: percentage < 70 ? ['前序智能体的完整分析结果'] : [],
  };
  const fact = { projectId, ...fields };
  const completeness = { percentage, categories, acquired: evidence.filter((item) => item.count).map((item) => item.label), missing };
  await pool.query(`INSERT INTO tender_project_fact (project_id,fact_payload,field_sources,conflicts,completeness_payload,agent_limitations)
    VALUES (?,?,?,?,?,?) ON DUPLICATE KEY UPDATE fact_payload=VALUES(fact_payload),field_sources=VALUES(field_sources),conflicts=VALUES(conflicts),completeness_payload=VALUES(completeness_payload),agent_limitations=VALUES(agent_limitations),aggregated_at=NOW()`,
  [projectId, JSON.stringify(fact), JSON.stringify(fieldSources), JSON.stringify(conflicts), JSON.stringify(completeness), JSON.stringify(agentLimitations)]);
  await pool.query('UPDATE tender_project_master SET data_completeness=? WHERE project_id=?', [percentage, projectId]);
  return { project: master, fact, fieldSources, conflicts, completeness, agentLimitations, evidence, notices: rows.map((row) => ({ id:Number(row.id), type:classifyNotice({ ...row, notice_type:row.relation_type }), typeLabel:noticeTypeLabels[classifyNotice({ ...row, notice_type:row.relation_type })], title:row.title, sourceUrl:row.source_url, publishedAt:row.published_at, relationConfidence:Number(row.relation_confidence), relationMethod:row.relation_method })) };
}
