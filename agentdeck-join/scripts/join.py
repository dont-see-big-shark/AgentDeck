"""Resolve the calling workspace only. No bot tokens and no inbound ports."""
from pathlib import Path
import json,re,sys,urllib.request,urllib.error
def identity(path):
    for part in reversed(Path(path).parts):
        if re.fullmatch(r"agent-[0-9a-f-]{36}",part): return part
    raise SystemExit("请从自己的 OpenBot 助手工作目录运行")
def join(a,create=False):
    base="http://127.0.0.1:18764"
    print("接入或查看绑定 "+base+"/#enroll="+a)
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,*args): return None
    web=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    def api(payload=None):
        req=urllib.request.Request(base+"/api",json.dumps(payload).encode() if payload else None,headers={"X-Deck":"1","Origin":base,"Content-Type":"application/json"})
        try:
            with web.open(req,timeout=30) as res: return json.load(res)
        except urllib.error.HTTPError: raise SystemExit("请在管理端检查授权和待处理请求")
        except urllib.error.URLError: raise SystemExit("请在运行 AgentDeck 的管理电脑上打开上面的链接")
    d=api()
    # Ask the manager to resolve the local identity via its configured CLI.
    agents=api({"op":"targets","server":"本机"})["targets"]
    if not any(x["id"]==a for x in agents):
        raise SystemExit("未在本机发现此助手，请核对本地脚本授权或在管理电脑打开链接")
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
