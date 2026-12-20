"""Timestamped inputs and purged chronological splits."""
import pandas as pd
import numpy as np

def asof_inputs(origins, releases, keys, timestamp="available_at"):
    left = origins.copy()
    right = releases.copy()
    left["origin"] = pd.to_datetime(left["origin"], utc=True)
    right[timestamp] = pd.to_datetime(right[timestamp], utc=True)
    if right.duplicated([*keys, timestamp]).any():
        raise ValueError("Ambiguous release vintage")
    return pd.merge_asof(left.sort_values("origin"), right.sort_values(timestamp),
                         left_on="origin", right_on=timestamp, by=keys,
                         direction="backward", allow_exact_matches=True)

def split(frame, validation_start, test_start):
    origin = pd.to_datetime(frame.origin, utc=True)
    settled = pd.to_datetime(frame.settled_at, utc=True)
    v, t = (pd.Timestamp(x, tz="UTC") if pd.Timestamp(x).tzinfo is None else pd.Timestamp(x).tz_convert("UTC") for x in (validation_start,test_start))
    if v >= t or (settled <= origin).any():
        raise ValueError("Invalid chronology")
    return ((origin < v) & (settled < v),
            (origin >= v) & (origin < t) & (settled < t),
            origin >= t)

def session_targets(close):
    """Input is an adjusted close series reindexed to the exchange calendar."""
    return pd.DataFrame({f"step{h}": np.log(close.shift(-h)/close.shift(1-h))
                         for h in (1,2,3)})
