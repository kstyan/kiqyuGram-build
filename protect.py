"""Protect the verified IPA before handing a single file to upload-artifact."""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
IPA = ROOT / "output" / "AyuGram-13.5-unsigned.ipa"
ARCHIVE = IPA.with_name("AyuGram-13.5-arm64.7z")


def package(source, destination):
    password = os.environ.pop("IPA_PASSWORD", "")
    if not re.fullmatch(r"[a-zA-Z0-9_-]{24,100}", password):
        raise SystemExit("Set IPA_PASSWORD to a new random 24-100 character base64url string.")
    tool = shutil.which("7zz")
    if not tool or not source.is_file() or source.is_symlink() or destination.exists():
        raise SystemExit("Check 7zz, the input file and the output directory.")
    # Use stdin, never argv. Do not send archiver prompts or responses to CI logs.
    def invoke(args, value):
        return subprocess.run(
            [tool, *args], cwd=source.parent, input=(value + "\n").encode() * 2,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=300
        ).returncode

    with tempfile.TemporaryDirectory(dir=source.parent) as tmp:
        target = Path(tmp) / "sealed.7z"
        if invoke(["a", "-t7z", "-mx=0", "-mhe=on", "-p", str(target), source.name], password):
            raise SystemExit("Could not encrypt the file.")
        # On read, a bare -p selects an empty password. Let the encrypted
        # header trigger the password prompt so 7zz reads it from stdin.
        if invoke(["t", str(target)], password):
            raise SystemExit("The encrypted archive failed its integrity test.")
        if invoke(["t", str(target)], "invalid") == 0:
            raise SystemExit("Refusing to upload an unprotected archive.")
        target.replace(destination)
    print("Password-protected archive verified.")


def build():
    number = int(os.environ["GITHUB_RUN_NUMBER"]) + 23
    # Compiler diagnostics may contain expanded BuildConfig defines. Never
    # forward them to a public job log or artifact.
    result = subprocess.run(
        [sys.executable, "-u", "build.py", "--number", str(number)], cwd=ROOT,
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )
    if result.returncode or not IPA.is_file():
        raise SystemExit("Build or verification failed. Check Telegram secrets and reproduce locally.")
    print("IPA built and verified.")


if __name__ == "__main__":
    os.umask(0o077)
    mode = sys.argv[1]
    if mode == "check":
        with tempfile.TemporaryDirectory() as tmp:
            sample = Path(tmp) / "sample.txt"
            sample.write_bytes(b"Archive protection check")
            package(sample, sample.with_suffix(".7z"))
    elif mode == "build":
        build()
    elif mode == "seal":
        package(IPA, ARCHIVE)
        IPA.unlink()
    else:
        raise SystemExit("Expected check, build or seal.")
