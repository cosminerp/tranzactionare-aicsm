"""Verifică opțiunea economică pe intrarea normală a motorului de simulare."""
import shutil

from test_ai_17 import TMP, _engine


def test_marja():
    engine, exchange = _engine()
    engine.tick()
    for _ in range(2):
        exchange.advance(1)
        engine.tick()
        engine.on_bar()
    for symbol, position in list(engine.broker.positions.items()):
        engine.broker.close(symbol, position["entry"], "pregătire test")
    engine.store.execute("DELETE FROM trades")
    engine.s = dict(engine.s, invatare_marja_spread=True, prag_semnal=0.99)
    dec = engine.decisions.copy()
    candles = engine._cache["candles"]
    eligible = engine._eligibile_invatare(dec, candles)
    assert len(eligible) >= 2
    dec["e_long_pb"] = dec["e_short_pb"] = -2.0
    engine.trade(dec, candles)
    assert not engine.broker.positions and "CASH" in engine.funnel["invatare"]
    s1, s2 = eligible["symbol"].iloc[:2]
    engine.tickers[s1]["spread"] = 0.005
    engine.tickers[s2]["spread"] = 0.0005
    dec.loc[dec.symbol == s1, "e_long_pb"] = 40.0
    dec.loc[dec.symbol == s2, "e_short_pb"] = 18.0
    engine.trade(dec, candles)
    assert set(engine.broker.positions) == {s2}
    assert engine.broker.positions[s2]["side"] == -1


if __name__ == "__main__":
    try:
        test_marja()
        print("OK CASH + selecție SHORT după cost stresat, prin Engine.trade")
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
