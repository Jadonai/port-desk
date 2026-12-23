#!/usr/bin/env python3
"""Explicit loopback SSH preview forwards. No auto-connect, scans or external process termination."""
from __future__ import annotations
import argparse,ipaddress,json,os,re,shlex,shutil,socket,subprocess,sys,time,webbrowser
from pathlib import Path

NAME=re.compile(r'^[A-Za-z0-9][A-Za-z0-9_-]{0,39}$')
USER=re.compile(r'^[A-Za-z0-9_][A-Za-z0-9_.-]{0,63}$')
HOST=re.compile(r'^[A-Za-z0-9][A-Za-z0-9.-]{0,252}$')
class Refused(Exception):pass
def name(v):
 if not isinstance(v,str) or not NAME.fullmatch(v):raise Refused('Use a simple name (letters, numbers, _ or -).')
 return v
def port(v):
 try:n=int(v)
 except (TypeError,ValueError):raise Refused('Port must be an integer from 1 to 65535.')
 if isinstance(v,bool) or str(v).strip()!=str(n) or not 1<=n<=65535:raise Refused('Port must be an integer from 1 to 65535.')
 return n
def ssh_target(host,user,ssh_port):
 if not isinstance(host,str) or not HOST.fullmatch(host) or '..' in host or host.endswith('.') or host.startswith('-'):raise Refused('Use an explicitly approved IPv4/DNS hostname (not an SSH option, wildcard, or URI).')
 if not isinstance(user,str) or not USER.fullmatch(user):raise Refused('Enter the existing SSH username only.')
 return host,user,port(ssh_port)
def clean_profile(raw):
 if not isinstance(raw,dict) or set(raw)!= {'host','user','ssh_port','key','forwards'}:raise Refused('Unexpected profile fields.')
 host,user,p=ssh_target(raw['host'],raw['user'],raw['ssh_port'])
 key=raw['key']
 if key is not None and (not isinstance(key,str) or not key or '\n' in key or '\r' in key or '\x00' in key):raise Refused('Invalid identity path.')
 if not isinstance(raw['forwards'],dict):raise Refused('Invalid forward list.')
 fw={}
 for k,v in raw['forwards'].items():
  local=port(k)
  if local<1024:raise Refused('Use local preview ports 1024–65535.')
  if not isinstance(v,dict) or set(v)!= {'remote','label'} or not isinstance(v['label'],str) or len(v['label'])>80 or any(ord(c)<32 for c in v['label']):raise Refused('Invalid forward entry.')
  fw[str(local)]={'remote':port(v['remote']),'label':v['label']}
 return dict(host=host,user=user,ssh_port=p,key=key,forwards=fw)
def ssh_command(ssh,profile,local,remote):
 p=clean_profile(profile);local=port(local);remote=port(remote)
 if local<1024:raise Refused('Use local preview ports 1024–65535.')
 # Ignore inherited SSH config to exclude ProxyCommand, arbitrary LocalCommand, and hidden extra forwards.
 # OpenSSH's default known_hosts and standard agent keys still apply. No shell, no password prompts.
 a=[ssh,'-F','none','-N','-T','-p',str(p['ssh_port']),
 '-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','UpdateHostKeys=no',
 '-o','PasswordAuthentication=no','-o','KbdInteractiveAuthentication=no','-o','PubkeyAuthentication=yes',
 '-o','PreferredAuthentications=publickey','-o','ForwardAgent=no','-o','ForwardX11=no',
 '-o','PermitLocalCommand=no','-o','ExitOnForwardFailure=yes','-o','ConnectTimeout=10',
 '-o','ServerAliveInterval=20','-o','ServerAliveCountMax=3','-o','GatewayPorts=no',
 '-L',f'127.0.0.1:{local}:127.0.0.1:{remote}']
 if p['key']:
  key=Path(p['key']).expanduser().resolve()
  if not key.is_file():raise Refused('Specified identity file does not exist. No key was read.')
  a+=['-i',str(key),'-o','IdentitiesOnly=yes']
 return a+[p['user']+'@'+p['host']]
