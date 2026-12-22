"""Exercise the built Windows EXE and real local files via test-only WebView2 CDP."""
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
EXE = Path(os.environ.get('EMA_TEST_EXE', ROOT/'dist/EMA.exe'))
TEMP = Path(os.environ.get("EMA_TEST_DIR", ROOT/'dist'))
TEMP.mkdir(parents=True,exist_ok=True)


@contextmanager
def launch(folder, profile, exe=EXE):
    with socket.socket() as s:
        s.bind(('127.0.0.1',0))
        port=s.getsockname()[1]
    process=subprocess.Popen([exe,'--test',profile,str(port),folder])
    errors=[]
    try:
        with sync_playwright() as pw:
            deadline=time.monotonic()+50
            while True:
                try:
                    with socket.create_connection(('127.0.0.1',port),.2):
                        break
                except OSError:
                    if process.poll() is not None or time.monotonic()>deadline:
                        raise
                    time.sleep(.23)
            browser=pw.chromium.connect_over_cdp('http://127.0.0.1:'+str(port),timeout=8000)
            ctx=browser.contexts[0]
            page=ctx.pages[0] if ctx.pages else ctx.wait_for_event('page')
            page.on('pageerror',lambda e: errors.append(str(e)))
            page.set_default_timeout(7500)
            try:
                page.locator('.cite,dialog[open],.empty').first.wait_for(timeout=18000)
                if page.locator('dialog[open]').count():
                    raise RuntimeError(page.locator('dialog').inner_text())
                yield page
                assert not errors,errors
            except Exception:
                print('url:',page.url, 'JS errors:',errors)
                print('modal:',page.locator('dialog').text_content()[:600] if page.locator('dialog').count() else '')
                print('panel:',page.locator('#panel').inner_text()[:350] if page.locator('#panel').count() else '')
                page.screenshot(path=TEMP/'failure.png')
                raise
    finally:
        process.terminate()
        process.wait(timeout=12)


def check_workspace(folder,profile):
    with launch(folder,profile) as page:
        opts=page.locator('#topics option').all_text_contents()
        print('Discovered projects:',len(opts))
        page.locator('#panel .source').wait_for()
        page.screenshot(path=TEMP/'workspace.png')
        for i,topic in enumerate(opts):
            if i:
                page.locator('#topics').select_option(topic)
            page.locator('#documents button,article .empty').first.wait_for()
            if page.locator('[data-file="07_final/final.md"]').count()==0:continue
            page.locator('#panel .source').wait_for()
            print(i+1,'final refs:',page.locator('.cite').count(),'first source:',page.locator('.location').first.inner_text())
            assert page.locator('.source .text').first.inner_text()
            if page.locator('.cite').count()>1:
                page.locator('.cite').nth(1).click()
                page.locator('#panel .source').wait_for()
            for b in page.locator('#documents [data-file$=".tex"]').all():
                if not b.get_attribute('data-file').startswith(('08_pdf/','07_final/')):continue
                b.click()
                page.locator('#panel .source').wait_for()
                print('   TeX refs:',page.locator('.cite').count(),'first source:',page.locator('.location').first.inner_text())
                page.screenshot(path=TEMP/f'tex-{i}.png')


def fixture(folder):
    project=folder/'论文审阅样本'
    for name in ['02_clean_md','06_draft','07_final','08_pdf']:
        (project/name).mkdir(parents=True,exist_ok=True)
    papers={'P042':{'short_author':'Lee et al.', 'year':'2025', 'title':'Reading studies with care','venue':'Example journal'}}
    (project/'meta.json').write_text(json.dumps({'papers':papers}),encoding='utf-8')
    (project/'AGENTS.md').write_text('术语：CI = 置信区间\n隐私: other context\n',encoding='utf-8')
    (project/'02_clean_md/P042_reading.md').write_text('# Overview\n\nThe study included 80 adults. [P042-p1-s2]\n\n## Discussion\n\nThe design does not establish causality. [P042-p4-s7]\n',encoding='utf-8')
    draft='# 睡眠与日间注意力的关联\n\n## 1 研究背景\n\n隐私段落 🚲。重复内容。\n\n## 2 研究结果\n\n本研究的研究结果提示，睡眠与注意力可能相关，纳入 80 人（P = 0.05）[P042-p1-s2]。\n\n本项研究还需复核。\n\n## 3 讨论\n\n该设计无法证实因果关系[P042-p4-s7]。\n\n重复内容。\n'
    (project/'06_draft/merged.md').write_text(draft,encoding='utf-8')
    final=draft.replace('[P042-p1-s2]','[1]').replace('[P042-p4-s7]','[1]')+'\n## 参考文献\n\n[1] Lee et al. (2025). Reading studies with care.'
    target=project/'07_final/final.md'
    target.write_bytes(final.replace('\n','\r\n').replace('讨论\r\n','讨论\n').encode('utf-8-sig'))
    tex=r'''\documentclass[UTF8]{ctexart}
\begin{document}
\section{研究结果}
本研究的研究结果提示，睡眠与注意力可能相关，纳入 80 人（P = 0.05）\textsuperscript{[1]}。
\section{讨论}
该设计无法证实因果关系\textsuperscript{[1]}。
\end{document}
'''
    (project/'08_pdf/main.tex').write_text(tex,encoding='utf-8')
    return project,target


