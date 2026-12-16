import numpy as np


def icir(monthly):
    values = list(monthly.values())
    vol = np.std(values, ddof=1) if len(values) > 1 else np.nan
    return np.mean(values) / vol if vol > 1e-12 else np.nan


_icir = icir
