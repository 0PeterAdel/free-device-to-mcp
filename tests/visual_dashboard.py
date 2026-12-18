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
from desktop_app import CONTROL_SCRIPT, offline_html
from playwright.async_api import async_playwright, expect

OUT=Path(os.environ.get('FREEMCP_VISUAL_OUT','visual-results'))
CASES=[(320,400,1),(360,450,1.25),(480,550,1.5),(620,760,1),(640,420,2),(768,500,1),(960,700,1.25),(1280,720,1),(1440,900,1),(1920,1080,1)]
RESIZES=[(320,300),(280,240),(360,480),(640,340),(1024,500),(1920,1080),(620,760)]
TABS=['general','access','files','screen','workspaces']

async def wait_for_native_message(page):
    # Poll from Python rather than using string evaluation in the page's
    # main world, which is intentionally disallowed by the production CSP.
    deadline=time.monotonic()+30
    while time.monotonic()<deadline:
        if await page.evaluate('() => nativeMessages.length')==1:
            return
        await asyncio.sleep(.05)
    raise AssertionError('Expected one native message before deadline')

def fixture():
    ids=['a','b','c']
    clients={cid:{'redirect_uris':[uri]} for cid,uri in zip(ids,[m.REDIRECT,'https://claude.ai/api/mcp/auth_callback','https://oauth-redirect.googleusercontent.com/r/demo'])}
    now=time.monotonic()
    state=SimpleNamespace(deadline=float('inf'),audit_lock=threading.Lock(),jobs_lock=threading.Lock(),
        audit=deque([{'id':1,'time':m.stamp(),'provider':'chatgpt','kind':'execution','tool':'request_command',
            'status':'success','command':['fixture','C:/'+('VeryLongFolderName'*20)],
            'stdout':'Long unbroken output: '+('x'*700)+'\nCompleted synthetic task.','exit_code':0,'duration_ms':15},
            {'id':2,'time':m.stamp(),'provider':'claude','kind':'execution','tool':'request_command','status':'failed','command':['fixture-two'],'stderr':'Synthetic error','exit_code':1,'duration_ms':12},
            {'id':3,'time':m.stamp(),'provider':'gemini','kind':'auth','status':'connected','detail':'Synthetic OAuth event'}]),
        completed=123,tokens={cid:{'exp':now+600,'client_id':cid} for cid in ids},
        jobs={'a'*24:{'id':'a'*24,'status':'awaiting approval','expires':now+3600,'reason':'Synthetic pending command review','argv':['fixture.exe','C:/'+('LongFolderName'*28)],'cwd':'C:/fixture','workspace_id':'default','timeout_seconds':60,'created':m.stamp()}},
        ui_nonce='synthetic-only',resource='https://'+('very-long-fixture-host-'*2)+'demo.ngrok-free.dev/mcp',
        pair_used=False,local_pair='fixture-only',full_until=0,clients=clients,
        paired_providers=dict(zip(['chatgpt','claude','gemini'],ids)),workspace_owners={'default':'a'},workspaces={'default':{'id':'default','name':'ChatGPT','provider':'chatgpt','created':m.stamp()}})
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

async def modal_resize(page,dialog_id):
    modal=page.locator('#'+dialog_id)
    await modal.wait_for(state='visible')
    for w,h in RESIZES:
        await page.set_viewport_size({'width':w,'height':h})
        await contained(page,'#'+dialog_id)
        await no_horizontal_overflow(page)
        for button in await modal.locator('.glass-action-actions button').all():
            await button.scroll_into_view_if_needed()
            assert await button.is_visible()
            rect=await button.bounding_box()
            assert rect and rect['x']>=-1 and rect['x']+rect['width']<=w+1 and rect['y']>=-1 and rect['y']+rect['height']<=h+1,(w,h,rect)
    await page.set_viewport_size({'width':620,'height':760})


