"""Known OpenBot hosts only. Never interpolate chat text into remote commands."""
from core import HOME, ROOT, Issue, json, os, Path, sys, re
import socket, time, shlex, subprocess

def peers():
    try:
        p=subprocess.run(["tailscale","status","--json"],capture_output=True,timeout=6,creationflags=subprocess.CREATE_NO_WINDOW)
        nodes=json.loads(p.stdout)["Peer"].values()
        return {n["HostName"]:n["Online"] for n in nodes}
    except Exception: return {}

def ssh_cli(cfg,args,prompt):
    host=cfg["host"]
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9.-]*",host): raise Issue("服务器名称无效")
    dest=cfg.get("user","")
    if dest and not re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_-]*",dest): raise Issue("服务器用户无效")
    command=shlex.join([*args,"--json"])
    prefix="docker exec -i openbot node /opt/OpenBot/app/resources/cli/openbot-cli.mjs "
    if cfg["kind"]=="auto":
        prefix=("if command -v openbot-cli >/dev/null; then exec openbot-cli "+command+
                "; elif test -r /opt/OpenBot/app/resources/cli/openbot-cli.mjs && command -v node >/dev/null; then exec node /opt/OpenBot/app/resources/cli/openbot-cli.mjs "+command+
                "; else exec "+prefix)
        command+="; fi"
    try:
        p=subprocess.run(["ssh","-T","-o","BatchMode=yes","-o","StrictHostKeyChecking=yes","-o","ConnectTimeout=7",
            "-o","ClearAllForwardings=yes","-o","ForwardAgent=no",(dest+"@" if dest else "")+host,prefix+command],
            input=(prompt or "").encode(),capture_output=True,timeout=24,creationflags=subprocess.CREATE_NO_WINDOW)
    except Exception: raise Issue("SSH 不可用或连接超时") from None
    if p.returncode==255:
        if b"Host key" in p.stderr or b"host key" in p.stderr: raise Issue("请先核实 SSH 主机身份")
        if b"Permission denied" in p.stderr: raise Issue("SSH 尚未授权")
        raise Issue("SSH 无法连接，请检查服务器网络")
    try: result=json.loads(p.stdout)
    except ValueError: raise Issue("无法调用 OpenBot CLI，请检查安装或容器权限") from None
    if result.get("ok") or (args[0]=="status" and result.get("id")==args[-1]): return result
    raise Issue("远端助手未授权或任务失败")

def profiles():
    f=HOME/"hosts.json"
    return json.loads(f.read_text("utf8")) if f.exists() else {}

def servers():
    hosts=profiles()
    names=list(hosts)
    try:
        for s in json.loads((Path(os.environ["APPDATA"])/"OpenBot/openbot-remote-servers-v1.json").read_text("utf-8-sig"))["servers"]:
            if s["name"] not in names: names.append(s["name"])
    except (KeyError,OSError,ValueError): pass
    return [{"name":"本机","ready":True}]+[{"name":n,"ready":n in hosts} for n in names]

def call(server,args,prompt=None):
    cfg=profiles().get(server)
    if not cfg:
        if not any(x["name"]==server for x in servers()) or not peers().get(server): raise Issue("尚无可用的远程连接")
        cfg={"host":server,"kind":"auto"}
    if args!=["list"] and not (len(args) in (3,5) and re.fullmatch("agent-[a-f0-9-]{36}",args[1])
        and re.fullmatch("[a-zA-Z0-9_.:-]{1,160}",args[-1]) and
        ((len(args)==3 and args[0]=="status") or (len(args)==5 and args[0]=="run" and args[2:4]==["-","--id"]))):
        raise Issue("不支持的远程操作")
    if cfg.get("kind") in ("docker","auto"): return ssh_cli(cfg,args,prompt)
    sys.path.insert(0,str(HOME/"lib")) if str(HOME/"lib") not in sys.path else None
    try:
        import paramiko
        host=cfg["host"]
        pw=(Path(os.environ["APPDATA"])/"OpenBot/agent-api-keys/.vault"/ROOT.parent.name/cfg["key"]).read_text().strip()
        with socket.socket(socket.AF_INET6) as sock, paramiko.SSHClient() as c:
            c.load_system_host_keys(str(Path.home()/".ssh/known_hosts"))
            sock.settimeout(9)
            sock.connect((host,22))
            c.connect(host,username=cfg["user"],password=pw,sock=sock,look_for_keys=False,allow_agent=False,timeout=10,auth_timeout=12,banner_timeout=12)
            cmd=shlex.join([cfg["node"],"/opt/OpenBot/app/resources/cli/openbot-cli.mjs",*args,"--json"])
            script="echo DECK_READY; exec "+cmd
            with c.get_transport().open_session(timeout=10) as ch:
                ch.settimeout(20)
                ch.exec_command("sudo -Sk -p DECK_AUTH -H -u openbot sh -c "+shlex.quote(script))
                buf=err=b""
                sent=False
                deadline=time.monotonic()+20
                while not buf.startswith(b"DECK_READY\n"):
                    if ch.recv_stderr_ready(): err+=ch.recv_stderr(4096)
                    if not sent and b"DECK_AUTH" in err:
                        ch.sendall((pw+"\n").encode())
                        sent=True
                    if ch.recv_ready(): buf+=ch.recv(8192)
                    if buf.startswith(b"DECK_READY\n"): break
                    if time.monotonic()>deadline or ch.exit_status_ready(): raise Issue("远程 CLI 未启动，请检查服务账号权限")
                    time.sleep(.04)
                if prompt: ch.sendall(prompt.encode())
                ch.shutdown_write()
                while len(buf)<2000000:
                    part=ch.recv(65536)
                    if not part: break
                    buf+=part
                result=json.loads(buf.split(b"\n",1)[1])
                if result.get("ok") or (args[0]=="status" and result.get("id")==args[-1]): return result
                raise Issue("远端未接受请求，请检查助手的本地脚本权限")
    except Issue: raise
    except Exception: raise Issue("无法连接远程 OpenBot，请检查网络、主机身份和授权") from None

def agents(server):
    return [{"id":"remote:"+server+":"+a["id"],"name":a["name"]} for a in call(server,["list"])["agents"]]
