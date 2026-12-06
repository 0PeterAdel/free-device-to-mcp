"""Real browser layout regression: synthetic local dashboard, never a live device."""
import asyncio
from collections import deque
from http.server import HTTPServer
import os
from pathlib import Path
import sys
import threading
import time
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from prototype import free_device_to_mcp as m
from playwright.async_api import async_playwright

OUT=Path(os.environ.get('FREEMCP_VISUAL_OUT','visual-results'))
CASES=[(320,400,1),(360,450,1.25),(480,550,1.5),(620,760,1),(640,420,2),(960,700,1.25),(1280,720,1)]
TABS=['general','access','files','screen','workspaces']

def fixture():
    ids=['a','b','c']
    clients={cid:{'redirect_uris':[uri]} for cid,uri in zip(ids,[m.REDIRECT,'https://claude.ai/api/mcp/auth_callback','https://oauth-redirect.googleusercontent.com/r/demo'])}
    now=time.monotonic()
    state=SimpleNamespace(deadline=float('inf'),audit_lock=threading.Lock(),jobs_lock=threading.Lock(),
        audit=deque([{'id':1,'time':m.stamp(),'provider':'chatgpt','kind':'execution','tool':'request_command',
            'status':'success','command':['fixture','C:/'+('VeryLongFolderName'*20)],
            'stdout':'Long unbroken output: '+('x'*700)+'\nCompleted synthetic task.','exit_code':0,'duration_ms':15}]),
        completed=123,tokens={cid:{'exp':now+600,'client_id':cid} for cid in ids},
        jobs={'a'*24:{'id':'a'*24,'status':'awaiting approval','expires':now+3600,'reason':'Synthetic pending command review','argv':['fixture.exe','C:/'+('LongFolderName'*28)],'cwd':'C:/fixture','workspace_id':'default','timeout_seconds':60,'created':m.stamp()}},
        ui_nonce='synthetic-only',resource='https://'+('very-long-fixture-host-'*2)+'demo.ngrok-free.dev/mcp',
        pair_used=False,local_pair='fixture-only',full_until=0,clients=clients,
        paired_providers=dict(zip(['chatgpt','claude','gemini'],ids)),workspace_owners={},workspaces={})
    return state

async def contained(page,selector):
    info=await page.locator(selector).evaluate("""el => {
        const r=el.getBoundingClientRect();
        return {left:r.left,right:r.right,top:r.top,bottom:r.bottom,w:innerWidth,h:innerHeight}
    }""")
    assert info['left']>=-1 and info['right']<=info['w']+1 and info['top']>=-1 and info['bottom']<=info['h']+1,(selector,info)

async def no_horizontal_overflow(page):
    bounds=await page.evaluate("({width:document.documentElement.clientWidth,scroll:document.documentElement.scrollWidth})")
    assert bounds['scroll']<=bounds['width']+1,bounds
    for selector in ('.terminal #events','.settings-tab-body','.settings-tabs'):
        box=page.locator(selector)
        if await box.is_visible():
            dims=await box.evaluate("el=>({width:el.clientWidth,scroll:el.scrollWidth,overflow:[...el.querySelectorAll('*')].filter(n=>n.getBoundingClientRect().right>el.getBoundingClientRect().right+1).slice(0,8).map(n=>({tag:n.tagName,id:n.id,cls:n.className}))})")
            assert dims['scroll']<=dims['width']+2,(selector,dims)

