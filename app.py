import streamlit as st
import pandas as pd
import matplotlib.pyplot as plt
import math

st.set_page_config(page_title="Bio‑Grout Advisor – Sabi Gold Mine", layout="wide")

# ========== FIXED CONSTANTS (hidden from user) ==========
SURFACE_TEMP_C = 25.0
GEOTHERMAL_GRADIENT = 30.0          # °C/km
INJECTION_EFFICIENCY = 0.9
SAFETY_FACTOR = 1.5
ROCK_ROUGHNESS = 1.5
GROUT_VISCOSITY_CP = 10.0
GROUT_VISCOSITY_PAS = GROUT_VISCOSITY_CP / 1000.0
MAX_PUMP_PRESSURE_MPA = 5.0
DEFAULT_CRACK_HEIGHT_M = 1.0

# Setting speeds (reference time at 25°C in minutes)
SPEEDS = {"slow": 60.0, "medium": 30.0, "fast": 10.0}

# Chemical recommendations
CHEM = {
    "slow": ("0.5 – 1.0", "0.25 – 0.5", "0.25 – 0.5"),
    "medium": ("1.0 – 1.5", "0.5 – 0.75", "0.5 – 0.75"),
    "fast": ("2.0 – 3.0", "1.0 – 1.5", "1.0 – 1.5"),
}

# ========== AUTHENTICATION ==========
def authenticate():
    if "authenticated" not in st.session_state:
        st.session_state.authenticated = False
    if not st.session_state.authenticated:
        with st.sidebar:
            st.markdown("### 🔐 Login")
            username = st.text_input("Username")
            password = st.text_input("Password", type="password")
            if st.button("Login"):
                if username == "alchitiza" and password == "alchitiza230902":
                    st.session_state.authenticated = True
                    st.rerun()
                else:
                    st.error("Invalid credentials")
        return False
    else:
        st.sidebar.success("Logged in")
        return True

# ========== CORE FUNCTIONS ==========
def rock_temperature(depth_m):
    return SURFACE_TEMP_C + GEOTHERMAL_GRADIENT * depth_m / 1000.0

def setting_time(temp_c, ref_min):
    Ea, R = 65000.0, 8.314
    T_ref, T = 298.15, temp_c + 273.15
    exponent = (Ea / R) * (1.0/T - 1.0/T_ref)
    return ref_min * math.exp(exponent)

def required_pressure(aperture_mm, distance_m, t_avail_s):
    w = aperture_mm / 1000.0
    if t_avail_s <= 0:
        return float('inf')
    return (12.0 * GROUT_VISCOSITY_PAS * distance_m**2 * ROCK_ROUGHNESS) / (t_avail_s * w**2) / 1e6  # MPa

def injection_time(aperture_mm, distance_m, pressure_mpa):
    w = aperture_mm / 1000.0
    volume_m3 = w * distance_m * DEFAULT_CRACK_HEIGHT_M * INJECTION_EFFICIENCY
    Q = (w**3 * pressure_mpa * 1e6) / (12.0 * GROUT_VISCOSITY_PAS * distance_m * ROCK_ROUGHNESS)
    if Q <= 0:
        return float('inf')
    return volume_m3 / Q / 60.0  # minutes

def grout_volume(aperture_mm, distance_m):
    w = aperture_mm / 1000.0
    return w * distance_m * DEFAULT_CRACK_HEIGHT_M * INJECTION_EFFICIENCY * 1000.0  # litres

def rmr_improvement(aperture_mm, current_rmr):
    if aperture_mm < 0.5:
        eff = 0.95
    elif aperture_mm < 1.5:
        eff = 0.80
    elif aperture_mm < 3.0:
        eff = 0.55
    else:
        eff = 0.25
    delta = int(eff * 23)
    post = min(current_rmr + delta, 85)
    return delta, post, eff

def rmr_class(rmr):
    if rmr >= 81: return "I – Very Good"
    if rmr >= 61: return "II – Good"
    if rmr >= 41: return "III – Fair"
    if rmr >= 21: return "IV – Poor"
    return "V – Very Poor"

