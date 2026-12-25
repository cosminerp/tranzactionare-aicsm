/* Motorul Arenei: un creier trăiește pe tranzacțiile adevărate, pe toate piețele deodată, cu cont, stoc, plafoane, comision, finanțare și lichidare.
   Regulile de umplere sunt cele din studiul plasei (sim7): numai volumul care trece STRICT prin prețul nostru, prețul corect cunoscut cu întârziere, reașezare după întârziere.
   Repede fiindcă: (1) din toate tranzacțiile se păstrează numai cele care ar putea umple un ordin de intrare la cea mai mică lățime sau un ordin de ieșire; (2) creierul gândește numai
   în minutele în care o asemenea tranzacție chiar vine (în celelalte, orice ar hotărî, nu se umple nimic).
   Bibliotecile din bin/ se fac cu construieste.sh. */
#include <stdint.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>
#ifdef _WIN32
#define EXP __declspec(dllexport)
#else
#define EXP __attribute__((visibility("default")))
#endif
typedef int64_t i64; typedef int32_t i32; typedef int16_t i16; typedef int8_t i8; typedef uint8_t u8; typedef uint64_t u64;
typedef float v8 __attribute__((vector_size(32), aligned(4), may_alias)); typedef i32 w8 __attribute__((vector_size(32), aligned(4), may_alias));
#define MMAX 256                                                                       /* cel mult atâtea piețe într-o lume (multiplu de 64); lumile mai mari le refuză motor.py */
#define K 6
enum { PARTE = 1, NOU = 2, INTRA = 4, IESE = 8 };
typedef struct { i64 t; double f; float q; i32 pr, ep0; i16 m; u8 fl, x; } Ev;      /* 32 octeți: ora (ms), prețul corect știut atunci, cantitatea, prețul și începutul valului în pași */
typedef struct {
  i32 M, NM, NZ, D, NA, NR; const double *F, *V; const float *hs; const u8 *on; const double *rata, *adv, *tick; const i64 *gs; const Ev *ev;
  const i32 *ia, *ro; const i16 *rm; const i8 *X; const float *lat;                   /* minutul activ sau −1; rândurile lui; piața, intrările și lățimile celor șase brațe pe fiecare rând */
} Lume;
typedef struct { double Q, cap, parte, fm, ft, slip, k_inc, A2, part, min_usd, dbb, capital, brut_max, mm, taxa_lich, rateaza, zgomot, scara_q; i64 samanta; i32 lat, exact, x, y; double mu_e, mu_h, mu_x, fr_ora, fr_min, fr_stoc, fr_net, ies_pb, ies_hs, ies_av, ies_tau; const float *mu, *av, *dst, *vst; i32 n_dst, pas_dst; } Par;                /* x = 1: mărimea ordinului se reface după fiecare umplere, nu numai la minut (brațele, fără plafon pe parte).
   mu [NM][M]: mișcarea așteptată, în pb, cum o spun straturile la începutul fiecărui minut (0 = nimic de spus; pointer 0 = fără straturi). mu_e: cât din ea se adună la câștigul unui USD umplut;
   mu_h: cât timp e de partea poziției cu mai mult de atât, ordinul de ieșire se retrage (1e9 = niciodată); mu_x: dacă e împotrivă cu mai mult de mu_x × cât costă ieșirea imediată în plus, se iese imediat (0 = nu).
   av [NM][M][2]: cât câștigă, în pb, cine mai așteaptă cu o poziție LONG / SHORT (creierul „ieșirea”); 0 = se folosește ±mu. Frânele: după o oră cu o pierdere mai mare de fr_ora USD, straturile tac fr_min minute (contul joacă
   exact ca fără ele); fr_stoc: nu se mai așteaptă pe o parte cu peste atâția USD ținuți; fr_net: nici pe partea care o întrece pe cealaltă cu peste atâta (0 = fără).
   dst [n_dst][NM / pas_dst][M][2]: ce hotărăște creierul „ieșirea”: la câți pb de prețul corect stă ordinul de ieșire al unei poziții LONG / SHORT, după vârsta ei (clasa v: de la vst[v] minute); 1e5 = se retrage */
