"""Local encrypted PostgreSQL backup with archive and encryption validation.
Key remains on this VPS; independent offsite copy and restore drill still needed.
"""
import datetime, hashlib, os, secrets, subprocess, tempfile, stat, re
from pathlib import Path

def private_directory(path):
    st=path.lstat()
    if not stat.S_ISDIR(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077:
        raise ValueError("Unsafe backup directory")

def private_read(path,limit):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as f:
        st=os.fstat(f.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077 or st.st_nlink!=1:
            raise ValueError("Unsafe backup configuration file")
        data=f.read(limit+1)
        if len(data)>limit:raise ValueError("Oversized backup configuration file")
        return data

def main():
    os.umask(0o077)
    home=Path.home()
    cfg=home/".config/myrinvoice"
    folder=home/"myr-private-backups/native"
    folder.mkdir(mode=0o700,parents=True,exist_ok=True)
    private_directory(cfg)
    private_directory(folder.parent)
    private_directory(folder)
    key=cfg/"native-backup-key"
    try:
        with key.open("x") as f:
            f.write(secrets.token_hex(32)+"\n")
    except FileExistsError:
        pass
    if not re.fullmatch(rb"[a-f0-9]{64}\n?",private_read(key,128)):
        raise SystemExit("Invalid local backup key")
    pw=private_read(cfg/"db-password",4096).decode("utf-8").rstrip("\n")
    if not pw or "\n" in pw or "\r" in pw:
        raise SystemExit("Invalid database password file")
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    with tempfile.TemporaryDirectory(prefix=".backup-",dir=folder) as tmp:
        root=Path(tmp)
        pgpass=root/"pgpass"
        pgpass.write_text("127.0.0.1:5432:myrinvoice:myrinvoice_app:"+pw.replace("\\","\\\\").replace(":","\\:")+"\n")
        pgpass.chmod(0o600)
        env={k:v for k,v in os.environ.items() if not k.startswith("PG")}
        env.update(PGPASSFILE=str(pgpass),PGSSLMODE="require")
        plain=root/"db.dump"
        encrypted=root/"db.dump.gpg"
        subprocess.run(["pg_dump","--host=127.0.0.1","--port=5432","--username=myrinvoice_app","--dbname=myrinvoice","--format=custom","--no-password","--file",str(plain)],env=env,check=True)
        subprocess.run(["pg_restore","--list",str(plain)],stdout=subprocess.DEVNULL,check=True)
        gpg=["gpg","--batch","--yes","--no-symkey-cache","--pinentry-mode","loopback","--passphrase-file",str(key)]
        subprocess.run(gpg+["--symmetric","--cipher-algo","AES256","--output",str(encrypted),str(plain)],check=True)
        def file_hash(path):
            with path.open("rb") as f: return hashlib.file_digest(f,"sha256").digest()
        restored=root/"restored.dump"
        subprocess.run(gpg+["--decrypt","--output",str(restored),str(encrypted)],check=True)
        if file_hash(plain)!=file_hash(restored):
            raise SystemExit("Backup decrypt verification failed")
        target=folder/("native-"+stamp+".dump.gpg")
        encrypted.chmod(0o600)
        checksum=root/"archive.sha256"
        checksum.write_text(file_hash(encrypted).hex()+"  "+target.name+"\n")
        checksum.chmod(0o600)
        encrypted.rename(target)
        checksum.rename(target.with_name(target.name+".sha256"))
    # Prune only our own completed native backup files, after successful verification.
    cutoff=datetime.datetime.now(datetime.timezone.utc).timestamp()-14*86400
    for p in folder.glob("native-*.dump.gpg"):
        if re.fullmatch(r"native-\d{8}T\d{12}Z\.dump\.gpg",p.name) and p.is_file() and not p.is_symlink() and p.stat().st_uid==os.getuid() and p.stat().st_mtime<cutoff:
            p.unlink()
            checksum=p.with_name(p.name+".sha256")
            if checksum.is_file() and not checksum.is_symlink(): checksum.unlink()
    print("VPS_ENCRYPTED_NATIVE_BACKUP_OK",target.name)
    print("Local backup and checksum verified; offsite transfer must be checked independently.")

if __name__=="__main__":
    main()
