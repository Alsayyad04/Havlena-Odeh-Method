import streamlit as st
import pandas as pd
import numpy as np
import plotly.graph_objects as go
import plotly.express as px
from scipy import stats
from io import BytesIO

# ---------------------------------------------------------
# Page setup
# ---------------------------------------------------------

st.set_page_config(
    page_title="Havlena–Odeh Material Balance",
    page_icon="🛢️",
    layout="wide",
)

st.title("🛢️ Havlena–Odeh Gas-Cap Material Balance")

st.markdown("""
**Student Names:** Mohammed Alsayyad , Saud Al Riyami, Anas Al Siyabi  
**Course:** PNGE4412 – Reservoir Engineering (HW2 – Question 2)

This dashboard utilizes the **General Material Balance Equation (MBE)** rearranged by
**Havlena & Odeh** for a **Gas-Cap Drive Reservoir**.
""")

with st.expander("📘 Theory & Equations (Click to expand)"):
    st.markdown("The linearized equation for a reservoir with a gas cap and rock/water compressibility is:")
    
    st.latex(r"F = N \big[ (E_o + E_{f,w}) + m (E_g + E_{f,w}) \big]")
    
    st.markdown("Rearranging into a straight-line form ($Y = b + aX$):")
    
    st.latex(r"\frac{F}{E_o + E_{f,w}} = N + (N m) \frac{E_g + E_{f,w}}{E_o + E_{f,w}}")
    
    st.markdown("""
    So the Havlena–Odeh plot is:

    * **Y-axis:** $Y = \dfrac{F}{E_o + E_{f,w}}$
    * **X-axis:** $X = \dfrac{E_g + E_{f,w}}{E_o + E_{f,w}}$
    * **Intercept:** $N$ (Original Oil In Place, STB)
    * **Slope:** $N m$ → $m = \dfrac{\text{slope}}{\text{intercept}}$
    * Gas-cap GIIP: $G = \dfrac{m N B_{oi}}{B_{gi}}$ (SCF)
    """)

st.markdown("---")

# ---------------------------------------------------------
# Helper: build Excel template
# ---------------------------------------------------------

@st.cache_data
def make_template_bytes():
    prod_template = pd.DataFrame({
        "p":  [2740.0, 2500.0, 2290.0],
        "Np": [0.00,   7.88,  18.42],     # MMSTB
        "Gp": [0.0, 5988.8, 15565.0],     # MMSCF
        "Bo": [1.404, 1.374, 1.349],      # rb/STB
        "Bg": [0.0009, 0.0010, 0.0011],   # rb/SCF
        "Rs": [650.0, 592.0, 545.0],      # SCF/STB
    })
    init_template = pd.DataFrame({
        "Parameter": ["pi", "Boi",  "Bgi",   "Rsi", "Swc", "Cw",      "Cf"],
        "Value":     [2740.0, 1.404, 0.0009, 650.0, 0.05,  3.0e-6,    4.0e-6],
    })
    out = BytesIO()
    with pd.ExcelWriter(out, engine="openpyxl") as writer:
        prod_template.to_excel(writer, index=False, sheet_name="production_data")
        init_template.to_excel(writer, index=False, sheet_name="initial_data")
    out.seek(0)
    return out.getvalue()

# ---------------------------------------------------------
# Sidebar: inputs & options
# ---------------------------------------------------------

st.sidebar.header("1. Data Input")

uploaded_file = st.sidebar.file_uploader(
    "Upload Excel (.xlsx)",
    type=["xlsx"],
    help="File must contain sheets 'production_data' and 'initial_data'."
)

st.sidebar.download_button(
    label="📥 Download Template",
    data=make_template_bytes(),
    file_name="Havlena_Odeh_Template.xlsx",
    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
)

st.sidebar.markdown("---")
st.sidebar.header("2. Settings")

bg_unit = st.sidebar.radio(
    "Bg units in input file:",
    options=["rb/SCF", "ft³/SCF"],
    index=0,
)

# ---------------------------------------------------------
# Main Logic
# ---------------------------------------------------------

if uploaded_file is None:
    st.info("👆 Please upload your production data Excel file to begin (or download the template).")
    st.stop()

# Read Data
try:
    prod_df = pd.read_excel(uploaded_file, sheet_name="production_data")
    init_df = pd.read_excel(uploaded_file, sheet_name="initial_data")
except Exception as e:
    st.error(f"Error reading Excel file: {e}")
    st.stop()