typedef struct { i32 D, Da, H, G; const float *W1, *b1, *W2, *Ap, *baza; const i32 *ix; float q_usd, scara_x, sr, su; } Creier;
/* ix [D] intrările folosite; W1 [D + Da][H + 24], b1 [H + 24], W2 [H][24]; Ap deschiderea (sau 0); baza [rânduri][2][16]: ieșirile straturilor înghețate (rata 0–5, suma 8–13), înmulțite cu sr / su și adunate la ale rețelei (sau 0) */
typedef struct { double pos, cash, tdes, rz, f, eq0, rem[2], rez[2], tinta[2], w2[2]; i64 tr[2]; i32 desch, murdar; } Sta;
typedef struct { i32 m; i8 sens, fel, inch, k; i32 minut, x; i64 t; double p, q, F, w; } Fil;
typedef struct { double net, comision, finantare, rulaj, imediat, minim, scadere, ora_rea, stoc_max, ordine_med, umpleri, lichidat_la, intrat, stoc_med, x[2]; } Rez;
static inline double lim(double x, double a) { return x > a ? a : (x < -a ? -a : x); }
static inline u64 amesteca(u64 x) { x ^= x >> 33; x *= 0xff51afd7ed558ccdULL; x ^= x >> 33; x *= 0xc4ceb9fe1a85ec53ULL; x ^= x >> 33; return x; }
static inline double zar(i64 samanta, i64 a, i64 b) { return (double)(amesteca((u64)samanta * 0x9E3779B97F4A7C15ULL ^ (u64)a * 0xBF58476D1CE4E5B9ULL ^ (u64)b * 0x94D049BB133111EBULL) >> 11) / 9007199254740992.0; }

/* ---------- rețeaua ---------- */
static inline v8 toti(float x) { return (v8){x, x, x, x, x, x, x, x}; }
static inline v8 alege(w8 m, v8 a, v8 b) { return (v8)((m & (w8)a) | (~m & (w8)b)); }
static inline v8 vmin(v8 a, v8 b) { return alege(a < b, a, b); }
static inline v8 vmax(v8 a, v8 b) { return alege(a > b, a, b); }
static inline v8 vexp(v8 x) {                                                          /* e^x, eroare relativă ~1e-7, pentru |x| < 87 */
  v8 z = x * 1.44269504088896341f; w8 n = __builtin_convertvector(z + alege(z < 0, toti(-.5f), toti(.5f)), w8); v8 k = __builtin_convertvector(n, v8);
  x -= k * 0.693359375f; x -= k * -2.12194440e-4f;
  v8 y = toti(1.9875691500E-4f); y = y * x + 1.3981999507E-3f; y = y * x + 8.3334519073E-3f; y = y * x + 4.1665795894E-2f; y = y * x + 1.6666665459E-1f; y = y * x + 5.0000001201E-1f;
  y = y * x * x + x + 1.f; return y * (v8)((n + 127) << 23); }
static inline v8 vtanh(v8 x) {
  x = vmin(vmax(x, toti(-7.90531110763549805f)), toti(7.90531110763549805f)); v8 q = x * x;
  v8 p = toti(-2.76076847742355e-16f); p = p * q + 2.00018790482477e-13f; p = p * q + -8.60467152213735e-11f; p = p * q + 5.12229709037114e-08f; p = p * q + 1.48572235717979e-05f; p = p * q + 6.37261928875436e-04f; p = p * q + 4.89352455891786e-03f; p = p * x;
  v8 r = toti(1.19825839466702e-06f); r = r * q + 1.18534705686654e-04f; r = r * q + 2.26843463243900e-03f; r = r * q + 4.89352518554385e-03f; return p / r; }
#define NVMAX 11                                                                       /* cel mult 64 de neuroni */
typedef i8 b8 __attribute__((vector_size(8), aligned(1), may_alias));
#define ADUNA(N) { v8 a_[N]; for (int n = 0; n < N; n++) a_[n] = *(const v8 *)(c->b1 + 8 * n); const float *w = c->W1; int j = 0; \
    for (; j + 4 <= T; j += 4, w += 4 * S) { const v8 z0 = toti(z[j]), z1 = toti(z[j + 1]), z2 = toti(z[j + 2]), z3 = toti(z[j + 3]); \
      for (int n = 0; n < N; n++) { const float *q = w + 8 * n; a_[n] += (z0 * *(const v8 *)q + z1 * *(const v8 *)(q + S)) + (z2 * *(const v8 *)(q + 2 * S) + z3 * *(const v8 *)(q + 3 * S)); } } \
    for (; j < T; j++, w += S) { const v8 z0 = toti(z[j]); for (int n = 0; n < N; n++) a_[n] += z0 * *(const v8 *)(w + 8 * n); } for (int n = 0; n < N; n++) a[n] = a_[n]; }
