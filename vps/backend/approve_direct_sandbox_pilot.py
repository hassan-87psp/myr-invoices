"""Operator-only one-company, two-hour Sandbox pilot approval.
No production submission, no provider request, no credentials entered.
Requires explicit owner authorization and reviewed limited recovery scope.
"""
import datetime as dt
import fcntl
import json
import os
import stat
import subprocess
import sys
from pathlib import Path
from uuid import UUID

H=Path.home()
PIN="4942c9562c5012c75ab75c10f116fefae039d48a"
RUNTIME="faf40ae580af66bb114edbc4f2932e470c4f2743"
CONFIG=H/".config/myrinvoice"
GRANT=CONFIG/"direct-erp-pilot.json"

def need(ok,msg):
    if not ok: raise RuntimeError(msg)
def active(unit):
    return subprocess.run(["systemctl","--user","is-active","--quiet",unit],timeout=10).returncode==0
def private(p,dir=False):
    s=p.lstat()
    need((stat.S_ISDIR(s.st_mode) if dir else stat.S_ISREG(s.st_mode)) and s.st_uid==os.getuid() and not(s.st_mode&0o077),"Unsafe private storage")
def main():
    os.umask(0o077)
    need(os.getuid()!=0 and subprocess.check_output(["id","-un"],text=True).strip()=="myradmin","Run as myradmin")
    need(os.environ.get("MYR_PRODUCTION_RELEASE")==PIN,"Incorrect core release environment")
    from direct_pilot_reviewed_release import current, run, validate_commit, verify_folder
    need(len(sys.argv)<=2,"Supply at most one reviewed scoped release SHA")
    runtime=sys.argv[1] if len(sys.argv)==2 else RUNTIME
    validate_commit(runtime)
    run("git","-C",H/"myr-invoices","merge-base","--is-ancestor",RUNTIME,runtime)
    live=current()
    need(live.name==runtime and active("myr-direct-erp-guard.service"),"Expected scoped runtime is not active")
    verify_folder(live,runtime)
    sys.path.insert(0,str(live))
    need(active("myr-direct-vault-backup.timer"),"Local encrypted snapshot timer is not active")
    private(CONFIG,True)
    need(not GRANT.exists() and not GRANT.is_symlink(),"Existing grant requires review; not overwritten")
    from business_api import native_enabled
    from app import connect
    from lhdn_direct_vault_candidate import Scope
    import lhdn_direct_pilot_candidate as pilot
    need(native_enabled(),"Native authentication is not released")
    private(pilot.ROOT,True)
    need(not list(pilot.ROOT.glob("*.bin")),"Existing encrypted records require separate review")
    email=input("Real MYR Invoice company owner login email: ").strip().lower()
    need(bool(email) and len(email)<=254,"Invalid email")
    with connect() as conn:
        conn.execute("SET TRANSACTION READ ONLY")
        rows=conn.execute("""SELECT c.id,c.name,c.tin,c.data->>'brn',c.version,u.id
            FROM myr_native.companies c
            JOIN myr_native.company_members m ON m.company_id=c.id
            JOIN myr_native.users u ON u.email=m.email
            WHERE m.email=%s AND m.role='Owner' AND m.status='active'
            AND c.status='active' AND u.disabled=false
            AND u.email_verified_at IS NOT NULL AND u.password_hash IS NOT NULL
            AND NOT u.is_platform_admin
            AND c.data->>'demo' IS DISTINCT FROM 'true'
            AND c.data->>'vpsSyntheticWriteTest' IS DISTINCT FROM 'true'
            ORDER BY c.name,c.id""",(email,)).fetchall()
    choices=[]
    for cid,name,tin,brn,version,owner in rows:
        try: scope=Scope(str(cid),tin,brn)
        except (ValueError,TypeError): continue
        if type(version) is not int or version<0:continue
        choices.append((scope,name,version,owner))
    need(choices,"No eligible active native company owner with valid TIN and BRN")
    for i,(scope,name,version,owner) in enumerate(choices,1):
        print(f"{i}. {name!r} | TIN ending {scope.tin[-4:]} | BRN ending {scope.brn[-4:]}")
    ix=int(input("Select company number: ").strip())
    need(1<=ix<=len(choices),"Invalid choice")
    scope,name,version,owner=choices[ix-1]
    print("SANDBOX ONLY: 2-hour access; no production secrets, no submission.")
    print("Independent key recovery and local encrypted backup were reviewed; ongoing offsite ciphertext backups and retention are NOT complete.")
    print("Use revocable Sandbox credentials only. Disconnect/revoke them after testing.")
    need(input("Confirm owner permission, Sandbox portal access, independent recovery success and limited pilot recovery risk. Type APPROVE: ").strip()=="APPROVE","Approval cancelled")
    with (Path("/var/www/myrinvoice.com/auto/deploy.lock")).open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        need(current()==live and active("myr-direct-erp-guard.service"),"Scoped runtime changed during approval")
        need(not GRANT.exists() and not GRANT.is_symlink(),"Grant already exists")
        need(not list(pilot.ROOT.glob("*.bin")),"Existing vault records require review")
        with connect() as conn:
            conn.execute("SET TRANSACTION READ ONLY")
            row=conn.execute("""SELECT c.tin,c.data->>'brn',c.version
                FROM myr_native.companies c JOIN myr_native.company_members m ON m.company_id=c.id
                JOIN myr_native.users u ON u.email=m.email
                WHERE c.id=%s AND u.id=%s AND m.role='Owner' AND m.status='active'
                AND c.status='active' AND u.disabled=false AND u.email_verified_at IS NOT NULL
                AND u.password_hash IS NOT NULL AND NOT u.is_platform_admin
                AND c.data->>'demo' IS DISTINCT FROM 'true'
                AND c.data->>'vpsSyntheticWriteTest' IS DISTINCT FROM 'true'""",(UUID(scope.tenant),owner)).fetchone()
        need(row==(scope.tin,scope.brn,version),"Company or owner changed; repeat approval")
        expiry=(dt.datetime.now(dt.timezone.utc)+dt.timedelta(hours=2)).isoformat().replace("+00:00","Z")
        grant={"release":PIN,"environment":"sandbox","credential_storage_reviewed":True,"backup_recovery_reviewed":True,"pilots":{scope.tenant:{"owner":str(owner),"version":version,"tin":scope.tin,"brn":scope.brn,"expires_at":expiry}}}
        # Verify actual vault access without staging credentials or contacting provider.
        need(pilot.vault().status(scope,pilot.now())["status"]=="not_configured","Unexpected credential record")
        fd=os.open(GRANT,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
        try:
            with os.fdopen(fd,"w") as f:
                json.dump(grant,f);f.flush();os.fsync(f.fileno())
            need(pilot.allowed(scope,owner,version),"Grant validation failed")
            result=pilot.handle(scope,owner,version,{"action":"status","p_company_id":scope.tenant,"p_version":version})
            need(result.get("available") is True and result.get("submission_enabled") is False,"Sandbox status check failed")
        except BaseException:
            GRANT.unlink(missing_ok=True);raise
    print("MYR_DIRECT_SANDBOX_GRANT_ACTIVE")
    print("Expires:",expiry,"| Production submission remains disabled.")
if __name__=="__main__":main()