async def main():
    OUT.mkdir(parents=True,exist_ok=True)
    server=HTTPServer(('127.0.0.1',0),m.Dashboard);server.mcp=fixture()
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    try:
        async with async_playwright() as p:
            browser=await p.chromium.launch()
            for w,h,dpr in CASES:
                for theme in ('light','dark'):
                    context=await browser.new_context(viewport={'width':w,'height':h},device_scale_factor=dpr,color_scheme=theme)
                    page=await context.new_page()
                    errors=[]
                    page.on('pageerror',lambda error:errors.append(str(error)))
                    name=f'{w}x{h}-{dpr}-{theme}'
                    print('CHECK',name,flush=True)
                    await page.goto(f'http://127.0.0.1:{server.server_port}/')
                    await page.wait_for_function("document.getElementById('auth').textContent==='Connected'")
                    await page.locator('#approvals').wait_for(state='visible')
                    assert not await page.locator('.permission-overview').is_visible()
                    assert await page.locator('#session-settings').is_visible()
                    await no_horizontal_overflow(page)
                    preview=await page.locator('#jobs pre').evaluate("el=>({height:el.clientHeight,scroll:el.scrollHeight,overflow:getComputedStyle(el).overflowY,bottom:el.getBoundingClientRect().bottom,next:el.nextElementSibling.getBoundingClientRect().top})")
                    assert preview['bottom']<=preview['next']+1,preview
                    assert preview['scroll']<=preview['height']+1 or preview['overflow'] in ('auto','scroll'),preview
                    for label in ('Approve this command','Reject'):
                        button=page.get_by_role('button',name=label,exact=True)
                        await button.scroll_into_view_if_needed()
                        await contained(page,'#jobs button'+(':first-of-type' if label.startswith('Approve') else ':last-of-type'))
                    await page.evaluate('window.scrollTo(0,0)')
                    await page.screenshot(path=OUT/f'{name}-home.png',full_page=True)
                    await page.locator('#connect-more').click()
                    await no_horizontal_overflow(page)
                    await page.screenshot(path=OUT/f'{name}-connect.png',full_page=True)
                    await page.locator('#session-settings').click()
                    dialog=page.locator('#session-editor')
                    await dialog.wait_for(state='visible')
                    await contained(page,'#session-editor')
                    for tab in TABS:
                        await page.locator('#tab-'+tab).click()
                        await page.locator('#settings-'+tab).wait_for(state='visible')
                        if tab=='files':
                            assert await page.locator('#scope-root').count()==0
                            assert await page.locator('#scope-grant').inner_text()=='Allow full file access'
                            assert await page.locator('#scope-title').inner_text()=='Full local file access'
                        await contained(page,'#session-editor')
                        await contained(page,'#cancel-session')
                        await page.screenshot(path=OUT/f'{name}-{tab}.png')
                        print('  tab',tab,flush=True)
                        await no_horizontal_overflow(page)
                        body=page.locator('.settings-tab-body')
                        await body.evaluate("el=>el.scrollTop=el.scrollHeight")
                        await contained(page,'#cancel-session')
                    await page.keyboard.press('Escape')
                    await dialog.wait_for(state='hidden')
                    assert await page.locator('#session-settings').evaluate('el=>el===document.activeElement'), 'Settings focus was not restored'
                    assert not errors,errors
                    print('PASS',name,flush=True)
                    await context.close()
            # Reproduce the maximized dashboard with few log entries and a
            # remembered unlimited command preference bounded by authorization.
            with server.mcp.jobs_lock:
                server.mcp.jobs.clear()
                server.mcp.full_until=time.monotonic()+28*86400+17*3600
                server.mcp.access_duration=None
            for theme in ('light','dark'):
                context=await browser.new_context(viewport={'width':1591,'height':960},color_scheme=theme)
                page=await context.new_page()
                await page.goto(f'http://127.0.0.1:{server.server_port}/')
                await page.wait_for_function("document.getElementById('access-status').textContent==='Full Access'")
                assert not await page.locator('#approvals').is_visible()
                assert await page.locator('#full-mode').is_disabled()
                assert await page.locator('#full-mode').evaluate("el=>getComputedStyle(el).opacity")== '1'
                detail=await page.locator('#access-detail').inner_text()
                assert 'No timer' in detail and 'authorization/session limit' in detail and '28d' in detail,detail
                canvas=await page.evaluate("""() => ({
                    root:getComputedStyle(document.documentElement).backgroundImage,
                    body:getComputedStyle(document.body).backgroundColor,
                    bodyHeight:document.body.getBoundingClientRect().height,
                    footerBottom:document.querySelector('footer').getBoundingClientRect().bottom,
                    mainWidth:document.querySelector('main').getBoundingClientRect().width,
                    terminalHeight:document.querySelector('.terminal').getBoundingClientRect().height
                })""")
                assert 'gradient' in canvas['root'] and canvas['body']=='rgba(0, 0, 0, 0)',canvas
                assert canvas['bodyHeight']>=959 and canvas['footerBottom']>=920,canvas
                assert canvas['mainWidth']>=1200 and canvas['terminalHeight']>=300,canvas
                await no_horizontal_overflow(page)
                await page.screenshot(path=OUT/f'maximized-{theme}.png')
                await context.close()
            await browser.close()
    finally:server.shutdown();thread.join(3);server.server_close()

if __name__=='__main__':asyncio.run(main())
