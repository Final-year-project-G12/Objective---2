"""Picklable surrogate model classes (kept in a module, not in a script's __main__, so joblib models load in any later script)."""
import numpy as np
from sklearn.metrics import r2_score
from sklearn.neural_network import MLPRegressor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler


class MLPEnsemble:
    def __init__(self, n=5, seed=20261115):
        self.models = [make_pipeline(StandardScaler(), MLPRegressor(hidden_layer_sizes=(64, 64), alpha=1e-3, max_iter=1500, early_stopping=True,
                                                                     random_state=seed + i)) for i in range(n)]

    def fit(self, X, y):
        for m in self.models:
            m.fit(X, y)
        return self

    def predict(self, X):
        return np.mean([m.predict(X) for m in self.models], axis=0)

    def get_params(self, deep=False):
        return {}

    def score(self, X, y):
        return r2_score(y, self.predict(X))
