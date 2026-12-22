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


def pick(page,quote,occurrence=0,action='#annotate'):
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
    page.locator(action).click()
    if action=='#annotate':
        assert page.locator('.quote').inner_text()==quote


def check_themes(folder,profile):
    project,final=fixture(folder)
    original=final.read_bytes()
    saved=profile/'theme.txt'
    def palette():
        return p.evaluate("""()=>['body','nav','#documents .active','.translation','.cite.chosen']
            .map(selector=>getComputedStyle(document.querySelector(selector)).backgroundColor)""")
    with launch(folder,profile) as p:
        p.locator('#panel .source').wait_for()
        default=palette()
        p.locator('#search').click()
        p.locator('#query').fill('注意力')
        p.locator('#theme').click()
        p.get_by_role('button',name='墨夜').hover()
        p.wait_for_function("()=>getComputedStyle(document.body).colorScheme==='dark'")
        dark=palette()
        assert all(a!=b for a,b in zip(default,dark))
        p.keyboard.press('Escape')
        p.wait_for_function("()=>!pending.size")
        assert not saved.exists() and palette()==default
        assert p.locator('#query').is_visible() and p.locator('#query').input_value()=='注意力'
        p.locator('#closeFind').click()
        p.locator('#compareAll').click()
        p.locator('#audit .auditFilters').wait_for()
        p.locator('#theme').click()
        p.get_by_role('button',name='梨木').hover()
        p.wait_for_function("()=>document.documentElement.dataset.theme==='pear'")
        p.keyboard.press('Escape')
        assert p.locator('#audit').is_visible() and not saved.exists()
        p.keyboard.press('Escape')
        p.locator('#evidence').click()
        p.locator('#panel .source').wait_for()
        p.locator('#theme').press('Enter')
        p.keyboard.press('ArrowDown')
        p.keyboard.press('Enter')
        p.wait_for_function("()=>!pending.size")
        blue=palette()
        assert blue[0]==blue[2] and blue[1]!=blue[0] and saved.read_text()=='blue'
        p.set_viewport_size({'width':748,'height':500})
        p.locator('#theme').click()
        assert p.evaluate("""()=>{const r=document.querySelector('#themePanel').getBoundingClientRect();
            return r.left>=0&&r.right<=innerWidth&&r.bottom<=innerHeight&&document.body.scrollWidth<=innerWidth}""")
        p.get_by_role('button',name='梨木').click()
        p.wait_for_function("()=>!pending.size")
        assert saved.read_text()=='pear' and palette()[0] not in (blue[0],dark[0])
        p.locator('#paper').evaluate("e=>e.scrollTop=120")
        pick(p,'本研究的研究结果提示')
        review=p.get_by_label('修改意见',exact=True)
        review.fill('未保存的意见')
        y=p.locator('#paper').evaluate('e=>e.scrollTop')
        p.locator('#theme').click()
        p.get_by_role('button',name='墨夜').click()
        p.wait_for_function("()=>!pending.size")
        assert y>0 and p.locator('#paper').evaluate('e=>e.scrollTop')==y
        assert review.input_value()=='未保存的意见' and saved.read_text()=='night'
        assert p.evaluate("String([...CSS.highlights.get('selection')][0])")=='本研究的研究结果提示'
    with launch(folder,profile) as p:
        p.locator('#panel .source').wait_for()
        assert palette()==dark
        p.locator('#theme').click()
        assert p.get_by_role('button',name='墨夜',pressed=True).is_visible()
        p.get_by_role('button',name='青竹').hover()
        p.wait_for_function("()=>document.documentElement.dataset.theme==='bamboo'")
        p.locator('.brand').click()
        assert palette()==dark and p.locator('#themePanel').is_hidden()
    assert saved.read_text()=='night' and final.read_bytes()==original
    assert not list((project/'.yanjian/jobs').glob('*/request.json'))
    print('PASS theme previews, keyboard, Escape in search and audit, narrow window, pending edit and restart')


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
        assert 'EMA · 绘马' in p.title() and 'EMA · 绘马 2.4.0' in p.locator('dialog').inner_text()
        assert p.locator('.brand').inner_text() == 'EMA · 绘马'
        assert p.locator('.brand img').evaluate('img=>img.complete && img.naturalWidth>0 && img.naturalHeight>0')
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


