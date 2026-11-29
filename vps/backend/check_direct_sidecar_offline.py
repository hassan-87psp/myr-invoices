"""Offline tests for the actual connection-only sidecar operation.
Extract the route from source to avoid importing production auth/DB dependencies.
The separate pinned-runtime ASGI rehearsal is still required before deployment.
"""
import ast, sys, unittest
from pathlib import Path
from types import SimpleNamespace, ModuleType
from uuid import UUID
from unittest.mock import MagicMock, Mock, patch

class HTTPException(Exception):
    def __init__(self,status_code,detail):self.status_code=status_code

class Tests(unittest.TestCase):
    def setUp(self):
        root=Path(__file__).parent
        self.source=(root/"lhdn_direct_sidecar_candidate.py").read_text()
        tree=ast.parse(self.source)
        node=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=="direct_pilot_operation")
        self.cid=UUID(int=1);self.owner=UUID(int=2)
        self.profile={"id":self.owner}
        self.conn=MagicMock()
        self.conn.execute.return_value.fetchone.return_value=("C1234567890","202001234567",3)
        self.db=MagicMock();self.db.return_value.__enter__.return_value=self.conn
        self.native=SimpleNamespace(COOKIE="synthetic",throttle=Mock())
        self.owner_check=Mock()
        self.pilot=ModuleType("lhdn_direct_pilot_candidate")
        self.pilot.handle=Mock(return_value={"available":True,"submission_enabled":False})
        self.pilot.vault=Mock(side_effect=AssertionError("Unexpected vault access"))
        self.vault=ModuleType("lhdn_direct_vault_candidate")
        self.vault.Scope=lambda *a:a
        self.request=SimpleNamespace(cookies={"synthetic":"cookie"},headers={})
        self.env=dict(UUID=UUID,HTTPException=HTTPException,native=self.native,
            native_enabled=lambda:True,require_cutover=Mock(),connect=self.db,
            identity=Mock(return_value=self.profile),owner_company=self.owner_check)
        exec(compile(ast.Module(body=[node],type_ignores=[]),"<direct-sidecar>","exec"),self.env)
        modules={self.pilot.__name__:self.pilot,self.vault.__name__:self.vault}
        p=patch.dict(sys.modules,modules);p.start();self.addCleanup(p.stop)
    def call(self,action="status",**extra):
        return self.env["direct_pilot_operation"](self.request,{"action":action,"p_company_id":str(self.cid),"p_version":3,**extra})
    def denied(self,code,action="status"):
        with self.assertRaises(HTTPException) as ctx:self.call(action)
        self.assertEqual(ctx.exception.status_code,code)
    def test_native_session_required(self):
        self.request.cookies={}
        self.denied(401);self.db.assert_not_called();self.pilot.handle.assert_not_called()
        self.request.cookies={"synthetic":"cookie"};self.request.headers={"authorization":"Bearer legacy"}
        self.denied(401);self.db.assert_not_called()
    def test_nonowner_and_inactive(self):
        self.owner_check.side_effect=HTTPException(404,"Company unavailable")
        self.denied(404);self.pilot.handle.assert_not_called()
        self.owner_check.side_effect=None
        self.conn.execute.return_value.fetchone.return_value=None
        self.denied(404);self.pilot.handle.assert_not_called();self.native.throttle.assert_not_called()
    def test_self_service_scope_and_limits(self):
        result=self.call("save")
        self.assertFalse(result["submission_enabled"])
        self.assertTrue(result["secret_expiry_optional"])
        args=self.pilot.handle.call_args.args
        check=self.pilot.handle.call_args.kwargs["approve"]
        self.assertEqual(args[:3],((str(self.cid),"C1234567890","202001234567"),self.owner,3))
        self.assertTrue(check(args[0],self.owner,3))
        self.assertFalse(check(args[0],UUID(int=3),3))
        self.assertFalse(check(args[0],self.owner,4))
        self.native.throttle.assert_any_call(("direct-erp-provider-global",),20,60)
        self.native.throttle.assert_any_call(("direct-erp-provider-owner",str(self.owner)),6,60)
    def test_rate_limit_blocks_vault_and_provider(self):
        self.native.throttle.side_effect=HTTPException(429,"Retry later")
        self.denied(429,"verify");self.pilot.handle.assert_not_called();self.pilot.vault.assert_not_called()
    def test_document_operations_are_closed(self):
        for action in ("submit_invoice","invoice_status","refresh_invoice"):
            self.denied(409,action)
        self.pilot.handle.assert_not_called();self.pilot.vault.assert_not_called()
        self.assertNotIn("direct_sandbox_documents",self.source)
        root=Path(__file__).parent
        self.assertNotIn("def document_request(",(root/"lhdn_direct_candidate.py").read_text())
        self.assertNotIn("def document_session(",(root/"lhdn_direct_vault_candidate.py").read_text())

if __name__=="__main__":
    unittest.main()
