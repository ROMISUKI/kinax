'use strict';
// Offsets index LF-normalized UTF-16, just like the reader. No DOM or file access.
const Consistency = (() => {
  const number=String.raw`[+−-]?(?:\d+(?:\.\d+)?|\.\d+)`;
  const integer=String.raw`(?:\d{1,3}(?:,\d{3})+|\d+)`;
  const fraction=String.raw`${integer}\s*[/／]\s*${integer}`;
  const pct=String.raw`(?:\\?[%％]|percent\b)`;
  const unit=String.raw`(?:个百分点|百分点|percentage points?|[µμm]g\/(?:dL|mL|L|kg)|mmol\/L|mmHg|分钟|小时|秒|毫克|千克|mL|mg|kg|µg|μg|min(?:utes?)?|hours?|hrs?|h|sec(?:onds?)?|s|人|名|例|颗牙|颗|份|个样本|次|patients?|subjects?|participants?|adults?)(?![a-z])`;
  const calendar=String.raw`(?:周|个月|月|天|年|[- ]?(?:weeks?|months?|days?|years?)\b)`;
  const span=String.raw`(?:--?|[~～–—]|至|到|\bto\b)`;
  const period=String.raw`\d+(?:\.\d+)?\s*(?:${span}\s*\d+(?:\.\d+)?\s*)?${calendar}`;
  const timeLabel=new RegExp(String.raw`(?:第\s*)?${period}|(?:week|day|month|year)\s*\d+`,'gi');
  const tokens=new RegExp([
    String.raw`(?<ci>(?:\d{1,3}\s*${pct}\s*)?(?:\bCI\b|置信区间)\s*[：:=（(\[]?\s*${number}\s*(?:[,，~～–—-]|至|to)\s*${number}[\])）]?)`,
    String.raw`(?<p>(?<![a-z])p(?:[- ]?value|值)?\s*(?:[=<>≤≥]|<=|>=)\s*${number}(?:e[+−-]?\d+)?)`,
    String.raw`(?<effect>(?<![a-z])(?:a?RR|a?OR|a?HR|RD|SMD|MD|AUC|SE|SD|IQR)(?![a-z])\s*(?:[=:：]|为|of|was)?\s*${number}(?:\s*${pct})?)`,
    String.raw`(?<ratio>${fraction}(?:\s*[（(\[]\s*${number}\s*${pct}\s*[）)\]])?)`,
    String.raw`(?<reverse>${number}\s*${pct}\s*[（(\[]\s*${fraction}\s*[）)\]])`,
    String.raw`(?<sample>(?<![a-z])n\s*[=＝:：]\s*${integer}(?:\s*(?:人|例|名))?)`,
    String.raw`(?<range>(?<low>${number})\s*(?:${pct}\s*)?${span}\s*(?<high>${number})\s*(?<suffix>${pct}|${calendar}|${unit}))`,
    String.raw`(?<time>${period})`,
    String.raw`(?<value>(?:\d{1,3}(?:,\d{3})+|${number})\s*(?:${pct}|${unit}))`,
    String.raw`(?<plain>${number})`
  ].join('|'),'gi');
  const quantities={
    h:['时长',3600],hr:['时长',3600],hour:['时长',3600],小时:['时长',3600],
    min:['时长',60],minute:['时长',60],分钟:['时长',60],
    s:['时长',1],sec:['时长',1],second:['时长',1],秒:['时长',1],
    mg:['质量',1000],毫克:['质量',1000],kg:['质量',1e9],千克:['质量',1e9],
    μg:['质量',1],'µg':['质量',1],人:['人数',1],名:['人数',1],例:['例数',1],
    adult:['人数',1],patient:['人数',1],participant:['人数',1],subject:['人数',1],
    颗牙:['牙数',1],颗:['牙数',1],个样本:['样本数',1],份:['样本数',1],次:['次数',1]
  };
  const limits={line:12000,records:12000};
  const places=s=>(s.split('.')[1]||'').length;
  const decimal=s=>Number(s.replace('−','-'));
  const num=s=>Number(s.toPrecision(10)).toString();
  const last=(s,re)=>[...s.matchAll(re)].at(-1)?.[0]||'';
  const uniq=xs=>[...new Set(xs.filter(Boolean))];
  function interval(value,operator='=',scale=1,exact=false) {
    const n=decimal(value)*scale, step=exact||/e/i.test(value)?0:scale*0.5*10**-places(value);
    if(/[<≤]/.test(operator))return [-Infinity,n,operator==='<'];
    if(/[>≥]/.test(operator))return [n,Infinity,operator==='>'];
    return [n-step,n+step,false];
  }
  function compareBounds(a,b) {
    const d=Math.max(a[0]-b[1],b[0]-a[1]);
    if(d>1e-12)return 'apart';
    if(Math.abs(d)<1e-12 && (a[2]||b[2]||a[0]!==a[1]&&b[0]!==b[1]))return 'edge';
    return 'overlap';
  }
  // Integer cross-products avoid binary rounding at a displayed percentage's half-unit.
  function checkFraction(n,d,p) {
    const scale=10n**BigInt(places(p)), displayed=BigInt(p.replace('.','').replace('−','-'));
    const delta=2n*(100n*BigInt(n)*scale-BigInt(d)*displayed);
    const distance=delta<0n?-delta:delta;
    return distance>BigInt(d)?'apart':distance===BigInt(d)?'edge':'overlap';
  }
  function parse(m,before,after,metadata,header) {
    const raw=m[0], kind=Object.keys(m.groups).find(k=>m.groups[k]!==undefined);
    const out={kind,raw,dimensions:'',bounds:[],facts:[],alerts:[],questions:[]};
    if(kind==='range') {
      const {low,high,suffix}=m.groups;
      out.dimensions=/[%％]|^percent$/i.test(suffix)?'比例范围':new RegExp(calendar,'i').test(suffix)?'时间范围':'数值范围';
      out.rangeUnit=out.dimensions==='比例范围'?'%':suffix.toLowerCase();
      out.bounds=[interval(low),interval(high)];
      out.facts.push('上下限属于同一范围，按一处摘录保留。');
      return out;
    }
    const context=metadata+' '+before+' '+after;
    const stat=(kind==='ci'?raw:raw.replace(/,/g,'')).replace(/−/g,'-'), value=stat.match(new RegExp(number))[0];
    const unitText=stat.slice(stat.indexOf(value)+value.length).trim().replace(/^\\/,'');
    const add=(key,str,scale=1,exact=false)=>{
      out.dimensions=key;out.value=decimal(str)*scale;
      out.bounds.push(interval(str,'=',scale,exact));
    };
    if(kind==='ci') {
      const [,level,lo,hi]=stat.match(new RegExp(String.raw`^(?:(\d{1,3})\s*${pct}\s*)?(?:CI|置信区间)\s*[：:=（(\[]?\s*(${number})\s*(?:[,，~～–—-]|至|to)\s*(${number})`,'i'));
      out.dimensions=(level?level+'% ':'')+'CI';
      out.bounds=[interval(lo),interval(hi)];
      if(decimal(lo)>decimal(hi))out.alerts.push('区间下限高于上限。核实上下界、符号和录入次序。');
      if(!level)out.questions.push('区间水平未标明。');
      const type=last(context,/\b(?:a?RR|a?OR|a?HR|RD|SMD|MD)\b/gi).toUpperCase();
      if(type)out.dimensions=type+' · '+out.dimensions;
      const zero=/^(A?RR|A?OR|A?HR)$/.test(type)?1:0;
      if(type && decimal(lo)<=zero && decimal(hi)>=zero && /(?<!不|未|无)显著|\bsignificantly\b/i.test(context))
        out.questions.push(`区间包含 ${zero}，文中提到显著性。复核对应检验、区间水平、模型和方向。`);
    } else if(kind==='p') {
      const [,op,v]=stat.match(/(<=|>=|[=<>≤≥])\s*(.+)$/);
      out.dimensions='P 值';out.bounds=[interval(v,op)];
      if(+v<0 || +v>1 || op==='<'&&+v===0 || op==='>'&&+v===1)out.alerts.push('P 值的界限不在可行范围，请核对原始输出。');
      else if(op==='=' && +v===0)out.questions.push('P 值显示为零，核对显示精度和报告方式。');
    } else if(kind==='effect') {
      const type=raw.match(/^[a-z]+/i)[0].toUpperCase();
      add(type+(/[%％]|percent/i.test(raw)?' %':''),value);
    } else if(kind==='ratio'||kind==='reverse') {
      const [,n,d]=stat.match(/(\d+)\s*[/／]\s*(\d+)/);
      const p=raw.match(new RegExp(`(${number})\\s*${pct}`,'i'))?.[1];
      // A preceding, separately reported survival percentage need not describe this pair.
      const local=metadata+' '+before.replace(/^.*[%％][^,，]*[,，]/,'')+' '+after;
      const weighted=/(?:加权|调整|校正|估计|人年|人时|累积|重复事件|\b(?:weighted|adjusted|standardi[sz]ed|cumulative|Kaplan[-– ]Meier|person-years|recurrent)\b)/i.test(context.replace(/未(?:加权|调整|校正)/g,'')) || /生存|\bsurvival\b/i.test(local);
      const count=/人(?:数|群|中)|人数|例数|参与者|受试者|名患者|例患者|未加权|按人|原始比例|原始计数|\b(?:participants?|patients?|people|unweighted|raw counts?)\b/i.test(local);
      out.dimensions='比例';
      if(p)add('比例',p);
      if(weighted)out.questions.push('有加权、调整或特殊计数线索，不按人数直接相除。');
      else if(!count) {
        if(p && +d>0 && +n<=+d && checkFraction(n,d,p)==='apart')
          out.mismatch=`若按原始计数，${n} ÷ ${d} ≈ ${num(100*Number(n)/Number(d))}%，按所示位数四舍五入得不到 ${p}%。请核对原文是否截位或采用其他口径。`;
        else out.questions.push('未明确未加权计数口径，需先核实分子和分母。');
      } else if(+d===0)out.alerts.push('分母为零，无法复算。');
      else {
        out.counts=[n,d];
        const computed=100*Number(n)/Number(d);
        out.facts.push(`${n} ÷ ${d} × 100% = ${num(computed)}%（按未加权人数）`);
        if(+n>+d)out.alerts.push('人数比例的分子大于分母。');
        if(!p) {out.value=computed;out.bounds=[[computed,computed,false]];}
        else {
          const result=checkFraction(n,d,p);
          if(result==='apart')out.alerts.push(`人数比与 ${p}% 不相容。请核对三项，不能仅凭算式指定错项。`);
          if(result==='edge')out.questions.push('恰好落在舍入边界，请查舍入规则。');
        }
      }
    } else if(kind==='sample')add('样本量',value,1,true);
    else if(kind==='plain' && !header)out.dimensions='未归组';
    else {
      const suffix=kind==='plain'?header:unitText;
      const u=suffix.toLowerCase().replace(/^(hours?|hrs?|minutes?|seconds?|participants?|patients?|adults?|subjects?)$/,x=>x.replace(/s$/,''));
      const [key,scale]=quantities[u]||[u,1];
      if(/百分点|percentage point/i.test(suffix))add('百分点',value);
      else if(/[%％]|percent/i.test(suffix))add('比例',value);
      else {
        add(key,value,scale,/数$/.test(key));
        if(key==='时长')out.facts.push(`${raw} → ${num(out.value)} 秒`);
        if(key==='质量')out.facts.push(`${raw} → ${num(out.value)} μg`);
      }
    }
    return out;
  }

  function labels(before,after,extra,record) {
    if(record.dimensions==='未归组')return {outcome:'',scope:[]};
    const prefix=extra.replace(/ · (?:表?注|Note)\s*[:：.].*$/i,'')+' '+before, text=extra+' '+before+' '+after;
    const group=last(prefix,/(?:[A-Za-z0-9甲乙丙丁一二三四]+|[\u4e00-\u9fff]{1,8})(?<!入|分)组(?!内|成|合|别)|\b(?:group\s+[a-z0-9]+|(?:\w+)\s+(?:group|arm))\b/gi)
      .replace(/^(?:第?[一二三四五六七八九十\d]+周|其中|在|而|与|及|比较|分别|见|按|两组中|结果显示|结果)/,'').trim();
    const when=last(prefix,timeLabel).replace(/^第/,'').replace(/\s/g,'').toLowerCase();
    const population=last(prefix,/全体(?:入组者|受试者|患者)?|全部(?:入组者|受试者|患者)?|答卷者|应答者|完成者|随访者|亚组|\b(?:ITT|PP|respondents|completers|per.protocol)\b/gi);
    const model=last(text,/未(?:调整|加权|校正)|(?:调整|校正|加权)后?|粗估计|标准化|\b(?:unadjusted|adjusted|weighted|unweighted|crude|pooled)\b/gi);
    const method=last(text,/单侧|双侧|Bonferroni|FDR|Fisher|log.rank|卡方|配对检验|t.test/gi);
    const change=last(prefix,/相对(?:变化|增加|降低|减少)|绝对(?:变化|增加|降低|减少)|relative change|absolute change/gi);
    const study=last(prefix,/(?:研究|队列)\s*[a-z0-9]+|(?:study|cohort)\s+[a-z0-9]+|本研究|合并估计/gi);
    const dims=record.dimensions;
    const cleaned=prefix.replace(/按人数计(?:算)?|(?:\d+(?:\.\d+)?\s*[%％]?)|[（(]\s*(?:n|N)\s*[=＝]\s*[)）]/g,' ');
    const outcomes=/(?:[\u4e00-\u9fff]{1,10}(?:率|比例|时长|时间|温度|浓度|水平|评分|发生数|得分|总分|均值|均数|风险|人数|病例数|剂量|体重|血压|含量|直径|长度|质量|速度|距离|成本|效率|频率|个数|样本量)|\b(?:[a-z-]+\s+){0,2}(?:rate|risk|duration|time|score|level|incidence|prevalence|weight|mortality|accuracy|dose|pressure|temperature|count|concentration)\b)/gi;
    let outcome=last(cleaned,outcomes);
    if(!outcome && dims==='比例')outcome=after.match(/^\s*(?:的)?([\u4e00-\u9fff]{1,7}(?:率|比例|风险))/)?.[1]||'';
    outcome=outcome.replace(/^.*(?:(?<!入|分)组|显示|报告|提示|入组者|受试者|全部|全体|答卷者|周|月|天|其中|平均为|未调整|调整后|未加权|患者的|其|观察到|可见|总体|该项|本研究的|的)(?=.+)/,'')
      .replace(/^(?:(?:the|in|for|and|mean|a|an|group|arm)\s+)+/i,'').trim();
    if(!outcome && /^(?:人数|例数|样本量)$/.test(dims) && /入组|纳入|共计|包括|共|sample size|enrolled|included/i.test(prefix))outcome='纳入';
    if(!outcome && record.kind!=='range' && !/^(?:比例|人数|例数|次数|样本量|P 值)$/.test(dims)) {
      const match=cleaned.match(/([a-z]{3,}|[\u4e00-\u9fff]{2,9})\s*(?:约为|为|达|是|was|is|=|:|：)?\s*$/i);
      if(match)outcome=match[1].replace(/(?:约为|为|达|是)$/,'').replace(/^.*组/,'');
    }
    if(dims==='时长' && /率$|比例$|风险$|\b(?:rate|risk)$/i.test(outcome))outcome='';
    const pos=outcome && prefix.lastIndexOf(outcome);
    if(record.kind==='range') {
      const adjacent=pos>0 && /^\s*(?:为|约为|was|is|of|ranged from|[=：:])?\s*$/i.test(prefix.slice(pos+outcome.length));
      if(!adjacent || /^level$/i.test(outcome))return {outcome:'',scope:[]};
    }
    const marker=pos>0 && /^[\u4e00-\u9fff]/.test(outcome)?prefix.slice(0,pos).match(/\b([A-Z][A-Z0-9-]*)\s*$/)?.[1]:'';
    const scoped=uniq([study,group,when,population,model,method,change,marker,record.rangeUnit]);
    return {outcome,scope:scoped};
  }
  function makeGroup(items,manual=false) {
    const first=items[0], reasons=uniq(items.flatMap(r=>r.alerts)), questions=uniq(items.flatMap(r=>r.questions));
    const differences=[];
    if(manual)questions.push('已手动分组。请确认各处统计口径与可比性。');
    if(items.length>1) {
      if(items.some(r=>r.dimensions!==first.dimensions || r.rangeUnit!==first.rangeUnit || !r.bounds.length))questions.push('统计量或单位未对齐，不能直接比较。');
      else {
        for(let i=0;i<first.bounds.length;i++) {
          let hi=first,lo=first;
          for(const r of items) {
            if(r.bounds[i][0]>hi.bounds[i][0])hi=r;
            if(r.bounds[i][1]<lo.bounds[i][1])lo=r;
          }
          if(hi===lo)continue;
          const overlap=compareBounds(hi.bounds[i],lo.bounds[i]);
          if(overlap==='apart') {
            const gap=first.dimensions==='比例'?`，相差 ${num(Math.abs(hi.value-lo.value))} 个百分点`:'';
            const end=first.bounds.length===2?(i?'上限':'下限'):'';
            differences.push(`第 ${lo.line} 行与第 ${hi.line} 行的${first.dimensions}${end}不相容${gap}。先核实两处定义与来源。`);
          } else if(overlap==='edge')questions.push('显示精度处于临界点，请查舍入与不等号。');
        }
        const counts=items.filter(r=>r.counts);
        if(new Set(counts.map(r=>r.counts.join('/'))).size>1)differences.push('原始计数或分母不一致，请核对人群定义。');
        const r=counts[0];
        if(r)for(const other of items) {
          if(other.counts || !/[%％]/.test(other.raw))continue;
          const p=other.raw.match(new RegExp(`(${number})\\s*${pct}`,'i'))?.[1];
          if(!p)continue;
          const result=checkFraction(...r.counts,p);
          if(result==='edge')questions.push('人数与百分比恰在舍入边界。');
          if(result==='apart' && !differences.length)differences.push('原始计数与另一处的显示百分比不相容。');
        }
      }
    }
    const pairs=uniq(items.map(r=>r.mismatch));
    const status=reasons.length?'算术冲突':differences.length?'跨处差异':pairs.length?'比例疑点':questions.length?'待确认':items.length>1?'数值相容':'单处';
    const category=reasons.length||differences.length||pairs.length?'review':questions.length?'context':items.length>1?'compatible':'single';
    const title=first.dimensions==='未归组'?first.raw:uniq([first.outcome,first.dimensions]).join(' · ');
    return {items,title,category,status,manual,details:uniq([...reasons,...differences,...pairs,...questions]),
      label:uniq([...first.scope,...first.studies]).join(' · '),initial:items.find(r=>r.alerts.length)||items.find(r=>r.mismatch)||first};
  }
  function group(records) {
    const buckets=new Map(), variants=new Map();
    for(const r of records) {
      const family=JSON.stringify([r.studies,r.outcome.toLowerCase(),r.dimensions]);
      const key=!r.outcome||r.ambiguous||r.dimensions==='未归组'?`at:${r.start}`:JSON.stringify([family,r.scope]);
      if(!buckets.has(key))buckets.set(key,[]);
      buckets.get(key).push(r);
      if(!variants.has(family))variants.set(family,new Set());
      variants.get(family).add(JSON.stringify(r.scope));
      r.family=family;
    }
    // Several values under the same label in one sentence/cell can be a series.
    // Keep each searchable without losing comparisons between other, unambiguous passages.
    const place=r=>r.metadata?'row'+r.line:r.offset;
    const groups=[...buckets.values()].flatMap(items=>{
      const repeated=new Set(items.filter((r,i)=>i && place(r)===place(items[i-1])).map(place));
      if(!repeated.size)return [items];
      const distinct=items.filter(r=>!repeated.has(place(r)));
      const separate=items.filter(r=>repeated.has(place(r))).map(r=>[r]);
      if(distinct.length)separate.push(distinct);
      return separate;
    }).map(items=>{
      const g=makeGroup(items);
      if(items[0].outcome && variants.get(items[0].family).size>1) {
        g.details.push('另有不同组别、时点或条件的记录，已分开展示。未知条件不自动归并。');
        if(g.status==='单处')g.status='口径分列';
      }
      return g;
    });
    const order=['算术冲突','跨处差异','比例疑点','待确认','数值相容','口径分列','单处'];
    return groups.sort((a,b)=>order.indexOf(a.status)-order.indexOf(b.status));
  }
  const mask=s=>s.replace(/./g,' ');
  const skip=/`[^`\n]+`|!\[[^\]]*\]\([^)]*\)|https?:\/\/[^\s）)]+|10\.\d{4,9}\/[^\s）)]+|\bP\d{3,}(?:-p\d+)?(?:-s\d+)?\b|\[(?:\s*\d+(?:\s*[,，;、–—-]\s*\d+)*\s*)\]|\\(?:label|ref|eqref|tag|includegraphics|[a-z]*cite[a-z]*)\*?(?:\[[^\]]*\])*\{[^}]*\}|\$\$.*?\$\$|(?:表|图|公式|Fig(?:ure)?\.?|Table|Eq\.)\s*\d+(?:\.\d+)*[a-z]?|^\s*(?:\d+\.|[（(]\d+[)）])\s+|\(\d+\)\s*$|(?:研究|队列|study|cohort|group)\s*\d+(?![\d./％%])|\b(?:19|20)\d{2}年?|(?:week|month|day|year)\s*\d+/gi;
  const tableCells=line=>[...line.matchAll(/[^|]+/g)].filter((m,i,a)=>m[0].trim()||i>0&&i<a.length-1);
  function* scan(text,hits=[],sections=[],tex=false) {
    let start=0,section='正文',code='',at=0,heading=0,headers=null,caption='',note='',formula=false;
    const records=[], omitted=new Map(), lines=text.split('\n');
    const omit=why=>omitted.set(why,(omitted.get(why)||0)+1);
    let preamble=tex && text.includes('\\begin{document}');
    function read(fragment,offset,index,part,metadata,localHits,field='',row='') {
      let visible=fragment;
      for(const h of localHits) {
        const i=h.start-offset,j=h.end-offset;
        if(i>=0 && j<=fragment.length)visible=visible.slice(0,i)+mask(fragment.slice(i,j))+visible.slice(j);
      }
      if(/!\[|\\includegraphics/.test(visible))omit('图片内部未读');
      const unknown=/\[\s*\d+(?:\s*[,，;、–—-]\s*\d+)*\s*\]|\\[a-z]*cite[a-z]*\{/i.test(visible);
      visible=visible.replace(skip,mask);
      const refs=uniq(localHits.flatMap(h=>h.keys)), studies=uniq(refs.map(k=>k.split('-')[0]));
      const ambiguous=unknown||studies.length>1||localHits.some(h=>!['mapped','anchor','exact','context'].includes(h.kind)||h.unresolved.length);
      for(const m of visible.matchAll(tokens)) {
        if(m.groups.time)continue;
        if(records.length>=limits.records)return;
        const raw=m[0],left=offset+m.index,right=left+raw.length;
        if(raw!==fragment.slice(m.index,m.index+raw.length)) {omit('跨标记表达式未读');continue;}
        if(m.groups.plain && /[a-zA-Z_]/.test(visible[m.index-1]||''))continue;
        const before=fragment.slice(Math.max(0,m.index-120),m.index);
        const after=fragment.slice(m.index+raw.length,m.index+raw.length+90);
        const r=parse(m,before,after,metadata,field);
        const tags=labels(before,after,metadata,r);
        if(row && tags.outcome && row!==tags.outcome && !tags.scope.includes(row))tags.scope.push(row);
        records.push({...r,...tags,start:left,end:right,part,line:index+1,quote:fragment,offset,metadata,
          refs,studies,ambiguous});
      }
    }
    for(let i=0;i<lines.length;i++) {
      if(i%60===0)yield i/lines.length;
      if(records.length>=limits.records){omit('达到摘录上限，后续内容未读');break;}
      const line=lines[i],pos=start;start+=line.length+1;
      if(line.length>limits.line){omit('超长行未读');headers=null;continue;}
      if(preamble){if(line.includes('\\begin{document}'))preamble=false;continue;}
      if(/^\s*(?:```|~~~)/.test(line)){const tag=line.trim().slice(0,3);code=code===tag?'':code||tag;continue;}
      if(code)continue;
      if(formula||/^\s*\$\$|\\begin\{(?:equation|align|displaymath)\*?\}/.test(line)) {
        formula=line.trim()==='$$'?!formula:!(/\\end\{(?:equation|align|displaymath)\*?\}|\$\$\s*$/.test(line));
        omit('公式行未读');continue;
      }
      if(tex && /^\s*(?:%|\\(?:begin|end|input|include|newcommand|def)\b)/.test(line)){omit('TeX 结构、外部文件或注释未读');continue;}
      if(!line.trim()) {headers=null;continue;}
      while(heading<sections.length && sections[heading].start<pos)heading++;
      if(sections[heading]?.start===pos) {
        section=sections[heading++].title;headers=null;caption='';continue;
      }
      while(at<hits.length&&hits[at].end<=pos)at++;
      const local=[];
      for(let k=at;k<hits.length&&hits[k].start<start;k++)local.push(hits[k]);
      const label=line.match(/^\s*(?:\*{1,2})?((?:表|图|Fig(?:ure)?\.?|Table)\s*\d+)/i)?.[1];
      if(label && /^(表|Table)/i.test(label))caption=line;
      const part=label||section;
      if(!tex && (line.match(/\|/g)||[]).length>=2) {
        if(/^\s*\|?[\s:|-]+\|?\s*$/.test(line))continue;
        const cells=tableCells(line);
        if(/^\s*\|?\s*:?-{2,}:?\s*\|/.test(lines[i+1]||'')) {
          headers=cells.map(m=>m[0].trim());
          let j=i+2;
          while(j<lines.length && lines[j].includes('|'))j++;
          note=/^\s*(?:表?注|Note)\s*[:：.]/i.test(lines[j]||'')?lines[j].trim():'';
          continue;
        }
        if(!headers||cells.length!==headers.length||/\\\||<[^>]+>/.test(line)){omit('复杂表格行未读');continue;}
        const tab=caption.match(/(?:表|Table)\s*\d+/i)?.[0]||section+' · 表格';
        const row=cells[0][0].replace(skip,'').replace(/[\[\]*]/g,'').trim();
        for(let j=1;j<cells.length;j++) {
          const cell=cells[j], field=headers[j].match(/(?:[（(]\s*)([%％]|mg|kg|min|h|人|例)\s*[)）]/i)?.[1]||'';
          const metadata=[caption,headers[0]+'：'+cells[0][0].trim(),headers[j],note].filter(Boolean).join(' · ');
          read(cell[0],pos+cell.index,i,tab,metadata,local,field,row);
        }
        continue;
      }
      if(headers){headers=null;caption='';}
      if(tex && /&|\\(?:multicolumn|multirow)/.test(line)){omit('TeX 表格行未读');continue;}
      if(!label&&!line.includes('|'))caption='';
      for(const sentence of line.matchAll(/.+?(?:[。！？；;]|[.!?](?=\s|$)|$)/g)) {
        const from=pos+sentence.index, to=from+sentence[0].length;
        read(sentence[0],from,i,part,'',local.filter(h=>h.start>=from&&h.end<=to));
      }
    }
    return {records,groups:group(records),omitted:[...omitted],lines:lines.length};
  }
  return {scan,makeGroup,checkFraction};
})();
if(typeof module!=='undefined')module.exports=Consistency;