static inline void gandeste(const Creier *c, const i8 *x, const float *acc, const float *baza, float *o /*24*/) {
  const int H = c->H / 8, N = H + 3, S = N * 8, T = c->D + c->Da; v8 a[NVMAX]; float z[256]; const float sc = c->scara_x;
  for (int j = 0; j < c->D; j++) z[j] = (float)x[c->ix[j]] * sc;
  for (int j = 0; j < c->Da; j++) z[c->D + j] = acc[j];
  if (N == 3) ADUNA(3) else if (N == 4) ADUNA(4) else if (N == 5) ADUNA(5) else ADUNA(N)
  const float *u = c->W2; for (int h = 0; h < H; h++) { const v8 y = vtanh(a[h]); for (int l = 0; l < 8; l++, u += 24) { const v8 t = toti(y[l]); for (int n = 0; n < 3; n++) a[H + n] += t * *(const v8 *)(u + 8 * n); } }
  if (baza) { a[H] += toti(c->sr) * *(const v8 *)baza; a[H + 2] += toti(c->su) * *(const v8 *)(baza + 8); }
  memcpy(o, a + H, 96); }
/* ieșirea → brațul, prețul ultimului USD, suma obișnuită a unei umpleri; aceeași regulă ca în creiere/retea.py */
static inline int hotaraste(const float *o, float q0, double *pret, double *suma) {
  v8 g = *(const v8 *)o, e = *(const v8 *)(o + 8) * 100.f, u = *(const v8 *)(o + 16); g = vexp(vmin(vmax(g, toti(-20.f)), toti(1.5f))) * q0; u = vexp(vmin(vmax(u, toti(-6.f)), toti(1.f))) * q0; v8 v = g * e * 1e-4f;
  int k = 0; for (int j = 1; j < K; j++) if (v[j] > v[k]) k = j; if (!(v[k] > 0)) return -1; *pret = (double)v[k] / u[k]; *suma = u[k]; return k; }
EXP void creier_calcul(const Creier *c, i64 n, i32 Dx, const i8 *X, const float *acc, float *o) { for (i64 i = 0; i < n; i++) gandeste(c, X + i * Dx, acc + i * c->Da, 0, o + 24 * i); }
#ifndef SURSA
#define SURSA 0
#endif
EXP int versiune(void) { return 1; }
EXP uint32_t sursa(void) { return SURSA; }                                             /* amprenta fișierului din care a fost făcută biblioteca (vezi construieste.sh) */

/* ---------- împărțirea plafonului pe o parte: ultimul USD valorează la fel peste tot (ca în sim7) ---------- */
static void imparte(int n, const double *a, const double *b, const double *q0, double tot, double C, double *q) {
  if (tot <= C) { for (int j = 0; j < n; j++) q[j] = q0[j]; return; }
  double la[MMAX], hi = -1e300; for (int j = 0; j < n; j++) { la[j] = log(a[j]); if (la[j] > hi) hi = la[j]; }
  double lo = hi - 60, mu = hi - .5;                                                   /* suma(mu) scade cu mu; se caută suma = C, pe partea de unde nu trece peste C */
  for (int it = 0; it < 60 && hi - lo > 1e-12; it++) { double x = 0, p = 0; for (int j = 0; j < n; j++) { const double y = b[j] * (la[j] - mu); x += y > q0[j] ? q0[j] : (y > 0 ? y : 0); p += y > 0 && y < q0[j] ? b[j] : 0; }
    if (x > C) lo = mu; else hi = mu; if (x <= C && C - x < 1e-9 * C) break; double nou = p > 0 ? mu + (x - C) / p + 1e-14 : .5 * (lo + hi); mu = nou > lo && nou < hi ? nou : .5 * (lo + hi); }
  for (int j = 0; j < n; j++) { const double y = b[j] * (la[j] - hi); q[j] = y > q0[j] ? q0[j] : y; } }

