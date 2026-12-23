"""Host-only, explicitly allowlisted project rehearsal starter for Port Desk.
No web-supplied commands, no git pull, no broad process killing, no public listener.
"""
from __future__ import annotations
import hashlib,hmac,json,os,re,shutil,subprocess,time
from pathlib import Path
import portdesk as core
SHA=re.compile(r'^[0-9a-f]{40}$');HEX=re.compile(r'^[0-9a-f]{64}$')
class ProjectHold(core.Refused):pass

def safe_str(v,what,limit=400):
 if not isinstance(v,str) or not v or len(v)>limit or any(ord(c)<32 for c in v):raise ProjectHold('Invalid '+what)
 return v

def load_recipes(path,approved_sha256,base_home=None):
 # Only the machine owner can supply an exact digest through the launch command.
 if not isinstance(approved_sha256,str) or not HEX.fullmatch(approved_sha256):raise ProjectHold('Supply the locally reviewed recipe file SHA256.')
 raw=Path(path).read_bytes()
 if len(raw)>65536 or not hmac.compare_digest(hashlib.sha256(raw).hexdigest(),approved_sha256):raise ProjectHold('Recipe digest changed; approve the exact local file again.')
 d=json.loads(raw);home=Path(base_home or Path.home()).resolve()
 if set(d)!={'schema','projects'} or d['schema']!=1 or not isinstance(d['projects'],list) or not 1<=len(d['projects'])<=20:raise ProjectHold('Invalid projects recipe file.')
 result={};ports=set()
 for x in d['projects']:
  if set(x)!={'id','label','root','commit','port','checks','launch','ready_markers'}:raise ProjectHold('Unexpected project configuration fields.')
  key=core.name(x['id']); label=safe_str(x['label'],'label',90);commit=x['commit'];port=core.port(x['port'])
  if key in result or port in ports or port<1024 or not isinstance(commit,str) or not SHA.fullmatch(commit):raise ProjectHold('Duplicate/invalid project, port or pinned commit.')
  root=Path(safe_str(x['root'],'root')).expanduser().resolve()
  if not root.is_absolute() or not root.is_relative_to(home) or root==home:raise ProjectHold('Project directory must be an explicit owner-home subdirectory.')
  if not isinstance(x['checks'],list) or len(x['checks'])>6 or not isinstance(x['launch'],list):raise ProjectHold('Invalid project commands.')
  def argv(values,launch=False):
   if not isinstance(values,list) or not 1<=len(values)<=8:raise ProjectHold('Expected a short Node argv list.')
   vals=[safe_str(q,'argument') for q in values]
   # Only local .cjs scripts. No arbitrary shell, -e flags, eval, command strings, or pipe syntax.
   script=vals[1] if vals[0]=='--check' and not launch and len(vals)==2 else vals[0]
   if not re.fullmatch(r'[A-Za-z0-9_.-]+\.cjs',script) or script.startswith('-'):raise ProjectHold('Only an explicit repository .cjs script is supported.')
   if launch and not script.startswith('rehearse-'):raise ProjectHold('Launch script must be a named rehearsal script.')
   for val in vals[1:] if vals[0]!='--check' else vals[2:]:
    if val.startswith('-') or any(c in val for c in ('\n','\r','\x00')):raise ProjectHold('Unsafe script argument.')
   vals=[str(Path(q).expanduser()) if q.startswith('~/') else q for q in vals]
   return vals
  def markers(m):
   if not isinstance(m,list) or len(m)>8:return None
   return [safe_str(y,'verification marker',250) for y in m]
  checks=[]
  for c in x['checks']:
   if set(c)!={'argv','markers'}:raise ProjectHold('Invalid check fields.')
   m=markers(c['markers']);
   if m is None:raise ProjectHold('Invalid preflight markers.')
   checks.append({'argv':argv(c['argv']),'markers':m})
  ready=markers(x['ready_markers']);launch=argv(x['launch'],True)
  if not ready or not any(f'http://127.0.0.1:{port}' in m for m in ready):raise ProjectHold('Expected loopback-ready marker required.')
  result[key]=dict(id=key,label=label,root=root,commit=commit,port=port,checks=checks,launch=launch,ready_markers=ready);ports.add(port)
 return result

def loopback_listener(port):
 # Strictly query the selected local port; no network scans. For ownership unknown, fail closed.
 ss=shutil.which('ss');
 if not ss:return None
 try:r=subprocess.run([ss,'-H','-ltnp','sport','=',f':{int(port)}'],capture_output=True,text=True,timeout=5,check=True)
 except (OSError,subprocess.SubprocessError):return None
 pids=set()
 for line in r.stdout.splitlines():
  x=line.split()
  if len(x)<5 or x[0]!='LISTEN':continue
  host,sep,p=x[3].rpartition(':')
  if not sep or p!=str(port):continue
  if host.strip('[]') not in ('127.0.0.1','::1'):return None
  found={int(v) for v in re.findall(r'\bpid=(\d+)\b',line)}
  if not found:return None
  pids.update(found)
 return pids

def clean_env():
 return {**{k:v for k,v in os.environ.items() if k in ('HOME','USER','LOGNAME','PATH','LANG','LC_ALL','LC_CTYPE','TMPDIR','XDG_RUNTIME_DIR')},'GIT_OPTIONAL_LOCKS':'0','GIT_TERMINAL_PROMPT':'0'}
