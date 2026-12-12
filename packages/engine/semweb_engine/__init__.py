"""semweb_engine: mesin PLS-SEM untuk SEMWEB.

Paket Python murni (NumPy/pandas/SciPy) tanpa ketergantungan web, sehingga bisa
diuji terpisah, dipakai API/worker, dan kelak dijalankan di browser lewat Pyodide.

Contoh::

    import pandas as pd
    from semweb_engine import parse_syntax, estimate, bootstrap

    spec = parse_syntax('''
        Kepuasan  =~ KP1 + KP2 + KP3
        Loyalitas =~ LY1 + LY2 + LY3
        Loyalitas ~ Kepuasan
    ''')
    hasil = estimate(pd.read_csv("data.csv"), spec)
    hasil.outer_loadings, hasil.reliability, hasil.htmt, hasil.r_squared
"""

from .bootstrap import BootstrapResult, bootstrap
from .data import PreparedData, describe, prepare_data
from .errors import DataError, EstimationError, ModelError, SemwebError, SyntaxModelError
from .estimate import PLSResult, PLSSettings, estimate
from .fit import ModelFit, model_fit
from .ipma import IPMAResult, ipma
from .mga import MGAResult, mga
from .model import Construct, ModelSpec, Path, parse_syntax
from .predict import BlindfoldResult, PredictResult, blindfolding, predict_pls

__version__ = "0.1.0"

__all__ = [
    "BlindfoldResult",
    "BootstrapResult",
    "MGAResult",
    "Construct",
    "DataError",
    "IPMAResult",
    "EstimationError",
    "ModelError",
    "ModelFit",
    "ModelSpec",
    "PLSResult",
    "PLSSettings",
    "Path",
    "PredictResult",
    "PreparedData",
    "SemwebError",
    "SyntaxModelError",
    "blindfolding",
    "bootstrap",
    "describe",
    "estimate",
    "ipma",
    "mga",
    "model_fit",
    "parse_syntax",
    "predict_pls",
    "prepare_data",
]
