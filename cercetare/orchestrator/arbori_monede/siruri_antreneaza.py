"""Strategul pe șiruri: monedele, pe placa video (torch). Rețeaua vede ultimele 127 de zile ale fiecărei monede, nu numai tabelul, și învață direct netul portofoliului, după costuri și finanțare.
python cripto_antreneaza.py <cuda|cpu> <fire> <lista.json>      lista: [{"net": "T"|"S", "fel": "N"|"D", "pana": "2019-12-29", "test": ["2020-01-01", "2020-12-31"], "sam": 0}]
Mai multe procese pot lucra pe aceeași listă: fiecare ia prima rulare neîncepută. Scrie cripto/r/<nume>.npz: scorurile pe anii de test, la pașii ceruți, și greutățile rețelei."""
import json, os, sys, time
from pathlib import Path
import numpy as np, torch
from torch import nn
AICI = Path(__file__).resolve().parent; DOSAR = Path(os.environ.get("CRIPTO_DOSAR") or AICI / "cripto"); IES = DOSAR / "r"; IES.mkdir(exist_ok=True)
COST_ORI, AN = 1.25, 365; BLOC, ARDE, LOTURI, REC = 84, 20, {"T": 8, "S": 5}, 127; A = .2
PASI = {"N": (100, 200, 400, 800), "D": (50, 100, 200, 400)}
class Date:
    def __init__(s, dev):
        z = {k: v for i in range(1, 7) for k, v in np.load(DOSAR / f"cripto_{i}.npz", allow_pickle=False).items()}; z["X"] = np.concatenate([z.pop("X1"), z.pop("X2"), z.pop("X3")]).astype(np.float32); z["seq"] = np.concatenate([z.pop("s1"), z.pop("s2")]); s.T = z["T"]; s.P = [str(x) for x in z["P"]]; s.n, s.N = z["E"].shape; s.rows = z["rows"]; s.zi, s.ac = s.rows // s.N, s.rows % s.N; s.dev = dev
        s.inc = np.searchsorted(s.zi, np.arange(s.n + 1)); g = lambda x: torch.as_tensor(np.ascontiguousarray(x)).to(dev); s.X = g(z["X"]); s.nume = [str(x) for x in z["nume"]]
        inv = 1 / np.clip(np.nan_to_num(z["v60"], nan=.06), .01, .25); k = np.maximum(z["E"].sum(1), 20); s.sc = g((inv / k[:, None]).astype(np.float32)); s.inv2 = g((inv ** 2).astype(np.float32)); s.b = g(z["b1"]); s.fw = g(np.clip(np.nan_to_num(z["fw"]), -.9, 3.) - np.nan_to_num(z["fin"])); s.cost = g(z["cost"] * np.float32(COST_ORI)); s.E = g(z["E"]); s.tzi, s.tac = g(s.zi), g(s.ac)
        m = np.clip(z["rm"] / .035, -5, 5).astype(np.float16); s.seq = g(np.concatenate([z["seq"], np.repeat(m[:, None, None], s.N, 1)], -1).transpose(1, 2, 0)); s.seq[~torch.isfinite(s.seq)] = 0      # companie x canal x zi
class T(nn.Module):
    def __init__(s, f, c, h1=64, h2=32, drop=.3): super().__init__(); s.r = nn.Sequential(nn.Linear(f, h1), nn.Tanh(), nn.Dropout(drop), nn.Linear(h1, h2), nn.Tanh(), nn.Dropout(drop)); s.o = nn.Linear(h2, 1); s.o.weight.data *= .1; s.o.bias.data *= 0
    def forward(s, x, seq=None, zi=None, ac=None): return torch.tanh(s.o(s.r(x)))[:, 0]
class Strat(nn.Module):
    def __init__(s, c, d, drop): super().__init__(); s.d = 2 * d; s.a = nn.Conv1d(c, 2 * c, 3, dilation=d); s.b = nn.Conv1d(c, c, 1); s.dr = nn.Dropout(drop)
    def forward(s, x): y, g = s.a(nn.functional.pad(x, (s.d, 0))).chunk(2, 1); return x + s.b(s.dr(torch.tanh(y) * torch.sigmoid(g)))
class S(nn.Module):
    """Convoluții cauzale pe șirul zilelor (vede 127 de zile), lipite de tabel."""
    def __init__(s, f, c, h=24, drop=.3): super().__init__(); s.i = nn.Conv1d(c, h, 1); s.s = nn.Sequential(*[Strat(h, d, drop) for d in (1, 2, 4, 8, 16, 32)]); s.t = nn.Sequential(nn.Linear(f, 48), nn.Tanh(), nn.Dropout(drop)); s.r = nn.Sequential(nn.Linear(48 + h, 32), nn.Tanh(), nn.Dropout(drop)); s.o = nn.Linear(32, 1); s.o.weight.data *= .1; s.o.bias.data *= 0
    def forward(s, x, seq, zi, ac): h = s.s(s.i(seq)); return torch.tanh(s.o(s.r(torch.cat([s.t(x), torch.tanh(h[ac, :, zi])], 1))))[:, 0]
def nucleu(L, a, dev): i = torch.arange(L, device=dev); d = (i[:, None] - i[None]).float(); return torch.where(d >= 0, a * (1 - a) ** d.clamp(min=0), torch.zeros_like(d))
def neutru(W, E, q, b):
    """scoate media și beta din fiecare zi, cu ponderi după risc"""
    q = q * E; S = lambda x: x.sum(1, keepdim=True); aa, bb, cc = S(q), S(q * b), S(q * b * b) + 1e-9; det = (aa * cc - bb * bb).clamp(min=1e-9); x, y = S(W), S(W * b); return W - q * ((cc * x - bb * y) / det + (aa * y - bb * x) / det * b)
