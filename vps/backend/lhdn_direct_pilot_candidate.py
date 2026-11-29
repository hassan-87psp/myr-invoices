"""Owner-scoped Direct ERP Sandbox connection orchestration.
No production submission, no implicit credential acceptance or issuer binding.
The HTTP adapter supplies a live owner/company scope check from the database;
ordinary customer onboarding does not require an operator-created pilot grant.
"""
import datetime as dt
import os,unittest
from pathlib import Path
from uuid import UUID
from unittest.mock import Mock
import business_lhdn as central
from lhdn_direct_candidate import DirectSession
from lhdn_direct_vault_candidate import Vault,Scope
from lhdn_protocol_candidate import require

UTC=dt.timezone.utc
ROOT=Path.home()/".local/share/myrinvoice/direct-erp-vault"
def now():return dt.datetime.now(UTC)

def vault():return Vault.from_private_key(ROOT,central.CONFIG)
def unavailable():return {"environment":"sandbox","mode":"direct_erp","available":False,"status":"pilot_unavailable","issuer_binding_verified":False,"submission_enabled":False}
def provider(scope,client_id,client_secret):
    return DirectSession(scope.tenant,client_id,client_secret).probe(scope.tin,scope.brn)

def handle(scope,owner,version,body,approve=None,open_vault=vault,probe=provider,clock=now):
    # All body data is untrusted. No server identity can be supplied by the client.
    require(isinstance(body,dict),"Invalid request")
    action=body.get("action")
    fields={"status":{"action","p_company_id","p_version"},"save":{"action","p_company_id","p_version","revision","client_id","client_secret","expiry","consent"},"verify":{"action","p_company_id","p_version","revision"},"disconnect":{"action","p_company_id","p_version","revision"}}
    require(isinstance(action,str) and action in fields and (set(body)==fields[action] or action=="save" and set(body)==fields[action]-{"expiry"}),"Invalid request")
    require(body["p_company_id"]==scope.tenant and type(body["p_version"]) is int and body["p_version"]==version,"Company revision changed")
    # Fail closed unless the native-auth HTTP adapter supplies its DB-backed
    # owner/company check. No per-company operator grant or timer is required.
    if not callable(approve) or not approve(scope,owner,version):return unavailable()
    v=open_vault()
    check=lambda s:approve(s,owner,version)
    if action=="status":return {**v.status(scope,clock()),"available":True}
    revision=body["revision"]
    require(type(revision) is int and 0<=revision<=2**53-1,"Invalid revision")
    if action=="disconnect":return {**v.disconnect(scope,revision,clock()),"available":True}
    if action=="save":
        require(body["consent"] is True,"Explicit owner consent required")
        result=v.stage(scope,body["client_id"],body["client_secret"],body.get("expiry"),revision,clock())
        revision=result["revision"]
        # Automatically perform a bounded verification after staging. If a
        # previously persisted rate limit/review prevents it, retain pending status.
        if result.get("verification_review_required"):return {**result,"available":True}
    try:
        result=v.probe_staged(scope,revision,clock(),check,probe)
    except ValueError:
        # Never report verified on a stale request, revoked grant or failed claim.
        if not check(scope):return unavailable()
        result=v.status(scope,clock())
        return {**result,"available":True,"verification_deferred":True}
    if not check(scope):return unavailable()
    return {**result,"available":True}

class PilotTests(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.s=Scope("00000000-0000-4000-8000-000000000001","C1234567890","202001234567")
        self.owner=UUID(int=2);self.version=3;self.t=dt.datetime(2026,11,28,3,tzinfo=UTC)
        self.v=Vault(Path(self.tmp.name),os.urandom(32))
        self.approve=Mock(return_value=True);self.open=Mock(return_value=self.v)
        self.probe=Mock(return_value={"environment":"sandbox","mode":"direct_erp","login_status":"login_verified","tin_brn_lookup_verified":True,"issuer_binding_verified":False,"submission_enabled":False})
    def call(self,action,**data):
        return handle(self.s,self.owner,self.version,{"action":action,"p_company_id":self.s.tenant,"p_version":self.version,**data},self.approve,self.open,self.probe,lambda:self.t)
    def save(self,**changes):
        return self.call("save",**({"revision":0,"client_id":"synthetic-id","client_secret":"synthetic-secret","expiry":"2027-11-28","consent":True}|changes))
    def test_default_vault_loader_uses_private_key_directory(self):
        from unittest.mock import patch
        root=Path(self.tmp.name)/"records"
        config=Path(self.tmp.name)/"config"
        root.mkdir(mode=0o700);config.mkdir(mode=0o700)
        key=config/"direct-erp-vault.key"
        fd=os.open(key,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
        with os.fdopen(fd,"wb") as f:f.write(os.urandom(32))
        with patch.dict(globals(),{"ROOT":root}),patch.object(central,"CONFIG",config):
            self.assertEqual(vault().status(self.s,self.t)["status"],"not_configured")
    def test_missing_owner_check_unavailable(self):
        self.assertFalse(handle(self.s,self.owner,self.version,{"action":"status","p_company_id":self.s.tenant,"p_version":self.version})["available"])
        self.open.assert_not_called()
    def test_owner_check_required(self):
        self.approve.return_value=False
        self.assertFalse(self.call("status")["available"])
        self.assertFalse(self.save()["available"])
        self.open.assert_not_called();self.probe.assert_not_called()
    def test_save_auto_probe_disconnect(self):
        self.assertEqual(self.call("status")["status"],"not_configured")
        x=self.save()
        self.assertEqual(x["revision"],3);self.assertEqual(x["status"],"pending_identity_review")
        self.assertTrue(x["tin_brn_lookup_verified"]);self.assertFalse(x["issuer_binding_verified"])
        self.assertFalse(x["submission_enabled"]);self.assertNotIn("synthetic-secret",str(x))
        self.probe.assert_called_once()
        self.assertEqual(self.call("disconnect",revision=3)["status"],"disconnected")
        self.probe.assert_called_once()
    def test_missing_expiry(self):
        x=self.call("save",revision=0,client_id="synthetic-id",client_secret="synthetic-secret",consent=True)
        self.assertIsNone(x["expiry"])
        self.assertEqual(x["last_login_status"],"login_verified")
        self.assertFalse(x["submission_enabled"])
        self.probe.assert_called_once()
    def test_consent_and_stale_revision(self):
        with self.assertRaises(ValueError):self.save(consent=False)
        self.probe.assert_not_called()
        self.save()
        with self.assertRaises(ValueError):self.save()
        self.assertEqual(self.probe.call_count,1)
    def test_invalid_fields_and_version(self):
        with self.assertRaises(ValueError):self.call("status",client_secret="never-echo")
        with self.assertRaises(ValueError):handle(self.s,self.owner,self.version,{"action":"status","p_company_id":self.s.tenant,"p_version":2},self.approve,self.open,self.probe,lambda:self.t)
        self.open.assert_not_called()
    def test_owner_scope_check_is_repeated_after_provider_call(self):
        self.approve.side_effect=[True,True,True,True,False]
        x=self.save()
        self.assertFalse(x["available"])
        self.assertEqual(self.approve.call_count,5)
        self.assertNotIn("synthetic-secret",str(x))
if __name__=="__main__":unittest.main()