# ========== MAIN APP ==========
def main():
    st.markdown("<h1 style='text-align: center;'>🪨 Bio‑Grout Injection Advisor</h1>", unsafe_allow_html=True)
    st.markdown("<h4 style='text-align: center;'>Sabi Gold Mine – MICP Competency Restoration Tool</h4>", unsafe_allow_html=True)

    if not authenticate():
        st.info("Please log in using the sidebar.")
        return

    # ----- SIDEBAR INPUTS (ONLY WHAT USER SHOULD SEE) -----
    with st.sidebar:
        st.header("1. Site Parameters")
        depth = st.number_input("Depth from surface (m)", min_value=0, max_value=2000, value=850, step=10)
        speed = st.selectbox("Desired setting speed", list(SPEEDS.keys()), index=1)
        current_rmr = st.number_input("Current Rock Mass Rating (RMR)", min_value=0, max_value=100, value=43, step=1)

        st.markdown("---")
        st.header("2. Crack Data (max 3 cracks)")
        n_cracks = st.number_input("Number of cracks", min_value=1, max_value=3, value=3, step=1)
        cracks = []
        for i in range(n_cracks):
            st.markdown(f"**Crack #{i+1}**")
            col1, col2 = st.columns(2)
            with col1:
                apt = st.number_input(f"Aperture (mm)", min_value=0.2, max_value=5.0, value=1.2, step=0.1, key=f"apt_{i}")
            with col2:
                dist = st.number_input(f"Distance (m)", min_value=0.5, max_value=15.0, value=3.4, step=0.5, key=f"dist_{i}")
            cracks.append({"id": i+1, "aperture": apt, "distance": dist})

        run = st.button("🚀 Run Simulation", type="primary", use_container_width=True)

    if not run:
        st.info("👈 Enter parameters and click **Run Simulation**.")
        return

    # ----- CALCULATIONS -----
    T = rock_temperature(depth)
    ref_min = SPEEDS[speed]
    t_set_min = setting_time(T, ref_min)
    t_avail_s = t_set_min * 60 / SAFETY_FACTOR
    t_avail_min = t_avail_s / 60.0

    # Required pressure for each crack if injected alone
    for c in cracks:
        c["p_req"] = required_pressure(c["aperture"], c["distance"], t_avail_s)

    # Use the maximum required pressure as the actual injection pressure
    actual_pressure = max(c["p_req"] for c in cracks)

    # Compute actual injection times and volumes
    total_time_min = 0.0
    total_volume = 0.0
    for c in cracks:
        c["time_min"] = injection_time(c["aperture"], c["distance"], actual_pressure)
        c["volume_l"] = grout_volume(c["aperture"], c["distance"])
        total_time_min += c["time_min"]
        total_volume += c["volume_l"]

    # Feasibility checks
    pressure_ok = actual_pressure <= MAX_PUMP_PRESSURE_MPA
    time_ok = total_time_min <= t_avail_min
    feasible = pressure_ok and time_ok

    # RMR improvement (use first crack as dominant)
    gain, post_rmr, eff = rmr_improvement(cracks[0]["aperture"], current_rmr)

    # ----- DISPLAY RESULTS -----
    st.subheader("📋 Injection Parameters per Crack")
    df = pd.DataFrame([
        {
            "Crack": c["id"],
            "Aperture (mm)": c["aperture"],
            "Distance (m)": c["distance"],
            "Required Pressure (MPa)": round(c["p_req"], 2),
            "Volume (L)": round(c["volume_l"], 1),
            "Injection Time (min)": round(c["time_min"], 2),
            "Pressure OK": "✓" if c["p_req"] <= MAX_PUMP_PRESSURE_MPA else "✗"
        }
        for c in cracks
    ])
    st.dataframe(df, use_container_width=True)

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Total Grout Volume", f"{total_volume:.1f} L")
    col2.metric("Total Sequential Time", f"{total_time_min:.2f} min")
    col3.metric("Available Injection Window", f"{t_avail_min:.2f} min")
    col4.metric("Overall Feasible", "✅ YES" if feasible else "❌ NO")

    if not pressure_ok:
        st.warning(f"⚠️ Required pressure {actual_pressure:.2f} MPa exceeds pump limit (5 MPa). Consider larger apertures or shorter distances.")
    if not time_ok:
        st.info(f"💡 Total injection time exceeds window. Use **multiple boreholes** in parallel.")

    # Chemical recommendations
    st.subheader("🧪 Recommended Chemical Concentrations")
    od, urea, ca = CHEM[speed]
    cola, colb, colc = st.columns(3)
    cola.metric("Bacterial OD600", od)
    colb.metric("Urea (M)", urea)
    colc.metric("CaCl₂ (M)", ca)

    # RMR improvement
    st.subheader("📈 Rock Mass Rating Improvement")
    colr1, colr2, colr3 = st.columns(3)
    colr1.metric("Current RMR", f"{current_rmr} ({rmr_class(current_rmr)})")
    colr2.metric("Sealing Effectiveness", f"{eff*100:.0f}%")
    colr3.metric("Post‑treatment RMR", f"{post_rmr} ({rmr_class(post_rmr)})")
    st.progress(eff, text="Estimated crack filling")

    # ----- THREE ORIGINAL GRAPHS -----
    st.subheader("📊 Model Analysis Graphs")

    # Graph 1: Pressure vs Aperture (fixed distance = 3.4 m)
    apertures_test = [0.5, 1.0, 1.5, 2.0, 2.5, 3.0]
    pressures_test = [required_pressure(a, 3.4, t_avail_s) for a in apertures_test]
    fig1, ax1 = plt.subplots()
    ax1.plot(apertures_test, pressures_test, 'bo-', linewidth=2)
    ax1.axhline(y=MAX_PUMP_PRESSURE_MPA, color='r', linestyle='--', label=f'Pump limit = {MAX_PUMP_PRESSURE_MPA} MPa')
    ax1.set_xlabel('Crack Aperture (mm)')
    ax1.set_ylabel('Required Pressure (MPa)')
    ax1.set_title(f'Pressure vs Aperture (Distance = 3.4 m, Window = {t_avail_min:.2f} min)')
    ax1.grid(True, alpha=0.3)
    ax1.legend()
    st.pyplot(fig1)

    # Graph 2: Setting Time vs Depth for chosen speed
    depths = list(range(0, 1100, 100))
    temps = [rock_temperature(d) for d in depths]
    set_times = [setting_time(t, ref_min) for t in temps]
    fig2, ax2 = plt.subplots()
    ax2.plot(depths, set_times, 'b-', linewidth=2)
    ax2.set_xlabel('Depth (m)')
    ax2.set_ylabel('Setting Time (min)')
    ax2.set_title(f'Setting Time vs Depth ({speed.upper()} speed)')
    ax2.grid(True, alpha=0.3)
    st.pyplot(fig2)

    # Graph 3: Feasibility Bar Chart for all three speeds at the current depth
    speeds_list = ["slow", "medium", "fast"]
    windows_s = []
    totals_s = []
    for sp in speeds_list:
        t_set_sp = setting_time(T, SPEEDS[sp])
        win_s = t_set_sp * 60 / SAFETY_FACTOR
        windows_s.append(win_s)
        # Compute total injection time for that speed
        p_sp = max(required_pressure(c["aperture"], c["distance"], win_s) for c in cracks)
        tot = sum(injection_time(c["aperture"], c["distance"], p_sp) for c in cracks)
        totals_s.append(tot * 60)  # convert to seconds for bar chart
    x = range(len(speeds_list))
    fig3, ax3 = plt.subplots(figsize=(8,4))
    ax3.bar(x, windows_s, width=0.4, label='Available Window (s)', align='center', color='#4b8c9f')
    ax3.bar([i+0.4 for i in x], totals_s, width=0.4, label='Total Injection Time (s)', align='center', color='#d96c2b')
    ax3.set_xticks([i+0.2 for i in x])
    ax3.set_xticklabels([s.capitalize() for s in speeds_list])
    ax3.set_ylabel('Time (seconds)')
    ax3.set_title(f'Feasibility at {depth} m Depth')
    ax3.legend()
    st.pyplot(fig3)

    if feasible:
        st.success("✅ Simulation is feasible. You may proceed with the treatment plan.")
        st.balloons()
    else:
        st.warning("❌ Not feasible. Try a slower setting speed or reduce the number/width of cracks.")

if __name__ == "__main__":
    main()