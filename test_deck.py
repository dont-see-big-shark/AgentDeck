import tempfile,os,unittest,json
from unittest.mock import patch
from pathlib import Path
temp=tempfile.TemporaryDirectory()
os.environ["AGENTDECK_HOME"]=temp.name
import app,worker,core
from core import *

class Deck(unittest.TestCase):
    def test_rename(self):
        self.add()
        put("owner",1)
        d=dict(op="rename",id=10,username="alpha_bot",name="example_bot",previous="old")
        with patch.object(app,"protect",return_value=b"dummy"),patch.object(app,"tg",side_effect=[dict(id=10,username="alpha_bot"),dict(name="old"),True,dict(name="example_bot")]) as api:
            for bad in (dict(name=" "),dict(name="x"*65),dict(username="other")):
                with self.assertRaises(Issue): app.action(d|bad)
            api.assert_not_called()
            self.assertEqual(app.action(d)["bots"][0]["display"],"example_bot")
            self.assertEqual(api.call_args_list[2].kwargs,dict(name="example_bot"))
            self.assertEqual(bot(10)["name"],"Name")
    def test_local_hello(self):
        import group_hello as h
        self.add(10,"agent-test")
        self.add(11,"remote:other:peer")
        put("owner",1)
        with patch.object(h,"protect",return_value=b"dummy"),patch.object(h,"tg") as api:
            d=h.run("agent-test")
            self.assertIn("@bravo_bot",d["text"])
            with self.assertRaises(Issue): h.run("agent-test","bad")
            api.assert_not_called()
            api.side_effect=[{"id":10},{"status":"member"},{"chat":{"id":-50},"from":{"id":10},"message_id":55}]
            self.assertEqual(h.run("agent-test",d["preview"])["message_id"],55)
            self.assertEqual(api.call_args.kwargs["chat_id"],-50)
            self.assertEqual(api.call_args.kwargs["text"],d["text"])
    def test_group_actions(self):
        import roster
        self.add()
        self.add(11,"remote:other:agent-x")
        roster.edit(bot(11),["数据分析"])
        for mid,text in enumerate(("@alpha_bot 你给其他 bot 问个好","/roster@alpha_bot","@alpha_bot 获取群列表"),20):
            change(10,sent=0)
            with patch.object(worker,"cli") as call,patch.object(worker,"tg",return_value={"message_id":11}) as send:
                worker.handle(bot(10),dict(message=self.m|dict(text=text,message_id=mid)),"")
                call.assert_not_called()
                out=send.call_args.kwargs["text"]
                self.assertEqual(send.call_args.kwargs["chat_id"],-50)
                self.assertIn("@bravo_bot",out)
                self.assertNotIn("remote:",out)
                if "问个好" in text: self.assertNotIn("@alpha_bot",out)
                else: self.assertIn("分析指标",out)
        change(10,sent=0)
        for text in ("/ask@alpha_bot hi","/roster@alpha_bot"):
            for sender in ({"id":2},{"id":1,"is_bot":True}):
                self.assertFalse(worker.question(bot(10),self.m|{"text":text,"from":sender}))
        change(11,room=-53)
        self.assertNotIn("@bravo_bot",roster.group_answer(bot(10),"获取群列表"))
    def test_mentions(self):
        self.add()
        self.add(11,"remote:server:peer")
        msg=self.m|{"from":{"id":11,"is_bot":True},"text":"@another_bot @alpha_bot 大家好！我是新助手"}
        with patch.object(worker,"cli") as cli,patch.object(worker,"tg",return_value={"message_id":45}) as send:
            worker.handle(bot(10),dict(message=msg),"")
            worker.handle(bot(10),dict(message=msg),"")
            send.assert_called_once()
            self.assertIn("你好",send.call_args.kwargs["text"])
            self.assertNotIn("@",send.call_args.kwargs["text"])
            worker.handle(bot(10),dict(message=msg|{"from":{"id":3},"message_id":15,"text":"请问 @alpha_bot 怎么操作"}),"")
            self.assertEqual(send.call_count,2)
            cli.assert_not_called()
    def test_peer_question(self):
        self.add()
        self.add(11,"remote:server:peer")
        msg=self.m|{"from":{"id":11,"is_bot":True},"text":"看看 @alpha_bot，怎么分工？"}
        with patch.object(worker,"cli",return_value=dict(status="completed",answer="@bravo_bot 帮忙")) as cli,patch.object(worker,"tg",return_value={"message_id":45}) as send:
            worker.handle(bot(10),dict(message=msg),"")
            cli.assert_called_once()
            self.assertNotIn("@",send.call_args.kwargs["text"])
    def test_public_profile(self):
        import roster
        self.add()
        short,full=roster.public_text(bot(10))
        self.assertLessEqual(len(short),120)
        self.assertLessEqual(len(full),512)
        self.assertIn("获取群列表",full)
        with patch.object(roster,"protect",return_value=b"dummy"),patch.object(roster,"tg",side_effect=[{"id":10},{"short_description":""},True,{"short_description":short},{"description":full}]) as api:
            roster.publish(bot(10))
            self.assertEqual(api.call_count,5)
    def test_roster_scope(self):
        from roster import context,edit
        self.add()
        self.add(11,"remote:other:agent-x","watch")
        edit(bot(11),["文档整理"])
        self.assertIn("文档整理",context(bot(10)))
        self.assertNotIn("remote:other",context(bot(10)))
        change(11,room=-51)
        self.assertNotIn("bravo_bot",context(bot(10)))
        self.assertNotIn("文档整理",context(bot(11)))
        change(11,room=-50,owner=77)
        self.assertNotIn("bravo_bot",context(bot(10)))
        change(11,room=None)
        self.assertEqual(context(bot(11)),"")
    def test_peer_prompt(self):
        put("owner",1)
        self.add()
        self.add(11,"peer","off")
        app.action(dict(op="card",id=11,agent="peer",room=-50,tags=["代码审查"]))
        with patch.object(worker,"cli",return_value=dict(deliveryId="test")) as call:
            worker.handle(bot(10),dict(message=self.m),"")
            prompt=call.call_args.args[1]
            for t in ["暂停","代码审查","@bravo_bot","hello"]: self.assertIn(t,prompt)
        with self.assertRaises(Issue): app.action(dict(op="card",id=11,agent="peer",room=-50,tags=["任意文本"]))
    def test_offline_and_return(self):
        with patch.object(app,"targets",return_value=[dict(id="x",name="A")]) as find:
            app.probe("demo",False,{"demo":False})
            find.assert_not_called()
            self.assertEqual(app.directory["demo"]["health"],"离线")
            app.probe("demo",False,{"demo":True})
            self.assertEqual(len(app.directory["demo"]["items"]),1)
    def test_docker_stdin(self):
        with patch.object(app.remote,"profiles",return_value={"demo":{"kind":"docker","host":"example.invalid"}}),patch.object(app.remote.subprocess,"run") as run:
            run.return_value.stdout=b'{"ok":true}'
            run.return_value.returncode=0
            app.remote.call("demo",["run","agent-"+"1"*36,"-","--id","test"],"untrusted group text")
            self.assertNotIn("untrusted group text",str(run.call_args.args))
            self.assertEqual(run.call_args.kwargs["input"],b"untrusted group text")
    def setUp(self):
        init()
        with db() as c:
            for table in ["events","bots","meta"]: c.execute("DELETE FROM "+table)
        app.status.update(username="ManagerBot",ready=True,error="")
        self.m={"message_id":10,"text":"@alpha_bot hello","chat":{"type":"group","id":-50},"from":{"id":1},"date":now()}
    def add(self,i=10,agent="agent",mode="ask"):
        with db() as c:
            c.execute("INSERT INTO bots(id,username,agent,name,owner,room,mode) VALUES(?,?,?,?,1,-50,?)",(i,"alpha_bot" if i==10 else "bravo_bot",agent,"Name",mode))
    def test_node_scope(self):
        import deploy
        self.add(10,"remote:A:aaa")
        self.add(11,"remote:B:bbb")
        put("node:10","A")
        with patch.object(deploy,"protect",return_value=b"placeholder") as stub:
            spec,ids=deploy.snapshot("A")
            self.assertEqual(ids,{10})
            self.assertEqual(len(spec["members"]),2)
            self.assertNotIn("token",spec["members"][1])
            stub.assert_called_once()
            change(11,room=-99)
            put("ack:10",0)
            spec,_=deploy.snapshot("A")
            self.assertEqual(len(spec["members"]),1)
            self.assertNotIn("token",spec["members"][0])
    def test_node_restart_and_pause(self):
        import node
        r=dict(id=65,name="test",username="a_bot",agent="remote:A:a",room=-20,title="G",owner=1,mode="ask",since=1,rev=0,owned=True,card="{}",token="placeholder")
        with patch("builtins.print"):
            node.apply(dict(members=[r],cursor=0))
            change(65,pos=15,sent=30)
            put("delivery:65","pending")
            del r["token"]
            node.apply(dict(members=[r],cursor=0))
            self.assertEqual(bot(65)["pos"],15)
            self.assertEqual(get("delivery:65"),"pending")
            node.apply(dict(members=[r|dict(rev=1,mode="off")],cursor=0))
            self.assertEqual(get("delivery:65"),"null")
            node.apply(dict(members=[r],cursor=0))
            self.assertEqual(bot(65)["mode"],"off")
    def test_remote_never_spawns_locally(self):
        self.add()
        put("node:10","A")
        with patch.object(subprocess,"Popen") as start:
            spawn(10)
            start.assert_not_called()
    def test_node_offline(self):
        import deploy
        self.add(10,"remote:A:a")
        put("node:10","A")
        put("ack:10",0)
        put("rev:10",1)
        with patch.object(deploy,"execute",side_effect=Issue("offline")):
            with self.assertRaises(Issue): deploy.sync("A")
        self.assertEqual(app.view()["bots"][0]["state"],"配置待同步")
    def test_onboard(self):
        app.action(dict(op="pair"))
        p=app.pending()
        m={"chat":{"type":"private","id":1},"from":{"id":1,"first_name":"A"},"text":"/start wrong"}
        app.process({"message":m})
        self.assertEqual(app.pending()["step"],"pair")
        m["text"]="/start "+p["nonce"]
        app.process({"message":m})
        app.action(dict(op="confirm",user=1))
        with patch.object(app,"discover",return_value=[dict(id="a",name="中文助手")]):
            d=app.action(dict(op="create",agent="a",username="Test_123_bot"))
            self.assertIn("newbot/ManagerBot/Test_123_bot",d["pending"]["url"])
        child=dict(username="Test_123_bot",id=10,is_bot=True)
        for owner in (2,1):
            app.process(dict(managed_bot=dict(user=dict(id=owner),bot=child)))
            self.assertEqual(app.pending()["step"],"create" if owner==2 else "bind")
        token="fake-only"
        with patch.object(app,"tg",side_effect=[token,child,dict(url="")]),patch.object(app,"manager",return_value="mock"),patch.object(app,"spawn") as spawn:
            result=app.action(dict(op="bind",id=10))
            spawn.assert_called_once_with(10)
            self.assertNotIn(token,json.dumps(result))
            self.assertNotEqual(bot(10)["secret"],token.encode())
            self.assertEqual(protect(bot(10)["secret"],True).decode(),token)
            self.assertEqual(bot(10)["mode"],"watch")
    def test_quick_external(self):
        put("owner",1)
        p=app.action(dict(op="create",agent="external",name="远程测试"))["pending"]
        self.assertTrue(p["auto"])
        self.assertIn("/newbot/ManagerBot/",p["url"])
        child=dict(id=42,is_bot=True,username=p["username"])
        app.process(dict(managed_bot=dict(user=dict(id=1),bot=child)))
        with patch.object(app,"tg",side_effect=["mock",child,dict(url="")]),patch.object(app,"manager",return_value="mock"),patch.object(app,"spawn") as spawn:
            app.auto_bind()
            app.auto_bind()
            spawn.assert_called_once_with(42)
        self.assertFalse(app.pending())
        worker.handle(bot(42),dict(my_chat_member={"from":{"id":1},"chat":self.m["chat"],"new_chat_member":{"status":"member"}}),"")
        self.assertEqual(bot(42)["room"],-50)
        with self.assertRaises(Issue): app.action(dict(op="mode",id=42,mode="ask"))
        with self.assertRaises(Issue): app.action(dict(op="create",agent="external",name="远程测试"))
    def test_quick_cancel(self):
        put("owner",1)
        p=app.action(dict(op="create",agent="external",name="trial"))["pending"]
        app.action(dict(op="cancel"))
        app.process(dict(managed_bot=dict(user=dict(id=1),bot=dict(id=42,is_bot=True,username=p["username"]))))
        app.auto_bind()
        self.assertFalse(app.view()["bots"])
    def test_remote_link(self):
        put("owner",1)
        self.add(10,"external:demo","watch")
        a=dict(id="remote:home:agent-123",name="助理")
        d=dict(op="associate",agent=a["id"],id=10,username="alpha_bot",room=-50,server="home",expected="助理")
        with patch.object(app.remote,"agents",return_value=[a]):
            for bad in (dict(room=-1),dict(expected="另一个"),dict(username="wrong")):
                with self.assertRaises(Issue): app.action(d|bad)
            app.action(d)
            self.assertEqual(bot(10)["agent"],a["id"])
            self.assertEqual(bot(10)["room"],-50)
            self.assertEqual(bot(10)["mode"],"watch")
            with self.assertRaises(Issue): app.action(d)
    def test_join(self):
        self.add()
        change(10,room=None,mode="watch")
        e=dict(chat=self.m["chat"],new_chat_member=dict(status="member"))
        for user in (7,1):
            e["from"]={"id":user}
            worker.handle(bot(10),dict(my_chat_member=e),"")
            self.assertEqual(bot(10)["room"],None if user==7 else -50)
    def test_filters(self):
        self.add()
        self.assertEqual(worker.question(bot(10),self.m),"hello")
        for fields in [{"text":"/ask@alpha_bot hello"},{"text":"@alpha_bot2 hi"},{"chat":{"type":"group","id":-51}},{"date":0},{"text":"/ask@other hi"},{"sender_chat":{"id":8}}]:
            self.assertFalse(worker.question(bot(10),self.m|fields))
        with self.assertRaises(Issue): app.action(dict(op="mode",id=10,mode="talk"))
    def test_answer(self):
        self.add()
        with patch.object(worker,"cli",return_value={"status":"completed","answer":"xyz"}),patch.object(worker,"tg",return_value={"message_id":11}) as send:
            worker.handle(bot(10),dict(message=self.m),"")
            worker.handle(bot(10),dict(message=self.m),"")
            send.assert_called_once()
            self.assertEqual(send.call_args.kwargs["chat_id"],-50)
            self.assertNotIn("xyz",json.dumps(app.view()))
            self.assertNotIn("hello",json.dumps(app.view()))
    def test_resume_after_sleep(self):
        self.add()
        msg=self.m|dict(is_topic_message=True,message_thread_id=25)
        with patch.object(worker,"cli",side_effect=[dict(deliveryId="a"),dict(id="a",status="running"),dict(id="a",status="completed",answer="test")]) as run,patch.object(worker,"tg",return_value={"message_id":12}) as send:
            worker.handle(bot(10),dict(message=msg),"")
            with patch.object(worker,"now",return_value=now()+480):
                worker.resume(10,"")
                send.assert_not_called()
                worker.resume(10,"")
                worker.resume(10,"")
            send.assert_called_once()
            self.assertEqual(send.call_args.kwargs["message_thread_id"],25)
            self.assertEqual([x.args[0][0] for x in run.call_args_list],["run","status","status"])
    def test_resume_after_mode_change(self):
        self.add()
        with patch.object(worker,"cli",return_value=dict(deliveryId="a")),patch.object(worker,"tg") as send:
            worker.handle(bot(10),dict(message=self.m),"")
            change(10,mode="watch")
            worker.resume(10,"")
            send.assert_not_called()
            self.assertEqual(get("delivery:10"),"null")
    def test_pause(self):
        self.add()
        def finish(*args):
            app.action(dict(op="mode",mode="off",id=10))
            return dict(status="completed",answer="blocked")
        with patch.object(worker,"cli",side_effect=finish),patch.object(worker,"tg") as send:
            worker.handle(bot(10),dict(message=self.m),"")
            send.assert_not_called()
    def test_discussion(self):
        self.add(10,"ollama:test","talk")
        self.add(11,"ollama:peer","talk")
        root=self.m|dict(text="/discuss cost")
        self.assertEqual(worker.discuss(bot(10),root),"cost")
        reply=self.m|dict(text="idea",message_id=44,reply_to_message=root)
        reply["from"]=dict(id=12,is_bot=True)
        self.assertFalse(worker.discuss(bot(10),reply))
        reply["from"]["id"]=11
        self.assertIn("idea",worker.discuss(bot(10),reply))
        self.assertFalse(worker.discuss(bot(10),reply))
    def test_expiry(self):
        put("pending",json.dumps(dict(step="pair",until=now()-1)))
        self.assertFalse(app.pending())
if __name__=="__main__": unittest.main()
