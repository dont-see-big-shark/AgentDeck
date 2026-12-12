"""Platform checks using only local data and stubbed assistants."""
import os, tempfile, unittest, json, subprocess, sys
from pathlib import Path
from unittest.mock import patch
import runpy

class Platforms(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home=Path(folder.name)
        env=patch.dict(os.environ,AGENTDECK_HOME=folder.name)
        env.start()
        self.addCleanup(env.stop)
        import core
        self.core=core
        home=patch.object(core,"HOME",self.home)
        home.start()
        self.addCleanup(home.stop)

    def test_credentials(self):
        secret=b"fake-token"
        cipher=self.core.protect(secret)
        self.assertNotIn(secret,cipher)
        self.assertEqual(self.core.protect(cipher,True),secret)
        with self.assertRaises(self.core.Issue):
            self.core.protect(cipher[:4],True)
        if os.name!="nt":
            key=self.home/"credentials.key"
            self.assertEqual(key.stat().st_mode & 0o777,0o600)
            key.chmod(0o644)
            with self.assertRaises(self.core.Issue): self.core.protect(cipher,True)

    def test_exclusive_lock(self):
        with open(self.home/"test.lock","ab") as a, open(self.home/"test.lock","ab") as b:
            self.core.lock_file(a)
            with self.assertRaises(OSError): self.core.lock_file(b)

    def test_cli_override(self):
        with patch.dict(os.environ,OPENBOT_CLI="My Folder/openbot.mjs"):
            self.assertEqual(self.core.cli_command(),["node",str(Path("My Folder/openbot.mjs"))])

    def test_manager_routes_remote(self):
        with patch("remote.call",return_value={}) as call:
            self.core.cli(["run","remote:lab:agent-test"],"hello")
            call.assert_called_once_with("lab",["run","agent-test"],"hello")

    def test_remote_uses_local_id(self):
        with patch.object(self.core,"NODE_COMMAND",["example"]), patch.object(subprocess,"run",return_value=subprocess.CompletedProcess([],0,'{"ok":true}')) as run:
            self.core.cli(["run","remote:lab:agent-test"])
            self.assertEqual(run.call_args.args[0],["example","run","agent-test","--json"])

    def test_join(self):
        join=runpy.run_path("agentdeck-join/scripts/join.py")["join"]
        from io import BytesIO
        replies=[{"bots":[],"pending":{}},{"targets":[{"id":"demo"}]},{"pending":{"agent":"demo","step":"create","url":"example"}}]
        with patch("urllib.request.build_opener") as web,patch("builtins.print"):
            web.return_value.open.side_effect=[BytesIO(json.dumps(x).encode()) for x in replies]
            join("demo",True)
            self.assertEqual(json.loads(web.return_value.open.call_args.args[0].data)["op"],"create")
