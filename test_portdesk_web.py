import http.client,json,threading,tempfile,unittest
from unittest.mock import patch
from http.server import HTTPServer
from portdesk_web import Api,Handler,Reject
from portdesk_control import Controller
from test_portdesk import Harness
from test_portdesk_gui import DummyStore
class BrowserTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.h=Harness(self.tmp.name);self.c=Controller(self.h.d,DummyStore());self.clock=0.;self.code='fixture-test-only';self.server=HTTPServer(('127.0.0.1',0),Handler);self.port=self.server.server_port;self.host=f'127.0.0.1:{self.port}';self.server.api=Api(self.c,self.port,28765,self.code,lambda:self.clock);self.t=threading.Thread(target=self.server.serve_forever,daemon=True);self.t.start();self.token=''
 def tearDown(self):self.server.shutdown();self.t.join();self.server.server_close();self.h.d.close();self.tmp.cleanup()
 def req(self,path,body=None,token=None,origin=None,host=None,ctype='application/json'):
  c=http.client.HTTPConnection('127.0.0.1',self.port,timeout=4);h={'Host':host or self.host}
  if token:h['Authorization']='Bearer '+token
  if body is not None:h.update({'Origin':origin or 'http://'+self.host,'Content-Type':ctype});body=json.dumps(body)
  c.request('POST' if body is not None else 'GET',path,body,headers=h);r=c.getresponse();data=r.read();headers=dict(r.getheaders());c.close();return r.status, data, headers
 def login(self):
  n,b,h=self.req('/api/login',{'code':self.code});self.assertEqual(n,200);self.assertNotIn('Set-Cookie',h);self.token=json.loads(b)['token'];return self.token
 def action(self,d):return self.req('/api/action',d,self.token)
 def test_public_page_has_no_saved_data(self):
  self.c.add_port('workstation',11080,21080,'Private example');n,b,h=self.req('/');self.assertEqual(n,200);self.assertNotIn(b'Private example',b);self.assertIn("frame-ancestors 'none'",h['Content-Security-Policy']);self.assertEqual(h['Cache-Control'],'no-store')
 def test_unauthenticated_get_and_post(self):
  self.assertEqual(self.req('/api/status')[0],401);self.assertEqual(self.req('/api/action',{'action':'refresh'})[0],401)
 def test_dns_rebinding_host_refused(self):self.assertEqual(self.req('/',host='evil.example')[0],403)
 def test_origin_wrong_port_refused(self):self.assertEqual(self.req('/api/login',{'code':self.code},origin='http://127.0.0.1:9999')[0],403)
 def test_origin_alternative_viewer_exact(self):self.assertEqual(self.req('/api/login',{'code':self.code},host='127.0.0.1:28765',origin='http://127.0.0.1:28765')[0],200)
 def test_login_and_status(self):
  t=self.login();self.assertEqual(self.req('/api/status',token=t)[0],200);self.assertEqual(self.h.procs,[])
 def test_rate_limit(self):
  for _ in range(5):self.assertEqual(self.req('/api/login',{'code':'bad'})[0],401)
  self.assertEqual(self.req('/api/login',{'code':self.code})[0],429);self.clock=61;self.login()
 def test_code_and_session_not_same(self):self.assertNotEqual(self.login(),self.code)
 def test_expiry(self):
  self.login();self.clock=8*60*60+1;self.assertEqual(self.req('/api/status',token=self.token)[0],401)
 def test_logout_revokes_bearer(self):
  self.login();self.assertEqual(self.action({'action':'logout'})[0],200);self.assertEqual(self.req('/api/status',token=self.token)[0],401)
 def test_profile_confirm_required(self):
  self.login();self.assertEqual(self.action({'action':'add_profile','name':'new','host':'example.test','user':'dev','sshPort':'22','confirm':False})[0],409);self.assertNotIn('new',self.c.profiles)
 def test_add_start_stop(self):
  self.login();a={'action':'add_port','profile':'workstation','remote':'11080','local':'21080','label':'Preview','start':True};n,b,_=self.action(a);self.assertEqual(n,200);self.assertEqual(json.loads(b)['state']['rows'][0]['power'],'ON');self.assertEqual(self.action({'action':'off','profile':'workstation','local':21080})[0],200);self.assertEqual(self.h.procs[0].terminated,1)
 def test_no_arbitrary_command(self):
  self.login();self.assertEqual(self.action({'action':'shell','command':'whoami'})[0],400);self.assertEqual(self.h.procs,[])
 def test_bad_origin_mutation_refused(self):
  self.login();a={'action':'add_port','profile':'workstation','remote':'11086','local':'21086','label':'demo','start':True};self.assertEqual(self.req('/api/action',a,self.token,origin='https://evil.example')[0],403);self.assertEqual(self.h.procs,[])
 def test_local_port_conflict(self):
  self.login();self.h.known[21080]={999};n,b,_=self.action({'action':'add_port','profile':'workstation','remote':11080,'local':21080,'label':'test','start':True});self.assertEqual(n,200);self.assertEqual(json.loads(b)['state']['rows'][0]['power'],'OCCUPIED');self.assertEqual(self.h.procs,[]);self.assertEqual(self.action({'action':'off','profile':'workstation','local':21080})[0],409)
 def test_no_dashboard_port_mapping(self):
  self.login();self.assertEqual(self.action({'action':'add_port','profile':'workstation','remote':11080,'local':self.port,'label':'test','start':True})[0],409)
 def test_preview_is_local_not_proxy(self):
  self.login();self.action({'action':'add_port','profile':'workstation','remote':11080,'local':21080,'label':'Demo','start':True});n,b,_=self.action({'action':'preview','profile':'workstation','local':21080,'path':'/demo'});self.assertEqual(n,200);self.assertEqual(json.loads(b)['preview'],'http://127.0.0.1:21080/demo');self.assertEqual(self.action({'action':'preview','profile':'workstation','local':21080,'path':'//evil.example'})[0],409)
 def test_project_requires_local_allowlist(self):
  self.login(); self.assertEqual(self.action({'action':'project_start','project':'app','confirm':True})[0],409)
 def test_project_named_only_and_confirmation(self):
  class P:
   def __init__(self):self.started=[]
   def status(self):return [{'id':'app','label':'Fixture','port':11081,'status':'OFF','commit':'012345678901'}]
   def start(self,key):self.started.append(key);return 'Fixture started'
  p=P();self.server.api.projects=p;self.login();self.assertEqual(self.action({'action':'project_start','project':'app','confirm':False})[0],409);self.assertEqual(p.started,[]);self.assertEqual(self.action({'action':'project_start','project':'app','confirm':True,'command':'anything'})[0],400);self.assertEqual(self.action({'action':'project_start','project':'app','confirm':True})[0],200);self.assertEqual(p.started,['app'])
 def test_non_json_refused(self):self.assertEqual(self.req('/api/login',{'code':self.code},ctype='text/plain')[0],415)

 def test_r8_machine_identity_authenticated_only(self):
  self.assertEqual(self.req('/api/status')[0],401)
  self.login()
  n,b,_=self.req('/api/status',token=self.token)
  self.assertEqual(n,200);self.assertEqual(json.loads(b)['machine']['version'],'R8');self.assertEqual(json.loads(b)['ownedCount'],0)
 def test_r8_bulk_stop_only_owns(self):
  self.c.add_port('workstation',8080,18080,'One',True)
  self.c.add_port('workstation',8081,18081,'Two',True)
  self.c.add_port('workstation',8082,18082,'External')
  self.h.known[18082]={999}
  self.login()
  self.assertEqual(self.action({'action':'all_off','confirm':False})[0],409);self.assertEqual([p.terminated for p in self.h.procs],[0,0])
  n,b,_=self.action({'action':'all_off','confirm':True});self.assertEqual(n,200);self.assertEqual([p.terminated for p in self.h.procs],[1,1]);self.assertEqual(json.loads(b)['state']['ownedCount'],0);self.assertEqual(self.h.known[18082],{999});self.assertEqual(len(self.c.rows()),3)
 def test_r8_details_and_access(self):
  self.c.add_port('workstation',8080,18080,'Example');self.login()
  sample={'status':'LOCAL AVAILABLE','time':'fixture','listeners':[],'counts':None,'warnings':['fixture']}
  with patch('portdesk_web.snapshot',return_value=sample) as observe:
   n,b,_=self.action({'action':'details','profile':'workstation','local':18080});self.assertEqual(n,200);self.assertEqual(json.loads(b)['details'],sample);self.assertEqual(json.loads(b)['access']['auth'],'unknown');observe.assert_called_once_with(self.c,'workstation',18080)
   n,b,_=self.action({'action':'set_access','profile':'workstation','local':18080,'environment':'rehearsal','auth':'operator'});self.assertEqual(n,200);self.assertEqual(json.loads(b)['access']['auth'],'operator')
   self.assertEqual(self.action({'action':'set_access','profile':'workstation','local':18080,'environment':'unknown','auth':'secret123'})[0],409)
   self.assertEqual(self.action({'action':'set_access','profile':'workstation','local':18080,'environment':'unknown','auth':'unknown','secret':'test'})[0],400)
   self.assertEqual(self.h.procs,[])
 def test_r8_remote_inspection_fixed_saved_mapping(self):
  self.c.add_port('workstation',8080,18080,'Example');self.login()
  with patch('portdesk_web.discover',return_value='fixture observation') as discover:
   self.assertEqual(self.action({'action':'remote_details','profile':'workstation','local':18080,'confirm':False})[0],409);discover.assert_not_called()
   self.assertEqual(self.action({'action':'remote_details','profile':'workstation','local':18080,'confirm':True,'remote':9999})[0],400);discover.assert_not_called()
   self.assertEqual(self.action({'action':'remote_details','profile':'nope','local':18080,'confirm':True})[0],409);discover.assert_not_called()
   n,b,_=self.action({'action':'remote_details','profile':'workstation','local':18080,'confirm':True});self.assertEqual(n,200);self.assertEqual(json.loads(b)['remoteDetails'],'fixture observation');discover.assert_called_once_with(self.c.desk.ssh,self.c.profiles['workstation'],8080)
 def test_r8_edit_does_not_start_and_protects_server_port(self):
  self.c.add_port('workstation',8080,18080,'Example');self.login()
  self.assertEqual(self.action({'action':'edit_port','profile':'workstation','current':18080,'remote':8080,'local':self.port,'label':'Invalid'})[0],409)
  n,b,_=self.action({'action':'edit_port','profile':'workstation','current':18080,'remote':8080,'local':18081,'label':'New'});self.assertEqual(n,200);self.assertEqual(json.loads(b)['state']['rows'][0]['local'],18081);self.assertEqual(self.h.procs,[])
 def test_r8_registry_and_check_require_auth(self):
  self.assertEqual(self.req('/api/action',{'action':'registry'})[0],401);self.login()
  with patch.object(self.c,'registry',return_value=[]) as reg:
   self.assertEqual(self.action({'action':'registry'})[0],200);reg.assert_called_once()
  n,b,_=self.action({'action':'check_port','local':18080});self.assertEqual(n,200);self.assertIn('LOCAL AVAILABLE',json.loads(b)['portCheck'])

if __name__=='__main__':unittest.main()
