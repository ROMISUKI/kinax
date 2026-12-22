'use strict';
const Audit=(()=>{
  const desk=$('audit'), filters={review:'需核对',all:'全部摘录',context:'其他提示',compatible:'数值相容',single:'单处'};
  let layout='matrix', data, group, item, filter='review', query='', scanId=0, viewId=0, previous;
  try {if(localStorage.getItem('ema.audit.layout')==='single')layout='single';}
  catch {toast('布局仅在当前窗口有效');}
  function setLayout(value) {
    layout=value;
    try {localStorage.setItem('ema.audit.layout',value);}
    catch {toast('布局仅在当前窗口有效');}
    draw();
  }
  function full(enabled) {
    desk.hidden=!enabled;main.hidden=enabled;
    $('compareAll').lastChild.textContent=enabled?'返回正文':'全稿核对';
    $('rail').disabled=enabled;
  }
  function hide() {
    scanId++;viewId++;full(false);desk.replaceChildren();
    paint('metrics',[]);paint('metric',[]);
  }
  function reset() {
    hide();
    if(data)previous={file:data.file,sha:data.sha,issues:data.groups.filter(g=>g.category==='review')
      .map(g=>({title:g.title,places:g.items.map(r=>[r.part,r.line,r.raw])}))};
    data=group=item=null;filter='review';query='';
    $('compareAll').disabled=$('compare').disabled=true;
    if(state.tab==='compare')state.tab='evidence';
  }
  function mark() {
    if(!group){paint('metrics',[]);paint('metric',[]);return;}
    paint('metrics',group.items.filter(x=>x!==item).map(x=>rangeAt(x.start,x.end)));
    paint('metric',[rangeAt(item.start,item.end)]);
  }
  function focus() {
    if(!item)return;
    if(state.doc.slice(item.start,item.end)!==item.raw)throw Error('位置失效，请刷新。');
    if(!rangeAt(item.start,item.end)&&!state.raw)mode(true);
    mark();jump(item.start);
  }
  function back() {
    full(false);desk.replaceChildren();
    if(data){draw();focus();}
    else showEvidence(state.index);
  }
  const anchors=g=>Core.unique(g.items.flatMap(r=>r.refs).filter(k=>/-s\d+$/.test(k)));
  const version=g=>call('auditVersion',{anchors:g?anchors(g):[]});
  function clearReview(g) {
    delete g.decision;delete g.job;delete g.reply;delete g.chosen;
    delete g.question;
    g.items.forEach(r=>{delete r.key;delete r.open;});
  }
  async function current(g) {
    const snap=await version(g);
    if(group!==g||state.tab!=='compare')return false;
    if(g.snapshot && snap!==g.snapshot) {
      clearReview(g);g.snapshot=snap;
      toast('关联原文已变化，本项旧判断与勾选已失效。');draw();return false;
    }
    g.snapshot=snap;return true;
  }
  function matches(g,q) {
    if(/^\d+(?:\.\d+)?$/.test(q))return g.items.some(r=>r.raw.match(/\d+(?:\.\d+)?/g)?.includes(q));
    if(/^[+−-]?(?:\d|\.\d)/.test(q))return g.items.some(r=>r.raw.toLowerCase().includes(q));
    return !q || [g.title,g.label,g.status].some(s=>s.toLowerCase().includes(q)) ||
      g.items.some(r=>[r.raw,r.part,r.quote,r.metadata,...r.refs].some(s=>s.toLowerCase().includes(q)));
  }
  const results=(key,q='')=>data.groups.filter(g=>(key==='all'||g.category===key)&&matches(g,q));
  function show(key,q='') {
    const rows=results(key,q);
    if(!rows.length&&q)return false;
    filter=key;query=q;
    if(!rows.includes(group)){group=rows[0];item=group?.last||group?.initial;}
    draw();
    if(desk.hidden)focus();
    return true;
  }
  function searchBox() {
    const input=el('input');input.type='search';input.value=query;
    input.placeholder='查全稿：指标、数值、出处';input.setAttribute('aria-label','筛选核对项');
    function apply() {
      const q=input.value.trim().toLowerCase();
      if(!show(q?'all':'review',q)){toast('未找到匹配项，请换一个关键词。');input.select();}
    }
    input.onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing){e.preventDefault();apply();}};
    input.oninput=()=>{if(!input.value&&query)apply();};
    return box('row auditSearch',input,small('',apply,'search','查找核对项'),
      query?small('清除',()=>show('review')):null);
  }
  function choose(g,r=g.last||g.initial) {
    if(!matches(g,query))query='';
    if(filter!=='all'&&g.category!==filter)filter='all';
    group=g;item=g.last=r;draw();
    if(desk.hidden)focus();
  }
  function locate(pick) {
    const r=data.records.find(x=>x.start<pick.start+pick.quote.length&&x.end>pick.start);
    if(r) {
      const g=data.groups.find(g=>g.items.includes(r));
      filter=g.category==='review'?'review':'all';
      query=filter==='review'?'':r.raw.toLowerCase();
      return choose(g,r);
    }
    if(pick.quote.length>300 || pick.quote.includes('\n')){
      toast('没有匹配值，请缩小到单行内的数值。');show('review');return;
    }
    const custom={start:pick.start,end:pick.start+pick.quote.length,raw:pick.quote,quote:pick.quote,
      offset:pick.start,part:state.sections.findLast(s=>s.start<=pick.start)?.title||'正文',
      line:state.doc.slice(0,pick.start).split('\n').length,metadata:'手动摘录',refs:[],scope:[],studies:[],
      dimensions:'手动选择',facts:[],alerts:[],questions:[],bounds:[]};
    const g=Consistency.makeGroup([custom],true);
    data.records.push(custom);data.groups.push(g);query=custom.raw.toLowerCase();choose(g);
  }
  function retrySummary() {
    if(previous?.file!==data.file||previous.sha===data.sha||!previous.issues.length)return;
    const exact=new Set(data.records.map(r=>JSON.stringify([r.part,r.line,r.raw])));
    const active=new Set(data.groups.filter(g=>g.category==='review').flatMap(g=>g.items.map(r=>JSON.stringify([r.part,r.line,r.raw]))));
    data.retest=previous.issues.map(({title,places})=>{
      const keys=places.map(x=>JSON.stringify(x));
      const status=keys.some(k=>active.has(k))?'疑点仍在':keys.every(k=>exact.has(k))?'本版未再命中':'位置失效';
      return `${title} · 原第 ${places[0][1]} 行：${status}`;
    });
  }
  async function open(all,pick) {
    if(!state.file||!canLeave())return;
    const ticket=++scanId;
    await version();
    if(ticket!==scanId)return;
    const resume=state.tab==='compare'&&data;
    getSelection().removeAllRanges();tab('compare');full(all);
    if(!data) {
      const progress=box('hint','读取当前稿件…');
      const host=all?desk:panel;
      host.replaceChildren(empty('grid','正在查找数值疑点',progress,btn('取消',()=>showEvidence(state.index),'ghost')));
      const iterator=Consistency.scan(Core.body(state.doc),state.hits,state.sections,/\.tex$/i.test(state.file));
      let next;
      do {
        await new Promise(resolve=>setTimeout(resolve,0));
        if(ticket!==scanId)return;
        const until=performance.now()+18;
        do {next=iterator.next();}while(!next.done&&performance.now()<until);
        if(!next.done)progress.textContent=`已扫描 ${Math.round(next.value*100)}%`;
      }while(!next.done);
      data={...next.value,sha:state.sha,file:state.project.dir+'/'+state.file};
      data.compared=data.groups.filter(g=>g.items.length>1&&g.items.every(r=>r.bounds.length)).length;
      retrySummary();
    }
    if(pick)locate(pick);
    else if(!resume)show('review');
    else {draw();if(!all)focus();}
  }
  function coverage() {
    const unresolved=data.records.filter(r=>r.ambiguous||!r.refs.length).length;
    const rows=[box('hint',state.file+' · '+state.sha.slice(0,12)),
      el('p','',`当前文件识别 ${data.records.length} 处数值，自动匹配 ${data.compared} 组可跨处比较的指标。${unresolved} 处缺少可直接对应的引文。`),
      el('p','','「需核对」只列算术冲突、跨处差异和成对比例的计算疑点。其他摘录供查找，出处不明不会单独报警。未发现疑点不代表已核实原文。'),
      el('p','','按研究、指标与已识别的组别、时点等条件寻找候选。相容仅指显示数值。请核对未标明的分母、方法、单位、方向和原始来源。'),
      el('p','','参考文献、代码、引文号和常见编号不计为结果。图片内部、复杂表头、外部文件与未展开的 TeX 宏不在核对范围。')];
    for(const [reason,count] of data.omitted)rows.push(box('hint',`${reason} · ${count}`));
    if(data.retest)rows.push(el('h3','','上版疑点复验'),box('hint','按原位置与摘录检查。位置失效或未再命中不代表已改正。'),
      el('pre','',data.retest.join('\n')));
    dialog('核对范围',rows,[btn('返回',closeDialog,'primary')]);
  }
  function decide(g,r) {
    const fields=box(''), select=el('select','auditSelect');
    select.setAttribute('aria-label','作者判断');
    for(const label of ['需更正','口径不同','核对无误','证据不足'])select.add(new Option(label,label));
    select.value=g.decision?.value||'证据不足';
    const note=field(fields,'依据或待补材料','注明原文、计算依据、差异位置或仍缺少什么',4);
    note.value=g.decision?.note||'';note.maxLength=3000;
    dialog('作者判断',[box('hint',`${g.title} · ${r.part} · 第 ${r.line} 行 · ${r.raw}`),select,fields,
      box('hint','判断对应整项，记下当前摘录位置。仅本次会话保留，请在刷新或离开稿件前复制记录。')],
      [btn('取消',closeDialog),btn('保存判断',async()=>{
        if(!note.value.trim()){note.focus();note.placeholder='请先写下依据或缺少的材料';return;}
        try {
          if(!await current(g)){closeDialog();return;}
        } catch(e){problem(e);return;}
        g.decision={value:select.value,note:note.value.trim(),line:r.line,raw:r.raw};
        closeDialog();draw();
      },'primary')]);
  }
  async function copyDecisions() {
    const selected=data.groups.filter(g=>g.decision);
    if(!selected.length){toast('尚未记录判断');return;}
    const rows=[`EMA · ${state.file} · SHA-256 ${state.sha}`];
    for(const g of selected) {
      if(await version(g)!==g.snapshot){clearReview(g);draw();throw Error('原文有更新，旧判断已失效，请重新核对。');}
      const a=g.decision;
      rows.push(`${g.title} ${g.label} · ${g.status} · 第 ${a.line} 行 ${a.raw} · ${a.value}：${a.note}`);
    }
    await copy(rows.join('\n'));
  }
  function regroup() {
    const origin=group, chosen=item, list=el('select','auditSelect');
    list.setAttribute('aria-label','目标指标');
    if(origin.items.length>1)list.add(new Option('从本项拆出，独立核对','new'));
    data.groups.forEach((g,i)=>{
      if(g!==origin)list.add(new Option(`${g.title} ${g.label} · 第 ${g.items[0].line} 行 · ${g.items[0].raw}`,i));
    });
    if(!list.options.length){toast('请先在正文选择另一处数值。');return;}
    dialog('调整分组',[box('hint',`${chosen.part} · 第 ${chosen.line} 行 · ${chosen.raw}`),list,
      el('p','','只移动当前摘录。变动涉及的指标将清除原判断、复核关联与材料勾选，不改稿件。')],
      [btn('取消',closeDialog),btn('确认分组',()=>{
        const target=list.value==='new'?null:data.groups[Number(list.value)];
        const remaining=origin.items.filter(x=>x!==chosen);
        const merged=Consistency.makeGroup([...(target?.items||[]),chosen],true);
        clearReview(origin);if(target)clearReview(target);
        data.groups=data.groups.flatMap(g=>g===origin?(remaining.length?[Consistency.makeGroup(remaining,true)]:[]):g===target?[merged]:[g]);
        if(!target)data.groups.push(merged);
        closeDialog();choose(merged,chosen);
      },'primary')]);
  }
  function evidenceLine(r) {
    return (r.metadata?r.metadata+'\n':'')+r.quote.trim();
  }
  async function materials(g) {
    if(!await current(g))return;
    const list=box('materials'), chosen=g.chosen??=new Map();
    function option(id,text,label) {
      const c=checkbox(label+' · '+text,chosen.has(id));
      c.box.onchange=()=>{if(c.box.checked)chosen.set(id,text);else chosen.delete(id);};
      list.append(c.label);
    }
    for(const r of g.items)option('m'+r.start,evidenceLine(r),`${r.part} 第 ${r.line} 行`);
    const refs=anchors(g);
    if(refs.length)list.append(el('h3','','可选原文 · 先核对来源'));
    for(const id of Core.unique(refs.map(Core.pid))) {
      const blocks=await call('source',{pid:id});
      for(const key of refs.filter(k=>Core.pid(k)===id)) {
        const found=blocks.filter(b=>b.key===key);
        const version=found.length===1&&Core.sourceVersion(state.locations,found[0]);
        if(found.length!==1||version?.changed) {
          chosen.delete(key);
          list.append(box('warn',key+(version?.changed?' 原段已变':' 缺失或重复')+'，无法加入'));
        } else option(key,`${key} · ${found[0].text}`,version?'原文（出稿版本未知）':'原文');
      }
    }
    if(group!==g||state.tab!=='compare')return;
    const fields=box(''),question=field(fields,'复核问题','说明要核实的问题',3);
    question.maxLength=2000;
    question.value=g.question||'这些摘录的统计口径是否可比？说明差异、证据和仍缺少的材料。';
    question.oninput=()=>g.question=question.value;
    const hint=box('hint','仅把下方勾选的完整片段和问题交给 Agent。表格摘录含所示行列标题与表注。');
    dialog('复核材料',[hint,list,fields],[btn('返回',()=>{closeDialog();draw();}),btn('预览任务',()=>{
      if(!chosen.size||!question.value.trim()){hint.textContent='请勾选材料并填写复核问题。';hint.scrollIntoView();return;}
      const id='check-'+crypto.randomUUID().replaceAll('-','');
      const evidence=[...chosen.values()].map((text,i)=>({id:`E${i+1}`,text}));
      const text=JSON.stringify({kind:'consistency-review',issue:id,question:question.value.trim(),evidence},null,2);
      const send=btn('生成只读任务',async()=>{
        send.disabled=true;
        try {
          if(!await current(g)){closeDialog();return;}
          const result=await call('auditSend',{id,text,anchors:refs,revision:g.snapshot});
          g.job={...result,id};delete g.reply;draw();
          jobDialog(result.job,'只读复核任务已生成','把指令交给自己的 Agent。完成后点「读取复核」查看 assessment.json。');
        }catch(e){problem(e);}finally{send.disabled=false;}
      },'primary');
      dialog('确认交接范围',[box('hint','以下是本次任务的全部字段。仅在生成后写入任务目录。'),el('pre','',text)],
        [btn('返回勾选',()=>materials(g)),send]);
    },'primary')]);
  }
  async function receive(g) {
    if(!await current(g))return;
    const reply=await call('auditReply',{id:g.job.id,anchors:anchors(g),revision:g.snapshot,previous:g.job.digest});
    if(g!==group)return;
    if(!reply){toast('尚未收到 assessment.json');return;}
    g.reply=reply;draw();
  }
  function controls(g) {
    const row=box('row auditControls');
    if(g.job)row.append(small('复制指令',()=>copy(g.job.job.command)),btn('读取复核',()=>receive(g).catch(problem),'ghost'));
    row.append(btn('复核材料'+(g.chosen?.size?` · ${g.chosen.size}`:''),()=>materials(g).catch(problem),'ghost'),
      btn(g.decision?'修改判断':'记录判断',()=>decide(g,item),'primary','edit'));
    return row;
  }
  function notes(g) {
    const a=g.decision, value=box('auditNotes');
    if(a)value.append(box('ok',el('strong','',`作者判断 · ${a.value} · 第 ${a.line} 行`),
      box('',a.note),box('hint',a.value==='需更正'?'待办 · 请在编辑器更正后重新核对':a.value==='证据不足'?'未决 · 仍需补充材料':'已记录 · 未改稿')));
    if(g.reply)value.append(box('translation',el('strong','',`只读复核 · ${g.reply.evidence.join('、')}`),
      box('text',g.reply.explanation),box('hint','缺口：'+g.reply.gaps)));
    return value;
  }
  function location(r) {
    const start=r.start-r.offset;
    return box('auditQuote',box('spread',box('eyebrow',`${r.part} · 第 ${r.line} 行`),small('调整分组',regroup)),
      r.metadata?box('hint',r.metadata):null,
      box('auditText',r.quote.slice(0,start),el('mark','',r.raw),r.quote.slice(start+r.raw.length)));
  }
  async function source(target,g,r,ticket) {
    if(!await current(g)||ticket!==viewId)return;
    target.replaceChildren(box('eyebrow','文献原段'));
    const refs=r.refs.filter(k=>/-s\d+$/.test(k));
    if(!refs.length){target.append(box('hint','本处未定位到唯一原文。请核对引文、提数表或原始分析输出。'));return;}
    if(r.ambiguous||refs.length>1)target.append(box('hint','候选段落，请先对照来源。'));
    if(!r.key&&!r.ambiguous&&refs.length===1)r.key=refs[0];
    target.append(box('chips',...refs.map(key=>btn(key,()=>{r.key=key;draw();},key===r.key?'active':''))));
    if(!r.key)return;
    const key=r.key, blocks=await call('source',{pid:Core.pid(key)});
    if(ticket!==viewId)return;
    const found=blocks.filter(b=>b.key===key);
    if(found.length!==1){target.append(box('warn',found.length?'锚点重复，待核对。':'没有找到此原文。'));return;}
    const b=found[0];
    const version=Core.sourceVersion(state.locations,b);
    if(version)target.append(box(version.changed?'warn':'hint',version.message));
    target.append(box('hint',`${b.filename} · 第 ${b.line} 行`),excerpt(b.text,380));
    if(version?.changed)return;
    if(b.zh) {
      const zh=box('translation',b.zh);zh.hidden=!r.open;
      const toggle=small(r.open?'收起译文':'展开译文',()=>{r.open=!r.open;toggle.textContent=r.open?'收起译文':'展开译文';zh.hidden=!r.open;});
      target.append(toggle,zh);
    } else if(!chinese(b.text))target.append(box('hint','暂无本地译文。'));
  }
  function reasoning(g,r) {
    const reason=box('auditReason',box('eyebrow','程序初判 · '+g.status));
    for(const t of g.details)reason.append(box('',t));
    if(!g.details.length)reason.append(box('',g.items.length===1?'本项只有一处，无法作跨处比较。':'显示精度或换算后的范围相容，请继续核查来源。'));
    for(const f of Core.unique([r,...g.items].flatMap(x=>x.facts)).slice(0,6))reason.append(el('strong','',f));
    return reason;
  }
  function count() {
    const n=data.groups.filter(g=>g.decision).length;
    const b=small(`已记录 ${n} 项`,()=>copyDecisions().catch(problem),'copy','复制本次判断记录');
    b.disabled=!n;return b;
  }
  function pager(rows,index) {
    if(rows.length<2)return null;
    const move=step=>choose(rows[(index+rows.length+step)%rows.length]);
    return box('row pager',small('',()=>move(-1),'left','上一项'),el('span','hint',`${index+1} / ${rows.length}`),small('',()=>move(1),'right','下一项'));
  }
  function positions(g) {
    return box('auditPositions',...g.items.map(r=>{
      const b=btn('',()=>choose(g,r),r===item?'chosen':'');
      b.append(el('span','',`${r.part} · ${r.line}`),el('strong','',r.raw));return b;
    }));
  }
  function matrix(subset) {
    const parts=Core.unique(subset.flatMap(g=>g.items).sort((a,b)=>a.start-b.start).map(r=>r.part));
    const table=el('table','auditMatrix'),body=el('tbody');
    table.append(el('thead','',el('tr','',...['核对指标',...parts,'程序初判'].map(v=>el('th','',v)))),body);
    for(const g of subset) {
      const head=btn('',()=>choose(g),'auditName');
      head.append(g.title,box('hint',g.label||`第 ${g.items[0].line} 行`));
      const tr=el('tr',g===group?'active':'',el('th','',head));
      for(const part of parts) {
        const td=el('td');
        for(const r of g.items.filter(r=>r.part===part)) {
          const b=btn(r.raw,()=>choose(g,r),r===item?'chosen':'');
          b.title=`第 ${r.line} 行 · ${r.quote.trim().slice(0,180)}`;td.append(b);
        }
        if(!td.childElementCount)td.textContent='—';
        tr.append(td);
      }
      tr.append(el('td','',box('tag '+g.category,g.status),g.decision?box('hint','已记 · '+g.decision.value):null));
      body.append(tr);
    }
    return box('matrixScroll',table);
  }
  function draw() {
    const ticket=++viewId, all=!desk.hidden, host=all?desk:panel;
    const area=box('auditPage '+(all?layout:'side'));
    host.replaceChildren(area);host.scrollTop=0;
    const scope=small(data.retest?'范围与复验':'核对范围',coverage);
    if(!data.groups.length) {
      area.append(empty('grid','未识别到可对照的数值','可在正文中划选数值，手动加入对照。',scope));return;
    }
    const rows=results(filter,query);
    const index=rows.indexOf(group),g=group,r=item;
    const pages=pager(rows,index);
    if(all) {
      const switcher=box('switch',...['matrix','single'].map(v=>btn(v==='matrix'?'矩阵':'逐条',()=>setLayout(v),layout===v?'on':'',v==='matrix'?'grid':'book')));
      const tabs=box('auditFilters');
      for(const [key,label] of Object.entries(filters)) {
        const n=results(key).length;
        if(!n&&key!=='review')continue;
        const b=btn(key==='review'?`${label} ${n}`:label,()=>show(key),filter===key?'on':'');
        b.setAttribute('aria-pressed',filter===key);tabs.append(b);
      }
      const summary=filter!=='review'?'查阅摘录，无需逐项确认':data.compared?`自动跨处对照 ${data.compared} 组`:'仅作局部检查，未匹配到可跨处比较的指标';
      area.append(box('spread',box('row',el('h2','','全文数据对照'),tabs),box('row',pages,g?switcher:null)),
        box('spread auditInfo',box('hint',`${state.file} · ${summary}`),box('row',searchBox(),count(),scope)));
    }
    if(!g) {
      if(!all){actions();mark();area.append(scope);}
      area.append(empty('search','未发现需核对的数值疑点','可在正文划选数字，或搜索全稿摘录。点「核对范围」查看程序能比较哪些内容。',
        all?btn('浏览全部摘录',()=>show('all'),'ghost'):btn('查找全稿摘录',()=>open(true).catch(problem),'ghost')));
      return;
    }
    const src=box('auditSource',box('hint','正在核对本地来源…'));
    if(!all) {
      area.append(box('spread',box('row',filter==='review'?box('hint',`需核对 ${rows.length} 项`):small('返回疑点',()=>show('review')),scope),pages),el('h3','',g.title),box('hint',g.label),
        reasoning(g,r),box('spread',el('strong','','稿件位置'),small('全稿核对',()=>open(true).catch(problem),'grid')),
        positions(g),location(r),src,notes(g),count());
      actions(controls(g));mark();
    } else {
      const start=Math.floor(index/24)*24, subset=rows.slice(start,start+24);
      if(layout==='matrix')area.append(matrix(subset));
      else area.append(box('topicStrip',...subset.map(x=>btn(`${x.title} · ${x.label||'行 '+x.items[0].line}`,()=>choose(x),g===x?'chosen':''))),positions(g));
      if(rows.length>24) {
        const prev=small('上页',()=>choose(rows[start-1])),next=small('下页',()=>choose(rows[start+24]));
        prev.disabled=start===0;next.disabled=start+24>=rows.length;
        area.append(box('row',prev,box('hint',`${start+1}–${start+subset.length} / ${rows.length}`),next));
      }
      area.append(box('auditCompare',location(r),src,reasoning(g,r)),notes(g),
        box('spread auditBottom',box('row',el('strong','',g.title),box('hint',g.label),small('定位正文',back,'pin')),controls(g)));
    }
    area.classList.toggle('priority',g.category==='review');
    for(const strip of area.querySelectorAll('.matrixScroll,.topicStrip,.auditPositions')) {
      const active=strip.querySelector('.chosen');
      if(!active)continue;
      const a=active.getBoundingClientRect(),s=strip.getBoundingClientRect();
      if(a.bottom>s.bottom||a.top<s.top+40)strip.scrollTop+=a.top-s.top-strip.clientHeight/2;
      if(a.right>s.right||a.left<s.left+180)strip.scrollLeft+=a.left-s.left-strip.clientWidth/2;
    }
    source(src,g,r,ticket).catch(e=>{if(viewId===ticket)problem(e);});
  }
  async function refresh() {
    if(!$('changed').hidden){hide();panel.replaceChildren(box('warn','稿件已变动，旧核对不可使用。请按 F5。'));actions();return;}
    if(group && await current(group))draw();
  }
  $('compare').onclick=()=>open(false).catch(problem);
  $('comparePick').onmousedown=e=>e.preventDefault();
  $('comparePick').onclick=()=>open(false,state.picked).catch(problem);
  $('compareAll').onclick=()=>desk.hidden?open(true).catch(problem):back();
  return {hide,reset,back,refresh,mark};
})();
workspace();