async def dashboard_dialog_checks(browser,url,theme):
    context=await browser.new_context(viewport={'width':620,'height':760},color_scheme=theme)
    page=await context.new_page()
    errors=[];requests=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    # Never execute real commands or change actual permissions.
    async def mock_approval(route):
        requests.append(route.request.post_data_json)
        await route.fulfill(status=204,body='')
    await page.route('**/decision',mock_approval)
    await page.goto(url)
    await expect(page.locator('#auth')).to_have_text('Connected',timeout=30000)
    approve=page.get_by_role('button',name='Approve this command',exact=True)
    await approve.focus();await approve.click()
    modal=page.locator('#dashboard-action-dialog')
    await modal.wait_for(state='visible')
    assert await modal.get_by_role('button',name='Cancel',exact=True).evaluate('el=>el===document.activeElement')
    await modal_resize(page,'dashboard-action-dialog')
    await page.screenshot(path=OUT/f'dialog-command-{theme}.png')
    # A scripted click may not approve a local action.
    await modal.locator('.glass-action-accept').evaluate('el=>el.click()')
    assert await modal.is_visible() and not requests
    await modal.get_by_role('button',name='Cancel',exact=True).click()
    await modal.wait_for(state='hidden')
    assert not requests
    await approve.focus();await approve.click()
    await modal.wait_for(state='visible')
    await page.keyboard.press('Escape')
    await modal.wait_for(state='hidden')
    assert not requests
    assert await approve.evaluate('el=>el===document.activeElement')
    await approve.click()
    async with page.expect_response('**/decision'):
        await modal.get_by_role('button',name='Run command').click()
    await modal.wait_for(state='hidden')
    assert requests==[{'id':'a'*24,'decision':'approve'}],requests
    # Settings stays open when a nested confirmation is dismissed.
    await page.locator('#session-settings').click()
    await page.locator('#tab-files').click()
    await expect(page.locator('#scope-workspace')).to_have_value('default',timeout=30000)
    await page.locator('#scope-grant').click()
    await modal.wait_for(state='visible')
    await modal.get_by_role('button',name='Cancel',exact=True).click()
    assert await page.locator('#session-editor').is_visible()
    await page.keyboard.press('Escape')
    assert not errors,errors
    await context.close()


async def native_dialog_checks(browser,theme):
    # Mock only the isolated host message sink; no service operations run.
    context=await browser.new_context(viewport={'width':620,'height':760},color_scheme=theme)
    page=await context.new_page()
    await page.set_content(offline_html())
    await page.evaluate("window.nativeMessages=[];window.webkit={messageHandlers:{freemcpService:{postMessage:v=>nativeMessages.push(v)}}}")
    await page.evaluate(CONTROL_SCRIPT)
    await page.evaluate("""window.freemcpDesktopUpdateState({status:'available',message:'Update available',current:'a'.repeat(40),target:'b'.repeat(40)},false)""")
    update=page.get_by_role('button',name='Update & Restart',exact=True).filter(visible=True)
    await update.click()
    modal=page.locator('#desktop-action-dialog')
    await modal.wait_for(state='visible')
    assert await modal.get_by_role('button',name='Cancel',exact=True).evaluate('el=>el===document.activeElement')
    await modal_resize(page,'desktop-action-dialog')
    await page.screenshot(path=OUT/f'dialog-update-{theme}.png')
    await modal.get_by_role('button',name='Cancel',exact=True).click()
    assert await page.evaluate('nativeMessages')==[]
    await update.click()
    await page.evaluate("""window.freemcpDesktopUpdateState({status:'available',message:'New update available',current:'a'.repeat(40),target:'c'.repeat(40)},false)""")
    await modal.get_by_role('button',name='Update & restart',exact=True).click()
    assert await page.evaluate('nativeMessages')==[]
    await update.click()
    await modal.get_by_role('button',name='Update & restart',exact=True).click()
    await wait_for_native_message(page)
    assert await page.evaluate('nativeMessages')==['apply-update:'+'a'*40+':'+'c'*40]
    await context.close()