def execute(argv,cwd,timeout=35):
 # bounded stdout/stderr: file capture avoids exposing logs to browser or holding unbounded terminal output in UI.
 # The approved recipes only run pinned local scripts; no proxy and no shell.
 try:
  r=subprocess.run(argv,cwd=cwd,env=clean_env(),stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=timeout,check=False)
 except (OSError,subprocess.TimeoutExpired) as e:raise ProjectHold('Preflight command could not finish within its safe timeout.') from e
 if len(r.stdout)>1024*1024:raise ProjectHold('Preflight output exceeded one MiB.')
 if r.returncode:raise ProjectHold('Preflight command failed; inspect the host command manually.')
 return r.stdout.decode(errors='replace')
def spawn(argv,cwd,log):return subprocess.Popen(argv,cwd=cwd,env=clean_env(),stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,shell=False)
class Projects:
 def __init__(self,recipes,logdir,listener=loopback_listener,runner=execute,launch=spawn,clock=time.monotonic,sleep=time.sleep,node=None,git=None,health=None):
  self.recipes=recipes;self.logdir=Path(logdir);self.listener=listener;self.runner=runner;self.launch=launch;self.clock=clock;self.sleep=sleep;self.node=node or shutil.which('node');self.git=git or shutil.which('git');self.health=health or self.host_health;self.owned={}
 def host_health(self):
  # Refuse new launches during known heavy CPU/storage pressure. No process adjustment.
  try:
   load=os.getloadavg()[0];cpu=os.cpu_count() or 1
   if load>cpu*1.5:raise ProjectHold('Host load is high; try again once it settles.')
  except AttributeError:pass
 def project(self,key):
  try:return self.recipes[key]
  except (KeyError,TypeError):raise ProjectHold('Unknown approved project.')
 def status(self):
  rows=[]
  for key,p in sorted(self.recipes.items()):
   owned=self.owned.get(key);listen=self.listener(p['port'])
   if owned and owned[0].poll() is None:state='ON' if listen=={owned[0].pid} else 'CHECK'
   elif listen is None:state='HOLD — OWNERSHIP UNKNOWN'
   elif listen:state='EXTERNAL — ALREADY SERVING'
   else:state='OFF'
   rows.append({'id':key,'label':p['label'],'port':p['port'],'status':state,'commit':p['commit'][:12]})
  return rows
 def check_revision(self,p):
  if not self.git or not self.node: raise ProjectHold('Git and Node must already be installed.')
  if not p['root'].is_dir():raise ProjectHold('Pinned project directory is missing.')
  sha=self.runner([self.git,'rev-parse','HEAD'],p['root'],10).strip()
  if sha!=p['commit']:raise ProjectHold('Git commit differs from approved recipe. Update separately; do not silently pull.')
  changes=self.runner([self.git,'status','--porcelain','--untracked-files=normal'],p['root'],10)
  if changes.strip():raise ProjectHold('Project has local changes. Review and pin a clean rehearsal commit first.')
  for c in p['checks']+[{'argv':p['launch']}]:
   v=c['argv'];script=v[1] if v[0]=='--check' else v[0];f=(p['root']/script).resolve()
   if not f.is_file() or f.parent!=p['root']:raise ProjectHold('Pinned local script missing or symlinked outside the project.')
 def start(self,key):
  p=self.project(key);self.health();listen=self.listener(p['port'])
  if listen is None or listen:raise ProjectHold('Existing listener or unknown ownership; leave it untouched. Open the existing preview or stop its original terminal yourself.')
  if key in self.owned:
   if self.owned[key][0].poll() is None:raise ProjectHold('This project already has a manager-owned process.')
   self.stop(key)
  self.check_revision(p)
  for c in p['checks']:
   got=self.runner([self.node]+c['argv'],p['root'],35)
   if not all(m in got for m in c['markers']):raise ProjectHold('Expected rehearsal verification gate is missing.')
  self.health();self.check_revision(p)
  if self.listener(p['port'])!=set():raise ProjectHold('Port is no longer clear; no process launched.')
  self.logdir.mkdir(parents=True,exist_ok=True);path=self.logdir/f'{key}.log';log=path.open('wb',buffering=0)
  try:proc=self.launch([self.node]+p['launch'],p['root'],log)
  except Exception:log.close();raise
  self.owned[key]=(proc,log);deadline=self.clock()+35
  try:
   while self.clock()<deadline:
    if proc.poll() is not None:raise ProjectHold('Rehearsal process exited; inspect the private local log.')
    ls=self.listener(p['port'])
    if ls is None or (ls and ls!={proc.pid}):raise ProjectHold('Listener ownership or loopback binding cannot be verified.')
    if ls=={proc.pid}:
     if path.stat().st_size>1024*1024:raise ProjectHold('Unexpected rehearsal output size.')
     output=path.read_text(errors='replace')
     if all(m in output for m in p['ready_markers']):return 'Verified rehearsal is listening on its approved loopback port.'
    self.sleep(.4)
   raise ProjectHold('Rehearsal readiness timed out; no unrelated process stopped.')
  except BaseException:
   try:self.stop(key)
   except Exception:pass
   raise
 def stop(self,key):
  if key not in self.owned:raise ProjectHold('Not a manager-owned process. Existing rehearsal left untouched.')
  proc,log=self.owned[key]
  if proc.poll() is None:
   proc.terminate()
   try:proc.wait(timeout=5)
   except subprocess.TimeoutExpired:raise ProjectHold('Owned process did not stop; inspect its original session. No forced kill.')
  log.close();del self.owned[key]
  return 'Manager-owned rehearsal stopped. Other services unchanged.'
 def close(self):
  errors=[]
  for key in list(self.owned):
   try:self.stop(key)
   except Exception as e:errors.append(str(e))
  return errors
