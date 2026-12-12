import socket,webbrowser
from core import *
def active():
    try:
        with socket.create_connection(("127.0.0.1",18764),.5): return True
    except OSError: return False
if not active():
    try: manager()
    except Issue:
        from tkinter import filedialog
        f=filedialog.askopenfilename(title="选择 OpenBot 保管的 TELEGRAM_MANAGER_TOKEN 凭据文件（取消可离线查看）")
        if f: (HOME/"manager.path").write_text(f,encoding="utf8")
    proc=subprocess.Popen([sys.executable,str(ROOT/"app.py")],creationflags=subprocess.CREATE_NO_WINDOW)
    for _ in range(50):
        if active(): break
        time.sleep(.1)
    if not active(): raise SystemExit("Cannot start AgentDeck on 127.0.0.1:18764")
webbrowser.open("http://127.0.0.1:18764/")