async def liquid_glass_checks(browser,url):
    # The light material must respond to explicit choice as well as system
    # theme, and retain readable foregrounds with a non-opaque surface.
    context=await browser.new_context(viewport={'width':1200,'height':800},color_scheme='dark')
    page=await context.new_page()
    await page.goto(url)
    await expect(page.locator('#auth')).to_have_text('Connected',timeout=30000)
    async def material():
        return await page.evaluate("""() => {
            const panel=document.querySelector('.access-panel'),s=getComputedStyle(panel),root=getComputedStyle(document.documentElement);
            return {surface:root.getPropertyValue('--surface').trim(),color:s.color,bg:s.backgroundColor,
              image:s.backgroundImage,blur:s.backdropFilter||s.webkitBackdropFilter,
              radius:s.borderRadius,ink:root.getPropertyValue('--ink').trim()};
        }""")
    dark=await material()
    await page.evaluate("const t=document.getElementById('theme');t.value='light';t.dispatchEvent(new Event('change'))")
    light=await material()
    assert light['ink']=='#20292e' and dark['ink']!=light['ink'],(light,dark)
    assert light['image']!='none' and light['radius']=='18px',light
    assert 'rgba' in light['surface'] and light['surface']!=dark['surface'],light
    assert light['bg'].startswith('rgba('),light
    supported=await page.evaluate("CSS.supports('backdrop-filter','blur(1px)')||CSS.supports('-webkit-backdrop-filter','blur(1px)')")
    if supported: assert 'blur(12px)' in light['blur'],light
    await page.locator('#events .terminal-entry').first.wait_for(state='visible')
    optical=await page.evaluate("""() => {
        const card=document.querySelector('#events .terminal-entry'),panel=document.querySelector('.activity-panel');
        const c=getComputedStyle(card),p=getComputedStyle(panel);
        return {card:c.backgroundColor,image:c.backgroundImage,position:c.position,blur:c.backdropFilter||c.webkitBackdropFilter,
            panel:p.backgroundColor,panelBlur:p.backdropFilter||p.webkitBackdropFilter,body:getComputedStyle(card.querySelector('.terminal-entry-body')).backgroundColor};
    }""")
    if supported:
        assert optical['card']=='rgba(0, 0, 0, 0)' and optical['body']=='rgba(0, 0, 0, 0)',optical
        assert optical['panel']=='rgba(0, 0, 0, 0)' and optical['panelBlur']=='none',optical
        assert 'blur(9px)' in optical['blur'],optical
    assert optical['position']=='relative',optical
    await no_horizontal_overflow(page)
    await page.screenshot(path=OUT/'liquid-glass-explicit-light.png',full_page=True)
    await page.locator('#session-settings').click()
    await contained(page,'#session-editor')
    await page.screenshot(path=OUT/'liquid-glass-settings.png')
    await page.keyboard.press('Escape')
    await page.evaluate("const t=document.getElementById('theme');t.value='dark';t.dispatchEvent(new Event('change'))")
    assert (await material())['ink']==dark['ink']
    await page.evaluate("const t=document.getElementById('theme');t.value='system';t.dispatchEvent(new Event('change'))")
    await page.emulate_media(color_scheme='light')
    assert (await material())['ink']==light['ink']
    await page.reload()
    assert (await material())['ink']==light['ink']
    await context.close()


async def navbar_checks(browser,url):
    # Native controls are injected by the desktop shell. Exercise their shared
    # layout in both themes without wiring any actual service actions.
    for theme in ('light','dark'):
        context=await browser.new_context(viewport={'width':1591,'height':960},color_scheme=theme)
        page=await context.new_page()
        await page.goto(url)
        await page.evaluate("""()=>{
          const group=document.createElement('div');group.className='desktop-service-controls';
          for(const [verb,label] of [['start','▶ Start'],['stop','■ Stop'],['refresh','↻']]){
            const b=document.createElement('button');b.className='desktop-'+verb;b.textContent=label;group.append(b);
          }
          const status=document.createElement('span');status.className='desktop-service-status';
          status.dataset.state='online';status.textContent='Running';group.append(status);
          document.querySelector('.header-controls').prepend(group);
        }""")
        for width,height in ((1591,960),(900,720),(640,400),(320,400)):
            await page.set_viewport_size({'width':width,'height':height})
            await no_horizontal_overflow(page)
            metrics=await page.evaluate("""()=>{
                const header=document.querySelector('body>header'),r=header.getBoundingClientRect();
                const strip=header.querySelector('.header-controls'),sr=strip.getBoundingClientRect();
                const controls=[...strip.querySelectorAll('button,#status')];
                const boxes=controls.map(b=>b.getBoundingClientRect());
                return {heights:boxes.map(b=>b.height), centers:boxes.map(b=>b.top+b.height/2),
                    singleRow:getComputedStyle(header).flexWrap==='nowrap'&&getComputedStyle(strip).flexWrap==='nowrap',
                    contained:sr.left>=r.left&&sr.right<=r.right+1&&sr.bottom<=r.bottom+1,
                    scrollable:strip.scrollWidth<=strip.clientWidth+1||getComputedStyle(strip).overflowX==='auto',
                    shortcut:header.querySelector('.theme-trigger-shortcut').textContent,headerHeight:r.height};
            }""")
            assert metrics['contained'] and metrics['shortcut']=='Ctrl+T' and metrics['singleRow'] and metrics['scrollable'],metrics
            assert max(metrics['heights'])-min(metrics['heights'])<=1,metrics
            assert max(metrics['centers'])-min(metrics['centers'])<=1,metrics
            assert 30<=min(metrics['heights'])<=33 and metrics['headerHeight']<=65,metrics
            await page.locator('#status').evaluate('el=>el.scrollIntoView({block:"nearest",inline:"nearest"})')
        await page.set_viewport_size({'width':1591,'height':960})
        await page.screenshot(path=OUT/f'navbar-{theme}.png')
        await context.close()


