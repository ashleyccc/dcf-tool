import numpy as np
import pandas as pd

def calculate_wacc(cost_of_equity, cost_of_debt, tax_rate, weight_equity, weight_debt):
    return (cost_of_equity * weight_equity) + (cost_of_debt * weight_debt * (1 - tax_rate))

def calculate_cost_of_equity(risk_free_rate, beta, market_risk_premium):
    return risk_free_rate + (beta * market_risk_premium)

def project_fcff(current_revenue, operating_margin, tax_rate, da_margin, capex_margin, nwc_margin, growth_rates, years=5):
    """
    Project Unlevered Free Cash Flow to Firm (FCFF).
    Explicit: FCFF = EBIT*(1 - t) + D&A - CapEx - Change in NWC
    """
    revenues = []
    fcffs = []
    
    rev = current_revenue
    for i in range(years):
        # Use specific growth rate for the year if provided, otherwise the last one
        g = growth_rates[i] if i < len(growth_rates) else growth_rates[-1]
        
        prev_rev = rev
        rev = rev * (1 + g)
        revenues.append(rev)
        
        ebit = rev * operating_margin
        nopat = ebit * (1 - tax_rate)
        
        da = rev * da_margin
        capex = rev * capex_margin
        
        # Change in NWC is typically a percentage of the *change* in revenue
        # For simplicity in this model, we project NWC as a % of revenue.
        # Change in NWC = NWC(t) - NWC(t-1)
        current_nwc = rev * nwc_margin
        prev_nwc = prev_rev * nwc_margin
        change_nwc = current_nwc - prev_nwc
        
        fcff = nopat + da - capex - change_nwc
        fcffs.append(fcff)
        
    return revenues, fcffs

def calculate_terminal_value(final_fcff, terminal_growth_rate, wacc):
    """
    Perpetuity Growth Method.
    Terminal Value = FCF_{t+1} / (WACC - g)
    Where FCF_{t+1} is a normalized steady-state cash flow.
    """
    if wacc <= terminal_growth_rate:
        raise ValueError(f"WACC ({wacc*100:.1f}%) must be greater than Perpetuity Growth Rate ({terminal_growth_rate*100:.1f}%) to calculate Terminal Value.")
        
    # Steady state FCFF for year 6
    steady_state_fcff = final_fcff * (1 + terminal_growth_rate)
    
    return steady_state_fcff / (wacc - terminal_growth_rate)

def calculate_present_value(cash_flows, discount_rate):
    pv = 0
    discount_factors = []
    for i, cf in enumerate(cash_flows):
        factor = (1 + discount_rate) ** (i + 1)
        discount_factors.append(factor)
        pv += cf / factor
    return pv, discount_factors

def run_dcf(inputs):
    """
    Main DCF execution logic with explicit checks for WACC > Growth.
    """
    wacc = inputs.get('wacc')
    terminal_growth_rate = inputs.get('terminal_growth_rate')
    
    if wacc <= terminal_growth_rate:
        raise ValueError(f"WACC ({wacc*100:.1f}%) must be strictly greater than the Terminal Growth Rate ({terminal_growth_rate*100:.1f}%).")
    
    # Project cash flows
    revs, fcffs = project_fcff(
        current_revenue=inputs['current_revenue'],
        operating_margin=inputs['operating_margin'],
        tax_rate=inputs['tax_rate'],
        da_margin=inputs.get('da_margin', 0.05),
        capex_margin=inputs.get('capex_margin', 0.08),
        nwc_margin=inputs.get('nwc_margin', 0.02),
        growth_rates=inputs['growth_rates'],
        years=5
    )
    
    # Check for negative cash flow warnings
    negative_years = sum(1 for f in fcffs if f < 0)
    warning_msg = None
    if negative_years > 0:
        warning_msg = f"Warning: {negative_years} year(s) of negative Free Cash Flow projected. Ensure sufficient liquidity."

    # Present value of forecasted FCFF
    pv_fcff, discount_factors = calculate_present_value(fcffs, wacc)
    
    # Terminal Value
    tv = calculate_terminal_value(fcffs[-1], terminal_growth_rate, wacc)
    pv_tv = tv / ((1 + wacc) ** 5)
    
    # Enterprise Value
    enterprise_value = pv_fcff + pv_tv
    
    # Equity Value bridge
    equity_value = enterprise_value - inputs.get('net_debt', 0)
    
    # Intrinsic Value Per Share
    shares = inputs.get('shares_outstanding', 1)
    intrinsic_value_per_share = equity_value / shares if shares > 0 else 0
    
    return {
        "revenue_projections": revs,
        "fcff_projections": fcffs,
        "pv_fcff": pv_fcff,
        "terminal_value": tv,
        "pv_tv": pv_tv,
        "enterprise_value": enterprise_value,
        "equity_value": equity_value,
        "intrinsic_value_per_share": intrinsic_value_per_share
    }

def generate_sensitivity_table(base_inputs, wacc_range, tg_range):
    """
    Generate a grid of Intrinsic Values varying WACC and Terminal Growth Rate.
    """
    results = []
    for w in wacc_range:
        row = {}
        for tg in tg_range:
            inputs = base_inputs.copy()
            inputs['wacc'] = w
            inputs['terminal_growth_rate'] = tg
            res = run_dcf(inputs)
            row[f"{tg*100:.1f}%"] = res.get('intrinsic_value_per_share', 0)
        
        row['WACC'] = f"{w*100:.1f}%"
        results.append(row)
        
    df = pd.DataFrame(results)
    if not df.empty:
        df = df.set_index('WACC')
    return df
