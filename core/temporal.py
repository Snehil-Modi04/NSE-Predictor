"""Optional causal temporal candidate; training must use purged origin splits."""
import numpy as np
from sklearn.neural_network import MLPClassifier

def windows(values,length=60):
    x=np.asarray(values,float)
    if x.ndim!=2 or length<1:raise ValueError("Expected time x features")
    if len(x)<length:return np.empty((0,length*x.shape[1]))
    return np.stack([x[i-length+1:i+1].reshape(-1) for i in range(length-1,len(x))])

def fit(x,y):
    # Caller supplies train-only standardized windows; no random validation split.
    return MLPClassifier(hidden_layer_sizes=(64,32),alpha=.01,max_iter=100,
                         early_stopping=False,random_state=42).fit(x,y)