async def theme_gallery_checks(browser,url):
    context=await browser.new_context(viewport={'width':900,'height':720},color_scheme='dark',reduced_motion='reduce')
    page=await context.new_page()
    errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    await page.goto(url)
    gallery=page.locator('#theme-gallery')
    trigger=page.locator('#theme-gallery-open')
    assert await trigger.locator('kbd').inner_text()=='Ctrl+T'
    await trigger.focus()
    # Physical key identity must be independent of keyboard layout.
    for character,modifier in (('ف',True),('е',True),('ف',False)):
        await page.evaluate("""([key,ctrlKey])=>document.activeElement.dispatchEvent(
            new KeyboardEvent('keydown',{key,code:'KeyT',ctrlKey,bubbles:true,cancelable:true}))""",[character,modifier])
        await gallery.wait_for(state='visible')
        await page.keyboard.press('Escape')
        await gallery.wait_for(state='detached')
    await page.evaluate("""()=>document.activeElement.dispatchEvent(
        new KeyboardEvent('keydown',{key:'t',code:'KeyY',ctrlKey:true,bubbles:true,cancelable:true}))""")
    assert not await gallery.is_visible()
    layout_width=await page.evaluate('document.documentElement.clientWidth')
    await page.keyboard.press('Control+t')
    await gallery.wait_for(state='visible')
    shell=await gallery.evaluate("""el=>({background:getComputedStyle(el).backgroundColor,
        border:getComputedStyle(el).borderTopWidth,shadow:getComputedStyle(el).boxShadow,
        width:el.getBoundingClientRect().width,height:el.getBoundingClientRect().height})""")
    assert shell['background']=='rgba(0, 0, 0, 0)' and shell['border']=='0px' and shell['shadow']=='none',shell
    # Classic scrollbars can disappear on modal activation, while the fixed
    # dialog retains the original layout viewport width. Both widths are valid.
    assert min(layout_width,await page.evaluate('document.documentElement.clientWidth'))-1<=shell['width']<=900 and shell['height']==720,(layout_width,shell)
    cards=gallery.locator('.theme-gallery-card')
    assert await cards.count()==7
    assert not await gallery.locator('.theme-gallery-footer,.theme-gallery-apply,.theme-gallery-hint,.theme-gallery-close').count()
    try:
        await expect(page.locator('#theme-gallery iframe[data-ready=true]')).to_have_count(3,timeout=30000)
    except AssertionError as exc:
        states=await gallery.locator('iframe[src]').evaluate_all("""frames=>frames.map(f=>({
            theme:f.closest('.theme-gallery-card').dataset.preview,
            status:f.dataset.previewStatus,ready:f.dataset.ready,
            document:f.contentDocument?.readyState,
            url:f.contentDocument?.URL
        }))""")
        raise AssertionError(f"Preview readiness: {states}") from exc
    previews=await gallery.evaluate("""el=>Array.from(el.querySelectorAll('iframe[data-ready=true]'),f=>{
        const d=f.contentDocument,root=d.documentElement;
        return {theme:root.dataset.theme,ink:d.defaultView.getComputedStyle(root).getPropertyValue('--ink').trim(),
            panels:d.querySelectorAll('.panel').length,logos:d.querySelectorAll('.provider-icon svg').length,
            terminals:d.querySelectorAll('.terminal-entry').length,script:d.querySelectorAll('script').length,
            sandbox:f.getAttribute('sandbox'),scale:f.style.transform};
    })""")
    assert {p['theme'] for p in previews}=={'system','light','dark'},previews
    assert next(p for p in previews if p['theme']=='light')['ink']!=next(p for p in previews if p['theme']=='dark')['ink'],previews
    assert all(p['panels']>=3 and p['logos']==3 and p['terminals']==2 and p['script']==0 and p['sandbox']=='allow-same-origin' and p['scale'] for p in previews),previews
    assert await gallery.locator('[data-offset="0"]').get_attribute('data-preview')=='system'
    # Reopening must create a new navigation, not reuse an iframe whose
    # old load event can incorrectly mark the next document as ready.
    old_frame=await gallery.locator('[data-offset="0"] iframe').element_handle()
    await page.keyboard.press('Escape')
    await gallery.wait_for(state='detached')
    assert not await old_frame.evaluate('el=>el.isConnected')
    # Abort one local preview navigation. A fresh bounded retry must recover;
    # an aborted frame must never be labeled ready.
    preview_url=url.rstrip('/')+'/theme-preview?theme=system'
    attempts=[]
    async def fail_first_preview(route):
        attempts.append(route.request.url)
        if len(attempts)==1:
            await route.abort()
        else:
            await route.continue_()
    await page.route(preview_url,fail_first_preview)
    try:
        await trigger.click()
        await gallery.wait_for(state='visible')
        current=gallery.locator('[data-offset="0"] iframe[data-ready="true"]')
        await current.wait_for(state='attached',timeout=30000)
        assert len(attempts)>=2,attempts
    finally:
        await page.unroute(preview_url,fail_first_preview)
    assert not await old_frame.evaluate('el=>el.isConnected')
    assert await current.evaluate("""f=>{
        const d=f.contentDocument,s=d.defaultView.getComputedStyle(d.documentElement);
        return d.readyState==='complete' && d.URL===f.src &&
            d.documentElement.dataset.theme==='system' &&
            !!s.getPropertyValue('--ink').trim() && !!s.getPropertyValue('--glass-bg').trim();
    }"""), 'Ready preview must have its own loaded stylesheet'
    await old_frame.dispose()
    await page.keyboard.press('ArrowRight')
    assert await gallery.locator('[data-offset="0"]').get_attribute('data-preview')=='light'
    assert await page.evaluate("document.documentElement.dataset.theme")=='system'
    await page.screenshot(path=OUT/'theme-gallery-coverflow.png')
    for w,h in ((320,400),(640,340),(1920,1080),(900,720)):
        await page.set_viewport_size({'width':w,'height':h})
        await contained(page,'#theme-gallery')
        await no_horizontal_overflow(page)
        for _ in range(3):
            gap=await gallery.evaluate("""el=>el.querySelector('.theme-gallery-nav').getBoundingClientRect().top-
                Math.max(...Array.from(el.querySelectorAll('.theme-gallery-card')).filter(c=>getComputedStyle(c).visibility==='visible').map(c=>c.getBoundingClientRect().bottom))""")
            assert gap>=12,(w,h,gap)
            await page.keyboard.press('ArrowRight')
    await page.keyboard.press('Escape')
    await gallery.wait_for(state='hidden')
    assert await page.evaluate("document.documentElement.dataset.theme")=='system'
    assert await trigger.evaluate('el=>document.activeElement===el')
    # Toggle with the same physical shortcut, without applying the preview.
    for _ in range(3):
        await page.keyboard.press('Control+t')
        await gallery.wait_for(state='visible')
        await page.keyboard.press('Control+t')
        await gallery.wait_for(state='detached')
        assert await page.evaluate("document.documentElement.dataset.theme")=='system'
    # Exercise the exact reported one-open-only sequence, including rapid
    # keyboard reentry and both explicit/native dismissal paths.
    for key in ('t','Control+t','t','Control+t','t'):
        await page.keyboard.press(key)
        await gallery.wait_for(state='visible')
        await page.keyboard.press('ArrowRight')
        await page.keyboard.press('Escape')
        await gallery.wait_for(state='detached')
        assert await trigger.evaluate('el=>document.activeElement===el')
        assert await trigger.get_attribute('aria-expanded')=='false'
    await page.keyboard.press('t')
    await gallery.click(position={'x':4,'y':4})
    await gallery.wait_for(state='detached')
    await trigger.click()
    await page.keyboard.press('ArrowLeft')
    assert await gallery.locator('[data-offset="0"]').get_attribute('data-preview')=='dark'
    await page.keyboard.press('Enter')
    await gallery.wait_for(state='hidden')
    assert await page.evaluate("document.documentElement.dataset.theme")=='dark'
    await page.reload()
    assert await page.evaluate("document.documentElement.dataset.theme")=='dark'
    await page.locator('#session-settings').click()
    await page.get_by_role('button',name='Browse themes · Ctrl+T').click()
    await gallery.wait_for(state='visible')
    await page.keyboard.press('Home')
    await page.keyboard.press('ArrowRight')
    await page.keyboard.press('Enter')
    assert await page.evaluate("document.documentElement.dataset.theme")=='light'
    assert await page.locator('#session-editor').is_visible()
    # Close Settings and focus a new field in the same task, before the
    # queued native close event. Focus restoration must not steal typing.
    await page.evaluate("""() => {
        const settings=document.getElementById('session-editor');
        const i=document.createElement('input');i.id='theme-test-input';
        document.body.append(i);
        settings.close();
        i.focus();
    }""")
    await page.locator('#session-editor').wait_for(state='hidden')
    # Locator polling does not evaluate strings through CSP-protected eval.
    await page.locator('#session-settings[aria-expanded="false"]').wait_for(state='attached')
    field=page.locator('#theme-test-input')
    assert await field.evaluate('el=>document.activeElement===el'), 'Settings close stole focus'
    await page.keyboard.press('t')
    assert await field.input_value()=='t', 'Typing was intercepted by the theme shortcut'
    assert not await gallery.is_visible()
    await page.keyboard.press('Control+t')
    await gallery.wait_for(state='visible')
    await page.keyboard.press('Escape')
    await gallery.wait_for(state='detached')
    await page.keyboard.press('t')
    await gallery.wait_for(state='visible')
    await page.keyboard.press('Escape')
    await page.locator('#theme-test-input').evaluate('el=>el.remove()')
    # Motion-enabled regression: reopening must not wait for a suspended
    # animation. A stale callback must not overwrite the newer selection.
    await page.emulate_media(reduced_motion='no-preference')
    await page.evaluate("""() => {
        window.galleryStaleCallbacks=[];
        document.startViewTransition=(callback)=>{
            galleryStaleCallbacks.push(callback);
            const pending=new Promise(()=>{});
            return {ready:pending,finished:pending,updateCallbackDone:pending,skipTransition(){}};
        };
    }""")
    await trigger.click()
    await page.keyboard.press('End')
    await page.keyboard.press('Enter')
    await gallery.wait_for(state='hidden')
    await page.evaluate("window.dispatchEvent(new Event('blur'))")
    await page.evaluate("window.dispatchEvent(new Event('focus'))")
    assert await page.evaluate("document.documentElement.dataset.theme")=='dark'
    await trigger.click()
    await gallery.wait_for(state='visible')
    await page.keyboard.press('ArrowRight')
    await page.keyboard.press('Enter')
    await gallery.wait_for(state='hidden')
    await page.evaluate("window.dispatchEvent(new Event('blur'))")
    assert await page.evaluate("document.documentElement.dataset.theme")=='system'
    await page.evaluate("galleryStaleCallbacks.forEach(fn=>fn())")
    assert await page.evaluate("document.documentElement.dataset.theme")=='system'
    assert not await page.locator('.theme-reveal-veil').count()
    await trigger.click()
    await gallery.wait_for(state='visible')
    await page.keyboard.press('Escape')
    await page.emulate_media(reduced_motion='reduce')
    seen=set()
    for index,theme in enumerate(('aurora','amber','paper','terminal'),start=2):
        await trigger.click()
        await page.keyboard.press('Home')
        for _ in range(index): await page.keyboard.press('ArrowRight')
        selected=gallery.locator('[data-offset="0"]')
        assert await selected.get_attribute('data-preview')==theme
        await selected.locator('iframe[data-ready="true"]').wait_for(state='attached')
        assert await gallery.locator('iframe[src]').count()==3
        preview=await selected.evaluate("""el=>{
          const d=el.querySelector('iframe').contentDocument,s=d.defaultView.getComputedStyle(d.documentElement);
          return [s.getPropertyValue('--ink').trim(),s.getPropertyValue('--glass-bg').trim()];
        }""")
        assert all(preview), (theme, 'Ready preview has no computed theme styles', preview)
        await page.keyboard.press('Enter')
        await gallery.wait_for(state='detached')
        for scheme in ('light','dark'):
            await page.emulate_media(color_scheme=scheme)
            assert await page.evaluate("document.documentElement.dataset.theme")==theme
            actual=await page.evaluate("""()=>{
              const s=getComputedStyle(document.documentElement);
              return [s.getPropertyValue('--ink').trim(),s.getPropertyValue('--glass-bg').trim()];
            }""")
            assert actual==preview,(theme,actual,preview)
            await no_horizontal_overflow(page)
        seen.add(tuple(preview))
        await page.screenshot(path=OUT/f'theme-{theme}.png')
        await page.reload()
        assert await page.evaluate("document.documentElement.dataset.theme")==theme
    assert len(seen)==4
    assert not errors,errors
    await context.close()