def parse_netstat(raw,local):
 result=set()
 for line in raw.splitlines():
  cols=line.split()
  # Windows: TCP local remote LISTENING PID; don't match established sessions.
  if len(cols)!=5 or cols[0].upper()!='TCP' or cols[3].upper()!='LISTENING':continue
  addr=cols[1];host,sep,p=addr.rpartition(':')
  if not sep or p!=str(local):continue
  host=host.strip('[]')
  if host not in ('127.0.0.1','0.0.0.0','::','::1'):continue
  try:pid=int(cols[4])
  except ValueError:continue
  if pid>0:result.add(pid)
 return result
def windows_owner(local):
 if os.name!='nt':return None
 exe=Path(os.environ.get('SystemRoot',r'C:\Windows'))/'System32'/'netstat.exe'
 try:r=subprocess.run([str(exe),'-a','-n','-o','-p','TCP'],capture_output=True,text=True,timeout=8,check=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
 except (OSError,subprocess.SubprocessError):return None
 return parse_netstat(r.stdout,local)
def bindable(local):
 try:
  with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as s:
   if os.name=='nt' and hasattr(socket,'SO_EXCLUSIVEADDRUSE'):s.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
   s.bind(('127.0.0.1',local));return True
 except OSError:return False
def spawn(argv,log):
 kwargs={'stdin':subprocess.DEVNULL,'stdout':log,'stderr':log,'shell':False}
 if os.name=='nt':kwargs['creationflags']=getattr(subprocess,'CREATE_NO_WINDOW',0)
 return subprocess.Popen(argv,**kwargs)
class Desk:
 def __init__(self,profiles,ssh,logdir,owner=windows_owner,probe=bindable,launch=spawn,clock=time.monotonic,sleep=time.sleep):
  self.profiles=profiles;self.ssh=ssh;self.logdir=Path(logdir);self.owner=owner;self.probe=probe;self.launch=launch;self.clock=clock;self.sleep=sleep;self.managed={}
 def profile(self,n):
  if n not in self.profiles:raise Refused('Unknown named profile. Create an explicitly approved target first.')
  return self.profiles[n]
 def mapping(self,n,p):
  prof=self.profile(n);p=port(p)
  if str(p) not in prof['forwards']:raise Refused('Unknown port under that profile. Add a mapping first.')
  return prof,prof['forwards'][str(p)]
 def profile_add(self,n,host,user,ssh_port):
  n=name(n)
  if n in self.profiles:raise Refused('Profile already exists; remove its forwards before deleting it.')
  host,user,p=ssh_target(host,user,ssh_port)
  self.profiles[n]=dict(host=host,user=user,ssh_port=p,key=None,forwards={})
 def add(self,n,local,remote,label=''):
  prof=self.profile(n);local=port(local);remote=port(remote)
  if local<1024:raise Refused('Use local preview ports 1024–65535.')
  if any(ord(c)<32 for c in label) or len(label)>80:raise Refused('Label too long/invalid.')
  if any(str(local) in p['forwards'] for p in self.profiles.values()):raise Refused('Local port already saved. Use a different port or remove the existing mapping.')
  prof['forwards'][str(local)]={'remote':remote,'label':label}
 def key(self,n,p):
  prof=self.profile(n)
  if any(k[0]==n for k in self.managed):raise Refused('Stop owned forwards before changing key path.')
  if p=='none':prof['key']=None;return
  q=Path(p).expanduser().resolve()
  if not q.is_file():raise Refused('Identity file path does not exist.')
  prof['key']=str(q)
 def status(self,local,n=None):
  local=port(local);owners=self.owner(local)
  item=self.managed.get((n,local)) if n else None
  if item is None and n is None:item=next((v for (pr,p),v in self.managed.items() if p==local),None)
  if item:
   proc,log=item
   if proc.poll() is None:
    if owners=={proc.pid}:return f'MANAGED LISTENING (PID {proc.pid}; upstream not tested)'
    return f'MANAGED PROCESS {proc.pid}; listener ownership unconfirmed'
   return f'MANAGED EXITED ({proc.returncode}); not listening under manager'
  if owners:return 'EXTERNAL LISTENER PID(s) '+','.join(map(str,sorted(owners)))
  return 'LOCAL AVAILABLE' if self.probe(local) else 'LOCAL OCCUPIED (owner unavailable)'
 def stop(self,n,local):
  key=(n,port(local));item=self.managed.get(key)
  if item is None:raise Refused('Not owned by this manager. Existing/external process intentionally left unchanged.')
  proc,log=item
  # Popen is this manager's original process handle, never a reattached PID.
  # Never terminate anything if child already exited; Windows Popen uses process handle.
  if proc.poll() is None:
   proc.terminate()
   try:proc.wait(timeout=5)
   except subprocess.TimeoutExpired:
    if proc.poll() is None:proc.kill()
    proc.wait(timeout=5)
  log.close();del self.managed[key]
 def start(self,n,local):
  local=port(local);prof,m=self.mapping(n,local);key=(n,local)
  if key in self.managed:
   if self.managed[key][0].poll() is None:raise Refused('Already managed; stop it first.')
   self.stop(n,local)
  if not self.ssh:raise Refused('Windows OpenSSH ssh.exe is unavailable. Install the optional OpenSSH Client first.')
  seen=self.owner(local)
  if seen is None:raise Refused('Unable to verify local listener ownership. No SSH started.')
  if seen or not self.probe(local):raise Refused('Local port is occupied. No existing process was stopped.')
  argv=ssh_command(self.ssh,prof,local,m['remote'])
  self.logdir.mkdir(parents=True,exist_ok=True);logpath=self.logdir/f'{n}-{local}.log'
  log=logpath.open('ab',buffering=0)
  try:proc=self.launch(argv,log)
  except BaseException:log.close();raise
  self.managed[key]=(proc,log)
  deadline=self.clock()+15
  try:
   while self.clock()<deadline:
    if proc.poll() is not None:raise Refused(f'SSH ended ({proc.returncode}); inspect {logpath.name}. No tunnel claimed.')
    own=self.owner(local)
    if own=={proc.pid}:return f'Managed local listener ready on 127.0.0.1:{local}; upstream service not tested.'
    if own and own!={proc.pid}:raise Refused('Listener is owned by another process; leaving it untouched.')
    self.sleep(.3)
   raise Refused('Could not verify the SSH listener within 15 seconds.')
  except BaseException:
   try:self.stop(n,local)
   except Exception:pass
   raise
 def remove(self,n,local):
  local=port(local);prof,_=self.mapping(n,local)
  if (n,local) in self.managed:self.stop(n,local)
  del prof['forwards'][str(local)]
 def close(self):
  errors=[]
  for n,p in list(self.managed):
   try:self.stop(n,p)
   except Exception as e:errors.append(str(e))
  return errors
 def open(self,n,local,path='/'):
  local=port(local);self.mapping(n,local)
  if not self.status(local,n).startswith('MANAGED LISTENING'):raise Refused('Open only a verified manager-owned listener. External listeners remain untouched.')
  if not isinstance(path,str) or not path.startswith('/') or path.startswith('//') or '\\' in path or any(ord(c)<32 for c in path):raise Refused('Use a local relative path beginning with / (no external URL).')
  return f'http://127.0.0.1:{local}'+path
class ProfileStore:
 def __init__(self,path):
  self.path=Path(path);self.lock=None
 def __enter__(self):
  self.path.parent.mkdir(parents=True,exist_ok=True);lp=self.path.with_suffix('.lock')
  self.lock=lp.open('a+b');self.lock.seek(0)
  if self.lock.read(1)==b'':self.lock.write(b'0');self.lock.flush()
  self.lock.seek(0)
  try:
   if os.name=='nt':
    import msvcrt;msvcrt.locking(self.lock.fileno(),msvcrt.LK_NBLCK,1)
   else:
    import fcntl;fcntl.flock(self.lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
  except OSError:self.lock.close();raise Refused('Another Port Desk instance owns this profile store.')
  if not self.path.exists():return {}
  try:
   raw=json.loads(self.path.read_text(encoding='utf-8'))
   if set(raw)!={'version','profiles'} or raw['version']!=1 or not isinstance(raw['profiles'],dict):raise Refused('Invalid profile file.')
   profiles={name(n):clean_profile(p) for n,p in raw['profiles'].items()}
   ports=[k for p in profiles.values() for k in p['forwards']]
   if len(ports)!=len(set(ports)):raise Refused('Duplicate saved local ports.')
   return profiles
  except Exception:self.__exit__(None,None,None);raise
 def save(self,p):
  value={'version':1,'profiles':{name(n):clean_profile(v) for n,v in p.items()}}
  temp=self.path.with_suffix('.tmp')
  with temp.open('w',encoding='utf-8') as f:json.dump(value,f,indent=2);f.write('\n');f.flush();os.fsync(f.fileno())
  os.replace(temp,self.path)
 def __exit__(self,*_):
  if self.lock and not self.lock.closed:self.lock.close()
HELP="""Commands (nothing connects automatically):
 profile NAME HOST USER [SSH_PORT]   save explicitly approved target
 key NAME "C:/path/to/private_key"    specify existing key path; key NAME none = default/agent
 add NAME LOCAL REMOTE [LABEL]        save one 127.0.0.1 → remote 127.0.0.1 mapping
 start NAME LOCAL                     connect that one mapping
 stop NAME LOCAL                      stop only this desk's original child process
 remove NAME LOCAL                    remove mapping; if owned, stop own child only
 list                                 show saved mappings and local owner/conflict state
 check LOCAL                          inspect one local port, no scan
 open NAME LOCAL [/path]              open owned localhost preview by explicit choice
 delete NAME                          delete an empty profile
 help | quit                           quit stops only this desk's tunnels
"""
def run():
 if os.name!='nt':print('Port Desk is intended for Windows OpenSSH. Linux tests are supported; real execution is Windows-only.');return 2
 home=Path(os.environ.get('LOCALAPPDATA',str(Path.home()/'AppData'/'Local')))/'Paraibis'/'PortDesk'
 parser=argparse.ArgumentParser();parser.add_argument('--profiles',type=Path,default=home/'profiles.json');a=parser.parse_args()
 store=ProfileStore(a.profiles)
 syspath=Path(os.environ.get('SystemRoot',r'C:\Windows'))/'System32'/'OpenSSH'/'ssh.exe'
 ssh=str(syspath) if syspath.is_file() else None
 try:
  with store as profiles:
   desk=Desk(profiles,ssh,a.profiles.parent/'logs')
   print('Paraibis Port Desk • all preview ports from one terminal');print(HELP)
   try:
    while True:
     try:parts=shlex.split(input('portdesk> '),posix=True)
     except EOFError:break
     except ValueError as e:print('Invalid quoting:',e);continue
     if not parts:continue
     cmd,*v=parts
     try:
      if cmd in ('quit','exit') and not v:break
      elif cmd=='help' and not v:print(HELP)
      elif cmd=='profile' and len(v) in (3,4):
       n,host,user=v[:3];p=v[3] if len(v)==4 else '22'
       ssh_target(host,user,p);name(n)
       if input(f'Approve this exact SSH endpoint {user}@{host}:{p}? Type YES: ')!='YES':print('Not saved.');continue
       desk.profile_add(n,host,user,p);store.save(profiles);print('Profile saved; not connected.')
      elif cmd=='key' and len(v)==2:desk.key(*v);store.save(profiles);print('Key path preference saved.')
      elif cmd=='add' and len(v)>=3:desk.add(v[0],v[1],v[2],' '.join(v[3:]));store.save(profiles);print('Mapping saved. Use start to connect.')
      elif cmd=='start' and len(v)==2:print(desk.start(*v))
      elif cmd=='stop' and len(v)==2:desk.stop(*v);print('Manager-owned SSH process stopped.')
      elif cmd=='remove' and len(v)==2:desk.remove(*v);store.save(profiles);print('Mapping removed. External processes untouched.')
      elif cmd=='delete' and len(v)==1:
       if desk.profile(v[0])['forwards']:raise Refused('Remove all mappings first.')
       del profiles[v[0]];store.save(profiles);print('Profile deleted.')
      elif cmd=='list' and not v:
       for n,p in profiles.items():
        print(f'{n}: {p["user"]}@{p["host"]}:{p["ssh_port"]}')
        for l,m in sorted(p['forwards'].items(),key=lambda x:int(x[0])):print(f'  {l} → {m["remote"]} {m["label"]} | {desk.status(int(l),n)}')
       if not profiles:print('No profiles saved.')
      elif cmd=='check' and len(v)==1:print(desk.status(v[0]))
      elif cmd=='open' and len(v) in (2,3):url=desk.open(*v);webbrowser.open(url);print(url)
      else:print('Unknown command or arguments. Type help.')
     except (Refused,OSError,subprocess.SubprocessError) as e:print('HOLD:',e)
   finally:
    if desk.managed:print('Stopping only this manager’s own SSH processes.')
    for e in desk.close():print('Unable to confirm one child stopped:',e)
  return 0
 except (Refused,ValueError,OSError) as e:print('HOLD:',e);return 2
if __name__=='__main__':sys.exit(run())
