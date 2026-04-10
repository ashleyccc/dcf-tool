import streamlit as st
import pandas as pd
import numpy as np
import plotly.express as px
import plotly.graph_objects as go
from data import get_company_data
from dcf_model import run_dcf, generate_sensitivity_table

st.set_page_config(page_title="DCF Valuation Tool", layout="wide")

st.title("Discounted Cash Flow (DCF) Valuation Wizard")
st.markdown("Enter a stock ticker to pull historical data using *yfinance* and calculate its intrinsic value based on your assumptions. Ideal for exploring high-growth narratives like **NVDA** or **TSLA**.")

st.info("**Disclaimer:** This tool is for educational and informational purposes only. The analyses are AI-simulated perspectives generated with the assistance of **Antigravity** and should not be used as the basis for any professional investment decisions.", icon="ℹ️")

# Sidebar for Ticker Input
st.sidebar.header("1. Data Retrieval")
ticker = st.sidebar.text_input("Enter Stock Ticker (e.g. NVDA, AAPL)", value="NVDA").upper()
fetch_button = st.sidebar.button("Fetch Financial Data")

if "company_data" not in st.session_state:
    st.session_state.company_data = None

if fetch_button and ticker:
    with st.spinner(f"Fetching data for {ticker}..."):
        try:
            st.session_state.company_data = get_company_data(ticker)
        except Exception as e:
            st.error(f"Error fetching data for {ticker}. The ticker might be invalid or yfinance is rate limiting.")