# Process Initial Params
try:
    init_params = init_df.set_index("Parameter")["Value"].to_dict()
    pi  = float(init_params["pi"])
    Boi = float(init_params["Boi"])
    Bgi = float(init_params["Bgi"])
    Rsi = float(init_params["Rsi"])
    Swc = float(init_params["Swc"])
    Cw  = float(init_params["Cw"])
    Cf  = float(init_params["Cf"])
except KeyError as e:
    st.error(f"Missing parameter in 'initial_data': {e}")
    st.stop()

# Display Input Data Summary
with st.expander("📋 View Input Data", expanded=False):
    c1, c2 = st.columns([2, 1])
    c1.write("**production_data**")
    c1.dataframe(prod_df, use_container_width=True)
    c2.write("**initial_data parameters**")
    c2.json(init_params)

# ---------------------------------------------------------
# Calculations
# ---------------------------------------------------------

df = prod_df.copy()

# Unit Conversion: Bg
if bg_unit == "ft³/SCF":
    df["Bg_res"] = df["Bg"] / 5.615
    Bgi_res = Bgi / 5.615
else:
    df["Bg_res"] = df["Bg"]
    Bgi_res = Bgi

# Unit Conversion: Volumes
df["Np_stb"] = df["Np"] * 1e6      # MMSTB → STB
df["Gp_scf"] = df["Gp"] * 1e6      # MMSCF → SCF

# 1. Produced GOR
df["Rp"] = np.where(df["Np_stb"] > 0, df["Gp_scf"] / df["Np_stb"], 0.0)

# 2. Underground Withdrawal (F)
# F = Np [ Bo + (Rp - Rs) Bg ]
df["F"] = df["Np_stb"] * (df["Bo"] + (df["Rp"] - df["Rs"]) * df["Bg_res"])

# 3. Expansion Terms
# Oil: Eo = (Bo - Boi) + (Rsi - Rs) Bg
df["Eo"] = (df["Bo"] - Boi) + (Rsi - df["Rs"]) * df["Bg_res"]

# Gas Cap: Eg = Boi (Bg/Bgi - 1)
df["Eg"] = Boi * (df["Bg_res"] / Bgi_res - 1.0)

# Rock/Water: Efw = Boi *[(Swc*Cw + Cf)/(1-Swc)]*(pi - p)
coef_efw = Boi * (Swc * Cw + Cf) / (1.0 - Swc)
df["Efw"] = coef_efw * (pi - df["p"])

# 4. Havlena-Odeh Plotting Variables
# Y = F / (Eo + Efw)
# X = (Eg + Efw) / (Eo + Efw)
denominator = df["Eo"] + df["Efw"]
denominator = denominator.replace(0, np.nan)   # avoid division by zero

df["X"] = (df["Eg"] + df["Efw"]) / denominator
df["Y"] = df["F"] / denominator

# Filter for regression (Np>0 and finite X,Y)
df_valid = df[(df["Np_stb"] > 0) & (df["X"].notna()) & (df["Y"].notna())].reset_index(drop=True)

if df_valid.empty:
    st.error("Not enough valid data points for calculation (Np>0 and finite X,Y).")
    st.stop()

# ---------------------------------------------------------
# Regression Interactive Section
# ---------------------------------------------------------

st.subheader("1. Straight-Line Regression Analysis")

col_sel, col_plot = st.columns([1, 2])

with col_sel:
    st.markdown("**Select Regression Range**")
    st.markdown("Use the slider to choose which points to include in the straight-line fit.")

    start_idx, end_idx = st.slider(
        "Data Points Range (in filtered data)",
        min_value=0,
        max_value=len(df_valid) - 1,
        value=(0, len(df_valid) - 1),
    )

    df_reg = df_valid.iloc[start_idx:end_idx + 1]

    if len(df_reg) < 2:
        st.warning("Select at least 2 points for regression.")
        st.stop()

    # Perform Regression: Y = intercept + slope * X
    slope, intercept, r_value, _, _ = stats.linregress(df_reg["X"], df_reg["Y"])

    # Calculate Parameters
    N_stb = intercept                 # STB
    m = slope / intercept if intercept != 0 else np.nan
    G_scf = m * N_stb * Boi / Bgi_res if np.isfinite(m) else np.nan

    # Display Metrics
    st.markdown("### Results")
    st.metric("OOIP (N)", f"{N_stb/1e6:,.2f} MMSTB")
    st.metric("Gas-Cap Ratio (m)", f"{m:.3f}")
    st.metric("Gas In Place (G)", f"{G_scf/1e6:,.2f} MMSCF")
    st.metric("Correlation (R²)", f"{r_value**2:.4f}")

