from core import *
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from urllib.parse import quote
import threading
import remote,deploy
import roster

def register_card(i):
    for delay in (0,8,15,30,60,120,240,300,300):
        time.sleep(delay)
        try:
            b=bot(i)
            if b["mode"]!="ask" or roster.profile(b)["source"]!="默认": return
            roster.assess(i)
            if json.loads(get("assessment:"+roster.key(b),"{}")).get("ended"): return
        except Exception: continue
from concurrent.futures import ThreadPoolExecutor
directory={}
scanning=threading.Lock()
def probe(name,configured,network):
    try:
        if not configured and network.get(name) is False: raise Issue("离线")
        if not configured and name not in network: raise Issue("未配置连接")
        found=targets(name)
        result={"items":found,"health":"在线"}
    except Exception as e:
        result={"items":[],"health":str(e) if isinstance(e,Issue) else "检测失败"}
    directory[name]=dict(result,checked=now())

def sweep():
    if not scanning.acquire(False): return
    try:
        network=remote.peers()
        with ThreadPoolExecutor(max_workers=4) as pool:
            for server in remote.servers():
                pool.submit(probe,server["name"],server["ready"],network)
    finally: scanning.release()

def monitor():
    while True:
        sweep()
        time.sleep(120)

HOST="127.0.0.1:18764"
guard=threading.RLock()
status={"error":"正在检查 Telegram","agents":[],"local":"正在发现助手"}
def refresh():
    try: status.update(agents=discover(),local="")
    except Issue as e: status.update(agents=[],local=str(e))
    try:
        t=manager()
        me=tg(t,"getMe")
        if tg(t,"getWebhookInfo")["url"]: raise Issue("已有 Webhook，请使用独立管理机器人")
        if get("manager",me["id"])!=me["id"]: raise Issue("管理机器人已变更，请使用原凭据")
        put("manager",me["id"])
        status.update(username=me["username"],ready=bool(me.get("can_manage_bots")),error="")
    except Issue as e: status.update(ready=False,error=str(e))
    with db() as c:
        ids=[r[0] for r in c.execute("SELECT id FROM bots WHERE owner=?",(get("owner"),))]
    for i in ids:
        try:
            key="display:"+str(i)
            before=get(key)
            value=tg(protect(bot(i)["secret"],True).decode(),"getMyName")["name"]
            with guard:
                if get(key)==before: put(key,value)
        except Issue: pass
def pending():
    p=json.loads(get("pending","{}"))
    return p if p and p["until"]>now() else {}
def process(u):
    p=pending()
    if not p: return
    m=u.get("message",{})
    if p["step"]=="pair" and m.get("chat",{}).get("type")=="private" and m.get("text")=="/start "+p["nonce"] and m["chat"]["id"]==m["from"]["id"]:
        p.update(step="confirm",user=m["from"]["id"],who=m["from"].get("username") or m["from"]["first_name"])
    elif p["step"]=="create" and "managed_bot" in u:
        event=u["managed_bot"]
        child=event["bot"]
        if event["user"]["id"]!=get("owner") or not child.get("is_bot") or child.get("username","").lower()!=p["username"].lower(): return
        p.update(step="bind",child=child["id"])
    else: return
    put("pending",json.dumps(p))
def auto_bind():
    with guard:
        p=pending()
        if p.get("step")!="bind" or not p.get("auto") or p.get("failure"): return
        try:
            action({"op":"bind","id":p["child"]})
        except Exception as e:
            if pending().get("child")==p["child"]:
                p["failure"]=str(e) if isinstance(e,Issue) else "绑定未完成，请重试"
                put("pending",json.dumps(p))

def poll():
    while True:
        try:
            if pending().get("step")=="bind" and not status["error"]:
                auto_bind()
                time.sleep(1)
            elif pending().get("step") in ("pair","create") and not status["error"]:
                batch=tg(manager(),"getUpdates",offset=get("offset",0),timeout=4,allowed_updates=["message","managed_bot"])
                for u in batch:
                    with guard:
                        process(u)
                        put("offset",u["update_id"]+1)
                status["poll"]=""
            else: time.sleep(1)
        except Exception as e:
            status["poll"]=str(e) if isinstance(e,Issue) else "请重试配对"
            time.sleep(8)

