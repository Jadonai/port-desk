#!/usr/bin/env python3
"""Local-only browser dashboard. No reverse/dynamic forwarding, public bind, shell or proxy."""
from __future__ import annotations
import argparse, collections, hmac, json, os, secrets, shutil, sys, time
from pathlib import Path
from http.server import BaseHTTPRequestHandler, HTTPServer
import portdesk as core
from portdesk_control import Controller, linux_owner
from project_launcher import Projects, load_recipes
from portdesk_access import machine_identity
from portdesk_insight import snapshot
from portdesk_discovery import discover

BASE=Path(__file__).resolve().parent
ASSETS={'/':('text/html; charset=utf-8','web/index.html'),'/app.js':('text/javascript; charset=utf-8','web/app.js'),'/app.css':('text/css; charset=utf-8','web/app.css')}
class Reject(Exception):
 def __init__(self,code,message): self.code,self.message=code,message;super().__init__(message)
class Api:
 def __init__(self,ctl,port,viewer_port,passcode=None,clock=time.monotonic,projects=None):
  self.ctl=ctl;self.hosts={f'127.0.0.1:{port}',f'127.0.0.1:{viewer_port}'};self.code=passcode or secrets.token_urlsafe(24);self.clock=clock;self.session=None;self.expiry=0;self.failures=collections.deque();self.viewer_port=viewer_port;self.server_port=port;self.projects=projects
 def check_request(self,host,origin=None,post=False):
  if host not in self.hosts:raise Reject(403,'Incorrect dashboard address.')
  if post and origin!=f'http://{host}':raise Reject(403,'Cross-origin action refused.')
 def login(self,payload):
  now=self.clock()
  while self.failures and self.failures[0]<now-60:self.failures.popleft()
  if len(self.failures)>=5:raise Reject(429,'Too many attempts; wait one minute.')
  if set(payload)!={'code'} or not isinstance(payload['code'],str) or not hmac.compare_digest(payload['code'].encode(),self.code.encode()):
   self.failures.append(now);raise Reject(401,'Incorrect temporary sign-in code.')
  self.failures.clear();self.session=secrets.token_urlsafe(32);self.expiry=now+8*60*60;return {'token':self.session,'expiresHours':8}
 def authenticate(self,header):
  if not isinstance(header,str) or not header.startswith('Bearer ') or not self.session or self.clock()>=self.expiry or not hmac.compare_digest(header[7:].encode(),self.session.encode()):raise Reject(401,'Sign in to Port Desk.')
 def logout(self):self.session=None;self.expiry=0
 def status(self):
  profiles=[{'name':n,'host':p['host'],'user':p['user'],'port':p['ssh_port']} for n,p in sorted(self.ctl.profiles.items())]
  rows=[{'profile':n,'local':l,'remote':r,'label':label,'power':power,'status':status} for n,l,r,label,power,status in self.ctl.rows()]
  return {'machine':machine_identity(),'profiles':profiles,'rows':rows,'projects':self.projects.status() if self.projects else [],'ownedCount':len(self.ctl.desk.managed)}
 def action(self,d):
  if not isinstance(d,dict) or not isinstance(d.get('action'),str):raise Reject(400,'Invalid action.')
  a=d['action'];expected={'add_profile':{'action','name','host','user','sshPort','confirm'},'add_port':{'action','profile','remote','local','label','start'},'on':{'action','profile','local'},'off':{'action','profile','local'},'remove':{'action','profile','local','confirm'},'preview':{'action','profile','local','path'},'refresh':{'action'},'logout':{'action'},'project_start':{'action','project','confirm'},'project_stop':{'action','project','confirm'},'all_off':{'action','confirm'},'details':{'action','profile','local'},'remote_details':{'action','profile','local','confirm'},'set_access':{'action','profile','local','environment','auth'},'check_port':{'action','local'},'registry':{'action'},'edit_port':{'action','profile','current','remote','local','label'}}
  if a not in expected or set(d)!=expected[a]:raise Reject(400,'Unsupported action or arguments.')
  try:
   if a=='add_profile':
    if d['confirm'] is not True:raise core.Refused('Explicit endpoint approval is required.')
    self.ctl.add_profile(d['name'],d['host'],d['user'],d['sshPort']);msg='Saved approved profile; not connected.'
   elif a=='add_port':
    if not isinstance(d['start'],bool) or not isinstance(d['label'],str):raise core.Refused('Invalid port form.')
    local=core.port(d['local']);remote=core.port(d['remote']);
    if local==self.server_port:raise core.Refused('The dashboard listen port cannot be reused.')
    msg=self.ctl.add_port(d['profile'],remote,local,d['label'],d['start'])
   elif a=='on':msg=self.ctl.turn_on(d['profile'],d['local'])
   elif a=='off':msg=self.ctl.turn_off(d['profile'],d['local'])
   elif a=='remove':
    if d['confirm'] is not True:raise core.Refused('Confirm mapping removal.')
    msg=self.ctl.remove(d['profile'],d['local'])
   elif a=='preview':return {'preview':self.ctl.open_url(d['profile'],d['local'],d['path'])}
   elif a in ('project_start','project_stop'):
    if self.projects is None:raise core.Refused('No locally approved project recipes are enabled.')
    if d['confirm'] is not True:raise core.Refused('Explicit project action confirmation required.')
    msg=self.projects.start(d['project']) if a=='project_start' else self.projects.stop(d['project'])
   elif a=='all_off':
    if d['confirm'] is not True:raise core.Refused('Explicit confirmation required to stop your tunnels.')
    errors=self.ctl.close()
    msg='All managed tunnels stopped. Mappings and remote services unchanged.' if not errors else 'Some managed tunnels could not stop: '+'; '.join(errors)
   elif a=='details':
    local=core.port(d['local'])
    self.ctl.desk.mapping(d['profile'],local)
    return {'details':snapshot(self.ctl,d['profile'],local),'access':self.ctl.access_details(d['profile'],local)}
   elif a=='remote_details':
    if d['confirm'] is not True:raise core.Refused('Explicit confirmation required for remote listener inspection.')
    prof,mapping=self.ctl.desk.mapping(d['profile'],d['local'])
    return {'remoteDetails':discover(self.ctl.desk.ssh,prof,mapping['remote'])}
   elif a=='set_access':
    msg=self.ctl.set_access(d['profile'],d['local'],d['environment'],d['auth'])
    return {'message':msg,'access':self.ctl.access_details(d['profile'],d['local'])}
   elif a=='check_port':return {'portCheck':self.ctl.check_port(d['local'])}
   elif a=='registry':return {'registry':self.ctl.registry()}
   elif a=='edit_port':
    if not isinstance(d['label'],str):raise core.Refused('Invalid mapping label.')
    local=core.port(d['local']);remote=core.port(d['remote'])
    if local==self.server_port:raise core.Refused('The dashboard listen port cannot be reused.')
    msg=self.ctl.edit_port(d['profile'],d['current'],remote,local,d['label'])
   elif a=='refresh':msg='Local port status refreshed.'
   else:self.logout();return {'message':'Signed out. Active tunnels continue.'}
   return {'message':str(msg),'state':self.status()}
  except core.Refused as e:raise Reject(409,str(e)) from e
  except (ValueError,TypeError,KeyError) as e:raise Reject(400,'Invalid form values.') from e

