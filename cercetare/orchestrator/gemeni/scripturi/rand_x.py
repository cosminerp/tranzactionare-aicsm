"""Rândul de tabel al unei familii."""
from viteza import *
def rand_X(X, luni):
    X = X.dropna(subset=['net_pb']); n = len(X)
    if n == 0: return dict(n=0)
    return dict(n=n, pe_luna=round(n / luni, 1), brut_pb=round(float(X.brut_pb.mean()), 1), finantare_pb=round(float(X.finantare_pb.mean()), 1), cost_pb=round(float(X.cost_pb.mean()), 1), net_pb=round(float(X.net_pb.mean()), 1), abatere_pb=round(float(X.net_pb.std()), 1), median_pb=round(float(X.net_pb.median()), 1), plus_pct=round(100 * float((X.net_pb > 0).mean())), t=round(float(t_pe_zile(X)), 2), ore_median=round(float(X.ore.median()), 1), cel_mai_rau_pb=round(float(X.cel_mai_rau_pb.min())), net_cost_x1_5=round(float((X.brut_pb + X.finantare_pb - 1.5 * X.cost_pb).mean()), 1), fara_cea_mai_buna_zi=fara_cea_mai_buna_zi(X))
