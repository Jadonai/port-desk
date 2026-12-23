#!/usr/bin/env python3
"""Port Desk R8: desktop dashboard over the qualified SSH core."""
from __future__ import annotations
import argparse, copy, os, queue, re, shutil, subprocess, sys, threading, webbrowser
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, simpledialog
import portdesk as core

from portdesk_control import Controller,parse_linux_ss,linux_owner
from portdesk_discovery import discover,open_terminal
from portdesk_insight import snapshot
from portdesk_access import machine_identity,ENVIRONMENTS,AUTH_METHODS,VERSION

class EntryDialog(tk.Toplevel):
    def __init__(self,parent,title,fields,button='Save',extra=None):
        super().__init__(parent);self.title(title);self.transient(parent);self.grab_set();self.resizable(False,False);self.result=None
        content=ttk.Frame(self,padding=20);content.grid(sticky='nsew');self.vars={}
        for i,(key,label,default,choices) in enumerate(fields):
            ttk.Label(content,text=label).grid(row=i,column=0,sticky='w',padx=(0,16),pady=6)
            v=tk.StringVar(value=default);self.vars[key]=v
            w=ttk.Combobox(content,textvariable=v,values=choices,state='readonly',width=32) if choices else ttk.Entry(content,textvariable=v,width=34)
            w.grid(row=i,column=1,sticky='ew',pady=6)
            if i==0:w.focus_set()
        self.start=tk.BooleanVar(value=True)
        if extra:ttk.Checkbutton(content,text=extra,variable=self.start).grid(row=len(fields),column=0,columnspan=2,sticky='w',pady=10)
        actions=ttk.Frame(content);actions.grid(row=len(fields)+1,column=0,columnspan=2,sticky='e',pady=(16,0))
        ttk.Button(actions,text='Cancel',command=self.destroy).pack(side='left',padx=4)
        ttk.Button(actions,text=button,command=self.accept,style='Accent.TButton').pack(side='left',padx=4)
        self.bind('<Escape>',lambda _e:self.destroy());self.bind('<Return>',lambda _e:self.accept());self.protocol('WM_DELETE_WINDOW',self.destroy)
    def accept(self):self.result={k:v.get().strip() for k,v in self.vars.items()};self.result['start']=self.start.get();self.destroy()

