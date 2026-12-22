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
for (const [x,y] of [['本研究的研究结果可能提示','结果可能提示'],['This is a study.','It was a review.'],['😊 \nβ','β \n😊'],['one','two'],['','more'],['less','']]) {
  const d=C.diff(x,y);
  assert.equal(d.map(c=>c.old).join(''),x);
  assert.equal(d.map(c=>c.next).join(''),y);
}
console.log('Citation mapping, repeated references, ambiguity and diff reconstruction OK');
