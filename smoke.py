"""Cold start on a clean runner with an unused loopback port."""
import shutil, os, socket, subprocess, sys, tempfile, time, json, urllib.request, sqlite3
from pathlib import Path

def main():
    with socket.socket() as sock:
        if os.name!="nt": sock.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
        sock.bind(("127.0.0.1",18764))
    with tempfile.TemporaryDirectory() as folder:
        home=Path(folder)
        env=dict(os.environ,AGENTDECK_DIAGNOSTICS="1",AGENTDECK_HOME=folder,OPENBOT_CONFIG_DIR=folder,
                 OPENBOT_CLI=str(home/"missing"),TELEGRAM_MANAGER_FILE=str(home/"missing"))
        cmd=[sys.executable,"launch.py","--headless"] if os.name=="nt" else ["sh","start.sh","--headless"]
        src=home/"src"
        src.mkdir()
        for f in [*Path.cwd().glob("*.py"),Path("start.sh"),Path("index.html")]:
            shutil.copyfile(f,src/f.name)
        env["PYTHON"]=sys.executable
        proc=subprocess.Popen(cmd,cwd=src,env=env)
        try:
            opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
            req=urllib.request.Request("http://127.0.0.1:18764/api",headers={"X-Deck":"1"})
            last="no database"
            for _ in range(150):
                time.sleep(.2)
                if proc.poll() is not None: raise RuntimeError("launcher exited")
                if not (home/"deck.db").exists(): continue
                try:
                    with opener.open(req,timeout=2) as r: data=json.load(r)
                    db=sqlite3.connect(home/"deck.db")
                    try: alive=db.execute("SELECT v FROM meta WHERE k='alive'").fetchone()
                    finally: db.close()
                    last=(alive, list(data))
                    if alive and data["servers"] and data["bots"]==[]:
                        print("Manager API and local node ready",sys.platform)
                        return
                except (OSError,sqlite3.OperationalError) as e: last=str(e)
            raise RuntimeError(("startup timed out",last,[f.name for f in home.iterdir()]))
        finally:
            # The supervisor exits when its source changes and it has no workers.
            os.utime(src/"node.py",(1,1))
            proc.terminate()
            proc.wait(timeout=10)
            time.sleep(5)
if __name__=="__main__": main()