class Dashboard:
    def __init__(self,root,ctl):
        self.root,self.ctl=root,ctl;self.jobs=queue.Queue();self.results=queue.Queue();self.busy=False;self.finished=False;self.rowmap={};self.buttons=[]
        self.thread=threading.Thread(target=self.worker,daemon=True,name='portdesk-local-worker');self.thread.start()
        identity=machine_identity();root.title('Paraibis Port Desk • '+VERSION);root.geometry('1080x700');root.minsize(800,520);root.configure(bg='#102b2c')
        st=ttk.Style();st.theme_use('clam');st.configure('.',font=('Segoe UI',11));st.configure('Base.TFrame',background='#f2f6f5');st.configure('Accent.TButton',background='#176a62',foreground='white',padding=(14,9),font=('Segoe UI Semibold',11));st.map('Accent.TButton',background=[('disabled','#b1bcb9'),('active','#13534d')]);st.configure('TButton',padding=(10,8));st.configure('Treeview',rowheight=36,background='white',fieldbackground='white',foreground='#173230');st.configure('Treeview.Heading',font=('Segoe UI Semibold',11),padding=7,background='#e1ebe7');st.map('Treeview',background=[('selected','#d0e8e1')],foreground=[('selected','#102b2c')]);st.configure('TLabel',background='#f2f6f5',foreground='#183230');st.configure('TFrame',background='#f2f6f5')
        header=tk.Frame(root,bg='#102b2c',padx=22,pady=16);header.pack(fill='x');tk.Label(header,text='PARAIBIS  /  PORT DESK',font=('Segoe UI Semibold',20),bg='#102b2c',fg='white').pack(anchor='w');tk.Label(header,text=f"{VERSION} • Managing {identity['hostname']} ({identity['platform']}) • Local SSH preview connections",font=('Segoe UI',11),bg='#102b2c',fg='#b4d6cd').pack(anchor='w',pady=(4,0))
        outer=ttk.Frame(root,padding=18);outer.pack(fill='both',expand=True)
        toolbar=ttk.Frame(outer);toolbar.pack(fill='x',pady=(0,12));self.make_btn(toolbar,'+ Add port',self.add_port,accent=True);self.make_btn(toolbar,'+ New profile',self.add_profile);self.make_btn(toolbar,'Refresh',self.refresh);self.make_btn(toolbar,'Profile settings',self.profile_settings);self.make_btn(toolbar,'SSH terminal',self.ssh_terminal);self.make_btn(toolbar,'Local registry',self.registry);self.alloff_btn=self.make_btn(toolbar,'Turn all off',self.turn_all_off)
        self.count=tk.StringVar(value='Checking saved mappings…');ttk.Label(outer,textvariable=self.count,font=('Segoe UI Semibold',12)).pack(anchor='w',pady=(0,9))
        box=ttk.Frame(outer);self.tree=ttk.Treeview(box,columns=('label','profile','local','remote','state','detail'),show='headings',selectmode='browse');scroll=ttk.Scrollbar(box,orient='vertical',command=self.tree.yview);self.tree.configure(yscrollcommand=scroll.set);scroll.pack(side='right',fill='y');self.tree.pack(side='left',fill='both',expand=True)
        for col,title,width,minimum in [('label','Project / label',180,120),('profile','SSH profile',95,85),('local','Local port',95,75),('remote','Remote port',105,80),('state','Power',100,90),('detail','Connection status',340,170)]:self.tree.heading(col,text=title);self.tree.column(col,width=width,minwidth=minimum,stretch=col in ('label','detail'))
        self.tree.tag_configure('ON',foreground='#177246');self.tree.tag_configure('OCCUPIED',foreground='#a06012');self.tree.tag_configure('CHECK',foreground='#9d6419');self.tree.tag_configure('OFF',foreground='#5b6a67');self.tree.bind('<<TreeviewSelect>>',self.selection_changed);self.tree.bind('<Double-1>',lambda _e:self.open_preview());self.tree.bind('<Return>',lambda _e:self.toggle());self.tree.bind('<ButtonRelease-1>',self.power_cell_clicked)
        footer=ttk.Frame(outer);footer.pack(side='bottom',fill='x',pady=(10,0));controls=ttk.Frame(footer);controls.pack(fill='x',pady=(0,5));self.toggle_btn=self.make_btn(controls,'ON / OFF',self.toggle,accent=True);self.start_btn=self.make_btn(controls,'Start',lambda:self.selected_action('start'));self.stop_btn=self.make_btn(controls,'Stop',lambda:self.selected_action('stop'));self.open_btn=self.make_btn(controls,'Open preview',self.open_preview);self.remove_btn=self.make_btn(controls,'Remove',self.remove_port);self.access_btn=self.make_btn(controls,'Access guide',self.access_guide);pathbar=ttk.Frame(footer);pathbar.pack(fill='x');self.discover_btn=self.make_btn(pathbar,'Find project directory',self.discover_project);self.edit_btn=self.make_btn(pathbar,'Edit mapping',self.edit_port);self.make_btn(pathbar,'Check port',self.check_port);self.details_btn=self.make_btn(pathbar,'Port details',self.port_details);ttk.Label(pathbar,text='Preview path:').pack(side='left',padx=(0,5));self.path=tk.StringVar(value='/');ttk.Entry(pathbar,textvariable=self.path,width=25).pack(side='left',fill='x',expand=True)
        self.status=tk.StringVar(value='Ready');ttk.Label(footer,textvariable=self.status,wraplength=720).pack(anchor='w',pady=4);ttk.Label(footer,text='Click an ON/OFF cell or select a row and use the controls. Remote servers are untouched.',font=('Segoe UI',10)).pack(anchor='w',pady=(0,2));box.pack(side='top',fill='both',expand=True)
        root.protocol('WM_DELETE_WINDOW',self.close);root.after(80,self.drain);self.refresh()
    def make_btn(self,parent,label,fn,accent=False):
        b=ttk.Button(parent,text=label,command=fn,style='Accent.TButton' if accent else 'TButton');b.pack(side='left',padx=(0,7));self.buttons.append(b);return b
    def worker(self):
        while True:
            item=self.jobs.get()
            if item is None:return
            desc,fn,done=item
            try:r=fn();rows=self.ctl.rows();self.results.put((desc,r,rows,None,done))
            except Exception as e:
                try:rows=self.ctl.rows()
                except Exception:rows=None
                self.results.put((desc,None,rows,str(e),done))
    def execute(self,desc,fn,done=None):
        if self.busy or self.finished:return
        self.busy=True;self.status.set(desc+'…');self.button_states();self.jobs.put((desc,fn,done))
    def drain(self):
        while True:
            try:desc,r,rows,error,done=self.results.get_nowait()
            except queue.Empty:break
            self.busy=False
            if rows is not None:self.display(rows)
            if error:self.status.set(error);messagebox.showwarning('Port Desk',error,parent=self.root)
            else:
                self.status.set(r if isinstance(r,str) else 'Ready: select a saved port.')
                if done:done(r)
            if self.finished:return
            self.button_states()
        if not self.finished:self.root.after(80,self.drain)
    def display(self,rows):
        old=self.selected();self.tree.delete(*self.tree.get_children());self.rowmap={}
        for n,l,r,label,state,status in rows:
            iid=f'{n}:{l}';self.rowmap[iid]=(n,l,r,label,state,status);self.tree.insert('', 'end',iid=iid,values=(label,n,l,r,state,status),tags=(state,))
        if old:
            iid=f'{old[0]}:{old[1]}';
            if iid in self.rowmap:self.tree.selection_set(iid);self.tree.focus(iid)
        on=sum(r[4]=='ON' for r in rows);occ=sum(r[4]=='OCCUPIED' for r in rows);self.count.set(f'{len(rows)} saved ports   •   {on} ON   •   {occ} occupied by another listener')
    def selected(self):
        s=self.tree.selection();return self.rowmap.get(s[0]) if s else None
    def selection_changed(self,_e=None):self.button_states()
    def power_cell_clicked(self,event):
        if self.busy or self.tree.identify_region(event.x,event.y)!='cell' or self.tree.identify_column(event.x)!='#5':return
        iid=self.tree.identify_row(event.y);row=self.rowmap.get(iid)
        if row and row[4] in ('ON','OFF','CHECK'):
            self.tree.selection_set(iid);self.tree.focus(iid);self.toggle()
    def button_states(self):
        if not hasattr(self,'toggle_btn'):return
        for b in self.buttons:b.config(state='disabled' if self.busy else 'normal')
        row=self.selected();state=row[4] if row else None
        self.toggle_btn.config(text=('Turn OFF' if state in ('ON','CHECK') else 'Turn ON'),state='normal' if not self.busy and state in ('ON','CHECK','OFF') else 'disabled')
        self.start_btn.config(state='normal' if not self.busy and state=='OFF' else 'disabled');self.stop_btn.config(state='normal' if not self.busy and state in ('ON','CHECK') else 'disabled');self.open_btn.config(state='normal' if not self.busy and state=='ON' else 'disabled');self.remove_btn.config(state='normal' if not self.busy and row else 'disabled');self.discover_btn.config(state='normal' if not self.busy and row else 'disabled');self.edit_btn.config(state='normal' if not self.busy and row and state not in ('ON','CHECK') else 'disabled');self.details_btn.config(state='normal' if not self.busy and row else 'disabled');self.access_btn.config(state='normal' if not self.busy and row else 'disabled');self.alloff_btn.config(state='normal' if not self.busy and self.ctl.desk.managed else 'disabled')
    def refresh(self):self.execute('Checking local port status',lambda:'Saved mappings refreshed.')
    def add_port(self):
        if self.busy:return
        profiles=sorted(self.ctl.profiles)
        if not profiles:messagebox.showinfo('Port Desk','Create your SSH profile first.',parent=self.root);self.add_profile();return
        d=EntryDialog(self.root,'Add a preview port',[('profile','SSH profile',profiles[0],profiles),('remote','Remote port','',None),('local','Local port (blank = same)','',None),('label','Project label','',None)],button='Add port',extra='Start this connection immediately');self.root.wait_window(d)
        if d.result:
            v=d.result;self.execute('Saving preview port',lambda:self.ctl.add_port(v['profile'],v['remote'],v['local'] or v['remote'],v['label'],v['start']))
    def add_profile(self):
        if self.busy:return
        d=EntryDialog(self.root,'New SSH profile',[('name','Profile name','',None),('host','Remote IP / hostname','',None),('user','SSH username','',None),('port','SSH port','22',None)],button='Save profile');self.root.wait_window(d)
        if not d.result:return
        v=d.result
        try:core.name(v['name']);core.ssh_target(v['host'],v['user'],v['port'])
        except core.Refused as e:messagebox.showerror('Profile',str(e),parent=self.root);return
        if messagebox.askyesno('Approve exact SSH target',f"Save {v['user']}@{v['host']}:{v['port']}?\nNo connection will start.",parent=self.root):self.execute('Saving profile',lambda:self.ctl.add_profile(v['name'],v['host'],v['user'],v['port']))
    def profile_settings(self):
        if self.busy:return
        names=sorted(self.ctl.profiles)
        if not names:return
        d=EntryDialog(self.root,'Profile settings',[('name','SSH profile',names[0],names),('action','Action','Use default SSH key/agent',['Use default SSH key/agent','Choose existing identity file','Delete empty profile'])],button='Continue');self.root.wait_window(d)
        if not d.result:return
        n=d.result['name']; action=d.result['action']
        if action=='Delete empty profile':
            if messagebox.askyesno('Delete profile',f'Delete empty profile {n}?',parent=self.root):self.execute('Deleting profile',lambda:self.ctl.delete_profile(n))
        elif action=='Choose existing identity file':
            path=filedialog.askopenfilename(parent=self.root,title='Select existing SSH identity file (not read by Port Desk)')
            if path:self.execute('Saving identity preference',lambda:self.ctl.key(n,path))
        else:self.execute('Using default SSH agent/key',lambda:self.ctl.key(n,'none'))
    def check_port(self):
        if self.busy:return
        n=simpledialog.askstring('Check local port','Enter the proposed local TCP port:',parent=self.root)
        if n:self.execute('Checking selected local port',lambda:self.ctl.check_port(n),lambda result:messagebox.showinfo('Port availability',result,parent=self.root))
    def registry(self):
        if self.busy:return
        def show(rows):
            w=tk.Toplevel(self.root);w.title('Local listener registry — read-only');w.geometry('800x470');w.minsize(520,320)
            ttk.Label(w,text='Local TCP listeners only. Nothing was scanned on the network or terminated.',padding=12,wraplength=600).pack(anchor='w')
            f=ttk.Frame(w,padding=10);f.pack(fill='both',expand=True);tr=ttk.Treeview(f,columns=('port','status','scope','pids','label'),show='headings');s=ttk.Scrollbar(f,orient='vertical',command=tr.yview);tr.configure(yscrollcommand=s.set);s.pack(side='right',fill='y');tr.pack(side='left',fill='both',expand=True)
            for col,title,width in [('port','Port',75),('status','Owner',165),('scope','Binding',130),('pids','PID(s)',95),('label','Saved project',180)]:tr.heading(col,text=title);tr.column(col,width=width,stretch=col=='label')
            for row in rows:tr.insert('', 'end',values=tuple(row[k] for k in ('port','status','scope','pids','label')))
            ttk.Button(w,text='Close',command=w.destroy).pack(pady=8)
        self.execute('Reading local listener registry',self.ctl.registry,show)
    def turn_all_off(self):
        if self.busy or not self.ctl.desk.managed:return
        if not messagebox.askyesno('Turn all off','Stop all Port Desk-owned SSH tunnels? Saved mappings and remote servers remain unchanged.',parent=self.root):return
        def done(errors):
            if errors:messagebox.showwarning('Some tunnels could not stop','; '.join(errors),parent=self.root)
            else:self.status.set('All managed tunnels stopped. Saved mappings and remote servers unchanged.')
        self.execute('Stopping owned tunnels',self.ctl.close,done)
    def port_details(self):
        row=self.selected()
        if self.busy or not row:return
        n,local,remote,label=row[:4]
        w=tk.Toplevel(self.root);w.title('Port details — '+label);w.geometry('760x550');w.minsize(550,400)
        heading=ttk.Label(w,text=f'{label}  |  {n}  |  {local} → {remote}',font=('Segoe UI Semibold',14),padding=14);heading.pack(anchor='w')
        f=ttk.Frame(w,padding=12);f.pack(fill='both',expand=True)
        output=tk.Text(f,wrap='word',height=16,relief='flat',padx=10,pady=10);output.pack(fill='both',expand=True);output.configure(state='disabled')
        remote_text=tk.StringVar(value='Remote application: not inspected. Use Inspect remote once to verify the Linux listener.')
        ttk.Label(f,textvariable=remote_text,wraplength=650,padding=8).pack(anchor='w')
        a=ttk.Frame(f);a.pack(fill='x')
        watching=tk.BooleanVar(value=False)
        def render(d):
            if not w.winfo_exists():return
            lines=[f"Observed: {d['time']}",d['status'],'']
            for x in d['listeners'] or []:lines.append(f"PID {x['pids']} | {x['scope']} | {x['status']}")
            if d['listeners']==[]:lines.append('No listener observed.')
            if d['listeners'] is None:lines.append('Listener observation unavailable.')
            c=d['counts']
            lines+=['',f"Established: {c['established']} | Pending: {c['pending']} | Other: {c['other']}" if c else 'Connection counts unavailable.','',*d['warnings'],'','Local TCP metadata only. Encrypted tunnel traffic and remote web requests are not inspected.']
            output.configure(state='normal');output.delete('1.0','end');output.insert('end','\n'.join(lines));output.configure(state='disabled')
        def refresh():
            if not w.winfo_exists() or self.busy:return
            self.execute('Observing selected local port',lambda:snapshot(self.ctl,n,local),render)
        def inspect():
            if self.busy:return
            p=self.ctl.profiles[n]
            if not messagebox.askyesno('Inspect remote listener',f"Check only Linux port {remote} on {p['host']}? No files, traffic contents or services changed.",parent=w):return
            self.execute('Inspecting selected remote application',lambda:discover(self.ctl.desk.ssh,p,remote),lambda result:remote_text.set(result) if w.winfo_exists() else None)
        def tick():
            if not w.winfo_exists():return
            if watching.get():refresh()
            w.after(12000,tick)
        ttk.Button(a,text='Refresh details',command=refresh).pack(side='left',padx=4)
        ttk.Button(a,text='Inspect remote once',command=inspect).pack(side='left',padx=4)
        ttk.Checkbutton(a,text='Live refresh (12s)',variable=watching).pack(side='left',padx=4)
        ttk.Button(a,text='Close',command=w.destroy).pack(side='right',padx=4)
        w.after(12000,tick);refresh()
    def access_guide(self):
        row=self.selected()
        if self.busy or not row:return
        n,local,remote,label=row[:4]
        def show(guide):
            if guide.get('unavailable'):
                messagebox.showwarning('Access guide',guide['notice'],parent=self.root);return
            if messagebox.askyesno('Project access guide',f"{label} — {local} → {remote}\nEnvironment: {guide['environmentLabel']}\nApplication sign-in: {guide['authLabel']}\n\n{guide['instructions']}\n\n{guide['notice']}\n\nEdit these owner declarations?",parent=self.root):
                names=list(ENVIRONMENTS.values());methods=list(AUTH_METHODS.values())
                d=EntryDialog(self.root,'Edit non-secret access guidance',[('environment','Environment',guide['environmentLabel'],names),('auth','Application sign-in',guide['authLabel'],methods)],button='Save guidance');self.root.wait_window(d)
                if d.result:
                    env=next(k for k,v in ENVIRONMENTS.items() if v==d.result['environment'])
                    auth=next(k for k,v in AUTH_METHODS.items() if v==d.result['auth'])
                    self.execute('Saving access guidance',lambda:self.ctl.set_access(n,local,env,auth))
        self.execute('Reading project access guidance',lambda:self.ctl.access_details(n,local),show)
    def edit_port(self):
        row=self.selected()
        if not row or self.busy or row[4] in ('ON','CHECK'):return
        n,l,r,label=row[:4];d=EntryDialog(self.root,'Edit saved mapping',[('remote','Remote port',str(r),None),('local','Local port',str(l),None),('label','Project label',label,None)],button='Save mapping');self.root.wait_window(d)
        if d.result:
            v=d.result;self.execute('Saving changed mapping',lambda:self.ctl.edit_port(n,l,v['remote'],v['local'],v['label']))
    def ssh_terminal(self):
        if self.busy:return
        names=sorted(self.ctl.profiles)
        if not names:messagebox.showinfo('SSH terminal','Save an approved SSH profile first.',parent=self.root);return
        row=self.selected();selected=row[0] if row else names[0]
        d=EntryDialog(self.root,'Open a user-operated SSH terminal',[('name','SSH profile',selected,names)],button='Open terminal');self.root.wait_window(d)
        if not d.result:return
        n=d.result['name'];p=self.ctl.profiles[n]
        if messagebox.askyesno('Open SSH shell',f"Open an interactive terminal to {p['user']}@{p['host']}:{p['ssh_port']}?\nYou type the commands. It is independent from the managed preview tunnels.",parent=self.root):
            self.execute('Opening SSH terminal',lambda:open_terminal(self.ctl.desk.ssh,p))
    def discover_project(self):
        row=self.selected()
        if self.busy or not row:return
        n,local,remote=row[:3];p=self.ctl.profiles[n]
        if not messagebox.askyesno('Find application directory',f"Read only Linux listener ownership and working directory for {p['host']}:{remote}?\nNo process command lines, secrets, file contents, or port changes.",parent=self.root):return
        self.execute('Discovering selected remote port',lambda:discover(self.ctl.desk.ssh,p,remote),lambda result:messagebox.showinfo('Project directory',result,parent=self.root))
    def toggle(self):
        row=self.selected()
        if row and row[4] in ('ON','OFF','CHECK'):self.execute('Changing tunnel power',lambda:self.ctl.toggle(row[0],row[1]))
    def selected_action(self,action):
        row=self.selected()
        if not row:return
        n,p=row[:2];self.execute(('Starting' if action=='start' else 'Stopping')+' tunnel',lambda:(self.ctl.turn_on(n,p) if action=='start' else self.ctl.turn_off(n,p)))
    def open_preview(self):
        row=self.selected()
        if not row or row[4]!='ON':return
        path=self.path.get() or '/';self.execute('Verifying managed preview',lambda:self.ctl.open_url(row[0],row[1],path),lambda url:webbrowser.open(url))
    def remove_port(self):
        row=self.selected()
        if row and messagebox.askyesno('Remove saved mapping',f"Remove {row[3]} (local port {row[1]})?\nOnly a tunnel started by this dashboard can stop. Other listeners and remote services are untouched.",parent=self.root):self.execute('Removing mapping',lambda:self.ctl.remove(row[0],row[1]))
    def close(self):
        if self.busy:messagebox.showinfo('Port Desk','Wait for the current operation to finish first.',parent=self.root);return
        n=len(self.ctl.desk.managed)
        if n and not messagebox.askyesno('Close Port Desk',f'Close and stop {n} dashboard-owned SSH connection(s)? Saved mappings will remain. Remote development servers are not stopped.',parent=self.root):return
        def done(errors):
            if errors:messagebox.showerror('Close incomplete','Some owned tunnels could not be stopped: '+ '; '.join(errors),parent=self.root);return
            self.finished=True;self.jobs.put(None);self.root.destroy()
        self.execute('Closing own tunnels',self.ctl.close,done)

