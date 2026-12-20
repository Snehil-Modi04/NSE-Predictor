"""Timestamped company notices. Interpretable text tags carry no fixed return sign."""
import re,html
from datetime import timedelta
from .business import records,stamp,number
RULES={
    'Credit risk':r'default(?:ed)?|downgrad(?:ed|e)|insolvency|bankruptcy|debt restructuring',
    'Operational disruption':r'disruption of operations|plant shutdown|production suspended|factory fire|halt in production',
    'Investor meeting':r'investor meet(?:ing)?|investor call|analysts? meet(?:ing)?|conference call',
    'Trading window':r'trading window',
    'Publication':r'newspaper publication',
    'Regulatory':r'orders passed|penalt(?:y|ies)|investigation|show cause|litigation|fraud|regulatory action|sebi order',
    'Order or contract':r'receiving of orders|order win|award of orders?|contracts?|wins?\b|letter of intent|purchase order',
    'Capital allocation':r'buyback|buy.back|dividend|rights issue|preferential allotment|fund raising',
    'Acquisition':r'acquisition|merger|divestment|takeover|disposal of',
    'Outlook':r'guidance|forecast|outlook',
    'Results':r'financial results|quarterly results|quarter ended|earnings|annual results',
    'Leadership':r'resignation|appointment|change in management',
    'Ratings':r'rating|upgrade'
}
def tag(text):
    text=re.sub(r'\s+',' ',html.unescape(re.sub('<[^>]*>',' ',text))).strip()
    matches=[]
    for key,rule in RULES.items():
        for term in re.finditer(r'\b(?:'+rule+r')\b',text,re.I):
            before=text[max(0,term.start()-40):term.start()]
            if not re.search(r'\b(no|not|without|denies|denied|rumour)\b(\s+\w+){0,3}\s*$',before,re.I):
                matches.append(key)
                break
    return matches or ['Other']

def snapshot(symbol,clock):
    seen=set()
    out=[]
    for at,row in reversed(records('releases.csv').get(symbol,[])):
        if at>clock:continue
        if clock-at>timedelta(days=100):break
        headline=row['headline']
        key=(row.get('period',''),re.sub(r'\W+','',headline.lower()))
        if key in seen:continue
        seen.add(key)
        labels=tag(headline)
        actual=number(row.get('actual'))
        expected=number(row.get('estimate'))
        event=dict(tone=sentiment(headline),at=at.isoformat(),headline=headline[:250],tags=labels,source=row['source'],
                   metric=row.get('metric',''),actual=actual,age=(clock-at).days,
                   watch=bool(set(labels)&{'Credit risk','Regulatory','Leadership','Acquisition','Results','Operational disruption'}) and clock-at<timedelta(days=4))
        if (expected and actual is not None and row.get('estimate_time') and stamp(row['estimate_time'])<at
              and (row.get('estimate_source') or '').startswith('https://')):
            event.update(expected=expected,surprise=100*(actual-expected)/abs(expected),
                         estimateSource=row['estimate_source'],estimateTime=row['estimate_time'])
        out.append(event)
        if len(out)==8:break
    return out

def sentiment(text):
    """Conservative headline polarity, zero for mixed or negated signals."""
    text = re.sub(r'<[^>]+>', ' ', html.unescape(text)).lower()
    if re.search(r'\b(no|not|denied|denies|without|rumou?r|may|could)\b', text):
        return 0
    good = re.search(r'\b(upgraded?|order win|wins|raised guidance|profit rises|beats estimates)\b', text)
    bad = re.search(r'\b(downgraded?|default|insolvency|shutdown|cut guidance|profit falls|misses estimates|fraud)\b', text)
    return int(bool(good))-int(bool(bad))