def pick(page,quote,occurrence=0):
    page.evaluate('''([q,k])=>{
      const nodes=[], w=document.createTreeWalker(document.getElementById('article'), NodeFilter.SHOW_TEXT);
      while(w.nextNode()) nodes.push(w.currentNode);
      const all=nodes.map(n=>n.data).join('');
      let i=-1;
      for(let n=0;n<=k;n++)i=all.indexOf(q,i+1);
      if(i<0)throw Error("selection not in view");
      const find=(off,last)=>{for(const n of nodes){if(off<n.length || last&&off===n.length)return [n,off];off-=n.length;}throw Error("offset");};
      const range=document.createRange();range.setStart(...find(i,false));range.setEnd(...find(i+q.length,true));
      const s=getSelection();s.removeAllRanges();s.addRange(range);
      document.getElementById("article").dispatchEvent(new PointerEvent("pointerup",{bubbles:true}));
    }''',[quote,occurrence])
    page.locator('#annotate').click()
    assert page.locator('.quote').inner_text()==quote


def check_review(folder,profile):
    project,final=fixture(folder)
    old=final.read_bytes()
    tex=project/'08_pdf/main.tex'
    texold=tex.read_bytes()
    with launch(folder,profile) as p:
        def click(text):
            p.get_by_role('button',name=text,exact=True).last.click()
        def ask(name):
            p.get_by_label('修改意见',exact=True).fill(name)
            click('保存批注')
            p.get_by_text('批注已保存',exact=True).wait_for()
            click('稍后处理')
            return next(path for path in (project/'.yanjian/jobs').glob('*/request.json') if json.loads(path.read_text('utf-8'))['note']==name)
        def bridge(op,**args):
            return p.evaluate('([op,args])=>call(op,args)',[op,args])
        def error(op,phrase,**args):
            msg=p.evaluate('async ([op,args])=>{try{await call(op,args);return ""}catch(e){return e.message}}',[op,args])
            assert phrase in msg,(phrase,msg)
        p.locator('#panel .source').wait_for()
        assert '80 adults' in p.locator('.source .text').inner_text()
        p.locator('.cite').nth(1).click()
        p.get_by_text('The design does not establish causality.',exact=True).wait_for()
        click('准备本稿缺失译文')
        p.get_by_text('已打包 2 段待译原文',exact=True).wait_for()
        req=next((project/'.yanjian/jobs').glob('zh-*/request.json'))
        items=json.loads(req.read_text('utf-8'))['items']
        assert len(items)==2
        out=project/items[1]['output'];out.parent.mkdir(parents=True)
        out.write_text('该研究设计无法确立因果关系。',encoding='utf-8')
        click('稍后处理')
        p.locator('#reload').click()
        p.get_by_text('该研究设计无法确立因果关系。',exact=True).wait_for()
        p.screenshot(path=TEMP/'evidence.png')
        click('放大')
        assert 'The design does not establish causality.' in p.locator('dialog .pair').inner_text()
        assert '该研究设计无法确立因果关系。' in p.locator('dialog .pair').inner_text()
        click('返回')
        click('编辑')
        p.get_by_label('中文译文').fill('该设计无法确立因果关系。')
        click('保存译文')
        p.get_by_text('该设计无法确立因果关系。',exact=True).wait_for()
        assert out.read_text('utf-8')=='该设计无法确立因果关系。'
        source=project/'02_clean_md/P042_reading.md'
        raw=source.read_bytes()
        source.write_bytes(raw.replace(b'causality',b'a claim'))
        p.locator('#reload').click()
        p.get_by_text('The design does not establish a claim.',exact=True).wait_for()
        assert not p.locator('.translation .text').count()
        source.write_bytes(raw)
        p.locator('#about').click()
        assert '段小段' in p.locator('dialog').inner_text()
        assert 'EMA · 绘马' in p.title() and 'EMA · 绘马 2.0.0' in p.locator('dialog').inner_text()
        assert p.locator('.brand').inner_text() == 'EMA · 绘马'
        click('第三方许可')
        p.get_by_text('Microsoft WebView2',exact=True).wait_for()
        assert 'Copyright' in p.locator('dialog').inner_text()
        p.locator('#close').click()
        print('PASS source mapping, batch translation, stale translation invalidation, about and licenses')
        quote='本研究的研究结果提示，睡眠与注意力可能相关，纳入 80 人（P = 0.05）[1]'
        pick(p,quote)
        p.get_by_label('审稿意见编号（可选）').fill('R2-3')
        p.get_by_text('所在段与前后各一段',exact=True).click()
        p.get_by_text('课题术语与缩写',exact=True).click()
        req=ask('压缩冗余，保留结论强度及引文')
        payload=json.loads(req.read_text('utf-8'))
        assert payload['selection']==quote and payload['reviewer']=='R2-3'
        assert '隐私' not in str(payload) and set(payload['context'])=={'glossary','evidence'}
        assert payload['context']['evidence']=={'P042-p1-s2':'The study included 80 adults.'}
        assert old==final.read_bytes()
        r1=req.parent.name
        error('create','覆盖',quote=quote,note='重叠',start=bridge('notes')['rows'][0]['start'])
        error('load','列表',file='../secret.md')
        for oldpart,newpart in [('80','81'),('0.05','0.5'),('[1]','[2]'),('P =','P <')]:
            change=quote.replace(oldpart,newpart)
            assert bridge('preview',id=r1,text=change)['block']
            error('apply','变动',id=r1,text=change,confirmed=True)
        risky=quote.replace('可能相关','有因果关系')
        assert bridge('preview',id=r1,text=risky)['warning']
        error('apply','确认',id=r1,text=risky)
        assert old==final.read_bytes()
        pick(p,'重复内容。',1)
        second=ask('只处理第二处同文')
        reply=quote.replace('本研究的研究结果','结果').replace('纳入','共纳入')
        req.with_name('proposal.txt').write_text(reply+'\n',encoding='utf-8')
        second.with_name('proposal.txt').write_text('末处重复内容。',encoding='utf-8')
        p.locator('#reload').click()
        p.locator('button.note').filter(has_text='R2-3').click()
        p.locator('#panel .ok').wait_for()
        assert p.locator('.change').count()==2
        p.locator('.change input').last.uncheck()
        p.locator('#panel .ok').wait_for()
        p.screenshot(path=TEMP/'review.png')
        click('写入选区')
        assert old==final.read_bytes()
        click('确认写入')
        p.get_by_text('撤销本次写入',exact=True).wait_for()
        expected=old.replace('本研究的研究结果'.encode(),'结果'.encode())
        assert final.read_bytes()==expected
        print('PASS context scope, overlap refusal, number/citation and language checks, partial acceptance, mixed EOL + BOM outside range')
        click('所有批注')
        p.locator('button.note').filter(has_text='第二处同文').click()
        p.locator('#panel .ok').wait_for()
        click('写入选区')
        click('确认写入')
        p.get_by_text('撤销本次写入',exact=True).wait_for()
        offset=expected.rfind('重复内容。'.encode())
        assert final.read_bytes()==expected[:offset]+'末处'.encode()+expected[offset:]
        for after in [expected,old]:
            if after==old:
                click('所有批注')
                p.locator('button.note').filter(has_text='R2-3').click()
            click('撤销本次写入')
            click('确认撤销')
            p.get_by_text('已撤销',exact=True).wait_for()
            assert final.read_bytes()==after
        pick(p,'本项研究还需复核。')
        ask('再复核')
        click('重提')
        newer=ask('再复核并精简')
        final.write_bytes(old+b'\r\nexternal')
        error('apply','变动',id=newer.parent.name,text='仍需复核。')
        assert final.read_bytes()==old+b'\r\nexternal'
        p.locator('#reload').click()
        p.get_by_text('版本冲突',exact=True).click()
        click('驳回')
        p.get_by_text('已驳回',exact=True).wait_for()
        print('PASS duplicate location, multi-note rebasing, two exact undos, external conflict, resubmission and rejection')
        p.locator('[data-file="08_pdf/main.tex"]').click()
        p.locator('#evidence').click()
        p.locator('#panel .source').wait_for()
        pick(p,'本研究的研究结果提示')
        texnote=ask('TeX 局部修订')
        assert bridge('preview',id=texnote.parent.name,text=r'\input{evil}提示')['block']
        p.get_by_text('手动填写或粘贴建议').click()
        p.get_by_label('替换文字').fill('结果提示')
        p.locator('#panel .ok').wait_for()
        click('写入选区')
        click('确认写入')
        p.get_by_text('撤销本次写入',exact=True).wait_for()
        assert tex.read_bytes()==texold.replace('本研究的研究结果'.encode(),'结果'.encode())
        assert final.read_bytes()==old+b'\r\nexternal'
        click('编译预览')
        p.locator('dialog[open]').wait_for(timeout=125000)
        assert '预览已生成' in p.locator('#dialogTitle').inner_text(),p.locator('dialog').inner_text()
        pdf=Path(p.locator('dialog pre').inner_text())
        assert pdf.read_bytes().startswith(b'%PDF-')
        import pymupdf
        with pymupdf.open(pdf) as doc:
            content=doc[0].get_text().replace(' ','')
            assert '结果提示' in content and '本研究的研究' not in content
        assert list(tex.parent.iterdir())==[tex]
        print('PASS TeX command protection, local edit, XeLaTeX two-pass actual PDF and text')
    with launch(folder,profile) as p:
        p.locator('#comments').click()
        p.get_by_text('已驳回',exact=True).wait_for()
        p.locator('[data-file="08_pdf/main.tex"]').click()
        p.locator('.note').filter(has_text='TeX 局部修订').click()
        p.get_by_text('撤销本次写入',exact=True).wait_for()
        print('PASS persistence across Windows processes')


