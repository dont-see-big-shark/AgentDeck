"""Push only the target bot's credential over pinned SSH. No inbound network ports."""
from transport import execute,profiles
from core import *
import roster,threading,shlex
INSTALL=r"""
import os,json,sys,subprocess,tempfile
from pathlib import Path
os.umask(0o077)
root=Path.home()/'.agentdeck'
root.mkdir(mode=0o700,exist_ok=True)
if root.is_symlink() or root.stat().st_uid!=os.getuid(): sys.exit(2)
root.chmod(0o700)
files=json.load(sys.stdin)
for name,content in files.items():
    with tempfile.NamedTemporaryFile(dir=root,delete=False) as f:
        f.write(content.encode())
    os.replace(f.name,root/name)
job='* * * * * /usr/bin/python3 "$HOME/.agentdeck/node.py" >/dev/null 2>&1 # agentdeck-node'
def read():
    p=subprocess.run(['crontab','-l'],env=dict(os.environ,LC_ALL='C'),capture_output=True)
    if p.returncode and b'no crontab for' not in p.stderr: sys.exit(3)
    return p.stdout
old=read()
if job.encode() not in old.splitlines():
    subprocess.run(['crontab','-'],input=old+b'\n'+job.encode()+b'\n',check=True)
    assert job.encode() in read().splitlines()
print('installed')
"""
CMD='umask 077; cd "$HOME/.agentdeck" && /usr/bin/python3 node.py '
START='cd "$HOME/.agentdeck" && (nohup /usr/bin/python3 node.py </dev/null >/dev/null 2>&1 &)'
def install(server):
    cfg=profiles()[server]
    command=(["/usr/bin/docker","exec","-i","openbot","node"] if cfg.get("kind")=="docker" else [cfg["node"]])+["/opt/OpenBot/app/resources/cli/openbot-cli.mjs"]
    files={n:(ROOT/n).read_text("utf-8-sig") for n in ["core.py","roster.py","worker.py","node.py"]}
    files["settings.json"]=json.dumps(dict(command=command))
    if execute(server,"python3 -c "+shlex.quote(INSTALL),json.dumps(files).encode()).strip()!=b'installed': raise Issue("未安装")
def assigned(server):
    with db() as c: return [dict(r) for r in c.execute("SELECT * FROM bots") if r["agent"].startswith("remote:"+server+":")]
def auth(b):
    return dict(id=b["id"],agent=b["agent"],token=protect(b["secret"],True).decode())
def check(server,rows):
    if execute(server,CMD+"check",json.dumps([auth(b) for b in rows]).encode()).strip()!=b'ready': raise Issue("节点验证失败")
def snapshot(server):
    with db() as c: rows=[dict(r) for r in c.execute("SELECT * FROM bots")]
    own={b['id'] for b in rows if get("node:"+str(b['id']))==server and b["agent"].startswith("remote:"+server+":")}
    groups={(b["owner"],b["room"]) for b in rows if b['id'] in own and b["room"]}
    members=[]
    for b in rows:
        i=b["id"]
        if i not in own and ((b["owner"],b["room"]) not in groups or b["agent"].startswith("external:")): continue
        m={k:b[k] for k in ('id','name','agent','username','owner','room','mode','title')}
        m["card"]=get(roster.key(b),'{"tags":["通用问答"],"source":"默认"}')
        if i in own:
            if get("ack:"+str(i)) is None: m.update(auth(b))
            m.update(owned=True,rev=get("rev:"+str(i),0),since=get("since"+str(i),0),pos=b["pos"],sent=b["sent"])
        else: m["agent"]="peer:"+str(i)
        members.append(m)
    return dict(cursor=get("cursor:"+server,0),members=members),own
locks={}
def sync(server):
    with locks.setdefault(server,threading.RLock()):
        data,own=snapshot(server)
        if not own: return []
        reply=json.loads(execute(server,CMD+"sync",json.dumps(data).encode()))
        out=[]
        for r in reply['rows']:
            i=r['id']
            if i not in own: continue
            expected=next(b for b in data['members'] if b["id"]==i)
            if get("rev:"+str(i),0)!=expected["rev"]: continue
            if r["mode"] not in ("off","watch",expected["mode"]): raise Issue("节点配置冲突")
            change(i,**{k:r[k] for k in ('room','title','mode','pos','tick','note','sent')})
            put("ack:"+str(i),expected["rev"])
            out.append(r)
        for e in reply['events']:
            if e["bot"] in own: audit(e["bot"],e["room"],str(e["actor"])[:90],str(e["kind"])[:90],e["msg"],e["parent"])
            put("cursor:"+server,e["id"])
        put("sync:"+server,now())
        return out
def migrate(server):
    with locks.setdefault(server,threading.RLock()):
        rows=[b for b in assigned(server) if not get("node:"+str(b["id"]))]
        if not rows: return sync(server)
        if not get("enabled:"+server): install(server)
        check(server,rows)
        import msvcrt
        for b in rows:
            i=b["id"]
            if get("delivery:"+str(i),"null")!="null": raise Issue("仍有任务在执行")
            put("node:"+str(i),server)
            with open(HOME/f"{i}.lock","ab") as f:
                for _ in range(35):
                    try:
                        msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
                        break
                    except OSError: time.sleep(1)
                else:
                    put("node:"+str(i),"")
                    raise Issue("原连接器仍在运行")
                if get("delivery:"+str(i),"null")!="null":
                    put("node:"+str(i),"")
                    raise Issue("仍有任务在执行")
                change(i,tick=0,note="正在切换到独立节点")
        sync(server)
        execute(server,START)
        time.sleep(7)
        return sync(server)
def loop(server):
    while True:
        try:
            if get("enabled:"+server): migrate(server)
            else: sync(server)
        except Exception: put("failure:"+server,now())
        time.sleep(24)
if __name__=="__main__":
    s=sys.argv[2]
    if sys.argv[1]=="prepare":
        install(s)
        check(s,assigned(s))
        print(s,"preflight ok")
    else:
        rows=migrate(s)
        print(s,[(r["mode"],r["note"],now()-r["tick"]) for r in rows])
        if rows and all(now()-r['tick']<50 for r in rows): put("enabled:"+s,1)