with col_plot:
    # Build Plotly Chart
    x_line = np.linspace(df_valid["X"].min(), df_valid["X"].max(), 100)
    y_line = intercept + slope * x_line

    fig = go.Figure()

    # All valid points
    fig.add_trace(go.Scatter(
        x=df_valid["X"], y=df_valid["Y"],
        mode="markers", name="Valid data (not used)",
        marker=dict(color="lightgrey", size=8, opacity=0.5)
    ))

    # Selected points
    fig.add_trace(go.Scatter(
        x=df_reg["X"], y=df_reg["Y"],
        mode="markers", name="Selected for regression",
        marker=dict(color="#FF4B4B", size=10, symbol="circle")
    ))

    # Regression line
    fig.add_trace(go.Scatter(
        x=x_line, y=y_line,
        mode="lines", name=f"Fit (R²={r_value**2:.3f})",
        line=dict(color="#1F77B4", dash="dash")
    ))

    fig.update_layout(
        title="Havlena–Odeh Plot",
        xaxis_title="(Eg + Efw) / (Eo + Efw)",
        yaxis_title="F / (Eo + Efw) [STB]",
        legend=dict(x=0.02, y=0.98),
        margin=dict(l=20, r=20, t=40, b=20),
        height=500,
        template="plotly_white",
    )
    st.plotly_chart(fig, use_container_width=True)

# ---------------------------------------------------------
# Diagnostics
# ---------------------------------------------------------

st.subheader("2. Diagnostic Plots")

d1, d2 = st.columns(2)

with d1:
    fig_p = px.line(
        df, x="Np", y="p", markers=True,
        title="Reservoir Pressure vs Np",
        labels={"Np": "Np (MMSTB)", "p": "p (psia)"}
    )
    fig_p.update_layout(template="plotly_white")
    st.plotly_chart(fig_p, use_container_width=True)

with d2:
    fig_rp = px.line(
        df, x="Np", y="Rp", markers=True,
        title="Produced GOR vs Np",
        labels={"Np": "Np (MMSTB)", "Rp": "Rp (SCF/STB)"}
    )
    fig_rp.update_layout(template="plotly_white")
    st.plotly_chart(fig_rp, use_container_width=True)

with st.expander("📥 Download Calculated Data"):
    st.dataframe(df)
    csv = df.to_csv(index=False).encode("utf-8")
    st.download_button(
        "Download CSV",
        csv,
        "MBE_Calculations.csv",
        "text/csv"
    )

# ---------------------------------------------------------
# How to use (for your report)
# ---------------------------------------------------------

st.markdown("""
---
### 3. How to Use This Dashboard (for the written HW solution)

1. **Prepare the Excel file** with two sheets:
   * Sheet **`production_data`** with columns: `p`, `Np`, `Gp`, `Bo`, `Bg`, `Rs`  
     - `p` in psia  
     - `Np` in MMSTB  
     - `Gp` in MMSCF  
     - `Bo` in rb/STB  
     - `Bg` in rb/SCF (or ft³/SCF)  
     - `Rs` in SCF/STB  

   * Sheet **`initial_data`** with columns `Parameter`, `Value`, including:  
     `pi`, `Boi`, `Bgi`, `Rsi`, `Swc`, `Cw`, `Cf`.

2. **Upload the Excel file** using the sidebar uploader, and select the correct **Bg units**.

3. The dashboard automatically computes:
   * Underground withdrawal **F**  
   * Expansion terms **Eo**, **Eg**, and rock/water expansion **Efw**  
   * Havlena–Odeh variables **X = (Eg + Efw)/(Eo + Efw)** and **Y = F/(Eo + Efw)**

4. In the **Straight-Line Regression** section, move the slider to select the pressure
   range that appears linear on the Havlena–Odeh plot.

5. From the straight-line fit:
   * The **intercept** gives **OOIP, N** (STB)  
   * The **slope/intercept** gives the gas-cap ratio **m**  
   * **G** is then computed as $G = m N B_{oi} / B_{gi}$ (SCF)

6. Use the **diagnostic plots** (`p vs Np`, `Rp vs Np`) to verify depletion behavior,
   and you can download the full calculated table as a CSV file for checking.

You can copy this explanation (with your own words) into your homework report, along
with screenshots of the dashboard and the final values of **N**, **m**, and **G**.
""")
