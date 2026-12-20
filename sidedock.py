#!/usr/bin/env python3
"""SideDock 1.0: local interface. No Apple login, pairing or remote UI."""
from urllib.parse import quote
import http.client
import hashlib, hmac, json, os, secrets, subprocess, sys, threading, time, zipfile
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PIN='fd50b37c58dda08b1e30a1e63e62191a69754ca8125df10b71c6c00367a32781'
RELEASES={'SideInstaller':'https://github.com/FrizzleM/SideInstaller/releases/download/v2.5.0/SideInstaller.ipa','SideStore':'https://github.com/SideStore/SideStore/releases/download/0.6.4/SideStore.ipa'}
GUIDE='https://github.com/FrizzleM/siboot#how-to-use-it'
INDEX=Path(__file__).resolve().with_name('index.html')
def installed(docs):
    app=docs/'.siboot'/'app'
    try:
        name=(app/'current').read_text().strip()
        if name!='siboot-'+PIN[:16]+'.zip': return 'other'
        file=app/name
        if file.stat().st_size>16*1024*1024: return 'other'
        with file.open('rb') as stream:
            digest=hashlib.sha256(stream.read()).hexdigest()
        if not hmac.compare_digest(PIN,digest): return 'other'
        with zipfile.ZipFile(file) as z:
            cmd=docs/'bin'/'siboot'
            if cmd.stat().st_size>128*1024 or cmd.read_bytes()!=z.read('siboot/command.py'): return 'other'
        return 'verified'
    except FileNotFoundError: return 'absent'
    except (OSError,ValueError,KeyError,zipfile.BadZipFile): return 'other'

class Server(ThreadingHTTPServer):
    daemon_threads=True
    def __init__(self,docs,device):
        super().__init__(('127.0.0.1',0),Handler)
        self.hostport='127.0.0.1:'+str(self.server_port)
        self.origin='http://'+self.hostport
        self.prefix='/'+secrets.token_urlsafe(24)+'/'
        self.docs=docs; self.device=device
        self.goal=None; self.done=threading.Event()
        self.guard=threading.Lock()
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def answer(self,status,content=b'',kind='application/json; charset=utf-8'):
        self.send_response(status); self.send_header('Content-Type',kind)
        self.send_header('Content-Length',str(len(content))); self.send_header('Cache-Control','no-store')
        self.send_header('Referrer-Policy','no-referrer'); self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('X-Frame-Options','DENY')
        self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; img-src data:; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
        self.end_headers()
        if content: self.wfile.write(content)
    def permitted(self):
        return self.headers.get_all('Host')==[self.server.hostport] and self.path.startswith(self.server.prefix)
    def do_GET(self):
        s=self.server
        if not self.permitted(): return self.answer(404)
        tail=self.path[len(s.prefix):]
        if tail=='': return self.answer(200,INDEX.read_bytes(),'text/html; charset=utf-8')
        if tail=='state': return self.answer(200,json.dumps({'build':installed(s.docs),'device':s.device}).encode())
        self.answer(404)
    def do_POST(self):
        s=self.server
        if not self.permitted() or self.path not in (s.prefix+'handoff',s.prefix+'network',s.prefix+'native'): return self.answer(404)
        if (self.headers.get_all('Origin')!=[s.origin] or self.headers.get_all('Content-Type')!=['application/json'] or self.headers.get('X-SideDock')!='continue' or self.headers.get('Transfer-Encoding')): return self.answer(403)
        lengths=self.headers.get_all('Content-Length') or []
        if len(lengths)!=1 or not lengths[0].isdigit() or not 0<int(lengths[0])<=96: return self.answer(400)
        try: obj=json.loads(self.rfile.read(int(lengths[0])))
        except (ValueError,UnicodeError): return self.answer(400)
        if self.path==s.prefix+'native':
            if not isinstance(obj,dict) or set(obj)!={'target'} or not isinstance(obj.get('target'),str) or obj['target'] not in RELEASES: return self.answer(400)
            if not s.device: return self.answer(409)
            # openurl receives a fixed, reviewed URI only. Never a request-supplied URL.
            target='sideinstaller://install?url='+quote(RELEASES[obj['target']],safe='')
            try: rc=subprocess.run(['openurl',target],timeout=5,check=False).returncode
            except (OSError,subprocess.SubprocessError): rc=1
            return self.answer(200,b'{"requested":true}') if rc==0 else self.answer(409)
        if self.path==s.prefix+'network':
            if obj!={}: return self.answer(400)
            con=http.client.HTTPSConnection('github.com',timeout=4)
            try:
                con.request('HEAD','/FrizzleM/siboot'); result=str(con.getresponse().status)
            except (OSError,http.client.HTTPException): result='offline'
            finally: con.close()
            return self.answer(200,json.dumps({'github':result}).encode())
        if obj not in ({'target':'SideInstaller'},{'target':'SideStore'},{'target':'IPA'}): return self.answer(400)
        with s.guard:
            if not s.device or s.goal or installed(s.docs)!='verified': return self.answer(409)
            s.goal=obj['target']
            try: self.answer(200,b'{"accepted":true}')
            finally: s.done.set()
def main():
    device=os.environ.get('TERM_PROGRAM')=='a-Shell'
    docs=Path.home()/'Documents'
    if not device:
        print("На iPhone: a-Shell → pickFolder → python3 -I sidedock.py. Для просмотра на компьютере открой index.html.")
        return 1
    s=Server(docs,device); url=s.origin+s.prefix
    worker=threading.Thread(target=s.serve_forever,daemon=True);worker.start()
    print("SideDock · интерфейс на этом iPhone. Ctrl-C закрывает сеанс.",flush=True)
    try:
        try: opened=subprocess.run(['internalbrowser',url],timeout=8,check=False).returncode==0
        except (OSError,subprocess.SubprocessError): opened=False
        if not opened: print("Если экран не открылся, закрой сеанс (Ctrl-C) и заново запусти SideDock в a-Shell.",flush=True)
        s.done.wait(timeout=30*60)
    except KeyboardInterrupt: pass
    finally: s.shutdown(); s.server_close()
    if not s.goal: return 0
    if installed(docs)!='verified':
        print("Сборка siboot изменилась. Запуск отменён."); return 2
    print("Переход в siboot. На вкладке Install выбери: "+s.goal,flush=True)
    try: return subprocess.run(['python3',str(docs/'bin'/'siboot')],check=False).returncode
    except OSError: print("Открой терминал и введи siboot.");return 3
if __name__=='__main__': raise SystemExit(main())
