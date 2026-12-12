from core import *
from remote import profiles
import shlex,socket
def execute(server,cmd,payload=b''):
    cfg=profiles()[server]
    if cfg.get("kind")=="docker":
        dest=cfg['user']+'@'+cfg['host']
        if not re.fullmatch(r'[\w.]+[\w.-]*@[\w.][\w.-]*',dest): raise Issue("服务器地址错误")
        p=subprocess.run(['ssh','-T','-oBatchMode=yes','-oStrictHostKeyChecking=yes','-oConnectTimeout=7','-oClearAllForwardings=yes','-oForwardAgent=no',dest,cmd],input=payload,capture_output=True,timeout=50,creationflags=subprocess.CREATE_NO_WINDOW)
        if p.returncode: raise Issue('远端执行失败 '+str(p.returncode))
        return p.stdout
    sys.path.insert(0,str(HOME/'lib')) if str(HOME/'lib') not in sys.path else None
    import paramiko
    pw=(Path(os.environ["APPDATA"])/"OpenBot/agent-api-keys/.vault"/ROOT.parent.name/cfg["key"]).read_text().strip()
    with socket.socket(socket.AF_INET6) as sock,paramiko.SSHClient() as c:
        c.load_system_host_keys(str(Path.home()/'.ssh/known_hosts'))
        sock.settimeout(10)
        sock.connect((cfg['host'],22))
        c.connect(cfg['host'],username=cfg['user'],password=pw,sock=sock,look_for_keys=False,allow_agent=False,timeout=10)
        with c.get_transport().open_session(timeout=10) as ch:
            ch.settimeout(40)
            ch.exec_command("sudo -Sk -p DECK_AUTH -H -u openbot sh -c "+shlex.quote("echo DECK_READY; "+cmd))
            buf=err=b''
            end=time.monotonic()+20
            while not buf.startswith(b'DECK_READY\n'):
                if ch.recv_stderr_ready(): err+=ch.recv_stderr(4096)
                if pw and b'DECK_AUTH' in err:
                    ch.sendall((pw+'\n').encode());pw=None
                if ch.recv_ready(): buf+=ch.recv(8192)
                if time.monotonic()>end or (not buf and ch.exit_status_ready()): raise Issue("服务器授权失败")
                time.sleep(.03)
            if payload: ch.sendall(payload)
            ch.shutdown_write()
            while True:
                x=ch.recv(65536)
                if not x: break
                buf+=x
            if ch.recv_exit_status(): raise Issue("远程命令失败")
            return buf.split(b'\n',1)[1]
