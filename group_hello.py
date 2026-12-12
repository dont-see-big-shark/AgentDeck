"""Local OpenBot chat helper. Preview first. Only a fixed group greeting is supported."""
import argparse, hashlib, json, sys
from core import db, bot, tg, protect, now, audit, Issue, get
from roster import members, group_answer

def preview(agent):
    with db() as c:
        row=c.execute("SELECT id FROM bots WHERE agent=?",(agent,)).fetchone()
    if not row or not agent.startswith("agent-"): raise Issue("未绑定本机助手")
    b=bot(row[0])
    if b["owner"]!=get("owner") or not b["room"] or b["mode"]!="ask":
        raise Issue("请检查配对、群组和问答模式")
    peers=members(b)
    text=group_answer(b,"给其他bot问好")
    if len(peers)<2 or not text.startswith("@"): raise Issue("未找到合适的同群伙伴")
    data=dict(group=b["title"],sender="@"+b["username"],members=peers,text=text)
    digest=hashlib.sha256(json.dumps([b["room"],b["id"],agent,data],sort_keys=True).encode()).hexdigest()
    return b,dict(data,preview=digest)

def run(agent,confirmed=None):
    b,d=preview(agent)
    if not confirmed: return d
    if confirmed!=d["preview"]: raise Issue("群或资料已更改，请重新预览")
    i=b["id"]
    token=protect(b["secret"],True).decode()
    if tg(token,"getMe")["id"]!=i or tg(token,"getChatMember",chat_id=b["room"],user_id=i)["status"] not in ("member","administrator","creator"):
        raise Issue("未确认发信身份或群成员资格")
    with db() as c:
        stamp=now()
        if not c.execute("UPDATE bots SET sent=? WHERE id=? AND agent=? AND room=? AND owner=? AND mode='ask' AND sent<=?",
                         (stamp,i,agent,b["room"],b["owner"],stamp-20)).rowcount or get("delivery:"+str(i),"null")!="null":
            raise Issue("正在处理问题、刚发过消息或绑定已变化")
    try:
        r=tg(token,"sendMessage",chat_id=b["room"],text=d["text"])
        if r.get("chat",{}).get("id")!=b["room"] or r.get("from",{}).get("id")!=i or not r.get("message_id"):
            raise Issue("群回执不匹配")
    except Issue:
        audit(i,b["room"],d["sender"],"群问候未确认，请勿重复发送")
        raise
    audit(i,b["room"],d["sender"],"Telegram 已接收群问候",r["message_id"])
    return dict(group=d["group"],sender=d["sender"],message_id=r["message_id"],status="Telegram 已接收，未确认已读")

if __name__=="__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    parser=argparse.ArgumentParser()
    parser.add_argument("agent")
    parser.add_argument("--confirm")
    args=parser.parse_args()
    try: print(json.dumps(run(args.agent,args.confirm),ensure_ascii=False))
    except Issue as e: sys.exit(str(e))
