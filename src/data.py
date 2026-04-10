import pandas as pd
import urllib.request
import json
import ssl
import os
import certifi
import ctypes

# --- Windows SSL Bug Bypass for yfinance (curl_cffi) ---
# The yfinance library uses curl_cffi, which fails if the certificate 
# path contains apostrophes (e.g. "Ashley's MacBook Pro"). 
# We bypass this by converting the path to a Windows 8.3 short path.
# IMPORTANT: This must run BEFORE yfinance is imported!
if os.name == 'nt':
    try:
        from ctypes import wintypes
        _GetShortPathNameW = ctypes.windll.kernel32.GetShortPathNameW
        _GetShortPathNameW.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD]
        _GetShortPathNameW.restype = wintypes.DWORD
        
        long_path = certifi.where()
        sz = _GetShortPathNameW(long_path, None, 0)
        buf = ctypes.create_unicode_buffer(sz)
        _GetShortPathNameW(long_path, buf, sz)
        os.environ['CURL_CA_BUNDLE'] = buf.value
    except Exception as e:
        print("Warning: Could not set CURL_CA_BUNDLE short path:", e)

import yfinance as yf

def get_company_data(ticker: str) -> dict:
    """
    Fetches required information from Yahoo Finance for a given ticker,
    extracting 10-K data for Unlevered Free Cash Flow assumptions.
    Gracefully handles missing data by returning defaults.
    """
    
    # Core Valuation Defaults
    current_price = 0.0
    shares_outstanding = 0.0
    beta = 1.2
    
    # Financials Defaults
    revenue_ttm = 0.0
    ebitda_margins = 0.20
    operating_margins = 0.20
    total_debt = 0.0
    total_cash = 0.0
    net_debt = 0.0
    tax_rate = 0.21
    risk_free_rate = 0.042
    mrp = 0.055
    
    # Cash Flow Defaults
    da_avg_margin = 0.05
    capex_avg_margin = 0.08
    nwc_avg_margin = 0.02
    long_name = ticker.upper()

    try:
        stock = yf.Ticker(ticker)
        info = stock.info
        
        if info:
            long_name = info.get('longName', ticker.upper())
            current_price = info.get('currentPrice', info.get('regularMarketPrice', 0))
            shares_outstanding = info.get('sharesOutstanding', 0)
            beta = info.get('beta', 1.2)
            
            revenue_ttm = info.get('totalRevenue', 0)
            ebitda_margins = info.get('ebitdaMargins', 0.2)
            operating_margins = info.get('operatingMargins', 0.2)
            
            total_debt = info.get('totalDebt', 0)
            total_cash = info.get('totalCash', 0)
            net_debt = total_debt - total_cash
            
        # Try fetching 10-Year Treasury Yield for Risk-Free Rate
        try:
            tnx = yf.Ticker("^TNX")
            risk_free_rate = tnx.info.get("previousClose", 4.2) / 100.0
        except Exception:
            risk_free_rate = 0.042
            
        # Parse Historical Cash Flows for D&A, CapEx, NWC Margins
        cf = stock.cash_flow
        inc = stock.financials
        
        if not cf.empty and not inc.empty and 'Total Revenue' in inc.index:
            historical_revenues = inc.loc['Total Revenue']
            # Align columns (years)
            common_cols = cf.columns.intersection(inc.columns)
            
            if len(common_cols) > 0:
                revs = historical_revenues[common_cols]
                
                # Depreciation & Amortization
                if 'Depreciation And Amortization' in cf.index:
                    da_vals = cf.loc['Depreciation And Amortization', common_cols]
                    da_margins = [abs(d)/r for d, r in zip(da_vals, revs) if r > 0]
                    if da_margins: da_avg_margin = sum(da_margins)/len(da_margins)
                
                # CapEx
                if 'Capital Expenditure' in cf.index:
                    capex_vals = cf.loc['Capital Expenditure', common_cols]
                    capex_margins = [abs(c)/r for c, r in zip(capex_vals, revs) if r > 0]
                    if capex_margins: capex_avg_margin = sum(capex_margins)/len(capex_margins)
                
                # Change in Net Working Capital
                if 'Change In Working Capital' in cf.index:
                    nwc_vals = cf.loc['Change In Working Capital', common_cols]
                    # Note: yfinance represents positive working capital *investment* as a negative cash flow.
                    # We want the absolute magnitude as a % of revenue.
                    nwc_margins = [abs(n)/r for n, r in zip(nwc_vals, revs) if r > 0]
                    if nwc_margins: nwc_avg_margin = sum(nwc_margins)/len(nwc_margins)

    except Exception as e:
        print("Yahoo Finance Fetch Error:", e)

    return {
        "ticker": ticker.upper(),
        "long_name": long_name,
        "current_price": current_price,
        "shares_outstanding": shares_outstanding,
        "beta": beta,
        "revenue_ttm": revenue_ttm,
        "ebitda_margins": ebitda_margins,
        "operating_margins": operating_margins,
        "tax_rate": tax_rate,
        "total_debt": total_debt,
        "total_cash": total_cash,
        "net_debt": net_debt,
        "risk_free_rate": risk_free_rate,
        "mrp": mrp,
        "da_avg_margin": da_avg_margin,
        "capex_avg_margin": capex_avg_margin,
        "nwc_avg_margin": nwc_avg_margin
    }
