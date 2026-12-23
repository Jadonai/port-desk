"""Read-only, selected-port socket metadata. No traffic payloads, scans or automatic blocking."""
from __future__ import annotations
import datetime, ipaddress, os, shutil, subprocess, sys
from pathlib import Path
import portdesk as core

def endpoint(value):
    host,sep,p=value.rpartition(':')
    if not sep: return None
    try: return int(p), ipaddress.ip_address(host.strip('[]').split('%')[0])
    except ValueError:
        try: return int(p),None
        except ValueError: return None

def parse_sockets(raw, selected, windows=False):
    selected=core.port(selected)
    counts={'established':0,'pending':0,'other':0,'non_loopback_peers':0}
    for line in raw.splitlines():
        f=line.split()
        if windows:
            if len(f)!=5 or f[0].upper()!='TCP':continue
            local,peer,state=f[1],f[2],f[3].upper()
        else:
            if len(f)<5:continue
            state,local,peer=f[0].upper(),f[3],f[4]
        a,b=endpoint(local),endpoint(peer)
        if not a or a[0]!=selected or state in ('LISTEN','LISTENING'):continue
        if state in ('ESTABLISHED','ESTAB'):counts['established']+=1
        elif state in ('SYN-RECV','SYN_RECV','SYN-RECEIVED','SYN_RECEIVED','SYN-SENT','SYN_SENT'):counts['pending']+=1
        else:counts['other']+=1
        if b and b[1] is not None and not b[1].is_loopback and not b[1].is_unspecified:
            counts['non_loopback_peers']+=1
    return counts

def socket_counts(port):
    port=core.port(port)
    if os.name=='nt':
        exe=Path(os.environ.get('SystemRoot',r'C:\Windows'))/'System32'/'netstat.exe'
        argv=[str(exe),'-a','-n','-o','-p','TCP'];kwargs={'creationflags':getattr(subprocess,'CREATE_NO_WINDOW',0)}
    elif sys.platform.startswith('linux'):
        exe=shutil.which('ss')
        if not exe:raise core.Refused('Local socket tool unavailable.')
        argv=[exe,'-H','-tan','sport','=',f':{port}'];kwargs={}
    else:raise core.Refused('Local connection observations are supported on Windows and Linux.')
    try:r=subprocess.run(argv,capture_output=True,text=True,timeout=5,check=True,shell=False,**kwargs)
    except (OSError,subprocess.SubprocessError) as e:raise core.Refused('Connection snapshot unavailable.') from e
    if len(r.stdout)>1024*1024:raise core.Refused('Socket table exceeds the safe observation limit.')
    return parse_sockets(r.stdout,port,os.name=='nt')

def summarize(status, listeners, counts):
    warnings=[]
    if not counts: warnings.append('Connection visibility unavailable; do not infer safety.')
    if any(x['scope']!='loopback' for x in listeners):
        warnings.append('NON-LOOPBACK LISTENER: this port may be reachable outside the machine. Check binding and firewall.')
    if status.startswith('EXTERNAL') or 'OCCUPIED' in status:
        warnings.append('UNMANAGED LISTENER: Port Desk cannot verify or control its owner.')
    if counts and counts['non_loopback_peers']:
        warnings.append('NON-LOOPBACK PEERS: review whether these connections are expected; not proof of an attack.')
    if not warnings:warnings.append('No selected warning conditions observed in this snapshot. This is not an attack detector.')
    return warnings

def snapshot(ctl,n,local):
    local=core.port(local); mapping=ctl.desk.mapping(n,local)
    status=ctl.desk.status(local,n)
    try: listeners=[x for x in ctl.registry() if x['port']==local]
    except core.Refused: listeners=None
    try: counts=socket_counts(local)
    except core.Refused: counts=None
    notes=summarize(status,listeners or [],counts)
    if listeners is None:notes.append('Listener registry unavailable; binding and owner are not independently verified.')
    return {'time':datetime.datetime.now().astimezone().isoformat(timespec='seconds'),'local':local,'status':status,'listeners':listeners,'counts':counts,'warnings':notes}
