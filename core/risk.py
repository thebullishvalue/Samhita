"""How rough today's holdings would have been to hold: their quantities as they are now, at the closes of days gone by.

It is not the record. What was truly put in and earned is core/performance.py's.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

import numpy as np
import pandas as pd

# Annual risk-free rate used by every risk-adjusted metric (Sharpe, Sortino,
# alpha, Treynor). Defined once so the cards and the rolling charts agree.
RF_RATE = 0.065
#: A one-day move past this is named on the page: a demerger or a mis-dated split looks like it.
JUMP_FLAG = 0.40
#: A year, less the holidays that can fall at either end of one. Below it no return is annualised.
ANNUALISE_FROM_DAYS = 350
#: Daily returns needed before a Sharpe or Sortino ratio says anything.
MIN_RATIO_DAYS = 20


def drop_bad_prints(prices: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """Blank a run of prices at a different scale that then comes back.

    Yahoo served MON100 at a tenth of its price for two sessions around its 2021 split: −90%, then
    +892%. A price that falls or rises more than fivefold and is back near its old level within
    five sessions was not traded there. A move that stays (a demerger, a crash) is left alone.
    """
    out, repaired = prices.copy(), []
    for sym in out.columns:
        s = out[sym].dropna()
        ratio = s / s.shift(1)
        for when in ratio.index[(ratio > 5) | (ratio < 0.2)]:
            i = s.index.get_loc(when)
            before = s.iloc[i - 1]
            after = s.iloc[i:i + 6] / before
            back = np.flatnonzero(((after > 0.67) & (after < 1.5)).to_numpy())
            if len(back) and back[0] > 0:
                out.loc[s.index[i:i + back[0]], sym] = np.nan
                repaired.append(f"{sym} {when:%d %b %Y}")
    return out, repaired


def jumps(prices: pd.DataFrame) -> list[tuple[str, pd.Timestamp, float]]:
    """Every one-day move past JUMP_FLAG, newest first: the symbol, the day, and that day's price over the one before."""
    moves = prices.pct_change(fill_method=None).stack()
    return [(sym, when, 1 + v) for (when, sym), v in moves[moves.abs() > JUMP_FLAG].sort_index(ascending=False).items()]


def large_moves(prices: pd.DataFrame) -> list[str]:
    """The same in words: 'SYMBOL −65% on 12 Nov 2025'."""
    return [f"{sym} {(ratio - 1) * 100:+.0f}% on {when:%d %b %Y}" for sym, when, ratio in jumps(prices)]


def confirm(prices: pd.DataFrame, session: Callable[[str, date], tuple[float, float] | None | bool], split: Callable[[str, date, float], float | None],
            most: int = 12) -> tuple[pd.DataFrame, list[str]]:
    """Each large move asked of the exchange. Returns the closes put right, and in words the moves that are left out because it knows of none such.

    ``session``: (close, the close before) of that day; None when the share did not trade; False when that day could not be read at all.
    ``split``: new shares for each old one, when a split or bonus of about that size took effect then."""
    out, untrue = prices, []
    for sym, when, ratio in jumps(prices)[:most]:
        got = session(sym, when.date())
        if got is False:
            continue
        theirs = got[0] / got[1] if got and got[0] > 0 and got[1] > 0 else 1.0
        if 0.8 < theirs / ratio < 1.25:                 # it did move so: by a split, or by a demerger or a crash, which are left as they are
            new = split(sym, when.date(), ratio)
            if not new:
                continue
            theirs = ratio * new
        else:
            untrue.append(f"{sym} {(ratio - 1) * 100:+.0f}% on {when:%d %b %Y}")
        out = out.copy() if out is prices else out
        out.loc[out.index < when, sym] *= ratio / theirs
    return out, untrue


def mend(prices: pd.DataFrame, changes: dict[str, list[tuple[date, float]]]) -> pd.DataFrame:
    """Closes from before a split or bonus that the record knows of and the source has not allowed for, brought to today's shares.

    ``changes``: symbol → (day, new shares for each old one). Only a jump of that very size, within a week of that day, is mended: a source that
    has allowed for it shows none."""
    out = None
    for sym, some in changes.items():
        if sym not in prices.columns:
            continue
        for day, ratio in some:
            if ratio <= 0 or 0.8 < ratio < 1.25:        # too small to be told from a day's trading
                continue
            s = (prices if out is None else out)[sym].dropna()
            near = (s / s.shift(1))[pd.Timestamp(day - timedelta(days=7), tz=s.index.tz): pd.Timestamp(day + timedelta(days=7), tz=s.index.tz)].dropna()
            fits = near[(near * ratio > 0.8) & (near * ratio < 1.25)]
            if len(fits):
                out = prices.copy() if out is None else out
                out.loc[out.index < (fits * ratio - 1).abs().idxmin(), sym] /= ratio
    return prices if out is None else out


