"""Optional synthetic local Chromium UI smoke check. No remote SSH or real application data."""
from __future__ import annotations
import shutil,threading,tempfile
from http.server import HTTPServer
from pathlib import Path
from unittest.mock import patch
from playwright.sync_api import sync_playwright,expect
from test_portdesk import Harness
from test_portdesk_gui import DummyStore
from portdesk_control import Controller
from portdesk_web import Api,Handler

def main():
 exe=shutil.which('chromium') or shutil.which('google-chrome')
 if not exe:raise SystemExit('Chromium not installed; UI smoke not run.')
 sample={'status':'FIXTURE LISTENER','time':'Synthetic timestamp','listeners':[],'counts':{'established':1,'pending':0,'other':0,'non_loopback_peers':0},'warnings':['Synthetic fixture warning']}
 with tempfile.TemporaryDirectory() as tmp:
  h=Harness(Path(tmp)/'logs');ctl=Controller(h.d,DummyStore())
  ctl.add_port('workstation',8080,18080,'Test project',False)
  ctl.add_port('workstation',8081,18081,'Second project',False)
  h.known[18081]={900}
  server=HTTPServer(('127.0.0.1',0),Handler);port=server.server_port
  server.api=Api(ctl,port,port,passcode='synthetic-fixture-only')
  worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
  try:
   with patch('portdesk_web.snapshot',return_value=sample),patch('portdesk_web.discover',return_value='Fixture remote details'),patch.object(ctl,'registry',return_value=[{'port':18081,'status':'EXTERNAL / UNKNOWN','scope':'loopback','pids':'900','label':'Second project'}]),sync_playwright() as playwright:
    browser=playwright.chromium.launch(executable_path=exe,headless=True,args=['--no-sandbox','--disable-dev-shm-usage'])
    page=browser.new_page();page.set_default_timeout(5000)
    errors=[];page.on('pageerror',lambda e:errors.append(str(e)));page.on('dialog',lambda d:d.accept())
    page.goto(f'http://127.0.0.1:{port}/');expect(page.locator('#dash')).to_be_hidden();expect(page.locator('#machine')).not_to_contain_text('R8')
    page.locator('#code').fill('synthetic-fixture-only');page.get_by_role('button',name='Sign in').click()
    expect(page.locator('#dash')).to_be_visible();expect(page.locator('#machine')).to_contain_text('R8');expect(page.locator('#rows tr')).to_have_count(2)
    row=page.locator('#rows tr').filter(has_text='Test project')
    row.get_by_role('button',name='Details / access').click();expect(page.locator('#snapshot')).to_contain_text('FIXTURE LISTENER')
    page.locator('#environment').select_option('rehearsal');page.locator('#auth').select_option('operator');page.locator('#access-save').click()
    expect(page.locator('#status')).to_contain_text('Access guidance saved');expect(page.locator('#access-guide')).to_contain_text('Operator key / temporary code')
    page.locator('#remote-once').click();expect(page.locator('#remote-result')).to_contain_text('Fixture remote details')
    page.locator('#detail-close').click();expect(page.locator('#detail-section')).to_be_hidden()
    page.locator('#registry').click();expect(page.locator('#registry-rows')).to_contain_text('EXTERNAL / UNKNOWN');page.locator('#registry-close').click()
    page.locator('#check-local').fill('18081');page.get_by_role('button',name='Check',exact=True).click();expect(page.locator('#check-result')).to_contain_text('EXTERNAL LISTENER')
    row.get_by_role('button',name='Turn ON').click();expect(row).to_contain_text('MANAGED LISTENING')
    page.locator('#alloff').click();expect(page.locator('#status')).to_contain_text('All managed tunnels stopped')
    assert h.procs[0].terminated==1 and h.known[18081]=={900}
    row.get_by_role('button',name='Edit').click();expect(page.locator('#edit-section')).to_be_visible();page.locator('#edit-local').fill('18082');page.get_by_role('button',name='Save changes').click();expect(page.locator('#rows')).to_contain_text('18082')
    page.locator('#out').click();expect(page.locator('#login')).to_be_visible();expect(page.locator('#machine')).not_to_contain_text('R8')
    assert not errors,errors
    browser.close();print('R8_BROWSER_UI_SMOKE=PASS synthetic fixtures, actual JS/UI, no remote service')
  finally:
   server.shutdown();worker.join();server.server_close();ctl.close()
if __name__=='__main__':main()
