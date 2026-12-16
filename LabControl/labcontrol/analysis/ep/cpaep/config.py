# 由 LabControl/tools/sync_cpaep.py 從 LabLogViewer/app/analysis/yig_fitting/cpaep/config.py 複製，請勿直接修改。
"""All CPAEP thresholds, windows, seeds and run sizes in one place (spec §0.1).

Every number used to reach a PASS / WARN / FAIL / INCONCLUSIVE verdict lives
here so it can be reviewed and changed without touching the fitting code.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field, fields, replace

from .report_lang import BiDict

VERSION = "2.1.0"


@dataclass(frozen=True)
class CPAEPConfig:
    # ---- reproducibility -------------------------------------------------
    seed: int = 20251129

    # ---- §2 pre-processing ------------------------------------------------
    # How many Γ away from the dip counts as "far" for noise and delay.
    far_detuning_gamma: float = 5.0
    # Fraction of the span on each side used as wings when no Γ is known yet.
    wing_fraction: float = 0.15
    # Polynomial order of the wing baseline (only used without a reference).
    baseline_order: int = 2
    # Savitzky–Golay smoothing window (points, odd) for minimum finding / weights.
    smooth_points: int = 7
    # Traces within this many dB of the deepest dip are candidates for the
    # automatic EP-trace choice; the flattest bottom among them wins.
    select_window_db: float = 10.0

    # ---- §4 quartic analysis ---------------------------------------------
    window_k: tuple[float, ...] = (1.0, 1.5, 2.0, 3.0)
    reference_k: float = 2.0             # window used for bootstrap + main figures
    # "general": poles p = −iΓ ± s with s free (any CPA EP / RSM EP, [W] Eq. S49,
    # [B] Eq. 6).  "double": the spec's single double pole −iΓ (symmetric point only).
    pole_model: str = "general"
    zero_merge_ratio: float = 0.1        # complex check: |z2| < 0.1 Γ counts as merged
    # Systematic tolerance on n.  At very high SNR the statistical interval
    # shrinks to ±0.01 and any small model imperfection excludes 4 exactly;
    # an interval within n_tolerance of 4 still counts as "contains 4" and the
    # report says so explicitly.  Set 0 for the spec's literal rule.
    n_tolerance: float = 0.15
    # Sign convention of the VNA phase: "auto" picks S or conj(S) by the
    # complex fit of the analysed trace; "model" (e^{−iωt}) or "conjugate".
    phase_convention: str = "auto"
    pole_q_max: float = 0.8              # poles stay ≥ 0.2Γ below the real axis (no pole–zero cancellation)
    n_free_bounds: tuple[float, float] = (1.0, 8.0)
    multistart: int = 20                 # random starts per fit (≥ 20 per spec)
    multistart_agree: float = 0.05       # |Δn| that counts as "same solution"
    profile_n_grid: tuple[float, float, float] = (1.5, 6.0, 0.05)
    profile_delta_chi2: float = 3.84     # 95 % for one parameter
    # If χ²_red is far from 1 the raw Δχ² interval is over-confident.  When
    # True the profile threshold is multiplied by max(1, χ²_red) — a
    # conservative deviation from the spec's literal rule, reported in the
    # output.  Set False to apply 3.84 exactly.
    scale_profile_by_reduced_chi2: bool = True
    bootstrap: int = 1000
    complex_check: bool = True

    # §4.6 judgement thresholds
    aic_strong: float = 10.0
    aic_moderate: float = 4.0
    chi2_red_range: tuple[float, float] = (0.5, 2.0)
    runs_p_min: float = 0.05
    lag1_max: float = 0.3
    dynamic_range_db: float = 35.0
    window_decades_min: float = 1.0
    window_snr_min: float = 3.0
    floor_ratio_max: float = 1e-3

    # ---- §5 2-D map fit --------------------------------------------------
    map_max_points: int = 120_000        # decimate larger maps (complex points)
    map_window_gamma: float = 8.0        # keep |f − f1| ≤ this × Γ̂ around YIG 1
    map_bootstrap: int = 30              # 2-D residual bootstrap repeats
    map_g_max_kappa: float = 3.0         # g ∈ [0, 3 κ1]
    map_aic_pass: float = 10.0
    map_aic_scale_by_reduced_chi2: bool = True   # 2026-12-13: ΔAIC ÷ max(1, χ²_red) before the 10 threshold
    map_offnode_reading: bool = True             # 2026-12-13: LA won narrowly but φ2 sits near a node → off-node LR
    zero_im_ratio: float = 0.1           # |Im f_z| < 0.1 Γ_p
    pole_merge_ratio: float = 0.1        # |p1 − p2| < 0.1 Γ_p
    sqrt_range_kappa: float = 0.5        # |Δ21 − Δ*| < 0.5 κ1 for the α fit
    expected_geometry: str = "auto"      # "auto" | "LR" (CPAEP) | "LA" (RSMEP)
    sqrt_alpha: tuple[float, float] = (0.5, 0.1)   # target ± tolerance
    sqrt_aic_min: float = 4.0
    condition_sigma: float = 2.0         # |difference| / σ < 2

    # ---- §6 W-merging ----------------------------------------------------
    dip_prominence_db: float = 3.0
    merging_min_points: int = 4

    def to_dict(self) -> dict:
        return asdict(self)

    def with_changes(self, **changes) -> "CPAEPConfig":
        return replace(self, **changes)


# Short labels (Chinese / English) for the settings dialog and the report.  Anything not listed here is
# still editable; it just shows its field name.
LABELS = BiDict({
    "seed": ("亂數種子 seed", "Random seed"),
    "window_k": ("擬合窗口 k（|δ| ≤ k·Γ̂）", "Fit window k (|δ| ≤ k·Γ̂)"),
    "reference_k": ("主要窗口 k（bootstrap 與主圖）", "Main window k (bootstrap and main plot)"),
    "multistart": ("每次擬合的隨機起點數", "Random starts per fit"),
    "bootstrap": ("bootstrap 次數 B", "Bootstrap count B"),
    "dynamic_range_db": ("動態範圍門檻 (dB)", "Dynamic range threshold (dB)"),
    "chi2_red_range": ("約化 χ² 合理範圍", "Acceptable reduced χ² range"),
    "aic_strong": ("ΔAIC 強支持門檻", "ΔAIC strong-support threshold"),
    "aic_moderate": ("ΔAIC 中等支持門檻", "ΔAIC moderate-support threshold"),
    "floor_ratio_max": ("底噪佔比 F/B0 上限", "Upper limit of floor share F/B0"),
    "scale_profile_by_reduced_chi2": ("χ²_red>1 時放寬 profile 區間（保守）", "Widen the profile interval when χ²_red > 1 (cautious)"),
    "map_bootstrap": ("二維擬合 bootstrap 次數", "2D fit bootstrap count"),
    "map_max_points": ("二維擬合最多點數（超過則抽點）", "2D fit maximum points (thinned above)"),
    "map_window_gamma": ("二維擬合頻率窗口（× Γ̂）", "2D fit frequency window (× Γ̂)"),
    "dip_prominence_db": ("凹陷偵測最小深度 (dB)", "Minimum dip depth for detection (dB)"),
    "pole_model": ("§4 極點模型 general / double", "§4 pole model general / double"),
    "expected_geometry": ("預期配置 auto / LR / LA", "Expected geometry auto / LR / LA"),
    "map_aic_scale_by_reduced_chi2": ("§5 ΔAIC 先除以 χ²_red 再比門檻（保守）", "§5 ΔAIC divided by χ²_red before the threshold (cautious)"),
    "map_offnode_reading": ("§5 φ2 靠近 node 且 LA 勉強勝出時判讀為偏離 node 的 LR", "§5 read a narrow LA win with φ2 near a node as off-node LR"),
    "select_window_db": ("自動選掃描：與最深差距 (dB)", "Automatic sweep choice: gap from the deepest (dB)"),
    "zero_merge_ratio": ("複數檢定：z2 合併門檻（× Γ）", "Complex test: z2 merge threshold (× Γ)"),
    "pole_q_max": ("§4 極點不對稱上限 |q|（防止極點與零點相消）", "§4 pole asymmetry limit |q| (prevents pole–zero cancellation)"),
    "n_tolerance": ("n 的系統誤差容許（0 = 規格書原規則）", "Systematic tolerance on n (0 = the original rule)"),
    "phase_convention": ("相位慣例 auto / model / conjugate", "Phase convention auto / model / conjugate"),
})


def config_fields():
    return [f for f in fields(CPAEPConfig)]


DEFAULT = CPAEPConfig()
__all__ = ["CPAEPConfig", "DEFAULT", "LABELS", "VERSION", "config_fields", "field"]