/* ce știe creierul despre contul lui, pe parte: aceleași opt numere ca în cont.py */
#define DA 8
EXP int arena(const Lume *L, const Par *c, const Creier *B, const float *dat /* [NR][2][3] lățime, preț, sumă hotărâte dinainte, dacă B e 0 */, i32 N0, i32 N1,
              double *pz /* [M][NZ] sau 0 */, double *zile /* [NZ] sau 0 */, double *eqm /* [NM] sau 0 */, Fil *fil, i64 nfmax, Rez *R) {
  const int M = L->M, NZ = L->NZ; static const Sta GOL = {.rem = {-1, -1}}; Sta S0[MMAX]; for (int m = 0; m < M; m++) S0[m] = GOL;
  u64 tin[MMAX / 64] = {0}; i64 nf = 0; double bani = 0, eq = 0, varf = 0, eqzi = 0, inel[60] = {0}; i32 n60 = 0; memset(R, 0, sizeof *R); R->lichidat_la = -1; double ordm = 0, stm = 0; i64 nact = 0;
  i32 franat = N0; double u5[2] = {0, 0}, u60[2] = {0, 0}, pmin[2]; const double a5 = exp(-1 / 5.), a60 = exp(-1 / 60.); int mort = 0;
#define TINE(m) (tin[(m) >> 6] |= 1ULL << ((m) & 63))
#define LASA(m) (tin[(m) >> 6] &= ~(1ULL << ((m) & 63)))
#define PENTRU_TINUTE(m) for (int w_ = 0; w_ < MMAX / 64; w_++) for (u64 b_ = tin[w_]; b_; b_ &= b_ - 1) for (int m = w_ * 64 + __builtin_ctzll(b_), o_ = 1; o_; o_ = 0)
  for (i32 i = N0; i < N1 && !mort; i++) {
    const i64 T = (i64)i * 60000; const int zi = i / 1440; const double *F = L->F + (i64)i * M, *V = L->V + (i64)i * M, *Vu = V + M; const float *hs = L->hs + (i64)i * M; const u8 *on = L->on + (i64)i * M; if (c->fr_ora > 0 && eq - (n60 < 60 ? 0 : inel[n60 % 60]) < -c->fr_ora) franat = i + (i32)c->fr_min;
    const float *mu = c->mu && i >= franat ? c->mu + (i64)i * M : 0, *av = c->av && i >= franat ? c->av + (i64)i * M * 2 : 0;
    double inv[2] = {0, 0}, loc[2]; if (i % 1440 == 0) for (int m = 0; m < M; m++) S0[m].rz = 0;
    PENTRU_TINUTE(m) { Sta *S = S0 + m; if (F[m] > 0) S->f = F[m];
      if (i % 60 == 0) { double x = S->pos * V[m] * L->rata[(i64)(i / 60) * M + m]; if (x == x) { S->cash -= x; bani -= x; R->finantare -= x; } }
      if ((T - S->tdes) / 60000.0 >= c->A2 || (mu && c->mu_x > 0 && V[m] == V[m] && (S->pos > 0 ? mu[m] : -mu[m]) < -c->mu_x * (2 * hs[m] + c->slip + c->ft - c->fm))) { double sg = S->pos > 0 ? 1 : -1, px = V[m] * (1 - sg * (hs[m] + c->slip) * 1e-4), qv = fabs(S->pos), tx = qv * px * c->ft * 1e-4; S->cash += S->pos * px - tx; bani += S->pos * px - tx; R->comision += tx; R->rulaj += qv * px;
        R->imediat += qv * V[m] * (hs[m] + c->slip) * 1e-4 + tx; if (nf < nfmax) fil[nf] = (Fil){m, (i8)(-sg), 4, 1, 0, i, 0, T + c->lat, px, qv, S->f, 0}; nf++; S->pos = 0; LASA(m); S->rem[0] = S->rem[1] = -1; S->tr[0] = S->tr[1] = T + c->lat; continue; }
      inv[S->pos > 0 ? 0 : 1] += fabs(S->pos) * S->f; }
    const int a = L->ia[i];
    loc[0] = c->parte - inv[0]; loc[1] = c->parte - inv[1];
    if (a >= 0) {
      const i32 r0 = L->ro[a], r1 = L->ro[a + 1]; for (int m = 0; m < M; m++) { Sta *S = S0 + m; S->w2[0] = S->w2[1] = S->rez[0] = S->rez[1] = S->tinta[0] = S->tinta[1] = 0; S->desch = on[m]; if (F[m] > 0) S->f = F[m]; }
      static const double ZERO8[DA] = {0}; (void)ZERO8; float acc[2][DA];
      if (B && (B->Da || B->Ap)) { const double des = eq - eqzi, desc = eq - bani; /* desc = cât valorează ce ținem, cu semn: LONG minus SHORT */ for (int s = 0; s < 2; s++) { float *q = acc[s]; q[0] = 0; q[1] = (float)(inv[s] / c->parte); q[2] = (float)(inv[1 - s] / c->parte); q[3] = (float)lim(des / c->capital * 50, 3);
            q[4] = (float)lim(desc / c->capital * 50, 3); q[5] = (float)log1p(u5[s] / 1000); q[6] = (float)log1p(u60[s] / 1000); q[7] = (float)lim((varf - eq) / c->capital * 20, 3); } }
      for (int s = 0; s < 2; s++) {
        const double sg = s == 0 ? 1 : -1; int n = 0, om[MMAX]; double q0[MMAX], aa[MMAX], bb[MMAX], q[MMAX], tot = 0, C = loc[s];
        if (!(C >= c->min_usd)) { if (!c->exact) continue; }
        for (i32 r = r0; r < r1; r++) { const int m = L->rm[r]; Sta *S = S0 + m; const double pu = S->pos * S->f; if (!S->desch || !(S->rz < c->part * L->adv[(i64)zi * M + m])) continue;
          if (pu * sg < 0) { if (c->x && !B) S->w2[s] = dat[((i64)r * 2 + s) * 3]; continue; }
          double w, pr, su; if (B) { float o[24] __attribute__((aligned(32))); acc[s][0] = (float)(fabs(pu) / c->cap); gandeste(B, L->X + ((i64)r * 2 + s) * L->D, acc[s], B->baza ? B->baza + ((i64)r * 2 + s) * 16 : 0, o); if (mu) { const float z = (float)(c->mu_e * sg * mu[m] * .01); for (int j = 8; j < 14; j++) o[j] += z; } int k = hotaraste(o, B->q_usd, &pr, &su); if (k < 0) continue; w = L->lat[(i64)r * K + k]; }
          else { const float *d = dat + ((i64)r * 2 + s) * 3; w = d[0]; pr = d[1]; su = d[2]; if (!(w > 0)) continue; }
          S->w2[s] = w; const double x = fmin(c->Q, c->cap - fabs(pu)); if (x < c->min_usd || !(pr > 0)) continue; om[n] = m; q0[n] = x; aa[n] = pr; bb[n] = su; tot += x; n++; }
        if (B && B->Ap) { double z = B->Ap[DA]; for (int j = 1; j < DA; j++) z += B->Ap[j] * acc[s][j]; C *= z >= 0 ? 1 : exp(z); }
        if (n == 0 || !(C >= c->min_usd)) continue;
        imparte(n, aa, bb, q0, tot, C, q);
        for (int j = 0; j < n; j++) { double y = q[j]; if (y < c->min_usd) y = 0; if (y > loc[s]) y = loc[s] >= c->min_usd ? loc[s] : 0; S0[om[j]].rez[s] = S0[om[j]].tinta[s] = y; loc[s] -= y; ordm += y; } }
      nact++; stm += inv[0] + inv[1]; }
    pmin[0] = pmin[1] = 0;
    for (i64 g = L->gs[i]; g < L->gs[i + 1]; g++) {
      const Ev *E = L->ev + g; const int m = E->m, fl = E->fl, s = fl & PARTE; Sta *S = S0 + m; const double sg = s == 0 ? 1 : -1; const int inch = S->pos * sg < 0;
      if (!c->exact && !(fl & (inch ? IESE : INTRA))) continue;
      double dl = -1; if (inch && c->dst && i >= franat) { const double v = (E->t - S->tdes) / 60000.0; int q = c->n_dst - 1; while (q > 0 && v < c->vst[q]) q--; dl = c->dst[(((i64)q * (L->NM / c->pas_dst) + i / c->pas_dst) * M + m) * 2 + (S->pos < 0)];
        if (dl >= 1e5) { const int p = S->pos < 0; if (!(c->fr_stoc > 0 && inv[p] > c->fr_stoc) && !(c->fr_net > 0 && inv[p] - inv[1 - p] > c->fr_net)) continue; dl = 0; } }
      if (inch && dl < 0 && (av || mu)) { const int p = S->pos < 0; if ((av ? av[2 * m + p] : p ? -mu[m] : mu[m]) > c->mu_h && !(c->fr_stoc > 0 && inv[p] > c->fr_stoc) && !(c->fr_net > 0 && inv[p] - inv[1 - p] > c->fr_net)) continue; }
      const double f = E->f; if (!(f > 0)) continue; if (a < 0 && !inch) continue; if (!(fmax(S->w2[0], S->w2[1]) > 0 && a >= 0) && S->pos == 0) continue;
      const double w = a >= 0 && S->w2[s] > 0 ? S->w2[s] : hs[m] + 5, pu = S->pos * f, u = lim(pu / c->cap, 1), tick = L->tick[m]; const i64 t = E->t; double d; if (inch && dl >= 0) d = dl; else if (inch) { const int p = S->pos < 0; d = c->ies_pb + c->ies_hs * hs[m]; if (c->ies_tau > 0) { const double v = 1 - (t - S->tdes) / 60000.0 / c->ies_tau; d *= v > 0 ? v : 0; }
        if (c->ies_av != 0 && (av || mu)) d += c->ies_av * (av ? av[2 * m + p] : p ? -mu[m] : mu[m]); if (d < 0) d = 0; } else d = w + sg * c->k_inc * u * w; if (!inch && d < .5 * w) d = .5 * w;
      if (!inch && c->zgomot > 0) d += c->zgomot * (zar(c->samanta, (i64)i * M + m, 2 + s) + zar(c->samanta, (i64)i * M + m, 4 + s) - 1);
      const double P = f * (1 - sg * d * 1e-4), gg = E->ep0 * (1 - sg * (inch ? 0 : c->dbb) * 1e-4); i64 iP = s == 0 ? (i64)floor(P / tick + 1e-6) : (i64)ceil(P / tick - 1e-6), ig = s == 0 ? (i64)floor(gg + 1e-6) : (i64)ceil(gg - 1e-6); if (s == 0 ? iP > ig : iP < ig) iP = ig;
      if (inch) { const double Q_ = fabs(pu) / f; if (S->rem[s] < 0 || t >= S->tr[s]) S->rem[s] = Q_; if (S->rem[s] > Q_) S->rem[s] = Q_; }
      else { const int des = S->desch && a >= 0 && S->w2[s] > 0 && S->rz < c->part * L->adv[(i64)zi * M + m]; double Qd = des ? fmin(c->x ? c->Q : S->tinta[s], c->cap - fabs(pu)) : 0; if (Qd < c->min_usd) Qd = 0; double tn = fmin(Qd, S->rez[s] + fmax(loc[s], 0)); if (tn < c->min_usd) tn = 0;
        if (S->rem[s] < 0 || t >= S->tr[s]) { loc[s] -= tn - S->rez[s]; S->rez[s] = tn; S->rem[s] = tn / f; } else if (S->rem[s] > tn / f) S->rem[s] = tn / f; }
      if (!(S->rem[s] > 0)) continue; const i64 pr = E->pr; const int lov = fl & NOU ? (s == 0 ? iP >= pr : iP <= pr) : (s == 0 ? iP > pr : iP < pr); if (!lov) continue;
      if ((!inch || c->y) && c->rateaza > 0 && zar(c->samanta, (i64)i * M + m, inch ? 6 + s : s) < c->rateaza) continue;
      const double q = fmin(S->rem[s], E->q * c->scara_q), px = (double)iP * tick, tx = q * px * c->fm * 1e-4, ab = fabs(S->pos); S->rem[s] -= q; S->tr[s] = t + c->lat;
      if (S->pos * sg >= 0) S->tdes = (S->tdes * ab + (double)t * q) / (ab + q); else if (q > ab) S->tdes = t;
      S->pos += sg * q; if (fabs(S->pos) * px < 1e-6) S->pos = 0; if (S->pos != 0) TINE(m); else LASA(m); S->murdar = 1; if (F[m] > 0) S->f = F[m];
      S->cash -= sg * q * px + tx; bani -= sg * q * px + tx; R->comision += tx; R->rulaj += q * px; S->rz += q * px;
      if (inch) { inv[1 - s] -= q * f; loc[1 - s] += q * f; } else { inv[s] += q * f; R->intrat += q * px; pmin[s] += q * px; S->rez[s] -= q * f; if (S->rez[s] < 0) { loc[s] += S->rez[s]; S->rez[s] = 0; } if (inv[s] > R->stoc_max) R->stoc_max = inv[s]; }
      if (nf < nfmax) fil[nf] = (Fil){m, (i8)sg, (i8)(fl & NOU ? 2 : 0), (i8)inch, 0, i, 0, t, px, q, f, d}; nf++; }
    for (int s = 0; s < 2; s++) { u5[s] = u5[s] * a5 + pmin[s]; u60[s] = u60[s] * a60 + pmin[s]; }
    /* sfârșitul minutului: valoarea contului, lichidarea, ziua */
    const int ult = i + 1 == N1; double brut = 0; eq = bani;
    PENTRU_TINUTE(m) { const double v = Vu[m] == Vu[m] ? Vu[m] : S0[m].f; eq += S0[m].pos * v; brut += fabs(S0[m].pos) * v; }
    if (c->mm > 0 && brut > 0 && c->capital + eq < c->mm * brut) { mort = 1; R->lichidat_la = i; }
    if (ult || mort) { PENTRU_TINUTE(m) { Sta *S = S0 + m; const double cst = fabs(S->pos) * Vu[m] * (hs[m] + c->slip + c->ft + (mort ? c->taxa_lich : 0)) * 1e-4; S->cash -= cst; bani -= cst; eq -= cst; R->imediat += cst; } }
    if ((i + 1) % 1440 == 0 || ult || mort) { double tz = 0; for (int m = 0; m < M; m++) { Sta *S = S0 + m; if (!S->murdar && S->pos == 0) continue; const double e = S->cash + (S->pos != 0 ? S->pos * Vu[m] : 0); if (e == e) { if (pz) pz[(i64)m * NZ + zi] += e - S->eq0; tz += e - S->eq0; S->eq0 = e; } }
      if (zile) zile[zi] += tz; eqzi = eq; }
    if (eqm) eqm[i] = eq;
    if (eq > varf) varf = eq; if (varf - eq > R->scadere) R->scadere = varf - eq; if (eq < R->minim) R->minim = eq;
    { double v = inel[n60 % 60]; if (n60 < 60) v = 0; if (eq - v < R->ora_rea) R->ora_rea = eq - v; inel[n60 % 60] = eq; n60++; }
  }
  R->net = eq; R->umpleri = (double)nf; R->ordine_med = nact ? ordm / nact : 0; R->stoc_med = nact ? stm / nact : 0; return mort; }

