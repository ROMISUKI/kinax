'use strict';
const $=id=>document.getElementById(id);
const icons={
  palette:'M12 3a9 9 0 1 0 0 18c2 0 2.6-1.6 1.6-3-1-1.5-.1-3 1.5-3H17c2.5 0 4-1.6 4-4 0-4.5-4.1-8-9-8zM7 12v.4M9.5 8v.4M14 7.5v.4M17 10.5v.4',
  grid:'M3 4h18v16H3zM3 10h18M3 15h18M10 4v16M16 4v16',
  panel:'M3 4h18v16H3z M9 4v16',book:'M12 6C9 4 5 4 2 5v14c3-1 7-1 10 1 3-2 7-2 10-1V5c-3-1-7-1-10 1v14',
  folder:'M3 8V5h7l2 2h9v3M3 8v11h16l3-9H6l-3 9',refresh:'M20 10a8 8 0 1 0-2 8M20 4v6h-6',
  help:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M9 9a3 3 0 1 1 5 2c-1 1-2 1-2 3m0 3v.1',
  play:'M6 4l13 8-13 8z',down:'M6 9l6 6 6-6',up:'M6 15l6-6 6 6',left:'M15 6l-6 6 6 6',right:'M9 6l6 6-6 6',
  search:'M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0M15 15l6 6',close:'M6 6l12 12M6 18L18 6',
  quote:'M4 5h6v6H5q0 6 5 7M14 5h6v6h-5q0 6 5 7', note:'M3 4h18v13H9l-5 4v-4H3zM7 9h10M7 12h6',
  device:'M3 4h18v13H3zM8 21h8M12 17v4',add:'M3 4h18v13H9l-5 4v-4H3zM9 10h6m-3-3v6',
  file:'M5 3h10l4 4v14H5zM14 3v5h5M9 12h6M9 16h5',tex:'M8 6l-6 6 6 6m8-12l6 6-6 6m-3-14l-2 16',
  copy:'M8 8h12v13H8zM4 16V3h11',edit:'M4 20l4-1L21 6l-3-3L5 16zM14 7l3 3',
  translate:'M2 5h12M8 2v3m4 0Q10 14 3 17M5 9l6 6M12 21l5-13 5 13m-8-4h6',
  undo:'M9 5l-6 6 6 6M3 11h11a6 6 0 0 1 6 6v2', check:'M4 12l5 5L20 6',
  lock:'M5 10h14v11H5zM8 10V7a4 4 0 1 1 8 0v3m-4 4v3', pin:'M19 10q0 5-7 12-7-7-7-12a7 7 0 1 1 14 0M14 10a2 2 0 1 1-4 0 2 2 0 1 1 4 0'
};
function icon(name) {
  const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');
  for(const [k,v] of Object.entries({width:17,height:17,viewBox:'0 0 24 24',fill:'none',stroke:'currentColor','stroke-width':1.75,'stroke-linecap':'round','stroke-linejoin':'round','aria-hidden':true})) svg.setAttribute(k,v);
  const path=document.createElementNS(svg.namespaceURI,'path');
  path.setAttribute('d',icons[name]);svg.append(path);return svg;
}
document.querySelectorAll('[data-icon]').forEach(el=>el.prepend(icon(el.dataset.icon)));
function el(tag,cls='',...children) {
  const node=document.createElement(tag);
  if(cls) node.className=cls;
  node.append(...children.filter(x=>x!=null));return node;
}
const box=(cls,...items)=>el('div',cls,...items);
function btn(label,click,cls='',glyph='',title='') {
  const button=el('button',cls,glyph?icon(glyph):null,label||null);
  button.onclick=click;
  if(title) {button.title=title;button.setAttribute('aria-label',title);}
  return button;
}
const small=(label,click,glyph='',title='')=>btn(label,click,'link',glyph,title);
function empty(glyph,title,text,...extra) {return box('empty',icon(glyph),el('strong','',title),box('',text),...extra);}
let seq=0, pending=new Map(), timer;
const state={topic:null,file:null,project:null,doc:'',sha:'',hits:[],rows:[],raw:false,index:0,tab:'evidence',nodes:[],sections:[],picked:null};
function call(op,fields={}) {
  const args={op,topic:state.topic,file:state.file,sha:state.sha,...fields,seq:++seq};
  return new Promise((resolve,reject)=>{pending.set(seq,{resolve,reject});window.chrome.webview.postMessage(args);});
}
window.chrome.webview.addEventListener('message',({data})=>{
  const p=pending.get(data.seq); if(!p)return;
  pending.delete(data.seq);
  if(data.error) p.reject(Error(data.error)); else p.resolve(data.value);
});
function toast(text) {
  clearTimeout(timer);$('toast').textContent=text;$('toast').hidden=false;
  timer=setTimeout(()=>$('toast').hidden=true,3200);
}
// Preview only changes paint. It must never re-enter a manuscript or dismiss a pending edit.
function setupThemes() {
  const names={bamboo:'青竹',night:'墨夜',blue:'蓝图',pear:'梨木'};
  const root=document.documentElement, trigger=$('theme'), popup=$('themePanel'), options=$('themeOptions');
  let chosen=root.dataset.theme, previewTimer;
  if(!Object.hasOwn(names,chosen)){
    chosen=root.dataset.theme='bamboo';
    toast('上次的主题设置无法读取，暂用青竹。');
  }
  function paintTheme(id,save=false) {
    clearTimeout(previewTimer);
    if(!save && root.dataset.theme===id)return;
    root.dataset.theme=id;
    call('theme',{text:id,confirmed:save}).catch(e=>toast((save?'主题仅在本次有效：':'标题栏换色失败：')+e.message));
  }
  function close(focus=false) {
    if(popup.hidden)return;
    popup.hidden=true;trigger.setAttribute('aria-expanded','false');
    paintTheme(chosen);
    if(focus)trigger.focus({preventScroll:true});
  }
  function mark() {
    trigger.title='阅读主题 · '+names[chosen];
    for(const b of options.children)b.setAttribute('aria-pressed',String(b.value===chosen));
  }
  for(const [id,name] of Object.entries(names)) {
    const sample=el('span','sample',el('i'),el('b','','Aa'));
    sample.dataset.theme=id;sample.setAttribute('aria-hidden','true');
    const b=btn('',()=>{
      chosen=id;mark();paintTheme(id,true);close(true);
    });
    b.value=id;
    b.append(sample,el('span','themeName',name,icon('check')));
    b.onpointerenter=e=>{
      if(e.pointerType==='touch')return;
      clearTimeout(previewTimer);
      previewTimer=setTimeout(()=>paintTheme(id),140);
    };
    b.onpointerleave=()=>clearTimeout(previewTimer);
    b.onfocus=()=>{if(b.matches(':focus-visible'))paintTheme(id);};
    options.append(b);
  }
  mark();
  trigger.onclick=e=>{
    if(!popup.hidden){close();return;}
    popup.hidden=false;trigger.setAttribute('aria-expanded','true');
    if(!e.detail)options.querySelector('[aria-pressed=true]').focus();
  };
  options.onpointerleave=()=>paintTheme(chosen);
  $('themes').onkeydown=e=>{
    const step={ArrowLeft:-1,ArrowRight:1,ArrowUp:-2,ArrowDown:2}[e.key];
    if(!step||popup.hidden)return;
    e.preventDefault();
    const items=[...options.children];
    const current=e.target===trigger?items.findIndex(b=>b.value===chosen):items.indexOf(e.target);
    items[(current+step+items.length)%items.length].focus();
  };
  document.addEventListener('pointerdown',e=>{if(!$('themes').contains(e.target))close();});
  document.addEventListener('focusin',e=>{if(!$('themes').contains(e.target))close();});
  window.addEventListener('blur',()=>close());
  document.addEventListener('keydown',e=>{
    if(popup.hidden)return;
    if(e.key==='Escape'){e.preventDefault();close(true);}
    else if(e.key==='F5'||(e.ctrlKey&&e.key.toLowerCase()==='f'))close();
  });
}
setupThemes();
async function copy(text) { await call('copy',{text});toast('已复制到剪贴板'); }
function dialog(title,children,actions=[]) {
  $('dialog').classList.remove('wide');
  $('dialogTitle').textContent=title;
  $('dialogBody').replaceChildren(...children);$('dialogActions').replaceChildren(...actions);
  if(!$('dialog').open) $('dialog').showModal();
  $('dialogBody').scrollTop=0;
}
const closeDialog=()=>$('dialog').close();
$('close').onclick=closeDialog;
function problem(e) {dialog('操作未完成',[el('pre','',e.message||String(e))],[btn('知道了',closeDialog,'ghost')]);}
window.addEventListener('unhandledrejection',e=>problem(e.reason));
window.addEventListener('error',e=>problem(e.error||e.message));
function jobDialog(job,title='批注已保存',description='把下面的指令粘贴到 AGY、OpenCode 或你使用的 Agent。返回 EMA 后，在批注中审阅建议。') {
  dialog(title,[el('p','',description),el('pre','',job.command),box('hint','任务文件仅供交接。EMA 不直接调用模型。')],
    [btn('稍后处理',closeDialog),btn('复制指令',async()=>{await copy(job.command);closeDialog();},'primary','copy')]);
}
$('about').onclick=()=>dialog('关于 EMA · 绘马 2.4.0',[
  el('p','',el('strong','','Manuscript Review Desk'),'　制作 / 署名：段小段'),
  el('p','','KINAX 的本地论文审阅台。批注由你写，建议由你取舍。可独立使用，无需配置模型。'),
  el('p','','点击引文，按本稿的引文对照表查看原文。「仅文献」表示该处没有段落锚点。旧稿没有对照表时，候选位置需另核实。可手填译文，也可把缺译段落打包交给 Agent。'),
  el('p','','「全稿核对」默认只列数值疑点。其他数字可划选后点「数据对照」，或在全稿中搜索。矩阵和逐条共用本次会话的判断，离开前可复制记录。核对不会改稿。'),
  el('p','','划选正文，点「写批注」或按 Ctrl+Enter。可指定参考材料、标记审稿意见编号。先看差异再逐处取舍，接受后仅写入当前稿件。'),
  el('p','','只将所选上下文放入任务包。若要限制外部 Agent 访问，把它的工作目录或文件权限限定在该任务目录。'),
  el('p','','Markdown 终稿、合稿和 TeX 是独立文件。若后续会重新渲染，请优先修改上游稿件。TeX 请选择可信的主文件编译，预览使用 XeLaTeX 两遍，关闭 shell-escape。'),
  box('hint','课题下 .yanjian 存任务、建议与译文。原稿备份和批注索引在当前用户的 %LOCALAPPDATA%\\YanJian\\projects。')],
  [btn('第三方许可',async()=>dialog('Microsoft WebView2',[el('pre','',await call('license'))]),'ghost'),btn('知道了',closeDialog,'primary')]);

