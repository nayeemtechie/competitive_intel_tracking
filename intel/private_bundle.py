"""Encrypt private pipeline output, because artifacts of a public repository are public.

  ARTIFACT_PASSPHRASE=... python -m intel.private_bundle seal FOLDER OUT.enc
  python -m intel.private_bundle open weekly-digest.zip [--out FOLDER]

`open` asks for the passphrase and accepts the zip exactly as GitHub downloads it.
Uses the openssl command, which ships with macOS, Linux and Git for Windows.
"""
import argparse
import getpass
import io
import os
import subprocess
import tarfile
import zipfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
CIPHER=["openssl","enc","-aes-256-cbc","-pbkdf2","-iter","600000","-md","sha256","-pass","env:ARTIFACT_PASSPHRASE"]
MINIMUM=20

def crypt(data,passphrase,decrypt=False):
    done=subprocess.run(CIPHER+(["-d"] if decrypt else ["-salt"]),input=data,capture_output=True,env={**os.environ,"ARTIFACT_PASSPHRASE":passphrase})
    if done.returncode: raise ValueError("Could not decrypt: wrong passphrase or damaged file" if decrypt else "Encryption failed")
    return done.stdout

def check(passphrase):
    if len(passphrase or "")<MINIMUM: raise ValueError(f"ARTIFACT_PASSPHRASE must be set and have at least {MINIMUM} characters")
    return passphrase

def seal(folder,out,passphrase):
    check(passphrase)
    files=sorted(p for p in folder.rglob("*") if p.is_file())
    if not files: raise ValueError("Nothing to encrypt in "+str(folder))
    buffer=io.BytesIO()
    with tarfile.open(fileobj=buffer,mode="w:gz") as tar:
        for p in files: tar.add(p,arcname=p.relative_to(folder).as_posix(),recursive=False)
    out.parent.mkdir(parents=True,exist_ok=True);out.write_bytes(crypt(buffer.getvalue(),passphrase))
    return len(files)

def unseal(source,out,passphrase):
    data=source.read_bytes()
    if zipfile.is_zipfile(io.BytesIO(data)):
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            names=[n for n in z.namelist() if n.endswith(".enc")]
            if len(names)!=1: raise ValueError("Expected exactly one encrypted file in the zip")
            data=z.read(names[0])
    plain=crypt(data,passphrase,decrypt=True)
    out.mkdir(parents=True,exist_ok=True)
    try:
        with tarfile.open(fileobj=io.BytesIO(plain),mode="r:gz") as tar: tar.extractall(out,filter="data")
    except tarfile.TarError as exc: raise ValueError("Could not decrypt: wrong passphrase or damaged file") from exc
    return out

def main():
    p=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    sub=p.add_subparsers(dest="command",required=True)
    sub.add_parser("check")
    a=sub.add_parser("seal");a.add_argument("folder",type=Path);a.add_argument("out",type=Path)
    b=sub.add_parser("open");b.add_argument("source",type=Path);b.add_argument("--out",type=Path)
    args=p.parse_args()
    try:
        if args.command=="check": check(os.environ.get("ARTIFACT_PASSPHRASE"))
        elif args.command=="seal": print("Encrypted",seal(args.folder,args.out,os.environ.get("ARTIFACT_PASSPHRASE")),"files")
        else:
            out=args.out or ROOT/"private_data"/args.source.stem
            print("Opened in",unseal(args.source,out,os.environ.get("ARTIFACT_PASSPHRASE") or getpass.getpass("Passphrase: ")))
    except ValueError as exc: p.error(str(exc))
if __name__=="__main__": main()
