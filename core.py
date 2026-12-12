"""Local state, Telegram and local credential storage."""
import os, sys, time, json, secrets, sqlite3, subprocess, urllib.request, urllib.error, ctypes, re
from pathlib import Path
from contextlib import contextmanager

ROOT = Path(__file__).resolve().parent
import shutil
WINDOWS = os.name == "nt"
MAC = sys.platform == "darwin"
SYSTEM = "Windows" if WINDOWS else "macOS" if MAC else "Linux"
user = Path.home()
support = user/"Library/Application Support"
local = Path(os.getenv("LOCALAPPDATA") or user/"AppData/Local")
data = local/"AgentDeck" if WINDOWS else support/"AgentDeck" if MAC else Path(os.getenv("XDG_DATA_HOME") or user/".local/share")/"agentdeck"
config = Path(os.getenv("APPDATA") or user/"AppData/Roaming") if WINDOWS else support if MAC else Path(os.getenv("XDG_CONFIG_HOME") or user/".config")
OPENBOT = Path(os.getenv("OPENBOT_CONFIG_DIR") or config/"OpenBot")
HOME = Path(os.getenv("AGENTDECK_HOME") or data).expanduser().absolute()
if not WINDOWS:
    os.umask(0o077)
HOME.mkdir(mode=0o700,parents=True,exist_ok=True)
if not WINDOWS and (HOME.is_symlink() or HOME.stat().st_uid!=os.getuid() or HOME.stat().st_mode & 0o077):
    raise SystemExit("AgentDeck needs a private data directory owned by you (0700): "+str(HOME))

def cli_command():
    custom=os.getenv("OPENBOT_CLI")
    if custom:
        path=str(Path(custom).expanduser())
        return ["node",path] if path.endswith((".mjs",".js",".cjs")) else [path]
    bundles=[local/"Programs/OpenBot/resources"] if WINDOWS else (
        [Path("/Applications/OpenBot.app/Contents/Resources"),user/"Applications/OpenBot.app/Contents/Resources"] if MAC
        else [Path("/opt/OpenBot/app/resources"),Path("/opt/OpenBot/resources"),Path("/usr/lib/openbot/resources")])
    for base in bundles:
        script=base/"cli/openbot-cli.mjs"
        if script.is_file(): return ["node",str(script)]
    return [shutil.which("openbot-cli") or "openbot-cli"]

def lock_file(f):
    if WINDOWS:
        import msvcrt
        msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
    else:
        import fcntl
        fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)

class Issue(Exception): pass

@contextmanager
def db():
    c = sqlite3.connect(HOME/"deck.db",timeout=10)
    c.row_factory = sqlite3.Row
    try:
        with c: yield c
    finally: c.close()