def view():
    p=pending()
    if p.get("step")=="pair": p["url"]="https://t.me/"+status.get("username","")+"?start="+p.pop("nonce")
    if p.get("step")=="create": p["url"]="https://t.me/newbot/"+status["username"]+"/"+p["username"]+"?name="+quote(p["name"],safe="")
    with db() as c:
        bots=[dict(r) for r in c.execute("SELECT id,username,name,agent,room,title,mode,tick,note FROM bots ORDER BY id")]
        events=[dict(r) for r in c.execute("SELECT e.*,b.username FROM events e JOIN bots b ON e.bot=b.id ORDER BY e.id DESC LIMIT 60")]
    for b in bots:
        i=str(b["id"])
        n=get("node:"+i)
        b["node"]=n or SYSTEM
        b["canDeploy"]=not n and b["agent"].startswith("remote:") and b["agent"].split(":")[1] in remote.profiles()
        b["state"]="配置待同步" if n and get("ack:"+i)!=get("rev:"+i,0) else "状态待更新" if n and now()-get("sync:"+n,0)>100 else "独立运行" if n else "本机运行"
        if b["state"]=="独立运行" and (b["mode"]=="off" or now()-b["tick"]>110): b["state"]="已暂停" if b["mode"]=="off" else "心跳过期"
        b["display"]=get("display:"+str(b["id"]),"")
        b["card"]=roster.profile(b)
        b["preview"]=roster.public_text(b)
        b["server"]=b["agent"].split(":")[1] if b["agent"].startswith("remote:") else ("未关联" if b["agent"].startswith("external:") else "本机")
    servers=[dict(x,**directory.get(x["name"],dict(items=[],health="检测中"))) for x in remote.servers()]
    return dict(status,bots=bots,events=events,pending=p,owner=get("owner"),now=now(),servers=servers,scanning=scanning.locked(),tags=roster.TAGS)

def targets(server):
    return discover() if server=="本机" else remote.agents(server)

def resolve(d):
    a=next((a for a in targets(d.get("server","本机")) if a["id"]==d["agent"]),None)
    if not a or d.get("expected",a["name"])!=a["name"]: raise Issue("目标已变化或尚未授权，请重新选择")
    return a

