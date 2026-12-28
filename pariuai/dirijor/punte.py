"""Puntea spre programul oficial Claude Code, instalat de Cosmin și conectat de el, în fereastra oficială, cu abonamentul lui.

Aplicația numai pornește programul, nemodificat, în modul fără fereastră (`claude -p`), îi dă întrebarea pe intrare și citește răspunsul. Nu vede parola, nu citește fișierul cu conectarea
și nu pune nicio cheie: din mediul programului se scot toate cheile, ca să nu se consume niciodată altceva decât abonamentul. Programul pornește fără unelte, fără conectori, fără setările
și notițele calculatorului, într-un dosar gol; singurul lucru care iese din calculator e textul întrebării.

De știut: Claude Code citește singur orice fișier scris ca @cale în întrebare, chiar și fără unelte. De aceea „@” nu ajunge niciodată la el (`neutru` la adunarea textului și încă o dată aici)."""
from __future__ import annotations

import datetime
import json
import os
import re
import signal
import subprocess
import threading
import time
from pathlib import Path

from .unelte import ascunde, curata, nr

NT = os.name == "nt"
STARE_VALABILA_S, TIMP_MAX_S, TIMP_SCURT_S = 300, 240, 45
FARA_FEREASTRA = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
SUB_NORMAL = getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0x00004000)
OBLIGATORII = ("-p", "--output-format", "--tools", "--disallowedTools", "--strict-mcp-config", "--setting-sources", "--system-prompt-file")      # fără ele nu pornim: ar însemna unelte sau conectori
SCOASE = ("ANTHROPIC", "CLAUDE", "AWS_", "GOOGLE_", "GCLOUD", "CLOUD_ML_", "VERTEX_", "AZURE_", "OPENAI_", "KRAKEN", "NODE_OPTIONS", "BUN_", "MCP_", "OTEL_")
SECRET = re.compile(r"KEY|TOKEN|SECRET|PASS(?:W|PHRASE)|CREDENTIAL|COOKIE|BEARER|AUTH", re.I)
PASTRATE = ("CLAUDE_CONFIG_DIR", "CLAUDE_CODE_GIT_BASH_PATH")                                      # locul conectării și al uneltei git, dacă le-a mutat cineva; nu sunt chei
PUSE = {"DISABLE_TELEMETRY": "1", "DISABLE_ERROR_REPORTING": "1", "CLAUDE_CODE_DISABLE_ARTIFACT": "1", "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1", "CLAUDE_CODE_DISABLE_CLAUDE_MDS": "1",
        "CLAUDE_CODE_MAX_RETRIES": "4", "MAX_STRUCTURED_OUTPUT_RETRIES": "3"}                       # setări oficiale: fără telemetrie, fără notițe locale, puține reîncercări (o pană de net se află repede)


MODELE = ("claude-opus-5-6", "opus", "sonnet")               # Cosmin vrea Opus 5.6; „opus” e cel mai nou pe care îl știe programul de pe calculator; Sonnet, numai când niciun Opus nu se poate
NU_ARE_S = 24 * 3600


def mediu_curat(mediu=None) -> dict:
    """Mediul programului: al nostru, fără chei, jetoane și fără nimic ce l-ar trimite spre alt cont sau alt server."""
    m = {k: v for k, v in (os.environ if mediu is None else mediu).items() if k.upper() in PASTRATE or not (k.upper().startswith(SCOASE) or SECRET.search(k))}
    return {**m, **PUSE}


def _miez(f: Path) -> Path:
    """Instalarea prin npm pune un `claude.cmd` care pornește un .exe de lângă el; pornim direct .exe-ul când se poate (fără trecerea prin cmd.exe)."""
    if f.suffix.lower() != ".cmd":
        return f
    try:
        m = re.search(r'"%(?:~dp0|dp0%)\\?([^"]*claude[^"\\]*\.exe)"', f.read_text(encoding="utf-8", errors="replace"), re.I)
    except OSError:
        return f
    x = f.parent.joinpath(*[p for p in re.split(r"[\\/]", m.group(1)) if p]) if m else None
    return x if x is not None and x.is_file() else f


