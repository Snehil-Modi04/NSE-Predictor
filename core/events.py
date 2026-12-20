"""Point-in-time event and earnings features; no invented consensus."""
import numpy as np

def earnings_surprise(actual,consensus):
    if actual is None or consensus is None or not np.isfinite(actual) or not np.isfinite(consensus) or consensus==0:
        return None
    return (actual-consensus)/abs(consensus)

def classify_headline(headline):
    text=headline.casefold()
    groups={"earnings":("financial results","quarterly results","earnings"),
            "capital":("buyback","dividend","rights issue","split"),
            "governance":("resignation","auditor","related party"),
            "operations":("order received","acquisition","merger")}
    return [k for k,words in groups.items() if any(w in text for w in words)]
