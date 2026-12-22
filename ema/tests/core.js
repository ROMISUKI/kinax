const assert=require('node:assert/strict');
const C=require('../src/core.js');
const papers={P042:{title:'First observation in the study',short_author:'Smith',year:2023},P006:{title:'An entirely different title',short_author:'Lee',year:2022}};
const a='The initial assessment found a significant result ', b='The follow-up data were incomplete ';
const draft=a+'[P042-p1-s2; P006-s2]。'+b+'[P042-p4-s1]。';
const numeric=a+'[1, 2]。'+b+'[1]。';
const bib='\n\n## 参考文献\n\n[1] First observation in the study\n[2] An entirely different title';
const p={papers,draft,final:numeric+bib};
assert.deepEqual(C.trace(p.final,p).map(x=>x.keys),[['P042-p1-s2','P006-s2'],['P042-p4-s1']]);
assert.deepEqual(C.trace(a+'(Smith, 2023; Lee, 2022)。'+b+'(Smith, 2023)。',p).map(x=>x.keys),[['P042-p1-s2','P006-s2'],['P042-p4-s1']]);
assert.deepEqual(C.trace(b+'\\textsuperscript{[1]}',p)[0].keys,['P042-p4-s1']);
assert.deepEqual(C.trace(a+'\\cite{P042,P006}',p)[0].keys,['P042-p1-s2','P006-s2']);
assert.deepEqual(C.trace('Completely rephrased [1].'+bib,p)[0].keys,['P042-p1-s2','P042-p4-s1']);
assert.equal(C.trace('Completely rephrased [1].'+bib,p)[0].kind,'candidates');
assert.equal(C.trace('Text [3] with no anchor.',{...p,draft:'',final:''}).length,0);
const reordered=numeric+'\n\n## 参考文献\n\n[1] An entirely different title\n[2] First observation in the study';
assert.ok(C.trace(reordered,p).every(x=>x.kind==='conflict' && !x.keys.length));
const changed='Original statement that appeared more than once ';
const amb=C.trace(changed+'[1]。'+bib,{...p,draft:changed+'[P042-s1]。\n'+changed+'[P042-s2]。'});
assert.equal(amb[0].kind,'candidates');
assert.deepEqual(amb[0].keys,['P042-s1','P042-s2']);
const document='07_final/second.md', sha='a'.repeat(64);
const mapped='🚲 [1] [1] [1] [1, 2]'+bib;
const map={document,sha256:sha,schema:'kinax.citations.v1',style:'numeric',
  papers:{P042:'1',P006:'2'},locations:{'P042-s1':{line:3},'P042-s2':{line:7},'P006-s1':{line:9}},
  citations:[{line:1,column:4,label:'[1]',keys:['P042-s2']},{line:1,column:8,label:'[1]',keys:['P042-s1']},
    {line:1,column:12,label:'[1]',keys:['P042']},{line:1,column:16,label:'[1, 2]',keys:['P042','P006-s1']}]};
const load=m=>C.citations(mapped,p,document,sha,JSON.stringify(m));
const valid=load(map);
assert.deepEqual(valid.hits.map(h=>[h.kind,h.keys]),[
  ['mapped',['P042-s2']],['mapped',['P042-s1']],['paper',['P042']],['mapped',['P042','P006-s1']]]);
for(const bad of [{...map,sha256:'b'.repeat(64)},{...map,document:'07_final/final.md'},
  {...map,locations:{}},{...map,citations:[map.citations[0],map.citations[0]]},
  {...map,papers:{P042:'2',P006:'1'}},{...map,citations:[{...map.citations[0],column:3}]}]) {
  const x=load(bad);
  assert.ok(x.warning && x.hits.length===4);
  assert.ok(x.hits.every(h=>h.kind==='paper'&&h.keys.every(k=>!k.includes('-s'))));
}
assert.ok(C.citations(mapped,p,document,sha,'{').warning);
const block={key:'P042-s2',sha:'b'.repeat(64)};
assert.match(C.sourceVersion(valid.locations,block).message,/旧表/);
const versioned={...map,locations:{...map.locations,[block.key]:{line:7,sha256:block.sha}}};
assert.equal(C.sourceVersion(load(versioned).locations,block),null);
assert.ok(C.sourceVersion(load(versioned).locations,{...block,sha:'c'.repeat(64)}).changed);
versioned.locations[block.key].recovered=true;
assert.match(C.sourceVersion(load(versioned).locations,block).message,/补表/);
versioned.locations[block.key].sha256='broken';
assert.ok(load(versioned).warning);
for (const [x,y] of [['本研究的研究结果可能提示','结果可能提示'],['This is a study.','It was a review.'],['😊 \nβ','β \n😊'],['one','two'],['','more'],['less','']]) {
  const d=C.diff(x,y);
  assert.equal(d.map(c=>c.old).join(''),x);
  assert.equal(d.map(c=>c.next).join(''),y);
}
console.log('Citation mapping, repeated references, ambiguity and diff reconstruction OK');