async def accessibility_material_checks(browser,url,engine):
    context=await browser.new_context(viewport={'width':900,'height':720},reduced_motion='reduce')
    page=await context.new_page()
    await page.goto(url)
    await expect(page.locator('#auth')).to_have_text('Connected',timeout=30000)
    for theme in ('light','dark','aurora','amber','paper','terminal','system'):
        await page.evaluate("(theme)=>document.documentElement.dataset.theme=theme",theme)
        opener=page.locator('#session-settings')
        await opener.focus()
        await page.keyboard.press('Enter')
        await expect(page.locator('#session-editor')).to_be_visible()
        tab=page.locator('#tab-general')
        await tab.focus()
        # Keyboard focus must remain visible even on the selected tab.
        await page.keyboard.press('Tab')
        await page.keyboard.press('Shift+Tab')
        style=await page.evaluate("""() => {
            const e=document.activeElement,s=getComputedStyle(e);
            return {id:e.id,visible:e.matches(':focus-visible'),style:s.outlineStyle,
                    width:parseFloat(s.outlineWidth),duration:s.transitionDuration}
        }""")
        assert style['id']=='tab-general' and style['visible'] and style['style']=='solid' and style['width']>=2, (theme,style)
        assert all(float(v.strip().rstrip('s'))==0 for v in style['duration'].split(',')),style
        await page.keyboard.press('Escape')
        await expect(page.locator('#session-editor')).to_be_hidden()
        assert await opener.evaluate('el=>el===document.activeElement')
    # Chromium supports forced-colors emulation. WebKit still exercises the
    # normal focus/reduced-motion contract without assuming OS emulation.
    if engine=='chromium':
        await page.emulate_media(forced_colors='active')
        assert await page.evaluate("matchMedia('(forced-colors: active)').matches")
        for theme in ('light','dark','aurora','paper'):
            await page.evaluate("(theme)=>document.documentElement.dataset.theme=theme",theme)
            panel=await page.locator('.providers').evaluate("""el=>{
                const s=getComputedStyle(el);
                return {blur:s.backdropFilter||s.webkitBackdropFilter,shadow:s.boxShadow,image:s.backgroundImage}
            }""")
            assert panel=={'blur':'none','shadow':'none','image':'none'},(theme,panel)
            await page.locator('#session-settings').focus()
            await page.keyboard.press('Enter')
            await expect(page.locator('#session-editor')).to_be_visible()
            selected=page.locator('#tab-general')
            assert await selected.evaluate("el=>getComputedStyle(el).borderTopWidth")=='2px'
            await page.screenshot(path=OUT/f'forced-colors-{theme}.png')
            await page.keyboard.press('Escape')
            await expect(page.locator('#session-editor')).to_be_hidden()
        await no_horizontal_overflow(page)
    await context.close()