def carried(prices: pd.DataFrame, quantities: dict[str, float]) -> tuple[pd.Series, pd.Series, pd.DataFrame]:
    """(what these quantities were worth each day, their daily returns, each holding's worth).

    Chain-linked: a day's return is measured across the holdings priced on both that day and the one before. Summed plainly, the whole worth of a
    share would count as a gain on the day it was listed."""
    held = pd.DataFrame({s: prices[s] * float(quantities[s]) for s in prices.columns if s in quantities}, index=prices.index)
    before = held.shift(1)
    both = held.notna() & before.notna()
    returns = held.where(both).sum(axis=1, min_count=1) / before.where(both).sum(axis=1, min_count=1) - 1
    returns = returns.replace([np.inf, -np.inf], np.nan).dropna()
    worth = held.sum(axis=1, min_count=1)
    first = worth.first_valid_index()
    if first is None:
        return pd.Series(dtype=float), pd.Series(dtype=float), held
    returns = returns[returns.index > first]
    base = float(worth.loc[first])
    return pd.concat([pd.Series([base], index=[first]), base * (1 + returns).cumprod()]).sort_index(), returns, held


@dataclass(frozen=True)
class Fall:
    """From a peak to the lowest close before that peak was seen again."""
    peak: pd.Timestamp
    low: pd.Timestamp
    back: pd.Timestamp | None           # the day it stood at the peak again; None: not yet
    depth: float                        # per cent, negative


def falls(value: pd.Series, least: float = 1.0) -> list[Fall]:
    """Every fall of at least ``least`` per cent, the deepest first."""
    top = value.cummax()
    out: list[Fall] = []
    under = value < top
    for _, days in value[under].groupby((~under).cumsum()[under]):
        i = value.index.get_loc(days.index[0])
        j = value.index.get_loc(days.index[-1])
        depth = (days.min() / value.iloc[i - 1] - 1) * 100
        if depth <= -least:
            out.append(Fall(value.index[i - 1], days.idxmin(), value.index[j + 1] if j + 1 < len(value) else None, float(depth)))
    return sorted(out, key=lambda f: f.depth)


def months(value: pd.Series) -> dict[int, list[float | None]]:
    """Year → the return of each of its twelve months, then of the year, in per cent. None: not in the window. A month or year is measured from the
    last close before it; the window's first ones, which began before it did, from the window's first day."""
    out: dict[int, list[float | None]] = {}
    for year in sorted(set(value.index.year)):
        row: list[float | None] = []
        for some in [value[(value.index.year == year) & (value.index.month == m)] for m in range(1, 13)] + [value[value.index.year == year]]:
            before = value[value.index < some.index[0]] if len(some) else some
            base = before.iloc[-1] if len(before) else some.iloc[0] if len(some) > 1 else None
            row.append(None if base is None else float(some.iloc[-1] / base - 1) * 100)
        out[int(year)] = row
    return out


