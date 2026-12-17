"""Lansator de test local. Niciun import din aplicație înainte de izolare."""
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAP = ROOT / "rapoarte"
if __name__ == "__main__":
    import runpy
    import socket
    import ipaddress
    import types
    import importlib.util
    import time
    import json
    script = Path(sys.argv[1]).resolve()
    if sys.flags.optimize or not script.is_relative_to(ROOT) or script.suffix!=".py" or script.name=="run.py":
        raise ValueError("script nepermis sau optimizări active")
    RAP.mkdir(exist_ok=True)
    tmp = Path(tempfile.mkdtemp(dir=RAP, prefix="tmp-"))
    for k in list(os.environ):
        if k.upper() not in ("SYSTEMROOT", "WINDIR", "COMSPEC", "PATH", "PATHEXT", "SYSTEMDRIVE",
                             "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE", "OS"):
            del os.environ[k]
    for k in ("TMP", "TEMP", "TMPDIR", "HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA"):
        os.environ[k] = str(tmp)
    tempfile.tempdir = str(tmp)
    os.environ.update(EWT_SIMULARE="1", PARIUAI_DATA=str(tmp / "date"), AITRADING_LUCRU=str(tmp / "lucru"),
                      PYTHON_KEYRING_BACKEND="keyring.backends.fail.Keyring", PYTHONUTF8="1",
                      OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1", NUMEXPR_NUM_THREADS="1")
    sys.modules["keyring"] = None
    def audit(event, args):
        if event == "open" or event.startswith(("os.listdir", "os.scandir", "sqlite3.connect", "os.remove", "os.mkdir", "os.rename")):
            for x in args[:2]:
                if isinstance(x, (str, bytes)):
                    p = os.fsdecode(x).lower().replace("\\", "/")
                    if "d:/aitrading" in p or "d%3a/aitrading" in p:
                        raise PermissionError("director extern blocat")
        # Windows implementează socketpair printr-o pereche locală efemeră pentru asyncio.
        if event in ("socket.connect","socket.bind") and args[1][0] in ("127.0.0.1","::1"):
            cadru=sys._getframe(1)
            if cadru.f_globals.get("__name__")=="socket" and cadru.f_code.co_name in ("socketpair","_fallback_socketpair"):
                return
        if event in ("socket.connect","socket.bind","socket.getaddrinfo","socket.sendto",
                     "subprocess.Popen","os.system","os.startfile"):
            raise PermissionError("conexiune sau proces extern blocat")
    sys.addaudithook(audit)
    os.chdir(ROOT)
    sys.path[:0] = [str(ROOT),str(script.parent)]
    sys.argv=sys.argv[1:]
    runpy.run_path(str(script),run_name="__main__")
