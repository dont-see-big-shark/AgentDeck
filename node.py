"""One machine supervisor. No network listener. Start from private installation directory."""
import os,sys,json,time,threading,subprocess
from pathlib import Path
os.umask(0o077)
root=Path(__file__).resolve().parent
standalone = (__name__=="__main__" and "--local" not in sys.argv and
              root.name==".agentdeck" and (root/"settings.json").is_file())
if standalone:
    os.environ.update(AGENTDECK_HOME=str(root),OPENBOT_CLI='/opt/OpenBot/app/resources/cli/openbot-cli.mjs')
from core import *
import worker
def apply(d):
    import roster
    with db() as c:
        for b in d["members"]:
            i=b["id"]
            def save(k,v): c.execute("REPLACE INTO meta VALUES(?,?)",(k,v))
            own=b.get('owned',False)
            old=c.execute("SELECT * FROM bots WHERE id=?",(i,)).fetchone()
            if old and old["secret"] and not own: continue
            if old and own and not old["secret"]: old=None
            if own and not old and not b.get("token"): raise Issue("缺少节点凭据")
            if old and own and old["agent"]!=b["agent"]: raise Issue("绑定不一致")
            # Only the node advances offsets, records membership and completes pending replies.
            rev="rev:"+str(i)
            current=c.execute("SELECT v FROM meta WHERE k=?",(rev,)).fetchone()
            if not old or not own:
                c.execute("INSERT OR REPLACE INTO bots(id,username,name,agent,owner,secret,room,title,mode,pos,sent,tick) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                  (i,b["username"],b["name"],b["agent"],b["owner"],b.get("token","").encode(),b["room"],b["title"],b["mode"],b.get("pos",0),b.get("sent",0),0))
            if own and (not current or current[0]<b["rev"]):
                if old:
                    if b["mode"]=="ask" and (not old["room"] or old["room"]!=b["room"]): raise Issue("群组已变更")
                    c.execute("UPDATE bots SET mode=?,sent=0,note=? WHERE id=?",(b["mode"],"已暂停" if b["mode"]=="off" else "等待连接",i))
                    save("delivery:"+str(i),"null")
                save("since"+str(i),b["since"])
                save(rev,b["rev"])
            save(roster.key(b),b["card"])
        keep={b["id"] for b in d["members"]}
        for r in c.execute("SELECT id FROM bots WHERE length(secret)=0").fetchall():
            if r[0] not in keep: c.execute("DELETE FROM bots WHERE id=?",(r[0],))
        rows=[dict(r) for r in c.execute("SELECT id,tick,room,title,mode,note,pos,sent FROM bots WHERE length(secret)>0")]
        events=[dict(r) for r in c.execute("SELECT * FROM events WHERE id>? ORDER BY id LIMIT 100",(d["cursor"],))]
    print(json.dumps(dict(rows=rows,events=events,alive=get("alive",0))))
def supervise():
    lock=open(HOME/"supervisor.lock","ab")
    try:
        lock_file(lock)
    except OSError: return
    version=(root/'node.py').stat().st_mtime_ns
    pool={}
    while True:
        if (root/'node.py').stat().st_mtime_ns!=version and not any(t.is_alive() for t in pool.values()):
            return
        put("alive",now())
        with db() as c:
            ids=[r[0] for r in c.execute("SELECT id FROM bots WHERE mode!='off' AND length(secret)>0")]
        for i in ids:
            if get("node:"+str(i)): continue
            if i not in pool or not pool[i].is_alive():
                pool[i]=threading.Thread(target=worker.run,args=(i,),daemon=True)
                pool[i].start()
        time.sleep(4)
if __name__=="__main__":
    if not standalone and sys.argv[1:] not in ([],["--local"]): raise SystemExit("Remote installation required")
    init()
    if standalone:
        cfg=json.loads((root/'settings.json').read_text())
        import core
        core.NODE_COMMAND=cfg["command"]
        if not core.NODE_COMMAND: raise SystemExit("Missing node command")
    if sys.argv[1:]==["sync"]: apply(json.load(sys.stdin))
    elif sys.argv[1:]==["check"]:
        who={a['id'] for a in cli(['list'])['agents']}
        for x in json.load(sys.stdin):
            assert x["agent"].split(":")[-1] in who
            assert tg(x["token"],"getMe")["id"]==x["id"]
        print('ready')
    else: supervise()
