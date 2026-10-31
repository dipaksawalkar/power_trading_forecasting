"""Error measures used by the model scripts."""
import numpy as np


def mape(actual, forecast):
    """Mean Absolute Percentage Error, in percent: the average of |actual - forecast| / actual x 100.

    Read it as "the forecast is off by this many percent on average".
    A block with a very low price counts heavily (a miss of 500 on a price of 50 is 1000 %),
    so MAPE is always larger than the MAE suggests and should be read together with MAE and RMSE.
    """
    actual = np.asarray(actual, dtype=float)
    forecast = np.asarray(forecast, dtype=float)
    keep = actual != 0                                   # a percentage of zero is not defined
    return float(np.mean(np.abs(actual[keep] - forecast[keep]) / np.abs(actual[keep])) * 100)