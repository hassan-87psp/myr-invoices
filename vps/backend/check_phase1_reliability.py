"""Offline regression tests for the Phase 1 reliability review. No provider or DB calls."""
import ast, json, tempfile, unittest, os, time
from pathlib import Path
from unittest.mock import patch, Mock, MagicMock
import business_lhdn as central
import native_backup as backup

class Tests(unittest.TestCase):
    def test_ambiguous_config(self):
        with patch.object(central,"private_text",return_value='{"publish_identity":false,"publish_identity":true}'):
            self.assertEqual(central.local_config(),{})
    def test_corrupt_throttle(self):
        with tempfile.TemporaryDirectory() as d, patch.object(central,"CONFIG",Path(d)):
            p=Path(d)/"lhdn-pilot-throttle"
            for value in ("nan","inf","-inf",str(time.time()+3600)):
                p.write_text(value);p.chmod(0o600)
                self.assertFalse(central.claim_slot())
                self.assertEqual(p.read_text(),value)
            p.write_text(str(time.time()-30))
            self.assertTrue(central.claim_slot())
            self.assertFalse(central.claim_slot())
    def test_bridge_rejects_oversized_or_ambiguous_response(self):
        fake=MagicMock()
        fake.open.return_value.__enter__.return_value.status=200
        res=fake.open.return_value.__enter__.return_value
        with patch.object(central,"private_text",return_value="a"*64),patch.object(central,"build_opener",return_value=fake):
            for raw in (b'{"ok":false,"ok":true}',b'{"ok":true}'+b' '*8183,b'[]'):
                res.read.return_value=raw
                self.assertEqual(central.bridge({"action":"configuration_status"})[0],503)
            res.read.return_value=b'{"ok":true}'
            self.assertEqual(central.bridge({"action":"configuration_status"}),(200,{"ok":True}))
    def test_backup_private_file(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);backup.private_directory(root)
            p=root/"secret";p.write_bytes(b"synthetic");p.chmod(0o600)
            self.assertEqual(backup.private_read(p,32),b"synthetic")
            with self.assertRaises(ValueError):backup.private_read(p,2)
            p.chmod(0o644)
            with self.assertRaises(ValueError):backup.private_read(p,32)
            p.chmod(0o600)
            alias=root/"alias";alias.symlink_to(p)
            with self.assertRaises(OSError):backup.private_read(alias,32)
            alias.unlink();os.link(p,alias)
            with self.assertRaises(ValueError):backup.private_read(p,32)
            root.chmod(0o755)
            with self.assertRaises(ValueError):backup.private_directory(root)
    def test_mail_response_and_proxy_guard(self):
        # Extract real sender function without importing production app or database.
        from urllib.request import Request,ProxyHandler,HTTPRedirectHandler
        from types import SimpleNamespace
        import re
        class HTTPException(Exception):
            def __init__(self,status_code,detail):self.status_code=status_code
        class NoRedirect(HTTPRedirectHandler):pass
        tree=ast.parse((Path(__file__).parent/"business_native_auth.py").read_text())
        node=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=="sender")
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);key=root/"supabase-mail-api-secret";key.write_text("a"*64);key.chmod(0o600)
            opener=MagicMock();build=Mock(return_value=opener)
            res=opener.open.return_value.__enter__.return_value;res.status=200
            env=dict(CONFIG=root,ORIGIN="https://synthetic.invalid",os=os,re=re,json=json,HTTPException=HTTPException,URLRequest=Request,ProxyHandler=ProxyHandler,NoRedirect=NoRedirect,build_opener=build,production_release=lambda:True)
            exec(compile(ast.Module(body=[node],type_ignores=[]),"<sender>","exec"),env)
            send=env["sender"]()
            for raw in (b'[]',b'{"accepted":false}',b'{"accepted":true}'+b' '*8183):
                res.read.return_value=raw
                with self.assertRaises(HTTPException) as exc:send("fixture@example.invalid","x"*43,"verify_email")
                self.assertEqual(exc.exception.status_code,503)
            res.read.return_value=b'{"accepted":true}'
            send("fixture@example.invalid","x"*43,"verify_email")
            self.assertEqual(build.call_args.args[0].proxies,{})
            req=opener.open.call_args.args[0]
            self.assertEqual(req.full_url,"https://synthetic.invalid/functions/v1/myr-transactional-mail")

if __name__=="__main__":
    unittest.main()
