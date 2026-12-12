"""Desktop launcher. Headless mode stays in the foreground."""
import socket,webbrowser
from core import *
def active():
    try:
        with socket.create_connection(("127.0.0.1",18764),.5): return True
    except OSError: return False

def main():
    url="http://127.0.0.1:18764/"
    headless="--headless" in sys.argv or (SYSTEM=="Linux" and not (os.getenv("DISPLAY") or os.getenv("WAYLAND_DISPLAY")))
    if not active():
        if headless:
            print(url,flush=True)
            import runpy
            runpy.run_path(str(ROOT/"app.py"),run_name="__main__")
            return
        try: manager()
        except Issue:
            try:
                import tkinter
                from tkinter import filedialog
            except ImportError: pass
            else:
                try: f=filedialog.askopenfilename(title="选择 TELEGRAM_MANAGER_TOKEN 文件（取消可离线查看）")
                except tkinter.TclError: f=None
                if f: (HOME/"manager.path").write_text(f,encoding="utf8")
        proc=subprocess.Popen([sys.executable,str(ROOT/"app.py")],creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0),start_new_session=not WINDOWS)
        for _ in range(100):
            if active() or proc.poll() is not None: break
            time.sleep(.1)
        if not active(): raise SystemExit("Cannot start AgentDeck on "+url)
    print(url)
    if not headless: webbrowser.open(url)

if __name__=="__main__": main()