class Handler(BaseHTTPRequestHandler):
 protocol_version='HTTP/1.0';server_version='PortDesk';sys_version=''
 def setup(self):super().setup();self.connection.settimeout(5)
 def log_message(self,*args):pass
 def respond(self,code,data,ctype='application/json; charset=utf-8'):
  if not isinstance(data,bytes):data=json.dumps(data,ensure_ascii=True,separators=(',',':')).encode()
  self.send_response(code);self.send_header('Content-Type',ctype);self.send_header('Content-Length',str(len(data)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('X-Frame-Options','DENY');self.send_header('Referrer-Policy','no-referrer');self.send_header('Cross-Origin-Resource-Policy','same-origin');self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'");self.end_headers();self.wfile.write(data)
 def guard(self,post=False):
  if self.client_address[0]!='127.0.0.1':raise Reject(403,'Loopback only.')
  self.server.api.check_request(self.headers.get('Host'),self.headers.get('Origin'),post)
 def body(self):
  if self.headers.get('Content-Type')!='application/json' or self.headers.get('Transfer-Encoding'):raise Reject(415,'JSON only.')
  try:n=int(self.headers.get('Content-Length','0'))
  except ValueError:raise Reject(400,'Invalid message size.')
  if not 1<=n<=8192:raise Reject(413,'Invalid message size.')
  try:data=json.loads(self.rfile.read(n))
  except (ValueError,UnicodeError):raise Reject(400,'Invalid JSON.')
  if not isinstance(data,dict):raise Reject(400,'JSON object required.')
  return data
 def do_GET(self):
  try:
   self.guard();
   if self.path in ASSETS:
    ct,name=ASSETS[self.path];self.respond(200,(BASE/name).read_bytes(),ct);return
   if self.path=='/api/status':self.server.api.authenticate(self.headers.get('Authorization'));self.respond(200,self.server.api.status());return
   raise Reject(404,'Not found.')
  except Reject as e:self.respond(e.code,{'error':e.message})
  except Exception:self.respond(500,{'error':'Dashboard request failed.'})
 def do_POST(self):
  try:
   self.guard(True)
   if self.path=='/api/login':self.respond(200,self.server.api.login(self.body()));return
   if self.path!='/api/action':raise Reject(404,'Not found.')
   self.server.api.authenticate(self.headers.get('Authorization'));self.respond(200,self.server.api.action(self.body()))
  except Reject as e:self.respond(e.code,{'error':e.message})
  except Exception:self.respond(500,{'error':'Operation failed safely; inspect the desktop or terminal status.'})

def main():
 p=argparse.ArgumentParser(description='Port Desk headless loopback dashboard, accessed through SSH.');p.add_argument('--port',type=core.port,default=8765);p.add_argument('--viewer-port',type=core.port,default=8765);p.add_argument('--profiles',type=Path);p.add_argument('--recipes',type=Path,help='Optional owner-maintained recipe file');p.add_argument('--recipes-sha256',help='Exact reviewed recipe file digest');args=p.parse_args()
 if args.port<1024 or args.viewer_port<1024:raise SystemExit('Use nonprivileged ports (1024–65535).')
 if os.name=='nt':
  home=Path(os.environ.get('LOCALAPPDATA',str(Path.home()/'AppData'/'Local')))/'Paraibis'/'PortDesk';sshpath=Path(os.environ.get('SystemRoot',r'C:\Windows'))/'System32'/'OpenSSH'/'ssh.exe';ssh=str(sshpath) if sshpath.is_file() else None;owner=core.windows_owner
 elif sys.platform.startswith('linux'):
  home=Path(os.environ.get('XDG_CONFIG_HOME',str(Path.home()/'.config')))/'paraibis'/'portdesk';ssh=shutil.which('ssh');owner=linux_owner
 else:raise SystemExit('Windows or Linux required.')
 profile= args.profiles or home/'profiles.json';store=core.ProfileStore(profile);projects=None
 if bool(args.recipes)!=bool(args.recipes_sha256):raise SystemExit('Supply both --recipes and --recipes-sha256, or neither.')
 if args.recipes:
  if not sys.platform.startswith('linux'):raise SystemExit('Project launcher R4 is qualified for Linux rehearsal recipes only.')
  projects=Projects(load_recipes(args.recipes,args.recipes_sha256),profile.parent/'project-logs')
 try:
  with store as profiles:
   desk=core.Desk(profiles,ssh,profile.parent/'logs',owner=owner);ctl=Controller(desk,store)
   try:
    if any(str(args.port) in p['forwards'] for p in profiles.values()):raise core.Refused('Dashboard port already assigned to a saved mapping. Pick another port.')
    with HTTPServer(('127.0.0.1',args.port),Handler) as server:
     server.api=Api(ctl,args.port,args.viewer_port,projects=projects);print(f'Port Desk R8 browser mode • Local only: http://127.0.0.1:{args.port}',flush=True);print(f'If forwarded over SSH, open http://127.0.0.1:{args.viewer_port} in your browser.',flush=True);print('Temporary code (enter in browser, never share): '+server.api.code,flush=True);print('No connections start automatically. Ctrl+C stops dashboard-owned tunnels.',flush=True)
     try:server.serve_forever()
     except KeyboardInterrupt:pass
   finally:
    for err in ctl.close():print('Stop error:',err,file=sys.stderr)
    if projects:
     for err in projects.close():print('Project stop error:',err,file=sys.stderr)
 except (OSError,core.Refused) as e:raise SystemExit(str(e))
if __name__=='__main__':main()
