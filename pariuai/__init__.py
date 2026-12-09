"""Pariu AI. La import: ieșirea text în UTF-8, ca diacriticele (ț, ș, ✔) să nu oprească programul pe Windows când
ieșirea e redirecționată (supraveghetorul rulează testele cu ieșirea capturată, iar Windows folosește implicit cp1252)."""
import sys as _sys

for _s in (_sys.stdout, _sys.stderr):
    try:
        if _s is not None and (getattr(_s, "encoding", "") or "").lower().replace("-", "") != "utf8":
            _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
