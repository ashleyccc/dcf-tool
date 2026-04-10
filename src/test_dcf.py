from dcf_model import run_dcf

inputs = {
    'current_revenue': 100e9,
    'operating_margin': 0.25,
    'tax_rate': 0.21,
    'reinvestment_rate': 0.20,
    'growth_rates': [0.15] * 5,
    'terminal_growth_rate': 0.025,
    'wacc': 0.10,
    'net_debt': 5e9,
    'shares_outstanding': 1e9
}

res = run_dcf(inputs)
print(f"Intrinsic Value per Share: ${res['intrinsic_value_per_share']:.2f}")
print("Test passed without errors!")