def main():
    if os.name=='nt':
        home=Path(os.environ.get('LOCALAPPDATA',str(Path.home()/'AppData'/'Local')))/'Paraibis'/'PortDesk'
        path=Path(os.environ.get('SystemRoot',r'C:\Windows'))/'System32'/'OpenSSH'/'ssh.exe'
        ssh=str(path) if path.is_file() else None; owner=core.windows_owner
    elif sys.platform.startswith('linux'):
        home=Path(os.environ.get('XDG_CONFIG_HOME',str(Path.home()/'.config')))/'paraibis'/'portdesk'
        ssh=shutil.which('ssh');owner=linux_owner
    else:print('Port Desk supports Windows and Linux.');return 2
    p=argparse.ArgumentParser();p.add_argument('--profiles',type=Path,default=home/'profiles.json');args=p.parse_args()
    root=tk.Tk();root.withdraw()
    try:
        store=core.ProfileStore(args.profiles)
        with store as profiles:
            desk=core.Desk(profiles,ssh,args.profiles.parent/'logs',owner=owner);ctl=Controller(desk,store)
            try:Dashboard(root,ctl);root.deiconify();root.mainloop()
            finally:ctl.close()
        return 0
    except Exception as e:
        messagebox.showerror('Port Desk',str(e)+'\n\nClose another Port Desk instance normally before opening R8. No existing tunnels have been taken over.',parent=root)
        root.destroy();return 1
if __name__=='__main__':raise SystemExit(main())