/* Urmările: ce s-ar fi întâmplat cu o poziție adevărată (piața pm, partea pp: 0 LONG, 1 SHORT, deschisă la t0 ms, usd) dacă ordinul de ieșire ar fi stat, pe fiecare etapă de vârstă [va[e], va[e+1]) minute, la fiecare
   din cele ND distanțe (dh × jumătatea de spread), cu aceleași reguli de umplere ca în Arenă. Etapele încep la minutul de după umplere. fr [n][NE][ND] ce parte s-ar fi închis; cs [n][NE][ND] câștigul ei, pb × parte, față de
   prețul corect de la începutul etapei; df [n][NE] mișcarea prețului corect pe etapă, în favoarea poziției (NaN = nu se știe). Din ele învață creierul „ieșirea” (pariuai/straturi/hotarare). */
EXP int urmari(const Lume *L, i64 n, const i32 *pm, const i8 *pp, const i64 *t0, const double *usd, i32 NE, const double *va, i32 ND, const double *dh, double scara_q, float *fr, float *cs, float *df) {
  const int M = L->M; const i64 G = L->gs[L->NM]; i64 *cap = calloc((size_t)M + 1, 8), *ix = malloc((size_t)(G > 0 ? G : 1) * 8); if (!cap || !ix) { free(cap); free(ix); return -1; }
  for (i64 g = 0; g < G; g++) if (L->ev[g].fl & IESE) cap[L->ev[g].m + 1]++; for (int m = 0; m < M; m++) cap[m + 1] += cap[m]; i64 *loc = malloc((size_t)M * 8); if (!loc) { free(cap); free(ix); return -1; } memcpy(loc, cap, (size_t)M * 8);
  for (i64 g = 0; g < G; g++) if (L->ev[g].fl & IESE) ix[loc[L->ev[g].m]++] = g; free(loc);
  for (i64 k = 0; k < n; k++) { const int m = pm[k], p = pp[k], s = 1 - p; const double sg = s == 0 ? 1 : -1, sp = p ? -1 : 1, tick = L->tick[m]; const i32 i0 = (i32)(t0[k] / 60000) + 1;
    i64 a = cap[m], b = cap[m + 1]; { const i64 T = (i64)i0 * 60000; while (a < b) { const i64 c_ = (a + b) / 2; if (L->ev[ix[c_]].t < T) a = c_ + 1; else b = c_; } } const i64 sf = cap[m + 1];
    for (int e = 0; e < NE; e++) { float *f_ = fr + (k * NE + e) * ND, *c_ = cs + (k * NE + e) * ND; for (int d = 0; d < ND; d++) f_[d] = c_[d] = 0; df[k * NE + e] = NAN; const i32 ia = i0 + (i32)va[e], ib = i0 + (i32)va[e + 1]; if (ib >= L->NM) continue;
      const double Fa = L->F[(i64)ia * M + m], Fb = L->F[(i64)ib * M + m]; const float hs = L->hs[(i64)ia * M + m]; if (!(Fa > 0) || !(Fb > 0)) continue; df[k * NE + e] = (float)(sp * (Fb / Fa - 1) * 1e4); double rem[16]; const double Q = usd[k] / Fa; for (int d = 0; d < ND; d++) rem[d] = Q;
      for (; a < sf && L->ev[ix[a]].t < (i64)ib * 60000; a++) { const Ev *E = L->ev + ix[a]; if ((E->fl & PARTE) != s || !(E->f > 0) || E->t < (i64)ia * 60000) continue; const i64 pr = E->pr;
        for (int d = 0; d < ND; d++) { if (!(rem[d] > 0)) continue; const double P = E->f * (1 - sg * dh[d] * hs * 1e-4); i64 iP = s == 0 ? (i64)floor(P / tick + 1e-6) : (i64)ceil(P / tick - 1e-6); if (s == 0 ? iP > E->ep0 : iP < E->ep0) iP = E->ep0;
          if (!(E->fl & NOU ? (s == 0 ? iP >= pr : iP <= pr) : (s == 0 ? iP > pr : iP < pr))) continue; const double q = fmin(rem[d], E->q * scara_q); rem[d] -= q; f_[d] += (float)(q / Q); c_[d] += (float)(q / Q * sp * ((double)iP * tick / Fa - 1) * 1e4); } } } }
  free(cap); free(ix); return 0; }