def check_consistency(folder,profile):
    project,final=fixture(folder)
    draft=project/'06_draft/merged.md'
    raw=('# 数据测试\n\n## 摘要\n甲组第8周退课率为18.0%[P042-p1-s2]。\n'
         '## 结果\n甲组第8周退课率为20.0%[P042-p1-s2]。\n'
         '表 2 第8周退课率\n| 组别 | 退课率 |\n| --- | --- |\n'
         '| 甲组 | 24/120（25.0%）[P042-p1-s2] |\n注：按人数计算。\n\n'
         '学习时长为 30 min。学习时长为 0.5 h。\n另一个检验 P = 1.2。🚲未勾选的材料。\n')
    draft.write_text(raw,encoding='utf-8')
    old=raw.replace('[P042-p1-s2]','[1]').replace('\n','\r\n').replace('结果\r\n','结果\n').encode('utf-8-sig')
    final.write_bytes(old)
    source=project/'02_clean_md/P042_reading.md'
    with launch(folder,profile) as p:
        def click(name):
            p.get_by_role('button',name=name,exact=True).last.click()
        p.locator('#panel .source').wait_for()
        click('手动填写')
        p.get_by_label('中文译文').fill('受试者为成年人。')
        click('保存译文')
        p.get_by_text('受试者为成年人。',exact=True).wait_for()
        pick(p,'25.0%',action='#comparePick')
        p.locator('#panel .auditSource .text').wait_for()
        assert '算术冲突' in p.locator('.auditReason').inner_text()
        assert '20%' in p.locator('.auditReason').inner_text()
        assert p.locator('.auditPositions button').count()==3
        p.locator('#compareAll').click()
        p.locator('.auditMatrix .chosen').wait_for()
        assert p.locator('.auditFilters .on').inner_text()=='需核对 2'
        assert p.locator('.auditMatrix tbody tr').count()==2
        assert p.locator('.auditMatrix .chosen').inner_text()=='24/120（25.0%）'
        p.locator('.auditFilters button').filter(has_text='需核对').click()
        click('展开译文')
        click('记录判断')
        p.get_by_label('作者判断').select_option('需更正')
        p.get_by_label('依据或待补材料').fill('核对原始计数后决定。')
        click('保存判断')
        click('复核材料')
        p.locator('.materials input').first.check()
        p.locator('.materials input').nth(2).check()
        click('预览任务')
        payload=json.loads(p.locator('dialog pre').inner_text())
        assert len(payload['evidence'])==2 and '20.0%' not in str(payload)
        assert '未勾选' not in str(payload) and 'adults' not in str(payload)
        assert set(payload)=={'issue','kind','question','evidence'}
        assert not list((project/'.yanjian/jobs').glob('check-*/request.json'))
        click('生成只读任务')
        p.get_by_text('只读复核任务已生成',exact=True).wait_for()
        request,=(project/'.yanjian/jobs').glob('check-*/request.json')
        assert json.loads(request.read_text('utf-8'))==payload
        click('稍后处理')
        p.screenshot(path=TEMP/'matrix.png')
        click('逐条')
        assert '25.0%' in p.locator('.auditPositions .chosen').inner_text()
        assert '需更正' in p.locator('.auditNotes').inner_text()
        assert '需核对' in p.locator('.auditFilters .on').inner_text()
        p.get_by_text('受试者为成年人。',exact=True).wait_for()
        click('复核材料 · 2')
        p.locator('dialog[open] .materials').wait_for()
        assert p.locator('.materials input:checked').count()==2
        assert p.locator('.materials input').evaluate_all('boxes=>boxes.map(b=>b.checked)')==[True,False,True,False]
        click('返回')
        res=request.with_name('assessment.json')
        answer={'issue':payload['issue'],'evidence':['E1','E2'],'explanation':'仅供人工判断。','gaps':'缺原始记录。'}
        for bad,why in [({'path':'final.md'},'字段不符'),({'issue':'unknown'},'编号不匹配'),({'evidence':['E3']},'未授权')]:
            res.write_text(json.dumps({**answer,**bad}),encoding='utf-8')
            click('读取复核')
            p.locator('dialog[open]').wait_for()
            assert why in p.locator('dialog').inner_text()
            click('知道了')
        res.write_text(json.dumps(answer),encoding='utf-8')
        click('读取复核')
        p.get_by_text('仅供人工判断。',exact=True).wait_for()
        p.screenshot(path=TEMP/'single.png')
        click('下一项')
        assert 'P 值' in p.locator('.auditBottom').inner_text()
        assert not p.locator('.auditNotes').inner_text().strip()
        click('下一项')
        assert '25.0%' in p.locator('.auditPositions .chosen').inner_text()
        click('返回正文')
        assert '需更正' in p.locator('#panel .auditNotes').inner_text()
        assert p.evaluate("String([...CSS.highlights.get('metric')][0])")=='24/120（25.0%）'
        p.screenshot(path=TEMP/'side.png')
        pick(p,'30 min',action='#comparePick')
        p.locator('#compareAll').click()
        p.locator('#audit .auditFilters').wait_for()
        assert '全部' in p.locator('.auditFilters .on').inner_text()
        assert '数值相容' in p.locator('.auditReason').inner_text()
        click('调整分组')
        click('确认分组')
        assert p.locator('.auditPositions button').count()==1
        click('调整分组')
        opt=p.locator('dialog option').filter(has_text='0.5 h').first
        p.get_by_label('目标指标').select_option(opt.get_attribute('value'))
        click('确认分组')
        assert p.locator('.auditPositions button').count()==2
        click('矩阵')
        p.get_by_label('筛选核对项').fill('P042')
        p.get_by_label('筛选核对项').press('Enter')
        assert p.locator('.auditMatrix tbody tr').count()==1
        click('逐条')
        assert p.get_by_label('筛选核对项').input_value()=='p042'
        click('清除')
        click('矩阵')
        p.locator('.auditMatrix button').filter(has_text='25.0%').click()
        source.write_bytes(source.read_bytes().replace(b'80 adults',b'85 adults'))
        click('逐条')
        p.get_by_text('The study included 85 adults.',exact=True).wait_for()
        assert not p.locator('.auditNotes').inner_text().strip()
        assert old==final.read_bytes()
        final.write_bytes(old+b'\r\nextra')
        click('记录判断')
        p.get_by_label('依据或待补材料').fill('必须拦截')
        click('保存判断')
        p.get_by_text('操作未完成',exact=True).wait_for()
        assert '稿件已变动' in p.locator('dialog').inner_text()
        click('知道了')
        p.keyboard.press('F5')
        p.locator('#panel .source').wait_for()
        p.locator('#compareAll').click()
        click('范围与复验')
        assert '疑点仍在' in p.locator('dialog').inner_text()
        click('返回')
        assert final.read_bytes()==old+b'\r\nextra'
        print('PASS real scan, navigation, both layouts, filtered progress, source invalidation, scoped assessment, no edits')
    with launch(folder,profile) as p:
        p.locator('#compareAll').click()
        p.locator('.auditPage.single').wait_for()
        assert p.locator('.auditFilters .on').inner_text()=='需核对 2'
        assert p.locator('.auditInfo [aria-label="复制本次判断记录"]').inner_text()=='已记录 0 项'
        assert not p.locator('.auditNotes').inner_text().strip()
        print('PASS only layout restored in new process')