def locuri(mediu=None, nt=NT) -> list[Path]:
    """Unde poate fi programul, în ordine: instalarea oficială, WinGet, npm, apoi PATH. „WindowsApps” se sare: acolo poate sta aplicația de birou Claude, care nu e același program."""
    m, L = os.environ if mediu is None else mediu, []
    for k, *p in ((("USERPROFILE", ".local", "bin", "claude.exe"), ("LOCALAPPDATA", "Microsoft", "WinGet", "Links", "claude.exe"), ("APPDATA", "npm", "claude.cmd")) if nt else (("HOME", ".local", "bin", "claude"),)):
        if m.get(k):
            L.append(Path(m[k], *p))
    for d in (m.get("PATH") or "").split(";" if nt else ":"):
        d = d.strip().strip('"')
        if d and "windowsapps" not in d.lower() and Path(d).is_absolute():
            L += [Path(d, n) for n in (("claude.exe", "claude.cmd") if nt else ("claude",))]
    o = []
    for f in L:
        try:
            if f.is_file() and _miez(f) not in o:
                o.append(_miez(f))
        except OSError:
            pass
    return o


def comanda(program, rol, schema, model=MODELE[0], fara=()) -> list[str]:
    """Linia de comandă, fără nimic din textul cuiva: întrebarea merge pe intrare, rolul e un fișier al nostru, forma răspunsului e fixă și numai ASCII. La primul model programului nu i se dă altul de rezervă:
    dacă nu îl are, spune de ce, iar trecerea o facem noi."""
    g = [("-p",), ("--output-format", "json"), ("--json-schema", json.dumps(schema, separators=(",", ":"))), ("--tools", ""), ("--disallowedTools", "mcp__*"), ("--strict-mcp-config",), ("--setting-sources", ""),
         ("--disable-slash-commands",), ("--no-session-persistence",), ("--permission-mode", "dontAsk"), ("--system-prompt-file", str(rol)), ("--model", model)] + ([("--fallback-model", MODELE[2])] if model == MODELE[1] else [])
    return [str(program)] + [x for y in g if y[0] not in fara for x in y]


# ---------- ce a spus programul ----------
_L = {n: i + 1 for i, n in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split())}
_Z = {n: i for i, n in enumerate("mon tue wed thu fri sat sun".split())}


def cand_revine(text: str, acum: float) -> float | None:
    """„resets 2:18pm (Europe/Bucharest)”, „resets Dec 28, 1:55pm”, „resets Mon 12:00am”, „…|1798200000”: clipa, după ceasul calculatorului; None dacă nu scrie."""
    m = re.search(r"\|\s*(\d{10})\b", text)
    if m:
        return float(m.group(1))
    m = re.search(r"resets?\s+(?:at\s+)?(?:(mon|tue|wed|thu|fri|sat|sun)[a-z]*,?\s+(?:at\s+)?|(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+(\d{1,2}),?\s+(?:at\s+)?)?(\d{1,2})(?::(\d{2}))?\s*(am|pm)?\b", text, re.I)
    if not m:
        return None
    h, mi = int(m.group(4)), int(m.group(5) or 0)
    if m.group(6):
        h = h % 12 + (12 if m.group(6).lower() == "pm" else 0)
    if h > 23 or mi > 59:
        return None
    a = datetime.datetime.fromtimestamp(acum)
    try:
        if m.group(2):
            z = a.replace(month=_L[m.group(2).lower()], day=int(m.group(3)), hour=h, minute=mi, second=0, microsecond=0)
            if z.timestamp() < acum - 86400:
                z = z.replace(year=a.year + 1)
        else:
            z = a.replace(hour=h, minute=mi, second=0, microsecond=0)
            if m.group(1):
                z += datetime.timedelta(days=(_Z[m.group(1).lower()] - a.weekday()) % 7)
            if z.timestamp() < acum - 60:
                z += datetime.timedelta(days=7 if m.group(1) else 1)
    except ValueError:
        return None
    return z.timestamp()


# întâi codul dat de program, apoi textul lui; la text, prima potrivire hotărăște
_CODURI = {"usage_limit_reached": "limita", "model_not_found": "model", "no_credential": "neconectat", "authentication_failed": "neconectat", "oauth_org_not_allowed": "fara_acces", "account_on_hold": "fara_acces", "billing_error": "credit", "claude_code_version_too_old": "vechi",
           "connection_failed": "fara_internet", "overloaded": "server", "rate_limit": "server", "server_error": "server"}
