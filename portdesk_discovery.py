"""Explicit one-port Linux process directory discovery and user-operated SSH shells.
Does not read command lines, environment, secrets, files, or list unrelated ports.
"""
from __future__ import annotations
import json, os, shlex, shutil, subprocess, sys
from pathlib import Path, PurePosixPath
import portdesk as core

# The remote command is fixed; only the destination port is substituted after
# strict integer validation. No arbitrary commands are accepted by this API.
DISCOVERY_SCRIPT=r'''import json,os,re,subprocess,sys
port=int(sys.argv[1]); result={"port":port,"state":"UNKNOWN","processes":[]}
try:
 r=subprocess.run(["ss","-H","-ltnp","sport","=",":"+str(port)],capture_output=True,text=True,timeout=4,check=True)
 endpoints=[];pids=set();unknown=False
 for line in r.stdout.splitlines():
  f=line.split()
  if len(f)<5 or f[0]!="LISTEN":continue
  host,sep,num=f[3].rpartition(":")
  if not sep or num!=str(port):continue
  ends=host.strip("[]");endpoints.append(ends)
  ids={int(v) for v in re.findall(r"\bpid=(\d+)\b",line) if int(v)>0}
  if not ids:unknown=True
  pids.update(ids)
 if not endpoints:result["state"]="AVAILABLE"
 elif unknown or len(pids)!=1:result["state"]="HOLD — ambiguous or inaccessible listener"
 else:
  pid=next(iter(pids));root="/proc/"+str(pid)
  if os.stat(root).st_uid!=os.getuid():result["state"]="HOLD — different process owner"
  else:
   cwd=os.readlink(root+"/cwd");exe=os.path.basename(os.readlink(root+"/exe"))
   # Confirm the listener still has the same PID and non-changing verified owner.
   r2=subprocess.run(["ss","-H","-ltnp","sport","=",":"+str(port)],capture_output=True,text=True,timeout=4,check=True)
   if r2.stdout.strip()!=r.stdout.strip() or os.stat(root).st_uid!=os.getuid() or os.readlink(root+"/cwd")!=cwd:result["state"]="HOLD — listener changed"
   else:
    result["state"]="FOUND";result["processes"]=[{"pid":pid,"directory":cwd,"program":exe,"binding":"loopback" if all(h in ("127.0.0.1","::1") for h in endpoints) else "non-loopback"}]
except (OSError,subprocess.SubprocessError,ValueError):result["state"]="HOLD — discovery unavailable"
print(json.dumps(result,separators=(",",":")))'''

def ssh_base(ssh,profile):
 if not ssh:raise core.Refused('OpenSSH Client is unavailable.')
 p=core.clean_profile(profile)
 argv=[ssh,'-F','none','-p',str(p['ssh_port']),'-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','UpdateHostKeys=no','-o','PasswordAuthentication=no','-o','KbdInteractiveAuthentication=no','-o','PubkeyAuthentication=yes','-o','PreferredAuthentications=publickey','-o','ForwardAgent=no','-o','ForwardX11=no','-o','PermitLocalCommand=no','-o','ClearAllForwardings=yes','-o','ConnectTimeout=10','-o','ServerAliveInterval=20','-o','ServerAliveCountMax=3']
 if p['key']:
  key=Path(p['key']).expanduser().resolve()
  if not key.is_file():raise core.Refused('Specified SSH identity path does not exist.')
  argv+=['-i',str(key),'-o','IdentitiesOnly=yes']
 return argv,p['user']+'@'+p['host']
def terminal_command(ssh,profile):
 argv,target=ssh_base(ssh,profile)
 return argv+['-tt',target] # interactive user-owned shell; no command suffix

def open_terminal(ssh,profile):
 argv=terminal_command(ssh,profile)
 if os.name=='nt':
  subprocess.Popen(argv,creationflags=subprocess.CREATE_NEW_CONSOLE,shell=False)
 elif sys.platform.startswith('linux'):
  choices=[('gnome-terminal',['--']),('konsole',['-e']),('xterm',['-e']),('x-terminal-emulator',['-e'])]
  for name,opts in choices:
   exe=shutil.which(name)
   if exe:
    subprocess.Popen([exe]+opts+argv,shell=False)
    break
  else:raise core.Refused('No supported graphical terminal found. Use your normal SSH terminal instead.')
 else:raise core.Refused('Interactive terminals are supported on Windows and Linux.')
 return 'SSH terminal opened. Type commands yourself; Port Desk does not send commands to it.'

def discovery_command(ssh,profile,remote):
 port=core.port(remote);argv,target=ssh_base(ssh,profile)
 remote_command='python3 -c '+shlex.quote(DISCOVERY_SCRIPT)+' '+str(port)
 return argv+['-T',target,remote_command]

def parse_result(raw,requested):
 if not isinstance(raw,str) or len(raw)>16384:raise core.Refused('Discovery returned an oversized or invalid response.')
 try:d=json.loads(raw)
 except (ValueError,TypeError):raise core.Refused('Remote host did not return a Linux discovery result.')
 if not isinstance(d,dict) or set(d)!={'port','state','processes'} or d['port']!=core.port(requested) or not isinstance(d['processes'],list):raise core.Refused('Malformed discovery result.')
 allowed={'AVAILABLE','FOUND','HOLD — ambiguous or inaccessible listener','HOLD — different process owner','HOLD — listener changed','HOLD — discovery unavailable','UNKNOWN'}
 if d['state'] not in allowed:raise core.Refused('Unrecognized discovery state.')
 if d['state']!='FOUND':
  if d['processes']:raise core.Refused('Unexpected process data.')
  return f"Remote port {requested}: {d['state']}. No changes made."
 if len(d['processes'])!=1:raise core.Refused('Ambiguous listener identity.')
 x=d['processes'][0]
 if not isinstance(x,dict) or set(x)!={'pid','directory','program','binding'} or type(x['pid'])!=int or x['pid']<=0 or x['binding'] not in ('loopback','non-loopback'):raise core.Refused('Invalid process record.')
 for k in ('directory','program'):
  if not isinstance(x[k],str) or not x[k] or len(x[k])>4096 or any(ord(c)<32 for c in x[k]):raise core.Refused('Unsafe process metadata.')
 if not PurePosixPath(x['directory']).is_absolute() or '/' in x['program']:raise core.Refused('Invalid Linux process metadata.')
 return f"Remote port {requested}: {x['program']} (PID {x['pid']}, {x['binding']})\nApplication working directory: {x['directory']}\nThis is a directory observation, not a launch command. No changes made."

def discover(ssh,profile,remote,run=subprocess.run):
 argv=discovery_command(ssh,profile,remote)
 kwargs={'capture_output':True,'text':True,'timeout':15,'shell':False,'check':False}
 if os.name=='nt':kwargs['creationflags']=getattr(subprocess,'CREATE_NO_WINDOW',0)
 try:r=run(argv,**kwargs)
 except (OSError,subprocess.SubprocessError) as e:raise core.Refused('Read-only port discovery did not complete. Use the approved host’s normal SSH connection.') from e
 if r.returncode!=0:raise core.Refused('Linux port discovery unavailable on this host. No command execution beyond the selected inspection.')
 return parse_result(r.stdout,remote)