def check_upgrade(folder,profile,legacy):
    project,final=fixture(folder)
    original=final.read_bytes()
    with launch(folder,profile,legacy) as p:
        p.locator('#panel .source').wait_for()
        pick(p,'本项研究还需复核。')
        p.get_by_label('修改意见',exact=True).fill('核对措辞')
        p.get_by_role('button',name='保存批注',exact=True).click()
        p.get_by_text('批注已保存',exact=True).wait_for()
        request,=(project/'.yanjian/jobs').glob('*/request.json')
        request.with_name('proposal.txt').write_text('本研究仍需复核。',encoding='utf-8')
    with launch(folder,profile) as p:
        p.locator('#comments').click()
        p.locator('button.note').filter(has_text='核对措辞').click()
        for name in ['写入选区','确认写入','撤销本次写入','确认撤销']:
            p.get_by_role('button',name=name,exact=True).click()
            if name=='确认写入':
                p.get_by_text('撤销本次写入',exact=True).wait_for()
                assert final.read_bytes()==original.replace('本项研究还需复核。'.encode(),'本研究仍需复核。'.encode())
        p.get_by_text('已撤销',exact=True).wait_for()
        assert final.read_bytes()==original
        print('PASS v1 pending edit opened, applied and undone in EMA')


if __name__=='__main__':
    temp=Path(tempfile.mkdtemp(prefix='yanjian-test-',dir=TEMP))
    print('Test profile:',temp,flush=True)
    if len(sys.argv)>1:
        check_workspace(Path(sys.argv[1]).resolve(),temp)
    else:
        check_review(temp/'workspace',temp)
        if os.environ.get('EMA_V1_EXE'):
            upgrade=Path(tempfile.mkdtemp(prefix='yanjian-test-',dir=TEMP))
            check_upgrade(upgrade/'workspace',upgrade,Path(os.environ['EMA_V1_EXE']))