# „refuz” = filtrul de siguranță al lui Claude nu a primit cererea. Nu se reia pe alt model: Anthropic spune că atunci se schimbă cererea, nu modelul (platform.claude.com, refusals-and-fallback/reference/categories)
_SEMNE = (("refuz", r"can.t help with this|safeguards? flagged|\[reasoning_extraction\]"),
          ("credit", r"spend limit|shared budget|credit balance is too low|usage is paused|out of usage credits|usage credits ran out"),
          ("limita", r"hit your .{0,40}limit|usage limit reached|limit reached"),
          ("model", r"not available with the claude|requires? usage credits|usage credits required|uses usage credits|issue with the selected model|restricts model selection|invalid model name"),      # înaintea lui „/login”, pe care îl pomenește și textul acesta
          ("fara_acces", r"does not have access to claude|organization has been disabled|disabled organization|disabled claude subscription access|oauth_org_not_allowed|supported countr"),
          ("neconectat", r"not logged in|/login|login expired|log ?in again|sign in again|reached its time limit|failed to authenticate|authentication required|invalid api key|oauth|no_credential|authentication_(?:failed|error)"),
          ("fara_internet", r"unable to connect|connection_failed|connection (?:refused|dropped)|can't reach|no internet|enotfound|econn|enetunreach|ehostunreach|eai_again|etimedout|proxy"),
          ("server", r"overloaded|high load|temporarily limiting|request rejected \(429\)|server error|server-side|no response from api|timed out|idle timeout|mid-response"),
          ("vechi", r"requires (?:a )?(?:newer|claude code)|minimum version|or (?:newer|later) is required|unknown option|please update"))


def intelege(cod, out, err, acum: float) -> dict:
    """Din ce a scris programul: {fel, date, reia_la, numai, steag, model, cost, intrare, iesire, consumat, detaliu}. fel = „raspuns” sau felul erorii."""
    o, e = (x.decode("utf-8", "replace") if isinstance(x, bytes) else x or "" for x in (out, err))
    r = {"fel": "eroare", "date": None, "reia_la": None, "numai": None, "steag": None, "model": None, "modele": [], "cost": None, "intrare": None, "iesire": None, "consumat": False, "detaliu": ""}
    j = _json(o)
    if j is None:
        t = (e + " " + o).strip()
        m = re.search(r"unknown option '?(--?[A-Za-z][\w-]*)", t)
        r.update(steag=m.group(1) if m else None, detaliu=ascunde(t, 300) or f"fără text, cod {cod}")
        r["fel"] = "vechi" if m else next((f for f, p in _SEMNE if re.search(p, t, re.I)), "raspuns_gresit" if cod == 0 else "eroare")
    else:
        mu = {k: v for k, v in (j.get("modelUsage") if isinstance(j.get("modelUsage"), dict) else {}).items() if isinstance(v, dict)}
        s = lambda *c: int(sum(nr(v.get(k)) or 0 for v in mu.values() for k in c))
        r.update(cost=nr(j.get("total_cost_usd")), intrare=s("inputTokens", "cacheReadInputTokens", "cacheCreationInputTokens"), iesire=s("outputTokens"),
                 model=nume_model(max(mu, key=lambda k: nr(mu[k].get("outputTokens")) or 0)) if mu else None, modele=[nume_model(k) for k in mu])
        r["consumat"] = bool(r["iesire"])
        text = j.get("result") if isinstance(j.get("result"), str) else " ".join(map(str, j["errors"])) if isinstance(j.get("errors"), list) else ""
        if j.get("is_error") or str(j.get("subtype", "")).startswith("error"):
            t = " ".join([text] + [str(j.get(k)) for k in ("api_error", "api_error_type") if j.get(k)])
            c, dupa_text = nr(j.get("api_error_status")) or 0, next((f for f, p in _SEMNE if re.search(p, t, re.I)), None)
            r["fel"] = ("refuz" if dupa_text == "refuz" else "raspuns_gresit" if "structured_output" in f"{j.get('subtype')} {j.get('terminal_reason')}" else "credit" if dupa_text == "credit" else _CODURI.get(str(j.get("api_error"))) or dupa_text
                        or ("neconectat" if c == 401 else "fara_acces" if c == 403 else "server" if c == 429 or c >= 500 else "eroare"))
            r["detaliu"] = ascunde(t, 300)
        else:
            d = j.get("structured_output")
            d = d if isinstance(d, dict) else _json(text)
            r.update(fel="raspuns" if d is not None else "raspuns_gresit", date=d, detaliu="" if d is not None else ascunde(text, 300) or "fără formă")
        if r["fel"] == "limita":
            m = re.search(r"hit your (opus|sonnet|fable|haiku) limit", text, re.I)
            r["numai"] = m.group(1).lower() if m else None
        if r["fel"] in ("limita", "credit"):
            r["reia_la"] = cand_revine(text, acum)
    return r