def check_quiet_scan(folder,profile):
    project,final=fixture(folder)
    text=('# 例稿\n随访 18–40.5 months，达标率 70%–90% [1, 2]。\n'
          '随访 18–40.5 months。时长 30 min。时长 0.5 h。\n'
          '加权比例 3/10 [55%]。另有 1/3（33.3%）。\n')
    final.write_text(text,encoding='utf-8')
    original=final.read_bytes()
    with launch(folder,profile) as p:
        p.locator('#compare').click()
        p.get_by_text('未发现需核对的数值疑点',exact=True).wait_for()
        assert not p.locator('#panel .auditQuote, #actions button').count()
        p.locator('#compareAll').click()
        p.locator('#audit .auditFilters').wait_for()
        assert p.locator('.auditFilters .on').inner_text()=='需核对 0'
        assert not p.locator('#audit .auditMatrix, #audit .auditBottom, #audit .pager').count()
        p.screenshot(path=TEMP/'quiet.png')
        p.get_by_label('筛选核对项').fill('70%')
        p.get_by_label('筛选核对项').press('Enter')
        assert p.locator('.auditText mark').inner_text()=='70%–90%'
        assert not p.locator('.pager').count()
        p.get_by_role('button',name='清除',exact=True).click()
        p.locator('#audit .empty').wait_for()
        p.get_by_role('button',name='浏览全部摘录',exact=True).click()
        assert p.locator('.auditFilters .on').inner_text()=='全部摘录'
        p.get_by_role('button',name='需核对 0',exact=True).click()
        p.keyboard.press('Escape')
        assert not p.evaluate("CSS.highlights.has('metric')")
        pick(p,'40.5',occurrence=1,action='#comparePick')
        p.locator('#panel .auditQuote').wait_for()
        assert p.locator('#panel .auditText mark').inner_text()=='18–40.5 months'
        assert p.locator('#panel .pager span').inner_text()=='2 / 2'
        assert p.evaluate("String([...CSS.highlights.get('metric')][0])")=='18–40.5 months'
        p.get_by_role('button',name='返回疑点',exact=True).click()
        assert not p.locator('#panel .auditQuote, #actions button').count()
        assert not p.evaluate("CSS.highlights.has('metric')")
    assert original==final.read_bytes() and not list((project/'.yanjian/jobs').glob('*/request.json'))
    print('PASS no default busywork, full index search, range selection, return to empty review')