if st.session_state.company_data:
    data = st.session_state.company_data
    
    st.sidebar.success(f"Successfully loaded data for {data['long_name']}")
    
    # Pre-populate defaults
    rev_ttm_b = data['revenue_ttm'] / 1e9 if data['revenue_ttm'] else 0.0
    default_margin = data['operating_margins'] if data['operating_margins'] else (data['ebitda_margins'] if data['ebitda_margins'] else 0.2)
    default_margin = max(0.0, min(1.0, float(default_margin))) # bound between 0 and 1
    
    st.sidebar.header("2. Revenue & Margin Scenarios")
    current_revenue = st.sidebar.number_input("Current Revenue (Billions $)", value=float(rev_ttm_b), min_value=0.0, key=f"rev_{ticker}") * 1e9
    
    st.sidebar.markdown('**Scenario Probabilities** *(Must sum to 100%)*')
    prob_col1, prob_col2, prob_col3 = st.sidebar.columns(3)
    p_base = prob_col1.number_input("Base (%)", min_value=0, max_value=100, value=60, key=f"p1_{ticker}")
    p_bull = prob_col2.number_input("Bull (%)", min_value=0, max_value=100, value=20, key=f"p2_{ticker}")
    p_bear = prob_col3.number_input("Bear (%)", min_value=0, max_value=100, value=20, key=f"p3_{ticker}")
    
    if (p_base + p_bull + p_bear) != 100:
        st.sidebar.error("⚠️ Probabilities must sum exactly to 100%.")
        
    st.sidebar.markdown('**Scenario Assumptions**')
    sc1, sc2, sc3 = st.sidebar.columns(3)
    
    with sc1:
        st.markdown("**Base Case**")
        g_base = st.number_input("Growth (%)", value=15.0, key=f"gb_{ticker}") / 100.0
        m_base = st.number_input("Margin (%)", value=float(default_margin*100), key=f"mb_{ticker}") / 100.0
    with sc2:
        st.markdown("**Bull Case**")
        g_bull = st.number_input("Growth (%)", value=20.0, key=f"gbu_{ticker}") / 100.0
        m_bull = st.number_input("Margin (%)", value=float(min(1.0, default_margin*100 + 5)), key=f"mbu_{ticker}") / 100.0
    with sc3:
        st.markdown("**Bear Case**")
        g_bear = st.number_input("Growth (%)", value=5.0, key=f"gbe_{ticker}") / 100.0
        m_bear = st.number_input("Margin (%)", value=float(max(0.0, default_margin*100 - 5)), key=f"mbe_{ticker}") / 100.0
    tax_rate = st.sidebar.slider("Effective Tax Rate", min_value=0.0, max_value=0.5, value=float(data['tax_rate']), step=0.01, key=f"tax_{ticker}")
    
    st.sidebar.header("3. Unlevered FCF Assumptions")
    st.sidebar.markdown("*Inputs expressed as a % of Revenue*")
    da_margin = st.sidebar.slider("D&A Margin", min_value=0.0, max_value=0.30, value=float(data.get('da_avg_margin', 0.05)), step=0.005, key=f"da_{ticker}", help="**Depreciation & Amortization**: Non-cash expenses representing the wearing out of tangible and intangible assets over time.")
    capex_margin = st.sidebar.slider("CapEx Margin", min_value=0.0, max_value=0.50, value=float(data.get('capex_avg_margin', 0.08)), step=0.005, key=f"capex_{ticker}", help="**Capital Expenditures**: The money the company spends to buy, maintain, or improve its fixed assets, such as buildings or equipment.")
    nwc_margin = st.sidebar.slider("Change in NWC Margin", min_value=-0.10, max_value=0.20, value=float(data.get('nwc_avg_margin', 0.02)), step=0.005, key=f"nwc_{ticker}", help="**Net Working Capital**: The capital required to fund day-to-day operations. An increase requires cash outflows.")
    
    st.sidebar.header("4. CAPM WACC Builder")
    st.sidebar.markdown("*Calculates Discount Rate dynamically*")
    
    # CAPM Inputs
    erp = st.sidebar.slider("Equity Risk Premium", min_value=0.02, max_value=0.10, value=0.055, step=0.005, key=f"erp_{ticker}", help="**ERP**: The extra return that investors demand above the risk-free rate to invest in the stock market.")
    cost_of_debt = st.sidebar.slider("Cost of Debt", min_value=0.01, max_value=0.15, value=0.050, step=0.005, key=f"cod_{ticker}", help="The effective interest rate the company pays on its borrowings.")
    
    weight_equity = st.sidebar.slider("Weight of Equity (%)", min_value=0.0, max_value=1.0, value=0.80, step=0.05, key=f"we_{ticker}")
    weight_debt = 1.0 - weight_equity  # Auto-calculate
    st.sidebar.markdown(f"**Weight of Debt**: `{weight_debt*100:.1f}%`")
    
    # Calculate Real-Time WACC
    rfr = data.get('risk_free_rate', 0.042)
    beta_val = data.get('beta', 1.2)
    
    from dcf_model import calculate_cost_of_equity, calculate_wacc
    cost_of_equity = calculate_cost_of_equity(rfr, beta_val, erp)
    wacc = calculate_wacc(cost_of_equity, cost_of_debt, tax_rate, weight_equity, weight_debt)
    
    # Display the math to the user
    st.sidebar.markdown("---")
    st.sidebar.markdown(f"**Cost of Equity**: `{cost_of_equity*100:.2f}%`  \n*(RFR {rfr*100:.1f}% + Beta {beta_val:.2f} * ERP {erp*100:.1f}%)*")
    st.sidebar.markdown(f"## **Resulting WACC**: `{wacc*100:.2f}%`")
    with st.sidebar.expander("ℹ️ What is WACC?", expanded=False):
        st.write("**Weighted Average Cost of Capital (WACC)**: The minimum return required by investors and lenders. It acts as the 'discount rate' to bring future cash returns down to their present value. A higher WACC means a lower present value.")
    st.sidebar.markdown("---")
    
    st.sidebar.header("5. Terminal Growth")
    terminal_growth_rate = st.sidebar.slider("Terminal Growth Rate", min_value=0.0, max_value=0.03, value=0.025, step=0.001, help="The constant rate at which the company is expected to grow forever after the initial 5-year forecast. Usually bound by long-term GDP growth. Must be < WACC.", key=f"tg_{ticker}")
    
    if wacc <= terminal_growth_rate:
        st.sidebar.error(f"⚠️ WACC ({wacc*100:.1f}%) must be greater than Terminal Growth.")
    
    # Basic Display of Data
    st.subheader(f"Baseline Data: {data['long_name']} ({ticker})")
    col1, col2, col3, col4 = st.columns(4)
    cp = data.get('current_price', 0)
    so = data.get('shares_outstanding', 0)
    nd = data.get('net_debt', 0)
    beta = data.get('beta', 1.0)
    col1.metric("Current Price", f"${cp:.2f}" if cp else "N/A", help="Current stock price in the open market.")
    col2.metric("Shares Out", f"{so / 1e9:.2f}B" if so else "N/A", help="Shares Outstanding: The total number of shares of a company's stock currently held by all its shareholders.")
    col3.metric("Net Debt", f"${nd / 1e9:.2f}B" if isinstance(nd, (int, float)) else "0.00B", help="Total debt minus cash and cash equivalents. A measure of true debt burden.")
    col4.metric("Beta", f"{beta:.2f}" if beta else "N/A", help="A measure of the stock's volatility compared to the overall market (Beta > 1 = more volatile, Beta < 1 = less volatile).")

    # Build Base Inputs
    base_inputs = {
        'current_revenue': current_revenue,
        'tax_rate': tax_rate,
        'da_margin': da_margin,
        'capex_margin': capex_margin,
        'nwc_margin': nwc_margin,
        'terminal_growth_rate': terminal_growth_rate,
        'wacc': wacc,
        'net_debt': nd if isinstance(nd, (int, float)) else 0,
        'shares_outstanding': so if so else 1
    }
    
    # Calculate Button
    calc_disabled = (wacc <= terminal_growth_rate) or ((p_base + p_bull + p_bear) != 100)
    if st.button("Calculate Probability-Weighted Intrinsic Value", type="primary", disabled=calc_disabled):
        with st.spinner("Running Multi-Scenario DCF Model..."):
            
            scenarios = [
                {'name': 'Base Case', 'prob': p_base/100.0, 'growth': g_base, 'margin': m_base},
                {'name': 'Bull Case', 'prob': p_bull/100.0, 'growth': g_bull, 'margin': m_bull},
                {'name': 'Bear Case', 'prob': p_bear/100.0, 'growth': g_bear, 'margin': m_bear}
            ]
            
            weighted_iv = 0.0
            results_dict = {}
            
            try:
                for sc in scenarios:
                    sc_inputs = base_inputs.copy()
                    sc_inputs['growth_rates'] = [sc['growth']] * 5
                    sc_inputs['operating_margin'] = sc['margin']
                    
                    res = run_dcf(sc_inputs)
                    results_dict[sc['name']] = res
                    weighted_iv += res['intrinsic_value_per_share'] * sc['prob']
                    
            except ValueError as ve:
                st.error(str(ve))
                st.stop()
            
            st.divider()
            st.header("Valuation Output")
            
            cp = data['current_price'] or 0
            diff = (weighted_iv - cp) / cp if (cp and cp > 0) else 0
            
            st.subheader("Probability-Weighted Intrinsic Value")
            vc1, vc2, vc3 = st.columns(3)
            vc1.metric("Weighted Intrinsic Value", f"${weighted_iv:.2f}")
            vc2.metric("Current Market Price", f"${cp:.2f}")
            vc3.metric("Upside / (Downside)", f"{diff:.1%}", delta=f"{diff:.1%}", delta_color="normal" if diff > 0 else "inverse")
            
            # Scenario Breakdown
            st.markdown("### Scenario Breakdown")
            sc_cols = st.columns(3)
            for idx, sc in enumerate(scenarios):
                res = results_dict[sc['name']]
                sc_iv = res['intrinsic_value_per_share']
                sc_cols[idx].metric(f"{sc['name']} ({sc['prob']*100:.0f}%)", f"${sc_iv:.2f}")
            
            st.divider()
            
            # Use Base Case for the detailed projections table
            base_results = results_dict['Base Case']
            if base_results.get('warning_msg'):
                st.warning(f"Base Case: {base_results['warning_msg']}")
            
            st.subheader("Base Case Free Cash Flow Projections")
            st.markdown("*FCFF = NOPAT + D&A - CapEx - Change in NWC*")
            with st.expander("🤔 What do these terms mean?"):
                st.markdown("""
                * **FCFF (Free Cash Flow to the Firm):** The cash generated by the company's operations that is freely available to all investors (both debt and equity holders). 
                * **NOPAT (Net Operating Profit After Tax):** The company's potential cash earnings if it had absolutely no debt.
                * **D&A (Depreciation & Amortization):** Added back because it's an accounting expense that doesn't actually cost the company literal cash.
                * **CapEx (Capital Expenditures):** Subtracted because purchasing physical or long-term assets uses up cash.
                * **Δ NWC (Change in Net Working Capital):** Subtracted because increasing short-term operating assets (like inventory) ties up cash.
                """)
            
            # Reconstruct the bridge for transparency in the UI
            revs = base_results['revenue_projections']
            nopats = [r * m_base * (1 - tax_rate) for r in revs]
            das = [r * da_margin for r in revs]
            capexs = [r * capex_margin for r in revs]
            
            nwcs = []
            prev_rev = current_revenue
            for r in revs:
                nwc_change = (r * nwc_margin) - (prev_rev * nwc_margin)
                nwcs.append(nwc_change)
                prev_rev = r
                
            df_proj = pd.DataFrame({
                'Year': [f"Year {i+1}" for i in range(5)],
                'Revenue ($B)': [r / 1e9 for r in revs],
                'NOPAT ($B)': [n / 1e9 for n in nopats],
                '+ D&A ($B)': [d / 1e9 for d in das],
                '- CapEx ($B)': [c / 1e9 for c in capexs],
                '- Δ NWC ($B)': [nwc / 1e9 for nwc in nwcs],
                '= FCFF ($B)': [f / 1e9 for f in base_results['fcff_projections']]
            })
            
            st.dataframe(df_proj.set_index('Year').style.format("${:,.2f}B"))
            
            # Plotly Bar Chart
            fig = px.bar(df_proj, x='Year', y='= FCFF ($B)', title="Base Case: Projected Free Cash Flow (FCFF)",
                         labels={'= FCFF ($B)': 'Billions USD'}, text_auto=".1f")
            fig.update_traces(marker_color='royalblue')
            st.plotly_chart(fig, use_container_width=True)
            
            # Display Base Terminal Value Calculation Details
            st.subheader("Base Case Terminal Value (Perpetuity Growth Method)")
            st.markdown(f"**Steady-State FCFF (Year 6)**: `${(base_results['fcff_projections'][-1] * (1 + terminal_growth_rate))/1e9:,.2f}B`")
            st.markdown(f"**Terminal Value**: `${base_results['terminal_value'] / 1e9:,.2f}B`")
            st.markdown(f"**Present Value of Terminal Value**: `${base_results['pv_tv'] / 1e9:,.2f}B`")
            with st.expander("💸 What is Terminal Value?"):
                st.markdown(f"""
                **Terminal Value** represents the value of all cash flows that occur *after* the initial 5-year forecast period. In most DCF models, this accounts for a large majority of the company's total worth!
                
                *Equation: (Year 5 FCFF * (1 + {terminal_growth_rate*100:.1f}%)) / ({wacc*100:.1f}% - {terminal_growth_rate*100:.1f}%)*
                """)
            
            st.subheader("Base Case Sensitivity Analysis Heatmap")
            st.markdown("Shows Intrinsic Value output based on varying **WACC** and **Terminal Growth Rate**.")
            
            wacc_range = [wacc - 0.02, wacc - 0.01, wacc, wacc + 0.01, wacc + 0.02]
            tg_range = [terminal_growth_rate - 0.01, terminal_growth_rate - 0.005, 
                        terminal_growth_rate, terminal_growth_rate + 0.005, terminal_growth_rate + 0.01]
            
            # Ensure values are valid
            wacc_range = [max(0.01, w) for w in wacc_range]
            tg_range = [max(0.0, t) for t in tg_range]
            
            base_sens_inputs = base_inputs.copy()
            base_sens_inputs['growth_rates'] = [g_base] * 5
            base_sens_inputs['operating_margin'] = m_base
            df_sens = generate_sensitivity_table(base_sens_inputs, wacc_range, tg_range)
            
            if not df_sens.empty:
                # Format for Plotly Heatmap
                z_vals = df_sens.values
                x_vals = df_sens.columns.tolist()
                y_vals = df_sens.index.tolist()
                
                fig_heat = go.Figure(data=go.Heatmap(
                    z=z_vals,
                    x=x_vals,
                    y=y_vals,
                    colorscale='RdYlGn',
                    text=np.round(z_vals, 2),
                    texttemplate="$%{text}",
                    hoverinfo="skip"
                ))
                fig_heat.update_layout(
                    title="Intrinsic Value vs WACC and Term. Growth",
                    xaxis_title="Terminal Growth Rate",
                    yaxis_title="WACC"
                )
                st.plotly_chart(fig_heat, use_container_width=True)
            else:
                st.warning("Sensitivity table could not be generated with current assumptions.")
else:
    st.info("👈 Please enter a ticker and click 'Fetch Financial Data' in the sidebar to begin.")