def _json(t) -> dict | None:
    """Primul dicționar adevărat din text: tot textul, un bloc ```json sau de la prima acoladă la ultima. Un șir de evenimente = ultimul de felul „result”."""
    t = t.strip().lstrip("\ufeff") if isinstance(t, str) else ""

    def bucati():                                            # restul se caută numai dacă textul întreg nu e JSON, și prin tăiere simplă: o expresie putea ține toată aplicația în loc pe un răspuns lung și ciudat
        yield t
        yield from (x.removeprefix("json") for x in t.split("```", 11)[1::2])
        yield t[t.find("{"):t.rfind("}") + 1] if "{" in t else ""
    for x in bucati():
        try:
            d = json.loads(x) if x else None
        except (ValueError, RecursionError):
            continue
        if isinstance(d, list):
            d = next((y for y in reversed(d) if isinstance(y, dict) and y.get("type") == "result"), None)
        if isinstance(d, dict):
            return d
    return None


def nume_model(x: str) -> str:
    """claude-opus-5-6 → Claude Opus 5.6."""
    m = re.match(r"claude-([a-z]+)-(\d+)(?:-(\d{1,2}))?(?!\d)", x or "")
    return f"Claude {m.group(1).capitalize()} {m.group(2)}{'.' + m.group(3) if m.group(3) else ''}" if m else curata(x, 40)