def check_citation_map(folder,profile):
    project,original=fixture(folder)
    draft=project/'06_draft/en/merged.md'
    draft.parent.mkdir()
    draft.write_text('# Second manuscript\n\n🚲 Repeated [P042-p4-s7]. Repeated [P042-p1-s2].\n',encoding='utf-8')
    source=project/'02_clean_md/P042_reading.md'
    initial=source.read_text('utf-8').replace('The design','Second line 🚲\nThe design')
    source.write_bytes(initial.replace('\n','\r\n').encode('utf-8-sig'))
    renderer=Path(os.environ.get('KINAX_SCRIPTS',ROOT.parent/'skills/kinax/scripts'))/'render_citations.py'
    for style in ('numeric','apa'):
        output=project/f'07_final/{style}.md'
        subprocess.run([sys.executable,'-I','-B','-X','utf8',renderer,project,'--input',draft,
                        '--output',output,'--style',style,'--no-update-meta'],check=True)
    draft.unlink()  # The rendered copies retain their own bindings without this draft.
    source.write_bytes(('\n\n'+initial).encode())
    with launch(project/'07_final/numeric.md',profile) as p:
        p.locator('#panel .source').wait_for()
        assert p.locator('.cite.mapped').count()==2
        assert 'does not establish causality' in p.locator('.source .text').inner_text()
        assert not p.locator('#panel .warn').count()
        p.locator('.cite').nth(1).click()
        p.get_by_text('The study included 80 adults.',exact=True).wait_for()
        assert p.locator('#panel .chips button').all_inner_texts()==['P042-p1-s2']
        p.locator('[data-file="07_final/apa.md"]').click()
        p.locator('#panel .source').wait_for()
        assert p.locator('.cite.mapped').all_inner_texts()==['(Lee et al., 2025)']*2
        assert 'does not establish causality' in p.locator('.source .text').inner_text()
        source.write_text(initial.replace('80 adults','18 adults'),encoding='utf-8')
        p.locator('.cite').nth(1).click()
        p.locator('#panel .warn').filter(has_text='原段内容已变').wait_for()
        assert '18 adults' in p.locator('.source .text').inner_text()
        assert not p.locator('.translation').count()
        p.get_by_role('button',name='准备本稿缺失译文').click()
        p.get_by_text('已打包 1 段待译原文',exact=True).wait_for()
        task,=(project/'.yanjian/jobs').glob('zh-*/request.json')
        assert [x['key'] for x in json.loads(task.read_bytes())['items']]==['P042-p4-s7']
        p.get_by_role('button',name='稍后处理').click()
        p.locator('.cite').first.click()
        p.locator('.translation').wait_for()
        assert not p.locator('#panel .warn').count()
        source.write_text(initial,encoding='utf-8')
        p.locator(f'[data-file="07_final/{original.name}"]').click()
        p.locator('.cite.exact').first.wait_for()
        assert p.locator('.cite.exact').count()==2
        numeric=project/'07_final/numeric.md'
        numeric.write_bytes(b'Edit\n'+numeric.read_bytes())
        p.locator('[data-file="07_final/numeric.md"]').click()
        p.locator('#panel .warn').filter(has_text='版本不符').wait_for()
        assert p.locator('.cite.paper').count()==2
        assert not p.locator('#panel .source,#actions button').count()
    print('PASS real numeric and APA maps, UTF-16, independent manuscripts, missing draft, stale copy')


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
        check_themes(temp/'themes',temp)
        check_review(temp/'workspace',temp)
        check_consistency(temp/'audit',temp)
        check_quiet_scan(temp/'quiet',temp)
        check_citation_map(temp/'maps',temp)
        if os.environ.get('EMA_V1_EXE'):
            upgrade=Path(tempfile.mkdtemp(prefix='yanjian-test-',dir=TEMP))
            check_upgrade(upgrade/'workspace',upgrade,Path(os.environ['EMA_V1_EXE']))
