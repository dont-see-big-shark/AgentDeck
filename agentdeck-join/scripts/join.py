"""Resolve the calling workspace only. No bot tokens and no inbound ports."""
from pathlib import Path
import json,os,subprocess,re,sys,urllib.request,urllib.error
def identity(path):
    for part in reversed(Path(path).parts):
        if re.fullmatch(r"agent-[0-9a-f-]{36}",part): return part
    raise SystemExit("请从自己的 OpenBot 助手工作目录运行")
def join(a,create=False):
    base="http://127.0.0.1:18764"
    print("接入或查看绑定 "+base+"/#enroll="+a)
    if os.name!="nt": return
    cli=Path(os.environ["LOCALAPPDATA"])/"Programs/OpenBot/resources/cli/openbot-cli.mjs"
    r=subprocess.run(["node",str(cli),"list","--json"],stdin=subprocess.DEVNULL,capture_output=True,timeout=15)
    if r.returncode or not any(x["id"]==a for x in json.loads(r.stdout)["agents"]):
        raise SystemExit("此助手未获得本地脚本授权")
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,*args): return None
    web=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    def api(payload=None):
        req=urllib.request.Request(base+"/api",json.dumps(payload).encode() if payload else None,headers={"X-Deck":"1","Origin":base,"Content-Type":"application/json"})
        try:
            with web.open(req,timeout=30) as res: return json.load(res)
        except urllib.error.URLError: raise SystemExit("请检查 AgentDeck 是否运行或有未结束的创建请求")
    d=api()
    b=next((x for x in d["bots"] if x["agent"]==a),None)
    if b:
        print("已绑定",b["name"],"@"+b["username"],b["state"],b["title"] or "https://t.me/"+b["username"]+"?startgroup=deck")
        return
    if not d["pending"] and create: d=api({"op":"create","agent":a,"server":"本机"})
    p=d["pending"]
    if p.get("agent")==a and p.get("step")=="create": print("请本人确认",p["url"])
    elif p: print("存在待处理请求，请查看后台")
if __name__=="__main__":
    join(identity(Path.cwd()),sys.argv[1:]==["--create"])