# ---------- legătura ----------
class Punte:
    """`mediu`, `nt` și `ceas` se înlocuiesc numai în teste."""

    def __init__(self, dosar, noteaza=lambda m: None, mediu=None, nt=NT, ceas=time.time):
        self.dosar, self.noteaza, self.mediu, self.nt, self.ceas = Path(dosar), noteaza, mediu, nt, ceas
        self._apel, self._l_stare, self._l = threading.Lock(), threading.Lock(), threading.Lock()
        self._p, self._oprit, self._stare, self._bune, self._fara, self._spus = None, False, None, {}, set(), ""
        self._nu_are, self._cont, self._cheia, self._banuieli = {}, None, None, 0      # {(programul, modelul): (până când, de ce)}; contul cu care s-a aflat; programul de acum; de câte ori la rând a mers numai celălalt model

    # ---------- procesul ----------
    def _ruleaza(self, args, intrare=b"", timp=TIMP_SCURT_S, principal=False):
        """(cod, ieșire, erori); cod None = a depășit timpul și a fost oprit cu tot cu ce a pornit."""
        lucru = self.dosar / "lucru"
        lucru.mkdir(parents=True, exist_ok=True)
        fel = {"creationflags": FARA_FEREASTRA | SUB_NORMAL} if NT else {"start_new_session": True}
        p = subprocess.Popen([str(a) for a in args], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=str(lucru), env=mediu_curat(self.mediu), **fel)
        if principal:
            with self._l:
                self._p = p
                if self._oprit:                              # oprit chiar în clipa pornirii
                    _omoara(p)
        try:
            o, e = p.communicate(intrare, timeout=timp)
            return p.returncode, o, e
        except subprocess.TimeoutExpired:
            _omoara(p)
            try:
                o, e = p.communicate(timeout=10)
            except (subprocess.TimeoutExpired, ValueError, OSError):
                o, e = b"", b""
            return None, o, e
        finally:
            if principal:
                with self._l:
                    self._p = None

    def opreste(self):
        """Oprește apelul în curs (Cosmin a oprit Claude, steagul e „0” sau aplicația se închide)."""
        with self._l:
            self._oprit = True
            p = self._p
        if p is not None:
            _omoara(p)

    @property
    def lucreaza(self) -> bool:
        return self._apel.locked()

    # ---------- programul și conectarea ----------
    def de_ce_nu(self) -> str | None:
        """De ce nu răspunde acum modelul cerut întâi: „vechi” = programul de pe calculator nu îl știe încă, „limita”, sau alt motiv al contului. None = răspunde el, ori încă nu s-a încercat."""
        pana, de_ce = self._nu_are.get((self._cheia, MODELE[0])) or (0.0, None)
        return de_ce if self.ceas() < pana else None

    def program(self) -> Path | None:
        """Primul program găsit care chiar e Claude Code (se întreabă versiunea o dată; din nou numai dacă s-a actualizat)."""
        for f in locuri(self.mediu, self.nt):
            try:
                x = f.stat()
                cheie = (str(f), x.st_mtime_ns, x.st_size)
                ver, la = self._bune.get(cheie) or (None, None)
                if ver is None and (la is None or time.monotonic() - la > 300):      # un „nu” se mai încearcă: prima pornire poate fi ținută în loc de antivirus
                    cod, o, _ = self._ruleaza([f, "--version"])
                    m = re.search(rb"(\d+\.\d+\.\d+)[^\n]*Claude Code", o or b"")
                    ver = m.group(1).decode() if m else None
                    self._bune[cheie] = ver, time.monotonic()
                    self.noteaza(f"program: {f.name}, versiunea {ver or 'necunoscută'} (cod {cod})")
                if ver:
                    self._cheia = cheie                      # un program actualizat are altă cheie: ce nu avea înainte se încearcă din nou
                    return f
            except OSError as e:
                self.noteaza(f"program: {f.name} nu pornește ({type(e).__name__})")
        return None

    def starea(self, din_nou=False) -> dict:
        """{fel: gata | neinstalat | neconectat | alt_cont | eroare, expira, plan, la}, din `claude auth status`; ținută minte 5 minute. Adresa de e-mail din răspuns nu se păstrează."""
        with self._l_stare:
            if self._stare and not din_nou and 0 <= self.ceas() - self._stare["la"] < STARE_VALABILA_S:
                return self._stare
            s = {"fel": "neinstalat", "expira": None, "plan": None}
            f = self.program()
            if f:
                try:
                    cod, o, e = self._ruleaza([f, "auth", "status"])
                except OSError as x:
                    cod, o, e = -1, b"", type(x).__name__.encode()
                d = _json((o or b"").decode("utf-8", "replace"))
                if d is None or not isinstance(d.get("loggedIn"), bool):
                    s["fel"] = "neconectat" if re.search(rb"not logged in", (o or b"") + (e or b""), re.I) else "eroare"
                elif not d["loggedIn"]:
                    s["fel"] = "neconectat"
                else:                                        # numai abonamentul: o cheie API sau alt furnizor ar însemna bani plătiți separat
                    s.update(fel="gata" if d.get("authMethod") == "claude.ai" and d.get("apiProvider") in (None, "firstParty") else "alt_cont", expira=_epoca(d.get("loginExpiresAt")), plan=curata(d.get("subscriptionType"), 20) or None)
                nota = f"conectare: {s['fel']}{' (' + curata(str(d.get('authMethod')), 20) + ')' if d else ''}, cod {cod}"
                if nota != self._spus:                       # în jurnal numai schimbările: cât e deschisă fereastra se întreabă des
                    self._spus = nota
                    self.noteaza(nota)
            if s["fel"] == "gata":
                if self._cont not in (None, (s["expira"], s["plan"])):      # alt cont sau alt abonament: poate are ce nu avea celălalt
                    self._nu_are = {}
                self._cont = s["expira"], s["plan"]
            self._stare = {**s, "la": self.ceas()}
            return self._stare

    def uita_starea(self):
        self._stare = None

    # ---------- întrebarea ----------
    def _trece(self, model, r) -> bool:
        """Se reia același apel pe modelul următor? Ce nu are programul sau abonamentul se ține minte 24 de ore; o aglomerare nu se ține minte."""
        t, primul = self.ceas(), model == MODELE[0]
        if model == MODELE[-1] or r["steag"]:
            return False
        if r["fel"] == "limita" and r["numai"] == "opus":    # aceeași limită pentru orice Opus
            self._nu_are.update({(self._cheia, m): (r["reia_la"] or t + 5 * 3600, "limita") for m in MODELE[:2]})
        elif r["fel"] == "model" or primul and r["fel"] in ("vechi", "fara_acces"):
            self._nu_are[(self._cheia, model)] = t + NU_ARE_S, r["fel"]
        elif not (primul and r["fel"] in ("eroare", "server")):
            return False
        return True

    def intreaba(self, rol, intrebare: str, schema: dict, timp_max=TIMP_MAX_S) -> dict:
        """Un singur apel odată. Întoarce ce spune `intelege`, plus `durata_s`; fel poate fi și „ocupat”, „oprit”, „timp”, „neinstalat”, „vechi”."""
        if not self._apel.acquire(blocking=False):
            return _gol("ocupat")
        t0 = time.monotonic()
        try:
            with self._l:
                self._oprit = False
            f = self.program()
            if f is None:
                self.uita_starea()
                return _gol("neinstalat")
            L = [m for m in MODELE if self.ceas() >= self._nu_are.get((self._cheia, m), (0.0,))[0]]
            b, reluat, model, banuit = neutru_tot(intrebare).encode("utf-8", "replace"), False, L.pop(0), False
            for _ in range(len(MODELE) + 1):                 # întâi cum trebuie; o dată fără un steag pe care versiunea nu îl știe; apoi modelul următor, dacă acesta nu se poate
                ramas = timp_max - (time.monotonic() - t0)
                try:
                    cod, o, e = self._ruleaza(comanda(f, rol, schema, model, self._fara), b, max(1.0, ramas), True)
                except OSError as x:
                    r = {**_gol("eroare"), "detaliu": f"{type(x).__name__}: {str(x)[:120]}"}
                    break
                if self._oprit:
                    r = _gol("oprit")
                    break
                if cod is None:
                    r = {**_gol("timp"), "consumat": True, "detaliu": f"peste {timp_max:.0f} s"}
                    break
                r = intelege(cod, o, e, self.ceas())
                if r["steag"] and r["steag"] not in OBLIGATORII and not reluat:
                    self.noteaza(f"apel: programul nu știe {r['steag']}; reiau fără el")
                    self._fara.add(r["steag"])
                    reluat = True
                elif L and self._trece(model, r):
                    banuit = banuit or model == MODELE[0] and r["fel"] == "eroare"
                    L = [m for m in L if self.ceas() >= self._nu_are.get((self._cheia, m), (0.0,))[0]]
                    self.noteaza(f"apel: {model} nu se poate acum ({r['fel']}: {r['detaliu'][:200]}); reiau pe {L[0]}")
                    model = L.pop(0)
                else:
                    break
            if r["fel"] == "raspuns":
                singur = model == MODELE[0] and r["modele"] and nume_model(model) not in r["modele"]      # fără rezervă dată de noi, programul trece singur pe altul numai când contul nu îl are
                self._banuieli = self._banuieli + 1 if banuit else 0 if model == MODELE[0] else self._banuieli
                if singur or self._banuieli >= 2:            # sau de două ori la rând: o eroare pe care nu o știm, iar celălalt a mers
                    self._nu_are[(self._cheia, MODELE[0])], self._banuieli = (self.ceas() + NU_ARE_S, "model"), 0
            if r["fel"] == "model":                          # nici Sonnet: contul nu are Claude Code
                r["fel"] = "fara_acces"
            if r["fel"] in ("neconectat", "neinstalat", "fara_acces"):
                self.uita_starea()
            r["durata_s"] = round(time.monotonic() - t0, 1)
            self.noteaza(f"apel: {r['fel']}, {r['durata_s']} s, {r['model'] or model}, intrare {r['intrare']}, ieșire {r['iesire']}, cost estimat {r['cost']} USD (din abonament){'; ' + r['detaliu'] if r['detaliu'] else ''}")
            return r
        finally:
            self._apel.release()