async def main():
    OUT.mkdir(parents=True,exist_ok=True)
    server=HTTPServer(('127.0.0.1',0),m.Dashboard);server.mcp=fixture()
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    try:
        async with async_playwright() as p:
            engine=os.environ.get('FREEMCP_VISUAL_ENGINE','chromium')
            browser=await getattr(p,engine).launch()
            await liquid_glass_checks(browser,f"http://127.0.0.1:{server.server_port}/")
            await navbar_checks(browser,f'http://127.0.0.1:{server.server_port}/')
            await accessibility_material_checks(browser,f'http://127.0.0.1:{server.server_port}/',engine)
            await theme_gallery_checks(browser,f'http://127.0.0.1:{server.server_port}/')
            for theme in ('light','dark'):
                await dashboard_dialog_checks(browser,f'http://127.0.0.1:{server.server_port}/',theme)
                await native_dialog_checks(browser,theme)
            for w,h,dpr in CASES:
                for theme in ('light','dark'):
                    context=await browser.new_context(viewport={'width':w,'height':h},device_scale_factor=dpr,color_scheme=theme)
                    page=await context.new_page()
                    errors=[]
                    page.on('pageerror',lambda error:errors.append(str(error)))
                    name=f'{w}x{h}-{dpr}-{theme}'
                    print('CHECK',name,flush=True)
                    await page.goto(f'http://127.0.0.1:{server.server_port}/')
                    await expect(page.locator('#auth')).to_have_text('Connected',timeout=30000)
                    await page.locator('#approvals').wait_for(state='visible')
                    assert not await page.locator('.permission-overview').is_visible()
                    assert await page.locator('#session-settings').is_visible()
                    await no_horizontal_overflow(page)
                    cards=page.locator('#events > .terminal-entry')
                    assert await cards.count()==3
                    for card in await cards.all():
                        assert await card.locator('.terminal-bar .terminal-time').count()==1
                        assert await card.locator('.terminal-bar .terminal-tool').count()==1
                        assert await card.locator('.terminal-bar .terminal-state').count()==1
                        assert await card.locator('.terminal-entry-body').is_visible()
                        assert await card.evaluate("el=>getComputedStyle(el).borderTopWidth")!='0px'
                    assert await page.locator('.provider-icon svg').count()==3
                    assert await page.locator('#events .terminal-entry-head').count()==3
                    await page.locator('#provider-tabs [data-provider="claude"]').click()
                    assert await cards.count()==1
                    assert 'Claude' in await cards.first.locator('.terminal-tool').inner_text()
                    assert 'Synthetic error' in await cards.first.locator('.terminal-entry-body').inner_text()
                    await page.locator('#provider-tabs [data-provider="all"]').click()
                    assert await cards.count()==3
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
                for jid,status in (('b'*24,'running'),('c'*24,'queued')):
                    server.mcp.jobs[jid]={'id':jid,'status':status,'approval':'full_access','expires':time.monotonic()+600,'argv':['fixture.exe','auto-'+status],'cwd':'C:/fixture','reason':'Automatic execution test','workspace_id':'default','timeout_seconds':60,'created':m.stamp(),'stdout':'live output' if status=='running' else ''}
            for theme in ('light','dark'):
                context=await browser.new_context(viewport={'width':1591,'height':960},color_scheme=theme)
                page=await context.new_page()
                await page.goto(f'http://127.0.0.1:{server.server_port}/')
                await expect(page.locator('#access-status')).to_have_text('Full Access',timeout=30000)
                assert not await page.locator('#approvals').is_visible()
                assert await page.locator('#events .terminal-state[data-state="queued"]').count()==1
                assert await page.locator('#events .terminal-state[data-state="running"]').count()==1
                assert await page.locator('#events .terminal-actions button').count()==2
                assert await page.get_by_role('button',name='Approve this command',exact=True).count()==0
                assert 'Automatically approved' in await page.locator('#events').inner_text()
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
