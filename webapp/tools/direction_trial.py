"""Expanding-window direction and conditional magnitude experiment. No live writes."""
import json
import sys
import lightgbm as lgb
import numpy as np
from direction_panel import GROUPS

BOUNDARIES = ('2026-01-01', '2026-04-01', '2026-07-01', '2026-10-01', '2027-01-01')


def split(days, t, start, stop):
    # Reserve the full three sessions even for shorter targets.
    return days[t+3] < start, (days[t] >= start) & (days[t+3] < stop)


def fit(x, y, future, binary=False):
    params = dict(objective='binary' if binary else 'regression', num_leaves=7,
                  min_data_in_leaf=250, learning_rate=.06, lambda_l2=12,
                  verbosity=-1, num_threads=2, deterministic=True, force_col_wise=True)
    model = lgb.train(params, lgb.Dataset(x, label=y.astype(float)), num_boost_round=45)
    return model.predict(future, num_threads=2)


def magnitude(x, up, ret, scale, future, future_scale, prob):
    # Flat observations belong to the non-rise side with zero magnitude.
    size = np.abs(ret)/scale
    gain, loss = [fit(x[k], size[k], future) for k in (up, ~up)]
    return future_scale*(prob*gain - (1-prob)*loss)


def pct(x):
    return round(float(np.mean(x))*100, 3) if len(x) else None


def score(y, call, ret=None, move=None, prob=None):
    up = y > 0
    result = dict(rise=pct(call[up]), down=pct(~call[y < 0]), other=pct(~call[~up]),
                  precision=pct(up[call]), called_up=pct(call), missed=int(sum(up & ~call)))
    if move is not None:
        result.update(mae_pp=pct(abs(move-ret)), bias_pp=pct(move-ret))
    if prob is not None:
        result['brier'] = round(float(np.mean((prob-up)**2)), 6)
    return result


def compare(base, new):
    return bool(new['rise'] >= 55 and new['other'] >= base['other']
                and new['down'] >= base['down'] and new['mae_pp'] <= base['mae_pp'])


def matched_calls(t, base, p):
    # Diagnostic only. Rank the same number of stocks the baseline called up each day.
    calls = np.zeros(len(t), dtype=bool)
    for day in np.unique(t):
        idx = np.flatnonzero(t == day)
        calls[idx[np.argsort(-p[idx], kind='stable')[:base[idx].sum()]]] = True
    return calls


def run(path):
    z = np.load(path)
    days, rows = z['days'], z['rows']
    assert z['fields'].tolist() == ' '.join(GROUPS.values()).split()
    out = []
    for h in range(3):
        a = rows[np.isfinite(rows[:, 3+h]) & np.isfinite(rows[:, 6+h]) &
                 np.isfinite(rows[:, 9+h]) & (rows[:, 2] > 0)]
        t = a[:, 0].astype(int)
        c = a[:, 2]
        ret = a[:, 3+h]/c-1
        y = np.sign(np.rint(a[:, 3+h]*100)-np.rint(c*100))
        scale = a[:, 12].clip(.006, .08)
        baseline = a[:, 6+h]
        def direction(move):
            return np.rint(c*(1+move)*100) > np.rint(c*100)
        base = direction(baseline)
        core = np.column_stack([a[:, 9+h], baseline/scale, scale, a[:, 13], a[:, 1] < 10])
        designs = {'core': core}
        pos = 14
        for name, keys in GROUPS.items():
            end = pos + len(keys.split())
            designs[name] = np.column_stack([core, a[:, pos:end]])
            pos = end
        designs['all'] = np.column_stack([core, a[:, 14:]])
        predictions = {name: np.full(len(a), np.nan) for name in designs}
        move = np.full(len(a), np.nan)
        folds = []
        for start, stop in zip(BOUNDARIES, BOUNDARIES[1:]):
            train, test = split(days, t, start, stop)
            if not test.any():
                continue
            if not train.any():
                raise ValueError('No settled training history')
            for name, x in designs.items():
                predictions[name][test] = fit(x[train], y[train] > 0, x[test], True)
            x = designs['all']
            move[test] = magnitude(x[train], y[train] > 0, ret[train], scale[train],
                                   x[test], scale[test], predictions['all'][test])
            if not np.isfinite(move[test]).all():
                raise ValueError('Invalid predicted return')
            folds.append(dict(start=start, last_label=str(days[t[train].max()+3]),
                              training=int(train.sum()), evaluated=int(test.sum()),
                              base=score(y[test], base[test]),
                              price=score(y[test], direction(move)[test])))
        for name, period in [('early', days[t] < '2026-07-01'), ('late', days[t] >= '2026-07-01')]:
            k = period & np.isfinite(move)
            if not k.any():
                continue
            observed = y[k]
            old = score(observed, base[k], ret[k], baseline[k], a[k, 9+h])
            new = score(observed, direction(move)[k], ret[k], move[k], predictions['all'][k])
            groups = {label: score(observed, p[k] > .5, prob=p[k]) for label, p in predictions.items()}
            matched = {label: score(observed, matched_calls(t[k], base[k], p[k]))
                       for label, p in predictions.items()}
            diagnostics = {}
            for label, subset in [('after_loss', a[:, 13] < 0), ('other_origins', a[:, 13] >= 0),
                                  ('mapped_peers', np.isfinite(a[:, 14+z['fields'].tolist().index('peer_breadth')])),
                                  ('stress_uptrend', a[:, 14+z['fields'].tolist().index('risk_trend')] > 0),
                                  ('stress_downtrend', a[:, 14+z['fields'].tolist().index('risk_trend')] < 0),
                                  ('lower_risk_or_flat', a[:, 14+z['fields'].tolist().index('risk_trend')] == 0)]:
                m = k & subset
                diagnostics[label] = dict(n=int(m.sum()), base=score(y[m], base[m]),
                                          price=score(y[m], direction(move)[m]))
            out.append(dict(horizon=h+1, period=name, n=int(k.sum()), stocks=len(set(a[k, 1])),
                            dates=len(set(t[k])), flat=int(sum(observed == 0)), baseline=old,
                            price=new, matched_calls=matched, direction_only=groups, diagnostics=diagnostics,
                            passes_screen=compare(old, new),
                            folds=[f for f in folds if (f['start'] < '2026-07-01') == (name == 'early')]))
    return out


if __name__ == '__main__':
    print(json.dumps(run(sys.argv[1]), indent=2, allow_nan=False))
