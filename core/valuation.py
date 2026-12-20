"""Scenario valuation, not a short-term forecast."""
import numpy as np
from scipy.optimize import brentq

def dcf(fcf, growth, discount, terminal_growth, years=5, net_debt=0, shares=1):
    if not all(np.isfinite([fcf,growth,discount,terminal_growth,net_debt,shares])):
        raise ValueError("Missing valuation inputs")
    if fcf <= 0 or shares <= 0 or discount <= terminal_growth or min(growth,terminal_growth,discount)<=-1 or years<1:
        raise ValueError("Invalid DCF assumptions")
    flows=[fcf*(1+growth)**i for i in range(1,years+1)]
    enterprise=sum(x/(1+discount)**i for i,x in enumerate(flows,1))
    enterprise+=flows[-1]*(1+terminal_growth)/(discount-terminal_growth)/(1+discount)**years
    return (enterprise-net_debt)/shares

def implied_growth(price, **kwargs):
    if price<=0: raise ValueError("Invalid price")
    return brentq(lambda g: dcf(growth=g,**kwargs)-price,-.8,1.)

def margin_of_safety(price,value):
    return None if value<=0 else 1-price/value