def compute_metrics(
    returns: pd.Series,
    benchmark_returns: pd.Series | None = None,
    rf_rate: float = RF_RATE,
) -> dict[str, Any]:
    """Compute institutional-grade performance metrics.

    Handles edge cases:
    - Short periods (< 5 days)
    - Negative total returns
    - Zero volatility
    - Missing benchmark data
    """
    # What cannot be measured is NaN, shown as a dash. These used to be stand-ins (beta 1, capture
    # 100%, a benchmark return of 0), so the 1W window printed "NIFTY 50 +0.0%" beside a chart
    # whose legend read −1.74%.
    m = dict.fromkeys((
        'total_return', 'cagr', 'volatility', 'daily_vol', 'max_drawdown', 'sharpe', 'sortino',
        'calmar', 'var_95', 'var_99', 'cvar_95', 'win_rate', 'best_day', 'worst_day', 'skewness',
        'kurtosis', 'profit_factor', 'beta', 'alpha', 'correlation', 'r_squared', 'tracking_error',
        'info_ratio', 'treynor', 'up_capture', 'down_capture', 'benchmark_return'), np.nan)
    m |= {'periods': 0, 'annualised': False, 'win_days': 0, 'lose_days': 0,
          'drawdown_series': pd.Series(dtype=float)}
    if len(returns) < 2:
        return m
    a_year = (returns.index[-1] - returns.index[0]).days >= ANNUALISE_FROM_DAYS

    # Period metrics
    total_ret = (1 + returns).prod() - 1
    n_days = len(returns)
    
    m['total_return'] = total_ret * 100

    # Annualised only once there is a year to annualise. The GIPS standards forbid it for less, and
    # with reason: a 3-month return raised to the fourth power is a forecast. Everything built on
    # the annual rate (Calmar, Information Ratio, Treynor) waits with it.
    m['periods'] = n_days
    m['annualised'] = a_year
    if a_year:
        m['cagr'] = ((1 + total_ret) ** (252 / n_days) - 1) * 100 if total_ret > -1 else -100

    # Volatility
    daily_vol = returns.std()
    m['volatility'] = daily_vol * np.sqrt(252) * 100 if daily_vol > 0 else 0
    m['daily_vol'] = daily_vol * 100
    
    # Drawdown
    cum = (1 + returns).cumprod()
    # The starting value (1.0) is itself a peak candidate, so a portfolio that
    # falls from day one still registers the drawdown from its opening level.
    peak = cum.expanding().max().clip(lower=1.0)
    dd = (cum - peak) / peak
    m['max_drawdown'] = dd.min() * 100
    m['drawdown_series'] = dd * 100
    
    # Risk-adjusted ratios
    rf_daily = rf_rate / 252
    excess = returns - rf_daily
    excess_mean = excess.mean()
    
    # Sharpe - handle zero/near-zero volatility
    if daily_vol > 1e-8 and n_days >= MIN_RATIO_DAYS:
        m['sharpe'] = (excess_mean / daily_vol) * np.sqrt(252)
    
    # Sortino — downside deviation is the root-mean-square SHORTFALL below the
    # target, taken across every observation. The std() of just the negative
    # subset measures spread around the mean loss, which is a different (and
    # smaller) quantity that flatters the ratio.
    shortfall = np.minimum(returns - rf_daily, 0.0)
    downside_vol = float(np.sqrt((shortfall ** 2).mean()))
    if downside_vol > 1e-8 and n_days >= MIN_RATIO_DAYS:
        m['sortino'] = (excess_mean / downside_vol) * np.sqrt(252)
    # else it never fell short of the target: there is no downside to divide by.
    
    # Calmar - handle zero drawdown
    if abs(m['max_drawdown']) > 0.01:  # At least 0.01% drawdown
        m['calmar'] = m['cagr'] / abs(m['max_drawdown'])
    
    # VaR and CVaR (always negative or zero for losses)
    m['var_95'] = np.percentile(returns, 5) * 100
    m['var_99'] = np.percentile(returns, 1) * 100
    var_threshold = np.percentile(returns, 5)
    tail = returns[returns <= var_threshold]
    m['cvar_95'] = tail.mean() * 100 if len(tail) > 0 else m['var_95']
    
    # Win rate
    m['win_rate'] = (returns > 0).mean() * 100
    m['win_days'] = int((returns > 0).sum())
    m['lose_days'] = int((returns < 0).sum())
    
    # Best/Worst
    m['best_day'] = returns.max() * 100
    m['worst_day'] = returns.min() * 100
    
    # Skew and Kurtosis - need enough data
    if n_days >= 5:
        m['skewness'] = returns.skew()
        m['kurtosis'] = returns.kurtosis()
    
    # Profit Factor
    gains = returns[returns > 0].sum()
    losses = abs(returns[returns < 0].sum())
    if losses > 1e-8:
        m['profit_factor'] = gains / losses

    # Benchmark-relative metrics
    if benchmark_returns is not None:
        aligned = pd.concat([returns, benchmark_returns], axis=1).dropna()
        if len(aligned) > 0:       # what the index did needs no minimum; how the book moved with it does
            m['benchmark_return'] = ((1 + aligned.iloc[:, 1]).prod() - 1) * 100
        if len(aligned) > 5:
            p_ret = aligned.iloc[:, 0]
            b_ret = aligned.iloc[:, 1]
            
            # Beta
            var_b = b_ret.var()
            if var_b > 1e-10:
                cov = np.cov(p_ret, b_ret)[0, 1]
                m['beta'] = cov / var_b
            
            # Benchmark return
            b_total = (1 + b_ret).prod() - 1
            
            # Alpha (CAPM). Every term must be on the SAME basis. Over a year or more that is the
            # annual rate; over less, the period itself, with the risk-free rate for that period.
            aligned_days = len(aligned)
            p_rate, b_rate, rf = total_ret, b_total, (1 + rf_rate) ** (aligned_days / 252) - 1
            if a_year:
                p_rate, rf = m['cagr'] / 100, rf_rate
                b_rate = (1 + b_total) ** (252 / aligned_days) - 1 if b_total > -1 else -1
            m['alpha'] = (p_rate - (rf + m['beta'] * (b_rate - rf))) * 100

            # Correlation and R-squared
            corr = p_ret.corr(b_ret)
            m['correlation'] = corr
            m['r_squared'] = m['correlation'] ** 2
            
            # Tracking Error
            tracking_diff = p_ret - b_ret
            tracking = tracking_diff.std() * np.sqrt(252)
            m['tracking_error'] = tracking * 100
            
            # Information Ratio
            if tracking > 1e-8 and a_year:
                excess_ret = p_rate - b_rate
                m['info_ratio'] = excess_ret / tracking
            
            # Treynor Ratio
            if abs(m['beta']) > 0.01 and a_year:
                m['treynor'] = (p_rate - rf_rate) / m['beta']
            
            # Up/Down Capture
            up_mask = b_ret > 0
            down_mask = b_ret < 0
            
            # Capture ratios compare RETURNS, not growth factors. Dividing
            # 1.10 by 1.08 gives 101.8%; the portfolio actually captured
            # 10%/8% = 125% of the upside. Because both factors sit near 1.0,
            # the old form pinned every capture ratio near 100%.
            #
            # And per DAY, not compounded over the window: ten years of up days compounded on
            # each side put a book with a beta of 0.75 at 18% of the upside.
            def _per_day(r: pd.Series) -> float:
                return float(np.expm1(np.log1p(r).mean()))

            for key, mask in (('up_capture', up_mask), ('down_capture', down_mask)):
                if mask.any() and abs(_per_day(b_ret[mask])) > 1e-8:
                    m[key] = _per_day(p_ret[mask]) / _per_day(b_ret[mask]) * 100

    return m