def scoruri(M, D, a, b, seq):
    i, j = int(D.inc[a]), int(D.inc[b]); x, zi, ac = D.X[i:j], D.tzi[i:j] - a, D.tac[i:j]
    if not seq: return i, j, M(x), zi, ac
    u = max(0, a - REC); act = torch.unique(ac); m = torch.zeros(D.N, dtype=torch.long, device=D.dev); m[act] = torch.arange(len(act), device=D.dev); return i, j, M(x, D.seq[act, :, u:b].float(), zi + a - u, m[ac]), zi, ac      # numai companiile din perioada asta intră în convoluții
def pozitii(M, D, a, b, fel, seq, taie=0.):
    i, j, s, zi, ac = scoruri(M, D, a, b, seq); W = torch.zeros((b - a, D.N), device=D.dev).index_put((zi, ac), s) * D.sc[a:b]; return neutru(W, D.E[a:b], D.inv2[a:b], D.b[a:b]) if fel == "N" else W
def net(P, fw, c):
    dP = P[1:] - P[:-1]; return (P[1:] * fw[1:]).sum(1) - (c[1:] * torch.sqrt(dP * dP + 1e-10)).sum(1)
def invata(D, r):
    t0 = time.time(); fel, seq = r["fel"], r["net"] == "S"; pasi = tuple(r.get("pasi") or PASI[fel]); torch.manual_seed(1000 * int(r["pana"][:4]) + r["sam"]); g = np.random.default_rng(7919 * int(r["pana"][:4]) + r["sam"])
    M = (S if seq else T)(D.X.shape[1], D.seq.shape[1]).to(D.dev); o = torch.optim.AdamW(M.parameters(), lr=r.get("lr", 1.5e-3), weight_decay=r.get("wd", .02)); z0 = int(np.searchsorted(D.T, "2018-03-01")); z1 = int(np.searchsorted(D.T, r["pana"], "right")); K = nucleu(BLOC, A, D.dev)
    bl = np.arange(z0, z1 - BLOC, 7); gr = (bl - z0) // 42; bl = bl[(g.random(gr.max() + 1) < .8)[gr]]; iese, ult = {}, []
    for p in range(1, max(pasi) + 1):
        for q in o.param_groups: q["lr"] = r.get("lr", 1.5e-3) * (.15 + .85 * .5 * (1 + np.cos(np.pi * p / max(pasi)))) * min(1, p / 50)
        M.train(); N_ = []
        for a in g.choice(bl, LOTURI[r["net"]], replace=len(bl) < 9) + g.integers(0, 7, LOTURI[r["net"]]):
            a = int(min(a, z1 - BLOC)); W = pozitii(M, D, a, a + BLOC, fel, seq); N_.append(net((K @ W)[ARDE - 1:], D.fw[a + ARDE - 1:a + BLOC], D.cost[a + ARDE - 1:a + BLOC]))
        y = torch.cat(N_); L = -y.mean() / (y.std() + 1e-6) * AN ** .5; assert torch.isfinite(L), "pierderea nu e un număr"; o.zero_grad(set_to_none=True); L.backward(); nn.utils.clip_grad_norm_(M.parameters(), 1.); o.step(); ult.append(-float(L.detach())) if p % 20 == 0 else None
        if p in pasi:
            M.eval(); a, b = (int(np.searchsorted(D.T, x)) for x in r["test"]); b = int(np.searchsorted(D.T, r["test"][1], "right")); out = []
            with torch.no_grad():
                for u in range(a, b, 183): out.append(scoruri(M, D, u, min(b, u + 183), seq)[2].float().cpu().numpy())
            iese[f"s{p}"] = np.concatenate(out).astype(np.float16); print(r["nume"], p, "învățare", round(float(np.mean(ult[-10:])), 2), round(time.time() - t0), "s", flush=True)
    i, j = int(D.inc[a]), int(D.inc[b]); np.savez_compressed(IES / (r["nume"] + ".tmp.npz"), rows=D.rows[i:j], **iese, **{"w_" + k: v.cpu().numpy() for k, v in M.state_dict().items()}); (IES / (r["nume"] + ".tmp.npz")).replace(IES / (r["nume"] + ".npz"))
if __name__ == "__main__":
    dev = sys.argv[1] if sys.argv[1] != "cuda" or torch.cuda.is_available() else "cpu"; torch.set_num_threads(int(sys.argv[2])); L = json.loads((AICI / sys.argv[3]).read_text("utf-8")); t0 = time.time(); D = Date(dev); print(dev, torch.cuda.get_device_name(0) if dev == "cuda" else "", "date încărcate", tuple(D.X.shape), round(time.time() - t0), "s", flush=True)
    for r in L:
        r.setdefault("nume", f"{r['net']}{r['fel']}_{r['pana'][:4]}_{r['sam']}"); z = IES / (r["nume"] + ".incepe")
        if (IES / (r["nume"] + ".npz")).exists() or (z.exists() and time.time() - z.stat().st_mtime < 5400): continue
        z.write_text(str(os.getpid())); invata(D, r); z.unlink(missing_ok=True)
        if dev == "cuda": print("   memorie video", round(torch.cuda.max_memory_allocated() / 2 ** 30, 2), "GB", flush=True)
    print("GATA", round(time.time() - t0), "s", flush=True)