const main=document.querySelector('main'), panel=$('panel'), article=$('article'), paper=$('paper');
let epoch=0, panelVersion=0, size=17, composing=false;
const narrow=matchMedia('(max-width:980px)');
function sidebar() {main.classList.toggle('closed',narrow.matches);}
sidebar();narrow.onchange=sidebar;
$('rail').onclick=()=>main.classList.toggle('closed');
function dismissNav(){if(narrow.matches)main.classList.add('closed');}
function reset() {
  Audit.reset();
  epoch++;panelVersion++;composing=false;
  for(const k of ['documents','toc','actions','article','panel','summary','position','docCount','tocCount','filename','percent']) $(k).replaceChildren();
  $('compile').hidden=$('annotate').hidden=$('changed').hidden=$('findBar').hidden=true;
  state.rows=[];state.doc='';state.file=null;state.hits=[];state.nodes=[];state.sections=[];state.sha='';state.picked=null;
  $('count').textContent='0';CSS.highlights.clear();
}
function canLeave() {
  if(!composing)return true;
  return window.confirm('当前输入尚未保存，确定离开？');
}
async function workspace(op='scan',keep=false) {
  if(!canLeave())return;
  const old=keep?[state.topic,state.file,paper.scrollTop,state.index]:[];
  const info=await call(op);
  if(!info)return;
  reset();
  $('topics').replaceChildren(...info.topics.map(t=>new Option(t,t)));
  $('local').textContent=`本地工作区 · ${info.topics.length} 个课题`;$('local').title=info.path;
  if(!info.topics.length) {
    $('topicName').textContent='选择课题';
    article.append(empty('folder','打开论文工作区','选择包含课题的目录，或直接打开一个课题。',btn('打开目录',()=>workspace('folder'),'primary','folder')));
    return;
  }
  const topic=info.topics.includes(old[0])?old[0]:info.topics[0];
  await enter(topic,old[1]||info.preferred,old[2],old[3]);
}
$('topics').onchange=()=>{if(canLeave()) return enter($('topics').value);$('topics').value=state.topic;};
$('folder').onclick=()=>workspace('folder');
$('refresh').onclick=()=>workspace('scan',true);
async function enter(topic,file,scroll,index) {
  reset();
  state.topic=topic;$('topicName').textContent=topic;$('topics').value=topic;
  const now=epoch, p=await call('enter');
  if(now!==epoch)return;
  $('topicName').title=p.dir;
  p.papers={};
  if(p.meta) try {
    for(const [k,v] of Object.entries(JSON.parse(p.meta).papers||{})) if(/^P\d+$/i.test(k)&&v) p.papers[Core.canon(k)]=v;
  } catch(e){toast('meta.json 解析失败，部分引文无法匹配');}
  state.project=p;
  $('docCount').textContent=p.files.length;
  const more=el('details','extraDocs',el('summary','','分节与其他稿件'));
  for(const f of p.files) {
    const isTex=f.endsWith('.tex'), name=f.split('/').pop();
    const label=f==='07_final/final.md'?'终稿':f==='06_draft/merged.md'?'合稿 · 带锚点':name.replace(/\.(md|tex)$/i,'');
    const b=btn('',()=>{if(canLeave()){dismissNav();return openDoc(f);}},'',isTex?'tex':'file',f);
    b.dataset.file=f;b.append(el('span','',label),el('small','',isTex?'TEX':'MD'));
    const primary=f===p.files[0]||isTex||f==='07_final/final.md'||f==='06_draft/merged.md';
    (primary?$('documents'):more).append(b);
  }
  if(more.children.length>1)$('documents').append(more);
  if(!p.files.length) {article.append(empty('file','暂时没有稿件','找到课题后，会自动识别 06_draft、07_final 和 LaTeX 源文件。'));return;}
  await openDoc(p.files.includes(file)?file:p.files[0],scroll,index);
}
async function openDoc(file,scroll=0,index=0) {
  Audit.reset();
  const now=++epoch;panelVersion++;composing=false;
  state.file=file;state.picked=null;$('annotate').hidden=$('changed').hidden=true;
  const data=await call('load');
  if(epoch!==now)return;
  const p=state.project;
  state.doc=data.text;state.sha=data.sha;state.rows=data.rows;
  if(file==='06_draft/merged.md')p.draft=data.text;
  if(file==='07_final/final.md')p.final=data.text;
  const resolved=Core.citations(state.doc,p,file,data.sha,data.citationMap);
  state.hits=resolved.hits;state.mapWarning=resolved.warning;state.locations=resolved.locations;
  state.sections=Core.outline(state.doc);
  $('compareAll').disabled=$('compare').disabled=false;
  state.index=Math.max(0,Math.min(index,state.hits.length-1));
  for(const b of $('documents').querySelectorAll('button'))b.classList.toggle('active',b.dataset.file===file);
  const group=$('documents').querySelector('details');
  if(group?.querySelector('.active'))group.open=true;
  $('documents').querySelector('.active')?.scrollIntoView({block:'nearest'});
  $('filename').textContent=file.split('/').pop();$('filename').title=file;
  $('compile').hidden=!file.endsWith('.tex');
  $('summary').textContent=`${state.doc.replace(/\s/g,'').length.toLocaleString()} 字符 · ${state.hits.length} 处引文`;
  $('tocCount').textContent=state.sections.length;
  $('toc').replaceChildren(...state.sections.map(h=>{
    const b=btn('',()=>{dismissNav();jump(h.start);},h.level>2?'sub':'','',h.title);
    b.append(el('span','',h.title));return b;
  }));
  if(!state.sections.length)$('toc').append(box('hint',' 未识别到章节标题'));
  render();paper.scrollTop=scroll;progress();
  if(state.tab==='comments')listNotes();
  else await showEvidence(state.index);
}
function segment(parent,s,start) {
  if(!s)return;
  const node=document.createTextNode(s);node.offsetInFile=start;
  state.nodes.push(node);parent.append(node);
}
function prose(parent,s,pos,raw) {
  if(raw) {segment(parent,s,pos);return;}
  if(state.file.endsWith('.tex')) {
    const filtered=/\\(?:noindent|sffamily|bfseries|kaishu|small|footnotesize|quad|qquad|par)\b[ \t]*|\\color\{[^}]+\}|\$\\cdot\$|\\textbf\{(?:\\sffamily)?(?:\\color\{[^}]+\})?\s*([^{}]+)\}|\{\\small[ \t]+/g;
    let from=0;
    for(const m of s.matchAll(filtered)) {
      inline(parent,s.slice(from,m.index),pos+from);
      if(m[1]) {
        const strong=el('strong');segment(strong,m[1],pos+m.index+m[0].lastIndexOf(m[1]));parent.append(strong);
      }else if(m[0].includes('cdot'))parent.append(' · ');
      from=m.index+m[0].length;
    }
    inline(parent,s.slice(from),pos+from);
  } else inline(parent,s,pos);
}
function inline(parent,s,pos) {
  let cursor=0;
  for(const m of s.matchAll(/\*\*([^*\n]+)\*\*|`([^`\n]+)`|\\(?:textbf|emph|textit|textsuperscript|textsubscript)\{([^{}]+)\}|\\([%&_#])/g)) {
    segment(parent,s.slice(cursor,m.index),pos+cursor);
    const part=m[1]||m[2]||m[3]||m[4];
    const tag=el(m[2]?'code':m[1]||m[0].startsWith('\\textbf')?'strong':m[0].startsWith('\\textsuper')?'sup':m[0].startsWith('\\textsub')?'sub':m[4]?'span':'em');
    segment(tag,part,pos+m.index+(m[3]?m[0].indexOf('{')+1:m[1]?2:1));
    parent.append(tag);cursor=m.index+m[0].length;
  }
  segment(parent,s.slice(cursor),pos+cursor);
}
function render() {
  state.nodes=[];CSS.highlights.clear();article.classList.toggle('raw',state.raw);
  article.replaceChildren();
  const frag=document.createDocumentFragment(), headings=new Map(state.sections.map(h=>[h.start,h]));
  const tex=state.file.endsWith('.tex');
  let start=0, c=0, inCode=false, front=tex && !state.raw && state.doc.includes('\\begin{document}');
  const cutoff=Core.body(state.doc).length;
  for(const line of state.doc.split('\n')) {
    const pos=start;start+=line.length+1;
    const head=headings.get(pos);
    if(front && line.includes('\\begin{document}'))front=false;
    if(front && !head)continue;
    if(!state.raw && tex && !head && /^\s*(?:%|\\(?:begin|end)\{(?:document|center|footnotesize|abstract|tcolorbox)\}(?:\[[^\]]*\])?\s*$|\\(?:vspace\*?|hspace\*?|label|setlength|addcontentsline)\{|\\(?:small|maketitle|tableofcontents|noindent|newpage)\s*$)/.test(line))continue;
    if(line.startsWith('```'))inCode=!inCode;
    const raw=state.raw||inCode;
    const row=box('line');row.dataset.offset=pos;
    if(!line.trim())row.classList.add('blank');
    if(pos>cutoff && !raw)row.classList.add('bib');
    if(!raw && line.startsWith('|'))row.classList.add('table');
    if(inCode&&!state.raw)row.classList.add('code');
    let lo=0,hi=line.length;
    if(!raw && !tex && line.startsWith('> ')) {lo=2;row.classList.add('blockquote');}
    if(!raw && tex && !head) {
      const title=/^\s*\{\\(LARGE|Large|large|footnotesize)(?:\\(?:sffamily|bfseries|kaishu|color\{[^}]+\}))*\s*/.exec(line);
      if(title && /\}(?:\\par|\\\\(?:\[[^\]]+\])?)?\s*$/.test(line)) {
        lo=title[0].length;hi=line.lastIndexOf('}');
        if(['LARGE','Large'].includes(title[1]))row.classList.add('heading','h1');
        else row.classList.add('byline');
      } else if(line.includes('{\\small ') && line.endsWith('}'))hi--;
    }
    if(head) {
      head.row=row;
      if(!raw) {
        row.classList.add('heading','h'+head.level);
        lo=/^\s*#+\s+/.exec(line)?.[0].length??line.indexOf('{')+1;
        if(tex)hi=line.lastIndexOf('}');
      }
    }
    while(c<state.hits.length && state.hits[c].start<pos)c++;
    while(c<state.hits.length && state.hits[c].start<pos+line.length) {
      const h=state.hits[c],idx=c++;
      if(h.end>pos+line.length)continue;
      let before=line.slice(lo,h.start-pos);
      const sup=tex && !raw && before.endsWith('\\textsuperscript{') && line[h.end-pos]==='}';
      if(sup)before=before.slice(0,-'\\textsuperscript{'.length);
      prose(row,before,pos+lo,raw);
      const marker=el('span','cite '+h.kind);
      marker.setAttribute('role','button');marker.tabIndex=0;marker.dataset.idx=idx;
      marker.title=(h.kind==='paper'?'仅文献 · ':'')+(h.keys.join(' · ')||'未匹配到原文');
      segment(marker,h.raw,h.start);
      marker.onclick=()=>{if(getSelection().isCollapsed && canLeave())return showEvidence(idx);};
      marker.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();marker.click();}};
      row.append(marker);h.marker=marker;lo=h.end-pos+(sup?1:0);
    }
    prose(row,line.slice(lo,hi),pos+lo,raw);
    frag.append(row);
  }
  article.append(frag);
  if(!state.doc.trim())article.append(empty('file','稿件为空','保存内容后点右上角刷新。'));
  state.hits[state.index]?.marker?.classList.add('chosen');
  highlights();
  if(!$('findBar').hidden) find(0);
}
function firstAt(offset) {
  let a=0,b=state.nodes.length;
  while(a<b){const m=(a+b)>>1,n=state.nodes[m];if(n.offsetInFile+n.length<=offset)a=m+1;else b=m;}
  return a;
}
function rangeAt(start,end) {
  const i=firstAt(start),j=firstAt(end-1),a=state.nodes[i],b=state.nodes[j];
  if(!a || !b || a.offsetInFile>=end)return null;
  const range=new Range();
  range.setStart(a,Math.max(0,start-a.offsetInFile));range.setEnd(b,Math.max(0,end-b.offsetInFile));return range;
}
function paint(name,ranges) {
  const active=ranges.filter(Boolean);
  if(!active.length)CSS.highlights.delete(name);else CSS.highlights.set(name,new Highlight(...active));
}
function highlights() {
  const open=state.rows.filter(n=>n.state==='open');
  $('count').textContent=open.length;
  paint('notes',open.filter(n=>!n.stale).map(n=>rangeAt(n.start,n.start+n.quote.length)));
}
function jump(offset) {
  const node=state.nodes[firstAt(offset)];
  if(!node || node.offsetInFile>offset+50) {
    if(!state.raw){mode(true);jump(offset);}return;
  }
  const row=node.parentElement.closest('.line');
  if(row)paper.scrollTop=row.offsetTop-26;
}
function progress() {
  if(!state.file)return;
  const percent=Math.round(100*paper.scrollTop/Math.max(1,paper.scrollHeight-paper.clientHeight));
  $('percent').textContent=percent+'%';document.querySelector('.progress i').style.width=percent+'%';
  const current=state.sections.findLastIndex(h=>(h.row?.offsetTop??Infinity)<=paper.scrollTop+70);
  const next=$('toc').children[current];
  if(next && !next.classList.contains('active')) {
    $('toc').querySelector('.active')?.classList.remove('active');next.classList.add('active');
    next.scrollIntoView({block:'nearest'});
  }
  $('position').textContent=state.raw?'源码':'阅读';
}
paper.onscroll=()=>{progress();$('annotate').hidden=true;};
function mode(value) {
  if(!state.file)return;
  const y=paper.scrollTop, offset=[...article.children].find(n=>n.offsetTop>=y)?.dataset.offset;
  state.raw=value;$('read').classList.toggle('on',!value);$('raw').classList.toggle('on',value);
  render();if(y>4 && offset)jump(+offset);else paper.scrollTop=0;
  if(state.picked)selectHighlight(state.picked);
  if(state.tab==='compare')Audit.mark();
  progress();
}
$('read').onclick=()=>mode(false);$('raw').onclick=()=>mode(true);
function font(diff) {size=Math.min(25,Math.max(14,size+diff));document.documentElement.style.setProperty('--size',size+'px');progress();}
$('larger').onclick=()=>font(1);$('smaller').onclick=()=>font(-1);
let searchAt=0;
function find(step) {
  const q=$('query').value;
  const matches=[];
  if(q) {
    const re=new RegExp(q.replace(/[.*+?^${}()|[\]\\]/g,'\\$&'),'giu');
    for(const m of state.doc.matchAll(re)) matches.push(m.index);
  }
  if(!step)searchAt=0;
  const n=matches.length;
  if(n) {
    searchAt=(searchAt+n+step)%n;
    const start=matches[searchAt],end=start+q.length;
    if(!rangeAt(start,end) && !state.raw) {mode(true);return;}
    const range=rangeAt(start,end);
    if(range) {paint('search',[range]);paper.scrollTop+=range.getBoundingClientRect().top-paper.getBoundingClientRect().top-100;}
  } else paint('search',[]);
  $('matches').textContent=n?`${searchAt+1} / ${n}`:q?'无匹配':'';
}
$('query').oninput=()=>find(0);$('up').onclick=()=>find(-1);$('down').onclick=()=>find(1);
$('query').onkeydown=e=>{if(e.key==='Enter')find(e.shiftKey?-1:1);};
$('search').onclick=()=>{$('findBar').hidden=false;$('query').focus();$('query').select();find(0);};
$('closeFind').onclick=()=>{$('findBar').hidden=true;paint('search',[]);};
function boundary(node,index,isEnd) {
  if(node.nodeType===3)return node.offsetInFile+index;
  const child=node.childNodes[isEnd?index-1:index];
  const list=state.nodes.filter(n=>child?child.contains(n):node.contains(n));
  const last=(isEnd && index>0)||(!isEnd && !child);
  const item=last?list.at(-1):list[0];
  return item ? item.offsetInFile+(last?item.length:0) : Number(node.dataset?.offset);
}
function capture(show=true) {
  const s=getSelection();
  if(!s.rangeCount||s.isCollapsed||!article.contains(s.anchorNode)||!article.contains(s.focusNode))return null;
  const r=s.getRangeAt(0);
  let start=boundary(r.startContainer,r.startOffset,false),end=boundary(r.endContainer,r.endOffset,true);
  if(!Number.isFinite(start)||!Number.isFinite(end)||end<=start)return null;
  if(!state.doc.slice(start,end).trim())return null;
  const picked={start,quote:state.doc.slice(start,end)};
  if(show) {
    state.picked=picked;
    const rect=r.getBoundingClientRect(), b=$('annotate');
    const compare=$('comparePick');
    compare.hidden=!/\d/.test(picked.quote);
    b.hidden=false;b.style.left=Math.max(6,Math.min(innerWidth-(compare.hidden?120:234),(rect.right+rect.left)/2-(compare.hidden?46:104)))+'px';
    b.style.top=Math.max(10,rect.top>58?rect.top-48:Math.min(innerHeight-50,rect.bottom+5))+'px';
    compare.style.left=b.offsetLeft+b.offsetWidth+5+'px';compare.style.top=b.style.top;
  }
  return picked;
}
article.onpointerup=()=>requestAnimationFrame(()=>capture());
article.onkeyup=e=>{if(e.shiftKey)capture();};
document.addEventListener('pointerdown',e=>{if(!e.target.closest('#annotate,#comparePick'))$('annotate').hidden=true;});
$('annotate').onmousedown=e=>e.preventDefault();
$('annotate').onclick=()=>{if(state.picked && canLeave())compose(state.picked);};
document.addEventListener('keydown',e=>{
  if(e.defaultPrevented||$('dialog').open)return;
  if(e.key==='F5'){e.preventDefault();workspace('scan',true);}
  if(!$('audit').hidden){if(e.key==='Escape')Audit.back();return;}
  if(e.ctrlKey && e.key.toLowerCase()==='f'){e.preventDefault();$('search').click();}
  if(e.key==='Escape'){$('closeFind').click();$('annotate').hidden=true;}
  if(e.ctrlKey && e.key==='Enter' && !/INPUT|TEXTAREA/.test(e.target.tagName)){
    const picked=capture(false);if(picked && canLeave())compose(picked);
  }
});
function selectHighlight(picked) {
  state.picked=picked;$('annotate').hidden=true;
  getSelection().removeAllRanges();
  paint('selection',[rangeAt(picked.start,picked.start+picked.quote.length)]);
}
function tab(name) {
  panelVersion++;state.tab=name;composing=false;state.picked=null;
  $('compare').classList.toggle('active',name==='compare');
  if(name!=='compare')Audit.hide();
  $('evidence').classList.toggle('active',name==='evidence');$('comments').classList.toggle('active',name==='comments');
  $('annotate').hidden=true;panel.replaceChildren();panel.scrollTop=0;$('actions').replaceChildren();
  article.querySelector('.inlineDiff')?.remove();paint('selection',[]);
  return panelVersion;
}
const actions=(...nodes)=>$('actions').replaceChildren(...nodes);
$('evidence').onclick=()=>{if(canLeave())return showEvidence(state.index);};
$('comments').onclick=()=>{if(canLeave())listNotes();};
const chinese=s=>(s.match(/[\u3400-\u9fff]/g)||[]).length*3>(s.match(/[a-z]/gi)||[]).length;
async function translate(keys) {
  const anchors=Core.unique(keys);
  const versions=Object.fromEntries(anchors.filter(k=>state.locations?.[k]?.sha256).map(k=>[k,state.locations[k].sha256]));
  const result=await call('translate',{anchors,versions});
  const detail=(result.missing?`有 ${result.missing} 段缺失或重复，已跳过。`:'')+
    (result.changed?`有 ${result.changed} 段原文已变，已跳过。`:'');
  if(!result.count){toast('没有可新增的译文任务。'+detail);return;}
  jobDialog(result.job,`已打包 ${result.count} 段待译原文`,detail+'只收录缺少中文译文的外文段落。复制指令给 Agent，译完后点右栏刷新即可对照。');
}
function editTranslation(block,index,k) {
  const t=el('textarea');t.rows=9;t.value=block.zh;t.placeholder='填写忠实于原文的中文译文';t.setAttribute('aria-label','中文译文');
  dialog('中文译文 · '+block.key,[t,box('hint','译文按锚点和原文指纹保存在课题 .yanjian/zh 下，原文改变后将重新匹配。')],[
    btn('取消',closeDialog),btn('保存译文',async()=>{
      await call('saveZh',{text:t.value,key:block.key,sha:block.sha});
      closeDialog();await showEvidence(index,k);
    },'primary')]);
  t.focus();
}
function excerpt(text,limit=440) {
  const child=box('text',text);
  if(text.length<=limit)return child;
  let expanded=false;
  const b=small('展开全文',()=>{expanded=!expanded;draw();});
  function draw(){child.textContent=expanded?text:text.slice(0,limit)+'…';b.textContent=expanded?'收起':'展开全文';}
  draw();return box('',child,b);
}
let selectedKey=0;
async function showEvidence(index,k=0,follow=false) {
  const token=tab('evidence'), hits=state.hits, hit=hits[index];selectedKey=k;
  if(state.mapWarning)panel.append(box('warn',state.mapWarning));
  if(!hit) {
    panel.append(empty('quote','点击正文中的引文','支持数字引文、作者年份、LaTeX 引用和原文锚点。划选文字可添加批注。'));return;
  }
  hits[state.index]?.marker?.classList.remove('chosen');
  state.index=index;hit.marker?.classList.add('chosen');
  if(follow)hit.marker?.scrollIntoView({block:'center'});
  const prev=small('',()=>showEvidence((index+hits.length-1)%hits.length,0,true),'left','上一处引文');
  const next=small('',()=>showEvidence((index+1)%hits.length,0,true),'right','下一处引文');
  const kinds={mapped:'引文对照表 · 第 '+hit.line+' 行',paper:'仅文献',anchor:'原文锚点',exact:'合稿精确对应',context:'上下文匹配',candidates:'候选段落',weak:'待核对编号',unknown:'未定位',conflict:'文后条目与合稿编号冲突'};
  panel.append(box('spread',box('eyebrow',kinds[hit.kind]),box('row',prev,el('span','hint',`${index+1} / ${hits.length}`),next)));
  if(hit.unresolved.length)panel.append(box('warn','无法确认文献：'+hit.unresolved.join('、')));
  if(['candidates','weak'].includes(hit.kind))panel.append(box('warn',hit.kind==='weak'?'当前稿件缺少可核对的参考条目，仅按旧稿推测。请复核文献编号。':'未能唯一对应合稿中的句子。以下是相关文献在合稿中引用过的段落，请核对。'));
  const key=hit.keys[k];
  const anchors=hits.flatMap(h=>h.keys).filter(key=>/-s\d+$/.test(key));
  if(anchors.length)actions(btn('准备本稿缺失译文',()=>translate(anchors),'ghost','translate'));
  if(!key){panel.append(box('hint','请确认参考文献表、meta.json 和合稿的版本。'));return;}
  const id=Core.pid(key),record=state.project.papers[id]||{};
  const chips=box('chips',...hit.keys.map((item,i)=>btn(item+(/-s\d+$/.test(item)?'':' · 仅文献'),()=>showEvidence(index,i),i===k?'active':'')));
  panel.append(chips);chips.children[k].scrollIntoView({block:'nearest'});
  const author=[record.short_author,record.year].filter(Boolean).join(' · ')||id;
  const title=String(record.title||id);
  const meta=box('meta',box('eyebrow',author),el('h3','',title));
  const doi=record.doi||record.doi_or_url;
  const metadata=()=>dialog('文献信息',[box('eyebrow',id),el('h3','',title),el('p','',String(record.authors||author)),box('hint',[record.venue,record.year].filter(Boolean).join(' · ')),doi?el('pre','',String(doi)):box('hint','无 DOI / URL')],
    [doi?btn('复制 DOI / URL',()=>copy(String(doi)),'ghost','copy'):btn('关闭',closeDialog)]);
  meta.firstChild.classList.add('spread');meta.firstChild.append(small('题录',metadata,'book'));
  meta.querySelector('h3').title=title;
  panel.append(meta);
  if(!/-s\d+$/.test(key)) {
    panel.append(box('hint','这处引文只定位到文献，没有绑定原文段落。'));
    return;
  }
  const blocks=await call('source',{pid:id});
  if(token!==panelVersion)return;
  const matches=blocks.filter(b=>b.key===key);
  if(matches.length!==1) {
    panel.append(box('warn',matches.length?'此锚点重复，不能确认原文。':`在 02_clean_md/${id}.md 中没有找到对应段落。`));
    if(!matches.length && blocks.length) {
      const d=el('details','',el('summary','',`浏览本篇 ${blocks.length} 个段落`));
      for(const b of blocks)d.append(el('p','',el('b','',b.key+'　'),b.text));
      panel.append(d);
    }
    return;
  }
  const b=matches[0], row=blocks.indexOf(b);
  const version=Core.sourceVersion(state.locations,b);
  if(version)panel.append(box(version.changed?'warn':'hint',version.message));
  if(version?.changed) {
    panel.append(box('source',box('location',`当前文本 · ${b.filename} : ${b.line}`),excerpt(b.text)));
    return;
  }
  const expand=()=>{
    const pair=box('pair',box('',box('eyebrow','原文 · '+key),el('p','',b.text)));
    if(b.zh)pair.append(box('',box('eyebrow','中文译文'),el('p','',b.zh)));
    dialog('段落对照',[box('hint',b.filename+' · 第 '+b.line+' 行'),pair],[btn('复制原文',()=>copy(b.text),'ghost','copy'),btn('返回',closeDialog,'primary')]);
    $('dialog').classList.add('wide');
  };
  const origin=box('source',box('spread',box('location',icon('pin'),`${id}.md : ${b.line}`),box('row',small('放大',expand,'search'),small('复制原文',()=>copy(b.text),'copy'))),
    excerpt(b.text,b.zh?148:330));
  origin.querySelector('.location').title=`02_clean_md/${b.filename} : ${b.line}`;
  if(b.filename!==id+'.md')origin.querySelector('.location').lastChild.textContent=`${id} · 第 ${b.line} 行`;
  panel.append(origin);
  if(!chinese(b.text)||b.zh) {
    const zh=box('translation',box('spread',box('eyebrow','中文译文'),small(b.zh?'编辑':'手动填写',()=>editTranslation(b,index,k),'edit')));
    if(b.zh)zh.append(excerpt(b.zh,200));
    else zh.append(box('hint','这段还没有本地译文。可将原文交给 Agent 翻译，或手动填写。'),btn('复制本段翻译任务',()=>translate([key]),'ghost','translate'));
    panel.append(zh);
  } else panel.append(box('hint','原文为中文。'));
  const around=el('details','',el('summary','','查看相邻原文'));
  for(const s of [blocks[row-1],blocks[row+1]].filter(Boolean))around.append(el('p','',el('strong','',s.key+'　'),s.text));
  if(around.children.length>1)panel.append(around);
}
function checkbox(text,checked=false,disabled=false,extra='') {
  const box=el('input');box.type='checkbox';box.checked=checked;box.disabled=disabled;
  const label=el('label','check',box,el('span','',text),extra?el('small','',extra):null);
  return {box,label};
}
function field(target,name,placeholder,rows=0) {
  const input=el(rows?'textarea':'input');
  if(rows)input.rows=rows;
  input.placeholder=placeholder;input.setAttribute('aria-label',name);
  target.append(el('label','label',name),input);
  return input;
}
function contextPicker(pick) {
  const container=box('');
  const {doc,sections,project}=state,end=pick.start+pick.quote.length;
  const keys=Core.unique(state.hits.filter(h=>h.start<end && h.end>pick.start && ['mapped','anchor','exact','context'].includes(h.kind)).flatMap(h=>h.keys).filter(k=>/-s\d+$/.test(k)));
  const terms=(project.rules.match(/^[^\n]*(?:术语|缩写|glossary|abbreviations)[^\n]*(?:\n[ \t]{2,}[^\n]+)*/gim)||[]).join('\n');
  const results=sections.filter(h=>/^(?:[第\d.、一二三四五六七八九十章\s]*)(?:研究结果|结果|主要发现|results|findings)(?:\s|$|[：:与])/i.test(h.title));
  const around=checkbox('所在段与前后各一段',true);
  const result=checkbox('本文研究结果',false,!results.length,results.length?`${results.length} 节`:'未识别');
  const glossary=checkbox('课题术语与缩写',false,!terms,terms?'AGENTS.md':'未设置');
  const cites=checkbox('指定参考文献原文',keys.length>0);
  const refs=el('input');refs.placeholder='如 P001-p3-s2、P052-s6';refs.value=keys.join('、');refs.setAttribute('aria-label','原文锚点');
  refs.hidden=!cites.box.checked;cites.box.onchange=()=>refs.hidden=!cites.box.checked;
  const other=el('details','',el('summary','','指定其他章节'));
  const choices=sections.filter(h=>h.level>1 && !/参考文献|References/i.test(h.title)).map(h=>({h,...checkbox(h.title)}));
  other.append(...choices.map(c=>c.label));
  const full=checkbox('全文',false,false,'仅当前文件');
  container.append(el('hr'),box('spread',el('strong','','允许参考'),box('location',icon('lock'),'只改选区')),
    checkbox('当前选中文字',true,true,'必选').label,around.label,result.label,glossary.label,cites.label,refs);
  if(choices.length)container.append(other);
  container.append(full.label,box('hint','EMA 只把勾选内容放进任务包。参考范围不会扩大可写选区。'));
  full.box.onchange=()=>{
    around.box.disabled=full.box.checked;result.box.disabled=full.box.checked||!results.length;
    other.hidden=full.box.checked;
  };
  async function collect() {
    const context={};
    if(full.box.checked)context.manuscript=doc;
    else {
      if(around.box.checked) {
        const [previous,before,after,next]=Core.paragraphs(doc,pick.start,end);
        context.surroundings={previous,before,after,next};
      }
      const chosen=Core.unique([...(result.box.checked?results:[]),...choices.filter(c=>c.box.checked).map(c=>c.h)]);
      if(chosen.length)context.sections=chosen.map(h=>doc.slice(h.start,h.end));
    }
    if(glossary.box.checked)context.glossary=terms;
    if(cites.box.checked) {
      const wanted=Core.unique(refs.value.trim().split(/[,，、;；\s]+/).filter(Boolean).map(Core.canon));
      if(!wanted.length || wanted.some(k=>!/^P\d{3,}(?:-p\d+)?-s\d+$/.test(k)))throw Error('请填写完整原文锚点，如 P001-p3-s2；或取消勾选参考文献。');
      const evidence={};
      for(const id of Core.unique(wanted.map(Core.pid))) {
        const blocks=await call('source',{pid:id});
        for(const key of wanted.filter(k=>Core.pid(k)===id)) {
          const rows=blocks.filter(x=>x.key===key);
          if(rows.length!==1)throw Error('无法唯一找到 '+key+'，请核对或取消该锚点。');
          if(Core.sourceVersion(state.locations,rows[0])?.changed)
            throw Error(key+' 原段内容已变，请先回源核实或取消该锚点。');
          evidence[key]=rows[0].text;
        }
      }
      context.evidence=evidence;
    }
    return context;
  }
  return {container,collect};
}
function compose(pick,old=null) {
  const v=tab('comments');selectHighlight(pick);
  panel.append(box('spread',el('strong','',old?'重新提案':'新建批注'),box('hint',`${[...pick.quote].length} 字符`)),box('quote',pick.quote));
  const instruction=field(panel,'修改意见','例如：删去重复表述，保留“可能”和全部数据。',4);
  const reviewer=field(panel,'审稿意见编号（可选）','如 R2 · 第 3 条');
  reviewer.value=old?.reviewer||'';
  instruction.value=old?.note||'';
  const options=contextPicker(pick);
  panel.append(options.container);
  panel.oninput=()=>{if(v===panelVersion)composing=true;};
  const submit=btn('保存批注',async()=>{
    if(!instruction.value.trim()){instruction.focus();toast('请先填写修改意见');return;}
    submit.disabled=true;
    try {
      const context=await options.collect();
      if(v!==panelVersion)return;
      const job=await call('create',{start:pick.start,quote:pick.quote,reviewer:reviewer.value.trim(),note:instruction.value,previous:old?.id,context});
      if(v!==panelVersion)return;
      composing=false;await syncNotes();
      const item=state.rows.find(n=>n.id===job.id);
      if(item)detail(item);
      jobDialog(job);
    }finally{submit.disabled=false;}
  },'primary','check');
  actions(btn('取消',()=>old?detail(old):listNotes()),submit);
  instruction.focus();
}
function noteStatus(n) {
  return n.state==='open'?(n.stale?'版本冲突':n.reply!=null?'待审阅':'待提案'):
    ({applied:'已写入',rejected:'已驳回',revised:'已重提',undone:'已撤销'})[n.state];
}
function listNotes() {
  tab('comments');
  const rows=state.rows.slice().reverse().sort((a,b)=>Number(b.state==='open')-Number(a.state==='open'));
  if(!rows.length)panel.append(empty('note','给作者留一条批注','划选正文，点击「写批注」或按 Ctrl + Enter。批注和建议保存在正文之外。'));
  else panel.append(box('spread',el('strong','','当前稿件'),box('hint',`共 ${rows.length} 条`)));
  for(const n of rows) {
    const item=btn('',()=>detail(n),'note');
    item.append(box('spread',el('span','status',noteStatus(n)),el('span','hint',n.created)),
      box('excerpt',n.reviewer?`${n.reviewer} · ${n.note}`:n.note),box('hint',n.quote.slice(0,85)+(n.quote.length>85?'…':'')));
    panel.append(item);
  }
  if(rows.some(n=>n.state==='open'&&!n.stale && n.reply==null))
    actions(btn('复制全部待提案指令',()=>copy(rows.filter(n=>n.state==='open'&&!n.stale&&n.reply==null).map(n=>n.command).join('\n\n')),'ghost','copy'));
}
function focusNote(n) {
  if(n.state!=='open' && !n.canUndo || n.stale)return;
  const pick={start:n.start,quote:n.canUndo?n.accepted:n.quote};
  if(!rangeAt(pick.start,pick.start+pick.quote.length))mode(true);
  jump(pick.start);selectHighlight(pick);
}
function diffContent(parts,showRejected) {
  const fragment=document.createDocumentFragment();
  for(const d of parts) {
    if(d.same)fragment.append(d.old);
    else if(!d.use && !showRejected)fragment.append(d.old);
    else fragment.append(el('span',d.use?'':'off',d.old?el('del','',d.old):null,d.next?el('ins','',d.next):null));
  }
  return fragment;
}
async function changeDocument(op,n,extra={}) {
  const scroll=paper.scrollTop;
  await call(op,{id:n.id,...extra});
  composing=false;
  await openDoc(state.file,scroll,state.index);
  detail(state.rows.find(x=>x.id===n.id));
  toast(op==='apply'?'已写入选区，备份已保存':'已恢复到修改前版本');
}
function detail(n) {
  const ver=tab('comments');
  focusNote(n);
  panel.append(box('spread',small('所有批注',listNotes,'left'),el('span','status',noteStatus(n))),
    el('h3','',n.reviewer||'修改意见'),box('',n.note),box('quote',n.quote));
  if(n.state!=='open') {
    if(n.accepted!=null)panel.append(el('strong','','当时的修改'),box('diff',diffContent(Core.diff(n.quote,n.accepted),true)));
    if(n.canUndo)actions(btn('撤销本次写入',()=>dialog('撤销这次修改？',[box('','将恢复写入前的完整文件。只有当前文件与写入后的指纹完全相同时才可恢复。')],[
      btn('取消',closeDialog),btn('确认撤销',async()=>{closeDialog();await changeDocument('undo',n);},'primary')]),'ghost','undo'));
    else if(n.state==='applied')panel.append(box('hint','稿件已有后续变化，无法直接覆盖。请先撤销后续修改。'));
    return;
  }
  const reject=btn('驳回',async()=>{
    await call('reject',{id:n.id});await syncNotes();listNotes();toast('已驳回，原稿未改动');
  },'danger');
  if(n.stale) {
    panel.append(box('warn','原稿已被其他程序修改。请重新选段建批注；此建议不能写入新版本。'));actions(reject);return;
  }
  const retry=btn('重提',()=>compose({start:n.start,quote:n.quote},n),'ghost');
  const tools=box('row',small('复制指令',()=>copy(n.command),'copy'),small('读取提案',()=>refreshNotes(n.id),'refresh'));
  panel.append(tools);
  if(n.reply==null)panel.append(box('hint','等待 Agent 将建议保存到本次任务的 proposal.txt。也可以直接手动修改。'));
  const manual=el('details','',el('summary','',n.reply==null?'手动填写或粘贴建议':'手动调整建议'));
  const input=field(manual,'替换文字','只填写选中的部分',5);input.value=n.reply??n.quote;
  const preview=box(''), status=box(''), choices=box(''), diff=box('diff');
  const confirm=checkbox('已核对科学含义、方向及结论强度');
  confirm.label.hidden=true;
  const apply=btn('写入选区',()=>{
    const finalText=accepted();
    dialog('确认写入当前选区？',[box('hint',state.file),box('diff',diffContent(parts,false)),
      el('p','hint','保留选区外的原始字节。不会同步修改其他版本或自动运行编译。')],[
      btn('继续审阅',closeDialog),btn('确认写入',async()=>{
        closeDialog();
        if(ver===panelVersion)await changeDocument('apply',n,{text:finalText,revision:n.reply,confirmed:confirm.box.checked});
      },'primary','check')]);
  },'primary');
  apply.disabled=true;
  panel.append(manual,preview,status,confirm.label);
  actions(reject,retry,apply);
  let parts=[],ticket=0;
  const accepted=()=>parts.map(p=>p.use?p.next:p.old).join('');
  async function update() {
    const serial=++ticket;
    diff.replaceChildren(diffContent(parts,true));apply.disabled=true;confirm.box.checked=false;
    const row=state.nodes[firstAt(n.start)]?.parentElement.closest('.line');
    article.querySelector('.inlineDiff')?.remove();
    if(row)row.after(box('inlineDiff',box('eyebrow','局部修订预览 · 未写入'),diffContent(parts,false)));
    const check=await call('preview',{id:n.id,text:accepted()});
    if(ver!==panelVersion||serial!==ticket)return;
    const msg=check.block||check.warning;
    status.className=check.block?'block':check.warning?'warn':'ok';
    status.textContent=msg||'未发现受检数值、引文和措辞线索变化。';
    confirm.label.hidden=!!check.block||!check.warning;
    const toggle=()=>apply.disabled=!!check.block||!!check.warning&&!confirm.box.checked;
    confirm.box.onchange=toggle;toggle();
  }
  function compare() {
    parts=Core.diff(n.quote,input.value);choices.replaceChildren();
    const changes=parts.filter(d=>!d.same);
    preview.replaceChildren(box('spread',el('strong','',`修订建议 · ${changes.length} 处`),small('全选',()=>{for(const c of choices.querySelectorAll('input'))c.checked=true;changes.forEach(c=>c.use=true);update();})),diff,choices);
    for(const d of changes) {
      const c=checkbox('',true);
      c.label.classList.add('change');
      c.label.lastElementChild.append(d.old?el('del','',d.old):'∅',' → ',d.next?el('ins','',d.next):'∅');
      c.box.onchange=()=>{d.use=c.box.checked;composing=true;update();};
      choices.append(c.label);
    }
    update();
  }
  if(n.reply!=null)compare();
  input.oninput=()=>{composing=true;compare();};
}
async function syncNotes() {
  if(!state.file)return false;
  const v=epoch;
  const data=await call('notes');
  if(epoch!==v)return false;
  $('changed').hidden=data.sha===state.sha;
  state.rows=data.rows;highlights();return true;
}
async function refreshNotes(id) {
  if(!canLeave())return;
  if(!await syncNotes())return;
  if(!$('changed').hidden){listNotes();return;}
  if(id)detail(state.rows.find(n=>n.id===id));else listNotes();
}
$('reload').onclick=()=>state.tab==='compare'?Audit.refresh():state.tab==='comments'?refreshNotes():showEvidence(state.index,selectedKey);
window.addEventListener('focus',async()=>{
  if(!state.file || $('dialog').open || composing)return;
  const old=state.rows,version=panelVersion;
  if(!await syncNotes() || version!==panelVersion || composing)return;
  if(state.tab==='compare'){await Audit.refresh();return;}
  if(state.tab==='evidence' && !state.picked){const y=panel.scrollTop;await showEvidence(state.index,selectedKey);panel.scrollTop=y;}
  else if(state.rows.some(n=>n.reply!=null && n.reply!==old.find(o=>o.id===n.id)?.reply)) {
    listNotes();toast('已收到新提案，请审阅');
  }
});
$('compile').onclick=async()=>{
  const button=$('compile'),now=epoch;
  button.disabled=true;button.lastChild.textContent='编译中…';
  try {
    const info=await call('compile');
    if(now===epoch)dialog('XeLaTeX 预览已生成',[box('','已完成两遍编译。预览保存在本机，未覆盖课题中的 PDF。'),el('pre','',info.pdf)],[
      btn('关闭',closeDialog),btn('打开 PDF',async()=>{await call('pdf');closeDialog();},'primary','file')]);
  } finally {button.disabled=false;button.lastChild.textContent='编译预览';}
};
