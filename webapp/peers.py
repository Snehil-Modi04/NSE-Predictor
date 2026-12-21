"""Cross-sectional forecasts. All inputs are observable by the origin close."""
import numpy as np

KEYS="""rank1 rank5 rank20 rank60 rank120 rank252 turnover_rank delivery_rank ranker5
body gap range location delivery log_turnover stock1 residual1 beta sector_beta
relative3 relative5 relative20 rsi3 rsi14 rsi60 vol3 vol20 vol60 ma5 ma20
drawdown20 drawdown252 stochastic5 stochastic20 rel_volume5 rel_volume20
delivery_gap20 signed_volume5 signed_volume20 residual5 residual20
earnings_yield fii promoter dii""".split()

def design(f):
    # Training stores these features at float32 precision. Use the same precision
    # before binning live candle ratios so exact thresholds land on the same side.
    f={k:np.asarray(f[k],dtype='f') for k in KEYS+['state','dispersion','breadth','trend_regime','sector5']}
    scale=np.clip(f['vol20'],.006,.08)
    gap=np.digitize(f['gap']/scale,[-.4,-.1,.1,.4])
    body=np.digitize(f['body']/scale,[-1,-.25,.25,1])
    position=np.digitize(f['location'],[.2,.8])
    # Pattern and trading activity encoded separately to avoid sparse combinations.
    candle=15*body+3*gap+position
    active=np.digitize(f['rel_volume20'],[.6,1.6])
    stress=f['state']==3
    return np.column_stack([*[f[k] for k in KEYS],candle,active,
        np.floor((f['rank5']+.5)*10).clip(0,9),
        f['residual1']/scale,f['body']/scale,f['range']/scale,f['gap']/scale,
        f['rank1']*f['dispersion'],f['rank20']*f['breadth'],
        f['rank5']*stress,f['rank1']*f['trend_regime'],
        f['relative5']-f['sector5']]).astype('f')

def predict(f,m):
    from pipeline import predict_tree
    x=design(f)
    rise,beat=tuple((m[k+'_base']+predict_tree(m[k],x)).clip(.01,.99) for k in ('rise','beat'))

    # Blend a neutral-index scenario with the unconditional rise model.
    # Under a flat benchmark, outperforming the index means closing higher.
    return (rise+beat)/2,beat

def radius(scores,pooled,level=.95):
    """Upper order statistic from settled forecasts, shrunk for small histories."""
    n=len(scores)
    if n<60:return pooled
    k=min(n-1,int(np.ceil(level*(n+1)))-1)
    local=np.partition(scores,k)[k]
    return (n*local+80*pooled)/(n+80)