def init():
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS meta(k PRIMARY KEY,v);
        CREATE TABLE IF NOT EXISTS bots(id INTEGER PRIMARY KEY, username TEXT UNIQUE COLLATE NOCASE,
        agent TEXT UNIQUE,name TEXT, owner INTEGER, secret BLOB, room INTEGER, title TEXT,
        mode TEXT DEFAULT 'watch', tick INTEGER DEFAULT 0, pos INTEGER DEFAULT 0,
        sent INTEGER DEFAULT 0, note TEXT DEFAULT '等待连接');
        CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, at INTEGER, bot INTEGER,
        room INTEGER, actor TEXT, kind TEXT, msg INTEGER, parent INTEGER);
        """)
def now(): return int(time.time())
def get(k,default=None):
    with db() as c:
        r=c.execute("SELECT v FROM meta WHERE k=?",(k,)).fetchone()
        return r[0] if r else default
def put(k,v):
    with db() as c: c.execute("REPLACE INTO meta VALUES(?,?)",(k,v))
def bot(i):
    with db() as c:
        r=c.execute("SELECT * FROM bots WHERE id=?",(i,)).fetchone()
        if not r: raise Issue("未找到身份")
        return dict(r)
def change(i,**data):
    with db() as c:
        c.execute("UPDATE bots SET "+",".join(k+"=?" for k in data)+" WHERE id=?",(*data.values(),i))
def audit(i,room,actor,kind,msg=0,parent=0):
    with db() as c:
        c.execute("INSERT INTO events(at,bot,room,actor,kind,msg,parent) VALUES(?,?,?,?,?,?,?)",(now(),i,room,actor,kind,msg,parent))
        c.execute("DELETE FROM events WHERE id<=(SELECT max(id)-500 FROM events)")

class Blob(ctypes.Structure):
    _fields_=[("size",ctypes.c_uint32),("ptr",ctypes.c_void_p)]
def protect(data,decode=False):
    if not WINDOWS:
        try:
            from cryptography.fernet import Fernet, InvalidToken
        except ImportError:
            raise Issue("请先安装 requirements.txt 中的 cryptography") from None
        key=HOME/"credentials.key"
        try:
            if not decode and not key.exists():
                # Link a complete key atomically. Never overwrite a concurrent creator.
                import tempfile
                with tempfile.NamedTemporaryFile(dir=HOME) as tmp:
                    tmp.write(Fernet.generate_key())
                    tmp.flush()
                    os.fsync(tmp.fileno())
                    try: os.link(tmp.name,key)
                    except FileExistsError: pass
            if key.is_symlink() or not key.is_file() or key.stat().st_uid!=os.getuid() or key.stat().st_mode & 0o077:
                raise Issue("凭据密钥缺失或权限错误，需要 0600")
            box=Fernet(key.read_bytes())
            return box.decrypt(data) if decode else box.encrypt(data)
        except (OSError,InvalidToken,ValueError):
            raise Issue("本机凭据保护失败，请核对原密钥和数据目录") from None
    buf=ctypes.create_string_buffer(data)
    src=Blob(len(data),ctypes.addressof(buf))
    dst=Blob()
    api=ctypes.windll.crypt32
    fn=api.CryptUnprotectData if decode else api.CryptProtectData
    if not fn(ctypes.byref(src),None,None,None,None,1,ctypes.byref(dst)):
        raise Issue("Windows 凭据保护失败")
    try: return ctypes.string_at(dst.ptr,dst.size)
    finally: ctypes.windll.kernel32.LocalFree(ctypes.c_void_p(dst.ptr))

def manager():
    path=os.getenv("TELEGRAM_MANAGER_FILE")
    if not path:
        root=OPENBOT/"agent-api-keys/.vault"/ROOT.parent.name
        path=root/"TELEGRAM_MANAGER_TOKEN"
        if not path.is_file() and (HOME/"manager.path").is_file():
            path=(HOME/"manager.path").read_text(encoding="utf8").strip()
    try: return Path(path).read_text(encoding="utf-8-sig").strip()
    except OSError: raise Issue("未找到专用管理机器人凭据")

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args): return None
web=urllib.request.build_opener(NoRedirect())
def tg(token,method,**args):
    if not re.fullmatch(r"\d+:[\w-]+",token): raise Issue("凭据格式无效")
    req=urllib.request.Request("https://api.telegram.org/bot"+token+"/"+method,json.dumps(args).encode(),{"Content-Type":"application/json"})
    try:
        with web.open(req,timeout=15) as r: res=json.load(r)
    except urllib.error.HTTPError as e:
        raise Issue({401:"凭据失效",409:"存在其他接收程序，请暂停并检查",429:"平台限流，请稍后重试",403:"机器人没有权限"}.get(e.code,"Telegram 请求失败 "+str(e.code))) from None
    except Exception: raise Issue("Telegram 连接失败") from None
    if not res.get("ok"): raise Issue("Telegram 未接受请求")
    return res["result"]

NODE_COMMAND = None

def cli(args,prompt=None):
    command=NODE_COMMAND or cli_command()
    if NODE_COMMAND:
        if len(args)>1 and args[1].startswith("remote:"):
            args=[args[0],args[1].split(":",2)[2],*args[2:]]
    if len(args)>1 and args[1].startswith("remote:"):
        from remote import call
        _,server,agent=args[1].split(":",2)
        return call(server,[args[0],agent,*args[2:]],prompt)
    try:
        p=subprocess.run([*command,*args,"--json"],input=prompt or '',encoding="utf-8",capture_output=True,timeout=98,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        data=json.loads(p.stdout)
    except Exception: raise Issue("OpenBot CLI 不可用或响应超时") from None
    if args[0]=="status" and data.get("id")==args[2] and data.get("status") in ("failed","cancelled","interrupted"): return data
    if p.returncode or not data.get("ok"): raise Issue("OpenBot 未完成，请检查本地脚本权限或审批")
    return data
def discover():
    agents=[]
    try:
        opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
        with opener.open("http://127.0.0.1:11434/api/tags",timeout=1) as r:
            agents=[{"id":"ollama:"+m["name"],"name":m["name"]} for m in json.load(r)["models"]]
    except Exception: pass
    try: agents.extend({"id":a["id"],"name":a["name"]} for a in cli(["list"])["agents"])
    except Issue:
        if not agents: raise
    return agents
def spawn(i):
    if get("node:"+str(i)) or now()-get("alive",0)<12: return
    subprocess.Popen([sys.executable,str(ROOT/"worker.py"),str(i)],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))

