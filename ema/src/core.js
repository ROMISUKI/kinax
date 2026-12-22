'use strict';
const Core = (() => {
  const anchor = /P\d+(?:-p\d+)?(?:-s\d+)?/gi;
  const cluster = /(?:\[\s*P\d+(?:-p\d+)?(?:-s\d+)?(?:\s*[;,，；]\s*P\d+(?:-p\d+)?(?:-s\d+)?)*\s*\])+/gi;
  const numeric = /\[\s*\d{1,4}(?:\s*[,，;、–—-]\s*\d{1,4})*\s*\]/g;
  const texCite = /\\[a-zA-Z]*cite[a-zA-Z]*\*?(?:\[[^\]\n]*\])*\{([^{}\n]+)\}/g;
  const apa = /\((?=[^()\n]{1,120},\s*(?:(?:19|20)\d\d[a-z]?|n\.d\.))[^()\n]{1,800}\)/g;
  const unique = xs => [...new Set(xs)];
  const canon = k => k.toLowerCase().replace(/^p(\d+)/, (_,n)=>'P'+String(+n).padStart(3,'0'));
  const pid = k => k.split('-')[0];
  const cut = s => s.search(/^(?:#{1,6}\s+(?:参考文献|references|bibliography)\s*$|\\(?:begin\{thebibliography\}|(?:sub)*section\*?\{(?:参考文献|references)\}|printbibliography|bibliography\{))/im);
  function body(s) { const n=cut(s); return s.slice(0,n<0?s.length:n).trimEnd(); }
  function compact(s) {
    return s.replace(/\\(?:textsuperscript|textsubscript|textbf|textit|emph|mathrm|underline|cite|ref|label|href|url)\*?/gi,'')
      .normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{N}]/gu,'');
  }
  function authors(record,id) {
    let a=String(record.short_author || record.authors || id).trim();
    if (!a.includes('et al.')) a=a.split(',')[0].trim();
    return `${a}, ${record.year || 'n.d.'}`;
  }
  function numbers(s) {
    const ids=[];
    for (const part of s.slice(1,-1).split(/[,，;、]/)) {
      const [a,b]=part.split(/[–—-]/).map(Number);
      if (b!==undefined && (b<a || b-a>200)) return [];
      for(let i=a;i<=(b??a);i++) ids.push(String(i));
    }
    return ids;
  }
  function bibliography(text,papers) {
    const start=cut(text), map=new Map();
    if(start<0) return map;
    const signatures=Object.entries(papers).map(([k,p])=>[k,compact(String(p.title||'')),String(p.doi||p.doi_or_url||'').replace(/^https?:\/\/(?:dx\.)?doi\.org\//i,'').toLowerCase()]);
    const refs=[...text.slice(start).matchAll(/^(?:\\hangindent[^\n[]*)?(?:\[(\d{1,4})\]|\\bibitem(?:\[[^\]]+\])?\{([^}]+)\})[ \t]*(.*(?:\n(?!\n|\[\d+\]|\\)[^\n]+)?)/gm)];
    for(const m of refs) {
      const label=m[1]?String(+m[1]):m[2], raw=m[3].replace(/\\([_%])/g,'$1').toLowerCase();
      const ref=compact(raw);
      const dois=(raw.match(/10\.\d{4,9}\/[^\s}]+/g)||[]).map(x=>x.replace(/[.,;]+$/,''));
      const byDoi=signatures.filter(([,t,d])=>d && dois.includes(d));
      const byTitle=signatures.filter(([,t])=>t.length>=8 && ref.includes(t));
      const ids=unique((byDoi.length?byDoi:byTitle).map(row=>row[0]));
      let match=ids.length===1 ? ids[0] : null;
      if (match && byTitle.length && !byTitle.some(row=>row[0]===match)) match=null;
      for(const key of unique([label,label.replace(/^ref(?=\d+$)/i,'')]))
        map.set(key,map.has(key) ? null : match);
    }
    return map;
  }
  function nearby(s,start,end) {
    return [compact(s.slice(Math.max(0,start-160),start)).slice(-44),compact(s.slice(end,end+160)).slice(0,44)];
  }
  function common(a,b,last) {
    let n=0;
    while(n<a.length && n<b.length && (last?a[a.length-1-n]===b[b.length-1-n]:a[n]===b[n])) n++;
    return n;
  }
  function mappedHits(text,map,file,sha) {
    if(map?.schema!=='kinax.citations.v1' || map.document!==file || map.sha256!==sha ||
       !['numeric','apa'].includes(map.style) || !Array.isArray(map.citations) || !map.citations.length)
      return null;
    const lines=text.split('\n'), starts=[];
    let pos=0, end=0;
    for(const line of lines){starts.push(pos);pos+=line.length+1;}
    const hits=[];
    for(const row of map.citations) {
      const {line,column,label,keys}=row||{};
      if(!Number.isInteger(line)||line<1||line>lines.length||!Number.isInteger(column)||column<1||
         typeof label!=='string'||!label||!lines[line-1].startsWith(label,column-1)||
         !Array.isArray(keys)||!keys.length||!keys.every(k=>typeof k==='string'&&/^P\d{3,}(?:-p\d+)?-s\d+$|^P\d{3,}$/.test(k)))return null;
      const start=starts[line-1]+column-1, parts=unique(keys.map(pid)).map(id=>map.papers?.[id]);
      if(start<end||parts.some(p=>typeof p!=='string'||!p))return null;
      const expected=map.style==='numeric'?'['+parts.join(', ')+']':'('+parts.join('; ')+')';
      if(label!==expected||keys.some(k=>{
        if(!k.includes('-s'))return false;
        const loc=map.locations?.[k];
        return !loc||typeof loc!=='object'||Array.isArray(loc)||
          ('sha256' in loc&&!/^[a-f0-9]{64}$/.test(loc.sha256));
      }))return null;
      end=start+label.length;
      const kind=keys.some(k=>k.includes('-s'))?'mapped':'paper';
      hits.push({start,end,raw:label,keys:unique(keys),kind,unresolved:[],line});
    }
    return hits;
  }
  function citations(text,project,file,sha,raw) {
    if(raw==null)return {hits:trace(text,project)};
    let map;
    try {map=JSON.parse(raw);} catch {map=null;}
    const hits=mappedHits(text,map,file,sha);
    if(hits)return {hits,locations:map.locations};
    // Never apply a stale position, or use a different manuscript's draft to fill it.
    const fallback=trace(text,{papers:project.papers});
    for(const h of fallback)if(h.kind==='candidates')h.kind='paper';
    const warning=map?.sha256&&map.sha256!==sha?'稿件与引文对照表版本不符':'引文对照表无法读取或位置不符';
    return {hits:fallback,warning:warning+'，已停用段落绑定。请用同版合稿重新生成对照表。'};
  }
  function sourceVersion(locations,block) {
    const loc=locations?.[block.key];
    if(!loc)return null;
    if(!loc.sha256)return {message:'旧表未记录原段版本，请对照出稿时的来源。'};
    if(loc.sha256!==block.sha)return {changed:true,message:'原段内容已变。下方是当前文本，请重新核对这处引用。'};
    if(loc.recovered)return {message:'原段与补表时一致，出稿时的版本未知。'};
    return null;
  }
  function trace(text,project) {
    const {papers}=project, source=body(project.draft||''), visible=body(text);
    const assigned=[], origin=[], names=new Map();
    for(const [id,p] of Object.entries(papers)) {
      const name=authors(p,id);
      names.set(name,names.has(name)?null:id);
    }
    function render(style) {
      return source.replace(cluster,(raw,start)=>{
        const keys=unique(raw.match(anchor).map(canon)), ids=unique(keys.map(pid));
        if(style==='numeric') {
          for(const id of ids) if (!assigned.includes(id)) assigned.push(id);
          const formatted='['+ids.map(id=>assigned.indexOf(id)+1).sort((a,b)=>a-b).join(', ')+']';
          origin.push({keys,ids,formatted,near:nearby(source,start,start+raw.length)});
          return formatted;
        }
        return '('+ids.map(id=>authors(papers[id]||{},id)).join('; ')+')';
      });
    }
    const rendered=render('numeric');
    const exact=source && (rendered===visible ? 'numeric' : render('apa')===visible ? 'apa' : null);
    const byPosition=new Map();
    if(exact) {
      let offset=0,i=0;
      for(const m of source.matchAll(cluster)) {
        const item=origin[i++];
        const label=exact==='numeric'?item.formatted:'('+item.ids.map(id=>authors(papers[id]||{},id)).join('; ')+')';
        byPosition.set(m.index+offset,{...item,label});
        offset+=label.length-m[0].length;
      }
    }
    const bib=bibliography(text,papers), fallback=bibliography(project.final||'',papers);
    const anchorsById=new Map();
    for(const group of origin) for(const key of group.keys) {
      if(!anchorsById.has(pid(key))) anchorsById.set(pid(key),new Set());
      anchorsById.get(pid(key)).add(key);
    }
    const hits=[];
    function add(start,raw,keys,kind,unresolved=[]) {
      hits.push({start,end:start+raw.length,raw,keys:unique(keys),kind,unresolved});
    }
    for(const m of visible.matchAll(cluster)) add(m.index,m[0],m[0].match(anchor).map(canon),'anchor');
    for(const [start,item] of byPosition) {
      const conflict=exact==='numeric' ? numbers(item.label).filter(n=>bib.get(n) && bib.get(n)!==assigned[+n-1]) : [];
      if(conflict.length) add(start,item.label,[],'conflict',conflict);
      else add(start,item.label,item.keys,'exact');
    }
    for(const re of [texCite,numeric,apa]) for (const m of visible.matchAll(re)) {
      const raw=m[0], start=m.index, end=start+raw.length;
      if(hits.some(h=>h.start<end && h.end>start)) continue;
      if(re===numeric && /(?:\\[a-zA-Z]+|\\\\|!\[.*)$/.test(visible.slice(Math.max(start-45,0),start))) continue;
      const labels=re===texCite ? m[1].split(',').map(v=>v.trim()) : re===numeric ? numbers(raw) : raw.slice(1,-1).split(/;\s*/);
      if(!labels.length) continue;
      let weak=false;
      const resolve=label=>{
        if(re===apa) return names.get(label);
        if(/^P\d+(?:-p\d+)?(?:-s\d+)?$/i.test(label)) return canon(label);
        if(bib.has(label)) return bib.get(label);
        weak=true;
        const num=label.replace(/^ref(?=\d)/i,'');
        return fallback.has(num)?fallback.get(num):assigned[+num-1];
      };
      const result=labels.map(resolve), found=unique(result.filter(Boolean));
      const unresolved=labels.filter((x,i)=>!result[i]);
      if(!found.length) {
        if(re===texCite || re===numeric && (bib.has(labels[0]) || +labels[0]<=assigned.length))
          add(start,raw,[],'unknown',unresolved);
        continue;
      }
      if(found.every(k=>k.includes('-s'))) { add(start,raw,found,'anchor',unresolved); continue; }
      const ids=unique(found.map(pid)), [left,right]=nearby(visible,start,end);
      const ranked=origin.filter(item=>item.ids.length===ids.length && ids.every(k=>item.ids.includes(k))).map(item=>{
        const a=common(left,item.near[0],true), b=common(right,item.near[1],false);
        return {item,score:Math.max(a,b)+Math.min(a,b)*0.5};
      }).sort((a,b)=>b.score-a.score);
      const best=ranked[0];
      if(!unresolved.length && best && best.score>=10 && !ranked.some(row=>row.score>best.score-4 && row.item.keys.join()!==best.item.keys.join()))
        add(start,raw,best.item.keys,'context');
      else if(!weak || re!==numeric || best)
        add(start,raw,found.flatMap(k=>k.includes('-s')?[k]:[...(anchorsById.get(k)||[k])]),weak?'weak':'candidates',unresolved);
    }
    return hits.sort((a,b)=>a.start-b.start);
  }

  function outline(text) {
    const rows=[];
    for(const m of text.matchAll(/^(?:[ \t]*(#{1,6})[ \t]+([^\n]+)|[ \t]*\\((?:sub)*section|chapter|title)\*?\{([^\n]+)\})/gm)) {
      const level=m[1]?m[1].length:({chapter:1,title:1,section:2,subsection:3,subsubsection:4}[m[3]]||4);
      const row={start:m.index,title:(m[2]||m[4]).replace(/\*\*/g,'').trim(),level,end:text.length};
      for(let j=rows.length-1;j>=0 && rows[j].level>=level;j--) if(rows[j].end===text.length) rows[j].end=m.index;
      rows.push(row);
    }
    return rows;
  }
  function paragraphs(text,start,end) {
    const ranges=[...text.matchAll(/^[^\n]+(?:\n(?![ \t]*\n)[^\n]+)*/gm)];
    const a=ranges.findIndex(m=>m.index+m[0].length>=start);
    let b=ranges.findIndex(m=>m.index+m[0].length>=end);
    if (a<0) return [];
    if(b<0) b=ranges.length-1;
    return [ranges[a-1]?.[0],text.slice(ranges[a].index,start),text.slice(end,ranges[b].index+ranges[b][0].length),ranges[b+1]?.[0]].map(x=>x||'');
  }
  // Stable token diff. Bound quadratic work for long selections and preserve all whitespace.
  function diff(a,b) {
    const tokenize=s=>s.match(/[a-zA-Z0-9]+(?:['’-][a-zA-Z]+)?|\s+|./gu)||[];
    const u=tokenize(a),v=tokenize(b);
    const out=[];
    function push(old,next,same=false) {
      const prev=out.at(-1);
      if(prev && prev.same===same) {prev.old+=old;prev.next+=next;}
      else out.push({old,next,same,use:true});
    }
    let i=0,j=0,x=u.length,y=v.length;
    while(i<x && j<y && u[i]===v[j]) push(u[i++],v[j++],true);
    while(x>i && y>j && u[x-1]===v[y-1]) {x--;y--;}
    if((x-i)*(y-j)>2000000 || i===x || j===y) {
      if(i<x || j<y) push(u.slice(i,x).join(''),v.slice(j,y).join(''));
    } else {
      const rows=Array.from({length:x-i+1},()=>new Uint32Array(y-j+1)), a0=i,b0=j;
      for(let k=x-1;k>=i;k--) for(let l=y-1;l>=j;l--) {
        const r=k-i,c=l-j;
        rows[r][c]=u[k]===v[l]?rows[r+1][c+1]+1:Math.max(rows[r+1][c],rows[r][c+1]);
      }
      while(i<x || j<y) {
        if(i<x && j<y && u[i]===v[j]) push(u[i++],v[j++],true);
        else if(j>=y || i<x && rows[i+1-a0][j-b0]>=rows[i-a0][j+1-b0]) push(u[i++],'');
        else push('',v[j++]);
      }
    }
    if(x<u.length) {const rest=u.slice(x).join('');push(rest,rest,true);}
    return out;
  }
  return {citations, sourceVersion, trace, outline, diff, paragraphs, pid, canon, unique, body};
})();
if (typeof module!=='undefined') module.exports=Core;