def neutru_tot(text: str) -> str:
    """Ultima poartă, orice ar fi scăpat mai sus: niciun „@” și niciun început cu „/”, „!” sau „#”, pe care programul le-ar lua drept comenzi."""
    t = text.replace("@", "＠")
    return "Raport. " + t if t[:1] in "/!#" else t


def _gol(fel) -> dict:
    return {"fel": fel, "date": None, "reia_la": None, "numai": None, "steag": None, "model": None, "modele": [], "cost": None, "intrare": None, "iesire": None, "consumat": False, "detaliu": "", "durata_s": 0.0}


def _epoca(x) -> float | None:
    if nr(x) is not None:
        return nr(x) / 1000 if nr(x) > 1e11 else nr(x)
    try:
        return datetime.datetime.fromisoformat(x.replace("Z", "+00:00")).timestamp() if isinstance(x, str) else None
    except ValueError:
        return None


def _omoara(p):
    """Procesul și tot ce a pornit el."""
    try:
        if NT:
            subprocess.run([str(Path(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "taskkill.exe")), "/PID", str(p.pid), "/T", "/F"], stdin=subprocess.DEVNULL, capture_output=True, timeout=15, creationflags=FARA_FEREASTRA)
        else:
            os.killpg(p.pid, signal.SIGKILL)
    except (OSError, subprocess.SubprocessError):
        pass
    try:
        p.kill()
    except OSError:
        pass