def action(d):
    op=d["op"]
    p=pending()
    if op=="refresh":
        threading.Thread(target=sweep,daemon=True).start()
        threading.Thread(target=refresh,daemon=True).start()
    elif op=="targets": return {"targets":targets(d["server"])}
    elif op=="deploy":
        b=bot(int(d["id"]))
        if b["agent"]!=d["agent"] or not b["agent"].startswith("remote:") or b["owner"]!=get("owner"): raise Issue("请重新核对绑定")
        server=b["agent"].split(":")[1]
        if server not in remote.profiles(): raise Issue("尚未授权此服务器")
        def setup():
            try:
                deploy.migrate(server)
                put("enabled:"+server,1)
            except Exception:
                audit(b["id"],b["room"],"管理后台","独立运行未确认，请检查节点状态")
        threading.Thread(target=setup,daemon=True).start()
    elif op=="rename":
        b=bot(int(d["id"]))
        if not get("owner") or b["owner"]!=get("owner") or b["username"]!=d.get("username"):
            raise Issue("机器人身份已变化，请刷新")
        name=d.get("name")
        if not isinstance(name,str) or not 1<=len(name.strip())<=64 or not name.isprintable():
            raise Issue("请输入 1 至 64 个可显示字符")
        name=name.strip()
        t=protect(b["secret"],True).decode()
        me=tg(t,"getMe")
        if me["id"]!=b["id"] or me["username"]!=b["username"]: raise Issue("Telegram 身份不匹配")
        k="display:"+str(b["id"])
        old=tg(t,"getMyName")["name"]
        put(k,old)
        if old!=name:
            if old!=d.get("previous"): raise Issue("当前名称已变化，请重新打开改名面板")
            tg(t,"setMyName",name=name)
            current=tg(t,"getMyName")["name"]
            put(k,current)
            if current!=name: raise Issue("Telegram 尚未确认新名称，请稍后刷新")
            audit(b["id"],b["room"],"本机管理员","Telegram 已改名为 "+name)
    elif op in ("card","publish"):
        b=bot(int(d["id"]))
        if not b["room"] or b["room"]!=d["room"] or b["agent"]!=d["agent"] or b["owner"]!=get("owner"): raise Issue("群组或身份已变更，请刷新")
        if op=="publish":
            if b["agent"].startswith("external:") or d.get("preview")!=list(roster.public_text(b)): raise Issue("请刷新后重新确认公开资料")
            roster.publish(b)
            audit(b["id"],b["room"],"本机管理员","已核对 Telegram 公开简介")
            return view()
        roster.edit(b,d["tags"])
        audit(b["id"],b["room"],"本机管理员","更新公开能力")
    elif op=="associate" and not p:
        b=bot(int(d["id"]))
        if not b["agent"].startswith("external:") or b["username"]!=d["username"] or b["room"]!=d["room"] or b["owner"]!=get("owner"):
            raise Issue("机器人已关联或群组有变化，请刷新")
        a=resolve(d)
        with db() as c:
            if c.execute("SELECT 1 FROM bots WHERE agent=?",(a["id"],)).fetchone(): raise Issue("该助手已有独立机器人")
            updated=c.execute("UPDATE bots SET agent=?,name=?,sent=0 WHERE id=? AND agent=? AND room IS ?",(a["id"],a["name"],b["id"],b["agent"],b["room"]))
            if not updated.rowcount: raise Issue("绑定已变化，请刷新")
        put("since"+str(b["id"]),now()+1)
        audit(b["id"],b["room"],"本机管理员","已关联 "+d["server"]+" · "+a["name"])
    elif op=="cancel": put("pending","{}")
    elif op=="pair" and not get("owner") and not status["error"] and not p:
        put("pending",json.dumps(dict(step="pair",nonce=secrets.token_urlsafe(24),until=now()+600)))
    elif op=="confirm" and p.get("step")=="confirm" and d.get("user")==p["user"] and not get("owner"):
        put("owner",p["user"])
        put("pending","{}")
    elif op=="create" and status.get("ready") and get("owner") and not p:
        if d["agent"]=="external":
            name=d.get("name","").strip()
            if not 1<=len(name)<=48 or not name.isprintable(): raise Issue("请输入 1 至 48 个可显示字符")
            a={"name":name,"id":"external:"+name.casefold()}
        else:
            a=resolve(d)
        if not a: raise Issue("助手未授权")
        if not d.get("username"): d["username"]="Deck_"+secrets.token_hex(6)+"_bot"
        if not re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_]{1,28}[bB][oO][tT]",d["username"]): raise Issue("用户名为 5–32 位英文、数字、下划线，以字母开头和 bot 结尾")
        with db() as c:
            if c.execute("SELECT 1 FROM bots WHERE username=? OR agent=?",(d["username"],a["id"])).fetchone(): raise Issue("已有绑定")
        put("pending",json.dumps(dict(step="create",auto=True,agent=a["id"],name=a["name"][:64],username=d["username"],until=now()+1200)))
    elif op=="bind" and p.get("step")=="bind" and d["id"]==p["child"]:
        t=tg(manager(),"getManagedBotToken",user_id=p["child"])
        me=tg(t,"getMe")
        if me["id"]!=p["child"] or me["username"].lower()!=p["username"].lower() or tg(t,"getWebhookInfo")["url"]: raise Issue("身份不一致或已有 Webhook")
        with db() as c:
            c.execute("INSERT INTO bots(id,username,agent,name,owner,secret) VALUES(?,?,?,?,?,?)",(me["id"],me["username"],p["agent"],p["name"],get("owner"),protect(t.encode())))
        put("pending","{}")
        spawn(me["id"])
        put("display:"+str(me["id"]),me.get("first_name",""))
    elif op=="mode" and d["mode"] in ("off","watch","ask","talk"):
        b=bot(int(d["id"]))
        if d["mode"] in ("ask","talk") and b["agent"].startswith("external:"): raise Issue("外部身份仅支持观察")
        if d["mode"] in ("ask","talk") and not b["room"]: raise Issue("请先由配对人邀请机器人入群")
        if d["mode"]=="talk" and not b["agent"].startswith("ollama:"): raise Issue("讨论仅开放给本地模型")
        if d["mode"]=="ask": tg(protect(b["secret"],True).decode(),"setMySettings",can_communicate_with_bots=True)
        with deploy.locks.setdefault(b["agent"].split(":")[1] if b["agent"].startswith("remote:") else "本机",threading.RLock()):
            b=bot(b["id"])
            if d["mode"]=="ask" and not b["room"]: raise Issue("群组已变更")
            put("topic"+str(b["id"]),"{}")
            put("since"+str(b["id"]),now()+1)
            change(b["id"],mode=d["mode"],sent=0,note="已暂停" if d["mode"]=="off" else "等待连接")
            n=get("node:"+str(b["id"]))
            if n:
                put("rev:"+str(b["id"]),time.time_ns())
                threading.Thread(target=deploy.sync,args=(n,),daemon=True).start()
        audit(b["id"],b["room"],"本机管理员",{"off":"暂停","watch":"仅观察","ask":"开启问答","talk":"开启讨论"}[d["mode"]])
        if d["mode"]!="off": spawn(b["id"])
        if d["mode"]=="ask" and not b["agent"].startswith("ollama:"):
            threading.Thread(target=register_card,args=(b["id"],),daemon=True).start()
    else: raise Issue("操作已过期，请刷新")
    return view()

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def reply(self,data,code=200):
        html=isinstance(data,bytes)
        if not html: data=json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type",("text/html" if html else "application/json")+"; charset=utf-8")
        self.send_header("Cache-Control","no-store")
        self.send_header("Content-Security-Policy","default-src 'self'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.send_header("Referrer-Policy","no-referrer")
        self.end_headers()
        self.wfile.write(data)
    def do_GET(self):
        if self.headers.get("Host")!=HOST: return self.reply({},403)
        if self.path=="/": return self.reply((ROOT/"index.html").read_bytes())
        if self.path=="/api" and self.headers.get("X-Deck")=="1": return self.reply(view())
        self.reply({},404)
    def do_POST(self):
        if self.headers.get("Host")!=HOST or self.headers.get("Origin")!="http://"+HOST or self.headers.get("X-Deck")!="1" or self.path!="/api": return self.reply({},403)
        try:
            size=int(self.headers["Content-Length"])
            if not 0<size<4096: raise Issue("请求无效")
            data=json.loads(self.rfile.read(size))
            with guard: result=action(data)
            self.reply(result)
        except Issue as e: self.reply({"problem":str(e)},400)
        except Exception: self.reply({"problem":"操作失败，请检查绑定状态"},400)
class LoopbackServer(ThreadingHTTPServer):
    def server_bind(self):
        # No hostname or reverse DNS lookup needed for a loopback-only UI.
        from socketserver import TCPServer
        TCPServer.server_bind(self)
        self.server_name,self.server_port=self.server_address[:2]

if __name__=="__main__":
    server=LoopbackServer(("127.0.0.1",18764),Handler)
    init()
    subprocess.Popen([sys.executable,str(ROOT/"node.py"),"--local"],start_new_session=not WINDOWS,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=None if os.getenv("AGENTDECK_DIAGNOSTICS") else subprocess.DEVNULL,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    for n in remote.profiles():
        threading.Thread(target=deploy.loop,args=(n,),daemon=True).start()
    for b in view()["bots"]:
        if b["mode"]!="off": spawn(b["id"])
    threading.Thread(target=refresh,daemon=True).start()
    threading.Thread(target=monitor,daemon=True).start()
    threading.Thread(target=poll,daemon=True).start()
    server.serve_forever()
