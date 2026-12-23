"""Replay actual served prices alongside close-time candidate features."""
import sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import app
import engine
from factors import lag, rolling

GROUPS = {
    'reversal': 'slowdown losing_days rsi_div macd_turn bounce',
    'momentum': 'persistence acceleration relative_trend',
    'market': 'breadth_shift volatility_ratio nifty_gap risk_trend',
    'sector': 'peer_breadth peer_excess peer_gap peer_corr',
    'volume': 'sell_fade pressure delivery_shift turnover_surge',
}


def peer_series(u, j, start):
    members = [k for k, group in u.groups.items() if k != j and group == u.groups.get(j)]
    data = u.ret[start:, members]
    count = np.isfinite(data).sum(axis=1)
    denom = np.where(count >= 3, count, np.nan)
    return np.nansum(data, axis=1) / denom, (data > 0).sum(axis=1) / denom


def features(f, peer, breadth):
    r = f['stock1']
    vol = np.clip(f['vol20'], .006, .08)
    falling = np.maximum(-lag(f['move3']), 0) / vol
    cov = rolling(r*peer, 20) - rolling(r, 20)*rolling(peer, 20)
    volume = f['rel_volume20']
    columns = [
        falling*(r-lag(r))/vol,
        rolling((r < 0).astype(float), 5, 'sum'),
        f['rsi14']-lag(f['rsi14'], 5)-f['move5']/(5*vol),
        (f['macd_hist']-lag(f['macd_hist']))/vol,
        falling*f['location'],
        rolling(np.sign(r), 10)*f['move10']/vol,
        (f['move3']/3-f['move20']/20)/vol,
        (f['relative5']-f['relative20']/4)/vol,
        f['breadth']-rolling(f['breadth'], 10),
        f['mktvol5']/(f['mktvol60']+1e-6),
        f['nifty1']-f['market1'],
        f['risk_regime']*f['market20'],
        breadth, rolling(peer-f['market1'], 5, 'sum'),
        (f['move5']-rolling(peer, 5, 'sum'))/vol,
        cov/(vol*rolling(peer, 20, 'std')+1e-6),
        falling*(lag(volume)-volume),
        rolling((2*f['location']-1)*volume, 5),
        f['delivery_gap5']-f['delivery_gap20'],
        f['turnover_rank']-rolling(f['turnover_rank'], 20),
    ]
    return np.column_stack(columns)


def build(output):
    u = app.seed_universe()
    start = u.days.index(app.DATES[0])
    choices = sorted(set(u.idx).intersection(app.INDEX)-set(engine.BASKET))
    names = engine.BASKET+list(np.random.default_rng(434).choice(choices, 200, replace=False))
    rows = []
    for j, sym in enumerate(names):
        run = engine.path(u, sym, app.DATES, app.MODEL)
        c = app.history(None, sym, app.DATES)[:, 3]
        i = np.flatnonzero(run['valid'][:-3])
        if not len(i):
            continue
        y = np.column_stack([engine.observed(run, c, i, h) for h in (1, 2, 3)])
        m = run['values'][i, :, :3].sum(2)
        p = run['values'][i, :, 3]
        f = run['features']
        x = features(f, *peer_series(u, u.idx[sym], start))
        rows.append(np.column_stack((i, np.full(len(i), j), c[i], y, m, p,
                                     f['vol20'][i], f['stock1'][i], x[i])))
        if j % 25 == 9:
            print(j+1, flush=True)
    np.savez_compressed(output, rows=np.vstack(rows), days=app.DATES, names=names,
                        fields=' '.join(GROUPS.values()).split())


if __name__ == '__main__':
    build(sys.argv[1])