/* Intrarea imediată, cu cost întreg la intrare și la ieșire. mu, sd [NM][M]: mișcarea așteptată și abaterea ei pe orizont, pb. Intră când |mu| trece de costul dus-întors × (1 + marja); suma = Kelly
   (câștigul net / abaterea la pătrat) × parte_kelly, cel mult q_max, part_adv din volumul zilnic și lev × capital la un loc; iese când mișcarea așteptată nu mai e de partea ei. Execuția: la prețul de peste lat minute. */
typedef struct { double capital, q_max, part_adv, lev, kelly, marja, ft, slip, iese; i32 lat, x; } Sag;
EXP void sageata(const Lume *L, const float *mu, const float *sd, const Sag *c, i32 N0, i32 N1, double *zile, double *R /* net, cost, rulaj, intrări, cel mai mare brut, brut mediu, scădere */) {
  const int M = L->M; double pos[MMAX] = {0}, cash = 0, cost = 0, rul = 0, vf = 0, sc = 0, bm = 0, bx = 0, e0 = 0; i64 n = 0;
  for (i32 i = N0; i < N1; i++) {
    const double *V = L->V + (i64)i * M, *W = L->V + (i64)(i + c->lat) * M; const float *hs = L->hs + (i64)i * M, *u = mu + (i64)i * M, *d = sd + (i64)i * M; const u8 *on = L->on + (i64)i * M; double brut = 0; const int ult = i + 1 + c->lat >= N1;
    for (int m = 0; m < M; m++) if (pos[m] != 0) { if (i % 60 == 0) { double x = pos[m] * V[m] * L->rata[(i64)(i / 60) * M + m]; if (x == x) cash -= x; } brut += fabs(pos[m]) * (V[m] == V[m] ? V[m] : 0); }
    for (int m = 0; m < M; m++) { if (!(W[m] > 0)) continue; const double k = (hs[m] + c->slip + c->ft); double t = pos[m]; const double sg = pos[m] > 0 ? 1 : -1;
      if (pos[m] != 0) { if (ult || sg * u[m] <= c->iese) t = 0; }
      if (t == 0 && !ult && on[m] && fabs(u[m]) > 2 * k * (1 + c->marja) && d[m] > 0) { double q = c->kelly * (fabs(u[m]) - 2 * k) / ((double)d[m] * d[m]) * 1e4 * c->capital, lim_ = fmin(c->q_max, c->part_adv * L->adv[(i64)(i / 1440) * M + m]); if (q > lim_ || !(q == q)) q = lim_;
        double loc = c->lev * c->capital - brut + fabs(pos[m]) * W[m]; if (q > loc) q = loc; if (q >= 10) t = (u[m] > 0 ? 1 : -1) * q / W[m]; }
      if (t != pos[m]) { const double dq = t - pos[m], usd = fabs(dq) * W[m]; cash -= dq * W[m] + usd * k * 1e-4; cost += usd * k * 1e-4; rul += usd; brut += (fabs(t) - fabs(pos[m])) * W[m]; if (t != 0) n++; pos[m] = t; } }
    if (brut > bx) bx = brut; bm += brut;
    if (i % 15 == 14 || (i + 1) % 1440 == 0 || i + 1 == N1) { double e = cash; const double *Vu = L->V + (i64)(i + 1) * M; for (int m = 0; m < M; m++) if (pos[m] != 0) e += pos[m] * (Vu[m] == Vu[m] ? Vu[m] : W[m]); if (e > vf) vf = e; if (vf - e > sc) sc = vf - e; if ((i + 1) % 1440 == 0 || i + 1 == N1) { zile[i / 1440] += e - e0; e0 = e; } } }
  R[0] = e0; R[1] = cost; R[2] = rul; R[3] = (double)n; R[4] = bx; R[5] = bm / (N1 - N0); R[6] = sc; }
