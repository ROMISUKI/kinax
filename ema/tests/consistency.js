const assert=require('node:assert/strict');
const Core=require('../src/core');
const {scan,checkFraction}=require('../src/consistency');
function audit(doc,tex=false) {
  const iterator=scan(Core.body(doc),Core.trace(doc,{papers:{}}),Core.outline(doc),tex);
  let result;
  do {result=iterator.next();}while(!result.done);
  for(const r of result.value.records) {
    assert.equal(doc.slice(r.start,r.end),r.raw);
    assert.equal(doc.slice(r.offset,r.offset+r.quote.length),r.quote);
  }
  return result.value;
}
function statuses(text) {return audit(text).groups.map(g=>g.status);}
function issues(text) {return audit(text).groups.filter(g=>g.category==='review');}
assert.equal(checkFraction('1','3','33.3'),'overlap');
assert.equal(checkFraction('1','8','13'),'edge');
assert.equal(checkFraction('1','8','12.6'),'apart');
assert.deepEqual(statuses('未加权人数 24/120（25.0%）。'),['算术冲突']);
assert.deepEqual(statuses('按人数计算 10/0（0.0%）。'),['算术冲突']);
assert.deepEqual(statuses('按人数计算 25.0% (24/120)。'),['算术冲突']);
assert.deepEqual(statuses('加权比例：人数 1/10 (23%)。'),['待确认']);
assert.deepEqual(statuses('1/3（33.3%）。'),['待确认']);
assert.deepEqual(statuses('入组率按人数计 1/3。入组率 33.3%。'),['数值相容']);
assert.deepEqual(statuses('时长 0.5 h。时长 30 min。'),['数值相容']);
assert.deepEqual(statuses('Mean duration 0.5 h. Mean duration 45 min.'),['跨处差异']);
assert.deepEqual(statuses('P = 1.2。P = 0.000。95% CI 0.9–0.7。'),['算术冲突','算术冲突','待确认']);
assert.deepEqual(statuses('响应率 P < 0.05。响应率 P = 0.032。'),['数值相容']);
assert.ok(audit('显著降低，RR 0.82 (95% CI 0.71–1.15)。').groups.some(g=>g.details.some(s=>s.includes('检验'))));
assert.deepEqual(statuses('甲组退课率为8%。乙组退课率为14%。甲组退课率为14%。乙组退课率为8%。'),['跨处差异','跨处差异']);
const intervals=audit('🚲 Study-level follow-up 18–40.5 months: completion rate 72.3%–95% [1, 2]. 随访 6 至 12 个月，达标率 52～87%。');
assert.deepEqual(intervals.records.map(r=>r.raw),['18–40.5 months','72.3%–95%','6 至 12 个月','52～87%']);
assert.ok(intervals.records.every(r=>r.kind==='range'));
assert.ok(intervals.groups.every(g=>g.category==='single'));
assert.deepEqual(statuses('完成率为 20%–35%。完成率为 20–35%。'),['数值相容']);
assert.match(issues('完成率为 20%–35%。完成率为 20–40%。')[0].details[0],/上限/);
assert.deepEqual(issues('观察时间 2–3 周。观察时间 4–6 个月。'),[]);
assert.deepEqual(issues('响应率 27% [1, 2]。响应率 32% [1, 3]。加权 3/10 [55%]。1/3（33.3%）。P=0.000。'),[]);
assert.deepEqual(issues('生存率 44% [2/10]。Kaplan–Meier: 55% (3/10). 1/8 [13%].'),[]);
assert.deepEqual(issues('按人数计 19.0%（228/1,200）。1,500/2,000 [75%]。'),[]);
const pair=issues('Survival 80% (8/10), completion 66.6% [2/3] [1, 2].');
assert.equal(pair.length,1);
assert.equal(pair[0].status,'比例疑点');
assert.equal(pair[0].initial.raw,'66.6% [2/3]');
assert.match(pair[0].details[0],/若按原始计数/);
assert.deepEqual(issues('结果 7/20 [36%]；按人数计 5/10 [55%] [1, 3]。P=1.7 [3, 4]。95% CI 1.8–0.6。').map(g=>g.status),
  ['算术冲突','算术冲突','算术冲突','比例疑点']);
assert.deepEqual(issues('各地达标率分别为 20%、30%、40%。\n| 地区 | 达标率 |\n| --- | --- |\n| 北部 | 30% |\n| 南部 | 50% |'),[]);
assert.deepEqual(issues('A1 响应率为 25%。A2 响应率为 75%。'),[]);
const separate=issues('达标率 10%。达标率 25%、35%。达标率 20%。');
assert.equal(separate.length,1);
assert.deepEqual(separate[0].items.map(r=>r.raw),['10%','20%']);
assert.deepEqual(issues('时长 30 min。时长 0.5 h。'),[]);
for(const text of [
  '退课率为18%[P001-s2]。退课率为9%[P002-s2]。',
  '4周响应率 27%。8周响应率 32%。响应率 14%。',
  '调整后响应率 12%。未调整响应率 15%。',
  '响应率 10%。响应率差异 10 个百分点。',
  '全体推荐率 96/120。答卷者推荐率 96/108。',
  '浓度 100 mg/dL。浓度 5.5 mmol/L。',
  '人数 20 人。人数 20 颗牙。', '风险比 RR 1.1。风险比 HR 0.8。',
  'alpha 18%。beta 18%。', '响应率 18%[23]。响应率 18%[24]。'
])assert.ok(audit(text).groups.every(g=>g.items.length===1),text);
const tables=audit('# 稿件\n## 摘要\n甲组第8周退课率 18%[P001-s2]。\n## 结果\n甲组第8周退课率 15%[P001-s3]。\n表 2 第8周退课率\n| 组别 | 退课率 |\n| --- | --- |\n| 甲组 | 18/120（15.0%）[P001-s3] |\n注：按人数计算。');
assert.equal(tables.groups.length,1);
assert.equal(tables.groups[0].status,'跨处差异');
assert.equal(tables.groups[0].category,'review');
assert.deepEqual(tables.records.map(r=>r.part),['摘要','结果','表 2']);
assert.ok(tables.groups[0].details[0].includes('3 个百分点'));
const skip=audit('🚲 [P042-p6-s3] [12] (Doe, 2024) DOI: 10.1234/5678\n```\nP=5\n```\n![图 2](f18.png)\n图 1 准确率为 20%。\n## 参考文献\n[1] Paper 123.');
assert.deepEqual(skip.records.map(r=>r.raw),['20%']);
assert.equal(skip.omitted[0][0],'图片内部未读');
const latex=audit('\\documentclass[12pt]{article}\n\\begin{document}\n\\section{Results}\nAccuracy was 12\\% \\cite{P001-s2}.\n\\end{document}',true);
assert.deepEqual(latex.records.map(r=>r.raw),['12\\%']);
console.log('PASS data comparison: scopes, rounding, unit conversion, arithmetic, repeated signals, source offsets and exclusions');