def attribute_returns(holdings_value: pd.DataFrame, port_returns: pd.Series) -> tuple[pd.Series, pd.Series]:
    """Each holding's contribution to the window's return, and its average weight, both in points.

    Built from each holding's DAILY weight, not its weight today: applying today's weight to a
    year-old return credits the wrong holdings, and mixing holdings that only listed part-way
    through the window compares different periods. Daily contributions are then Carino-linked,
    which is what makes them sum exactly to the compounded portfolio return.
    """
    prev = holdings_value.shift(1)
    pairs = holdings_value.notna() & prev.notna()
    weights = prev.where(pairs).div(prev.where(pairs).sum(axis=1, min_count=1), axis=0)
    returns = holdings_value.where(pairs) / prev.where(pairs) - 1
    daily = (weights * returns).reindex(port_returns.index)

    # Carino scaling: k_t on each day, K over the whole window.
    total = float((1 + port_returns).prod() - 1)
    scale = pd.Series(1.0, index=port_returns.index)
    if abs(total) > 1e-12 and total > -1:
        K = np.log1p(total) / total
        safe = np.where(port_returns.values > -1 + 1e-12, port_returns.values, np.nan)
        k_t = np.where(np.abs(safe) > 1e-12, np.log1p(safe) / np.where(safe == 0, 1, safe), 1.0)
        scale = pd.Series(k_t / K, index=port_returns.index).replace([np.inf, -np.inf], np.nan).fillna(1.0)
    linked = daily.mul(scale, axis=0).sum(axis=0, min_count=1) * 100
    return linked, weights.reindex(port_returns.index).fillna(0.0).mean(axis=0) * 100      # none of it, on a day before it had a price
