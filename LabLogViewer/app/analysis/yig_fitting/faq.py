"""Questions people ask about the fitting results, with their answers (Chinese / English) — v1.1.0.

One source for the EP report, the General summary report and the help, so they never disagree. Numbers come
from the analysis settings in use (CPAEPConfig), so an answer always states the thresholds actually applied.
"""

from __future__ import annotations

from .report_lang import T


def ep_faq(cfg=None) -> list[tuple[str, str]]:
    """(question, answer) pairs for the EP report, in the current report language."""
    from .cpaep.config import CPAEPConfig

    cfg = cfg or CPAEPConfig()
    lo, hi, step = cfg.profile_n_grid
    windows = "、".join(f"{k:g}" for k in cfg.window_k)
    windows_en = ", ".join(f"{k:g}" for k in cfg.window_k)
    red_lo, red_hi = cfg.chi2_red_range
    alpha, alpha_tol = cfg.sqrt_alpha
    return [
        (T("n 和它的 95% 區間怎麼算？", "How are n and its 95% interval computed?"),
         T(f"把整條共振線型 R = |S|² 用完整模型擬合：R(f) = F + B₀(1 + b₁δ)·[δ²/|P(δ)|]^(n/2)，"
           f"f₀、Γ、極點形狀、n、B₀、b₁、底噪 F 一起做加權非線性最小平方（權重 σ_R² = 4σ_S²R + 4σ_S⁴，"
           f"每次 {cfg.multistart} 個隨機起點）。區間用 χ² profile：把 n 固定在 {lo:g}–{hi:g}（每格 {step:g}，"
           f"最小值附近再加密）的每個值上，其他參數重新擬合，取 Δχ² < {cfg.profile_delta_chi2:g} 的範圍"
           f"（單一參數的 95%）；χ²_red > 1 時門檻依它放寬。"
           + (f"另用 {cfg.bootstrap} 次殘差 bootstrap 交叉檢查，兩者不一致時以較保守者為準。" if cfg.bootstrap > 0
              else "這份結果沒有做 bootstrap 交叉檢查（設定為 0 次）。"),
           f"The whole resonance line R = |S|² is fitted with the full model R(f) = F + B₀(1 + b₁δ)·[δ²/|P(δ)|]^(n/2): "
           f"f₀, Γ, the pole shape, n, B₀, b₁ and the floor F together, by weighted nonlinear least squares "
           f"(weights σ_R² = 4σ_S²R + 4σ_S⁴, {cfg.multistart} random starts per fit). The interval is a χ² profile: "
           f"n is fixed at each value of {lo:g}–{hi:g} (step {step:g}, finer near the minimum), the other parameters "
           f"are fitted again, and the range with Δχ² < {cfg.profile_delta_chi2:g} (95 % for one parameter) is kept; "
           "the threshold is widened by χ²_red when it is above 1. "
           + (f"A residual bootstrap ({cfg.bootstrap} repeats) cross-checks it; when they disagree the more cautious "
              "one counts." if cfg.bootstrap > 0 else "This result has no bootstrap cross-check (set to 0 repeats)."))),
        (T("log-log 圖和 n 的區間是同一套算法嗎？", "Is the log-log plot the same method as the interval of n?"),
         T("不是。log-log 圖只是診斷圖：把量測的 R − F 對 |δ| 畫在雙對數座標上，旁邊畫斜率 2 與 4 的參考線，"
           "它只借用擬合出的 f₀ 與 F，本身不擬合，也不回饋任何數字。不用它的斜率當答案，是因為取對數會放大谷底"
           "的噪聲（R − F 接近 0 或為負的點只能丟掉），而且 |δ| 接近 Γ 時線型受極點影響、不是純冪次，直線斜率會"
           "隨取的範圍改變。完整模型把底噪、背景與極點一起算進去並正確加權，所以數字由它給出。",
           "No. The log-log plot is a diagnostic: the measured R − F against |δ| on log axes with reference lines of "
           "slope 2 and 4. It borrows f₀ and F from the fit; it fits nothing and feeds no number back. Its slope is "
           "not used because taking logs magnifies the noise at the bottom of the dip (points with R − F near 0 or "
           "negative must be dropped), and near |δ| ≈ Γ the poles bend the line away from a pure power law, so a "
           "straight-line slope depends on the range taken. The full model includes the floor, the background and the "
           "poles with proper weights, so it gives the numbers.")),
        (T("為什麼 n 不是整數？", "Why is n not an integer?"),
         T("n 刻意設成連續可變的「等效指數」，整數是要檢驗的假設：真正的雙重零點（EP）在谷底附近是 δ⁴（n = 4），"
           "一般單一零點是 δ²（n = 2）。把 n 固定成 4 去擬合等於先假設答案。量測有噪聲，點估計本來就不會剛好是整數，"
           "要看的是區間是否包含 4、排除 2。區間連整數都不含時，常見原因：(1) 不完全在 EP 上，兩個零點相距 ε，"
           "|δ| ≫ ε 時像四次方、靠近谷底時不是，擬合得到 2 到 4 之間、隨窗口改變的值；(2) 零點不在實軸上或有殘餘"
           "反射，谷底被墊高；(3) 動態範圍不足，谷底被噪聲填平；(4) 背景或參考線歸一化不完美。",
           "n is deliberately a continuous \"effective exponent\"; the integers are the hypotheses tested: a true "
           "double zero (EP) gives δ⁴ near the dip (n = 4), an ordinary single zero δ² (n = 2). Fixing n to 4 would "
           "assume the answer. With measurement noise the estimate is never exactly an integer; what matters is "
           "whether the interval contains 4 and excludes 2. When it contains neither, the usual reasons are: (1) not "
           "exactly at the EP: zeros ε apart look quartic for |δ| ≫ ε but not near the bottom, giving a value "
           "between 2 and 4 that changes with the window; (2) zeros off the real axis or residual reflection lift the "
           "bottom; (3) too little dynamic range, noise fills the bottom; (4) imperfect background or reference "
           "normalisation.")),
        (T("判定是用 R² 嗎？為什麼用 χ²？", "Is the verdict based on R²? Why χ²?"),
         T("不是。擬合、區間與模型比較都用 χ²（每個點除以自己的噪聲 σ 後的殘差平方和）、約化 χ² 與 AIC。"
           "R² 不考慮每個點的噪聲大小，共振谷很深時 n = 2 與 n = 4 的 R² 都可能超過 0.99、分不出來，也給不出"
           "信賴區間。R² 只出現在 §5 的「電流 → 頻率」直線換算與單條精調的模型表。",
           "No. The fit, the interval and the model comparison use χ² (squared residuals each divided by its own "
           "noise σ), reduced χ² and AIC. R² ignores how noisy each point is; with a deep dip n = 2 and n = 4 can "
           "both reach R² > 0.99, and R² gives no interval. R² appears only for the §5 current → frequency line and in "
           "the single-trace refinement's model table.")),
        (T("哪些步驟用 |S|²，哪些用複數 S？", "Which steps use |S|² and which the complex S?"),
         T("§4 四次方擬合（n、區間、ΔAIC）用功率 R = |S|²；§4 的複數檢定與 §5 整張二維圖擬合用複數 S（實部與虛部"
           "一起），因為要用相位分辨零點位置；§6 W 形合併在 |S|² 圖上找凹陷；單條精調的 Y 由你選。",
           "The §4 quartic fit (n, its interval, ΔAIC) uses the power R = |S|²; the §4 complex test and the §5 "
           "global 2D fit use the complex S (real and imaginary parts together), because the phase locates the "
           "zeros; §6 W-shape merging finds the dips on the |S|² map; the single-trace refinement uses the Y you "
           "choose.")),
        (T("為什麼列出好幾個窗口？", "Why several windows?"),
         T(f"同樣的分析在 |δ| ≤ {windows} 倍 Γ̂ 的窗口各做一次，全部列出、不挑選；主要結論用 k = {cfg.reference_k:g}。"
           "窗口越小越接近谷底的冪次行為、但點數少；越大越受極點影響。各窗口的區間都包含 4 才算穩健；"
           "n 隨窗口系統性變化，常表示不完全在 EP 上（兩零點略分開）或背景處理不足。",
           f"The same analysis runs in windows |δ| ≤ {windows_en} × Γ̂, all listed, none picked; the main result uses "
           f"k = {cfg.reference_k:g}. A small window is closest to the power law at the dip but has few points; a large "
           "one is bent by the poles. It is robust when every window's interval contains 4; n drifting with the window "
           "usually means not exactly at the EP (zeros slightly apart) or an imperfect background.")),
        (T("ΔAIC 怎麼看？", "How do I read ΔAIC?"),
         T(f"ΔAIC = AIC(n = 2) − AIC(n = 4)，直接比較兩個整數模型，不用到自由的 n。≥ {cfg.aic_strong:g} 強烈偏向四次方，"
           f"{cfg.aic_moderate:g}–{cfg.aic_strong:g} 中等，介於 ±{cfg.aic_moderate:g} 之間分不出來，負值偏向二次方。",
           f"ΔAIC = AIC(n = 2) − AIC(n = 4) compares the two integer models directly, without the free n. "
           f"≥ {cfg.aic_strong:g} strongly favours the quartic, {cfg.aic_moderate:g}–{cfg.aic_strong:g} moderately, "
           f"within ±{cfg.aic_moderate:g} it cannot tell, negative favours the quadratic.")),
        (T("約化 χ² 偏離 1 代表什麼？", "What if reduced χ² is far from 1?"),
         T(f"χ²_red ≈ 1 表示殘差和估計的噪聲相當。合理範圍 {red_lo:g}–{red_hi:g}；太大表示模型不足或噪聲估小了，"
           "太小表示噪聲估大了。偏大時 n 的區間會依 χ²_red 放寬（較保守），§5 的 EP 位置與條件只能當近似。",
           f"χ²_red ≈ 1 means the residuals match the estimated noise. The accepted range is {red_lo:g}–{red_hi:g}; "
           "too large means the model falls short or the noise is underestimated, too small that it is overestimated. "
           "When it is large the n interval is widened by it (more cautious) and the §5 EP position and conditions are "
           "only approximate.")),
        (T("「n 的系統誤差容許」是什麼？", "What is the systematic tolerance on n?"),
         T(f"目前為 ±{cfg.n_tolerance:g}：區間雖然不含 4，但與 4 的差距在這個範圍內仍算「含 4」，用來容納校正、"
           "基線等無法由統計誤差反映的偏差；報告會註明是否用到。設成 0 即回到規格書的原始規則。",
           f"Currently ±{cfg.n_tolerance:g}: an interval that misses 4 by less than this still counts as containing 4, "
           "allowing for calibration and baseline effects the statistical error cannot show; the report says when it "
           "was used. Set it to 0 for the specification's original rule.")),
        (T("PASS、WARN、FAIL、INCONCLUSIVE 各代表什麼？", "What do PASS, WARN, FAIL and INCONCLUSIVE mean?"),
         T("PASS：達到門檻。WARN：有警訊，看對應檢定（例如殘差有結構、結果依賴窗口）。FAIL：未達門檻（例如區間"
           f"不含 4）。INCONCLUSIVE（無法判斷）：資料不足以下結論，不等於失敗，例如動態範圍低於 {cfg.dynamic_range_db:g} dB "
           "或區間同時包含 2 與 4；這時改善量測（降低 IF 頻寬、多次平均、確認參考線）比改分析設定有用。",
           "PASS: the threshold is met. WARN: a warning sign; see that check (e.g. structured residuals, window "
           "dependence). FAIL: the threshold is not met (e.g. the interval excludes 4). INCONCLUSIVE: the data cannot "
           f"decide, which is not a failure, e.g. dynamic range below {cfg.dynamic_range_db:g} dB or an interval "
           "containing both 2 and 4; improving the measurement (lower IF bandwidth, more averaging, a correct "
           "reference) helps more than changing the analysis.")),
        (T("§5 的 Δ* 與 EP 位置可信嗎？", "Can I trust Δ* and the EP position of §5?"),
         T(f"Δ* 是模型找到的兩個零點最接近處，要和模型比較（兩者 ΔAIC ≥ {cfg.map_aic_pass:g}）、零點是否靠近實軸、"
           f"各 EP 條件（|差|/σ < {cfg.condition_sigma:g}）與殘差一起看。最佳模型的 χ²_red 很大時，代表與資料仍有系統"
           "偏差，Δ* 與條件數值只能當近似，§4 的掃描選擇也不會被它改掉。",
           f"Δ* is where the model's two zeros come closest; read it with the model comparison (ΔAIC ≥ "
           f"{cfg.map_aic_pass:g} against both others), how close the zeros are to the real axis, the EP conditions "
           f"(|difference|/σ < {cfg.condition_sigma:g}) and the residuals. When the best model's χ²_red is large it "
           "still deviates systematically, so Δ* and the conditions are approximate and do not change the §4 sweep "
           "choice.")),
        (T("§6 的 α 為什麼看 0.5？", "Why does §6 look for α = 0.5?"),
         T(f"在 EP 附近，兩個本徵值的分裂與失諧呈根號關係，所以凹陷間距 ∝ |Δ21|^α 的 α 應接近 0.5（判定 {alpha:g} ± "
           f"{alpha_tol:g}，並要求 α = 1 的模型明顯較差）。只看到一個凹陷的掃描代表已合併，間距擬合只用有兩個凹陷的掃描。",
           f"Near an EP the eigenvalue splitting grows as the square root of the detuning, so the dip spacing ∝ "
           f"|Δ21|^α should have α near 0.5 (checked as {alpha:g} ± {alpha_tol:g}, with α = 1 clearly worse). Sweeps "
           "with one dip have merged; the spacing fit uses only sweeps with two dips.")),
        (T("三種背景處理差在哪？", "What is the difference between the three background methods?"),
         T("「已去背景」直接使用 _debg 資料；「參考線 S / S_ref」除以兩顆 YIG 都失諧的量測，最可靠；「兩側翼基線」"
           "用頻段兩側擬合多項式當背景，假設兩側已遠離共振，基線不確定度較大，只在沒有參考線時使用。",
           "\"Already removed\" uses the _debg data as they are; \"reference S / S_ref\" divides by a measurement with "
           "both YIGs detuned and is the most reliable; \"wing baseline\" fits a polynomial to both ends of the band, "
           "assuming they are far from resonance, with a larger baseline uncertainty; use it only without a "
           "reference.")),
    ]


def general_faq() -> list[tuple[str, str]]:
    """(question, answer) pairs for the General summary report."""
    return [
        (T("R²（dB）和 R²（complex）有什麼不同？", "What is the difference between R² (dB) and R² (complex)?"),
         T("R²（dB）比較 dB 幅度，看整體線型像不像；R²（complex）比較複數值，相位也要對。只擬合幅度時 R²（complex）"
           "可能很低；兩者差很多常表示相位（延遲、相位偏移）沒有被模型描述好。R² 只是參考，判斷好壞請看 χ²_red 與殘差。",
           "R² (dB) compares the dB magnitude, i.e. whether the shape matches; R² (complex) compares complex values, "
           "so the phase must match too. A magnitude-only fit can have a low R² (complex); a large gap usually means "
           "the phase (delay, phase offset) is not described well. R² is for reference; judge the fit by χ²_red and "
           "the residuals.")),
        (T("χ²_red 怎麼看？", "How do I read χ²_red?"),
         T("χ²_red = Σ r² / (N − p)，r 是（加權後的）殘差。共振權重開啟時權重是相對的（σ = |S| + ε），所以 χ²_red "
           "的絕對值不等於統計意義上的 1；用來比較同一份資料不同模型或設定時較有意義：越小、殘差越沒有結構越好。",
           "χ²_red = Σ r² / (N − p), r being the (weighted) residuals. With resonance weighting the weights are relative "
           "(σ = |S| + ε), so its absolute value is not a statistical 1; it is most useful to compare models or "
           "settings on the same data: smaller, with structureless residuals, is better.")),
        (T("參數誤差怎麼算？為什麼有時空白或很大？", "How are parameter errors computed? Why are some blank or huge?"),
         T("誤差是共變異數矩陣對角線的平方根，已依殘差尺度調整（absolute_sigma = False）。固定的參數沒有誤差（顯示"
           "「固定」）；誤差很大或無法計算，通常是參數彼此高度相關、資料無法同時決定（例如線寬與耦合）、或參數卡在"
           "上下限。這時固定其中一個、縮小範圍或換頻段再擬合。",
           "Errors are the square roots of the covariance diagonal, scaled by the residuals (absolute_sigma = False). "
           "Fixed parameters have none (shown as \"fixed\"); a huge or missing error usually means parameters are "
           "strongly correlated and the data cannot fix them together (e.g. linewidth and coupling), or a parameter "
           "sits on a bound. Fix one of them, narrow the range or change the band and fit again.")),
        (T("為什麼要共振權重 σ = |S| + ε？", "Why the resonance weighting σ = |S| + ε?"),
         T("共振谷底 |S| 小、點數少，但最有物理資訊；不加權時遠離共振的大量點會主導擬合。σ = |S| + ε 讓谷底的點權重"
           "較大，ε 避免 |S| 接近 0 時權重爆掉。想讓每個點一樣重時，關掉共振權重。",
           "The dip bottom has small |S| and few points but carries the most physics; unweighted, the many points far "
           "from resonance dominate. σ = |S| + ε gives the dip more weight, and ε keeps the weight finite when |S| is "
           "near 0. Turn the weighting off for equal weights.")),
        (T("參數停在上下限代表什麼？", "What if a parameter stops at its bound?"),
         T("代表最佳解在範圍外或資料不足以決定它；該參數的誤差不可信，其他參數也可能被拉偏。放寬範圍、改初始值，"
           "或確認模型與資料是否相符。",
           "The best value is outside the range or the data cannot determine it; its error is not reliable and other "
           "parameters may be pulled. Widen the range, change the start, or check that the model fits the data.")),
        (T("為什麼換初始值結果不一樣？", "Why do different starts give different results?"),
         T("非線性擬合可能停在局部最小值。先用「自動估計初值」與「預覽初始擬合」讓起點接近資料，再比較 χ²_red；"
           "χ²_red 較小、殘差沒有結構的才是較好的解。",
           "A nonlinear fit can stop in a local minimum. Use Auto Guess and Preview Initial Fit to start close to the "
           "data, then compare χ²_red: the smaller one with structureless residuals is the better solution.")),
        (T("連續擬合有幾片失敗或跳掉怎麼辦？", "Some slices of the continuous fit fail or jump. What now?"),
         T("下一片的初始值來自上一片（或表格、或自動估計），共振移出頻率窗或兩個模態交會時容易跳到別的解。開啟追蹤"
           "讓頻率窗跟著共振移動、改用「每片自動估計」，或從失敗處以「帶入初值」重新開始。",
           "Each slice starts from the previous one (or the table, or an automatic guess); a resonance leaving the "
           "window or two modes crossing can make it jump. Turn on tracking so the window follows the resonance, use "
           "the per-slice automatic guess, or restart from the failed slice with Fitted → Initial.")),
        (T("整體連結擬合和逐片擬合差在哪？", "How does the global linked fit differ from slice-by-slice fitting?"),
         T("逐片擬合每片獨立；整體連結擬合把所有切片一起擬合，共用參數在所有切片取同一個值，相位依延遲連結"
           "（φ = φ_ref + 2πT(f − f_ref)），誤差通常比較小、物理上也一致；但若某片資料有問題，會影響所有切片。",
           "Slice-by-slice fits each slice on its own; the global linked fit fits all slices together, shared "
           "parameters take one value for all, and the phase is linked through the delay (φ = φ_ref + 2πT(f − f_ref)). "
           "Errors are usually smaller and physically consistent, but one bad slice affects all of them.")),
    ]


# -- Topic analyses -----------------------------------------------------------------------------------------------
def _calibration_faq() -> list[tuple[str, str]]:
    return [
        (T("為什麼要先校正？用哪一種？", "Why calibrate first, and which way?"),
         T("量測的 S 含有線材、接頭與放大器的背景（幅度起伏與電延遲）。背景沒除掉，擬合會把背景的起伏當成共振，"
           "線寬與耦合都會偏。最好用另一個檔案的參考線（沒有樣品或遠離共振）；沒有時用掃描的中位數 trace，"
           "但共振若在整段掃描都停在同一頻率，中位數會把它一起除掉。",
           "The measured S carries the background of cables, connectors and amplifiers (ripple and electrical delay). "
           "Left in, the fit takes the ripple for resonances and biases linewidths and couplings. A reference trace "
           "from another file (no sample, or far from resonance) is best; without one the median trace of the sweep "
           "is used, but a resonance that stays at one frequency through the whole sweep is divided out with it.")),
        (T("為什麼有些 trace 沒被採用？", "Why are some traces not used?"),
         T("擬合後 R² 低於門檻（預設 0.8）且殘差不比噪聲好、線寬超過擬合頻寬的一半、或 κ_ext 明顯大於 κ（不物理）"
           "的 trace 不採用；原因與條數寫在結果的備註裡。不到一半可用時，結論會標示「可信度低」。",
           "A trace is left out when its R² is below the threshold (0.8 by default) and its residuals are no better "
           "than the noise, when a linewidth exceeds half the fitted span, or when κ_ext is clearly larger than κ "
           "(unphysical); the reasons and counts are in the notes. With fewer than half usable, the verdict is marked "
           "\"low confidence\".")),
        (T("任兩個端口都可以分析嗎？", "Can any two ports be analysed?"),
         T("可以，只要是同一次掃描的複數通道；結果的意義依端口而定：透射（S21）看凹陷與阻帶，反射（S11）看吸收與相位。"
           "不同端口的線寬可以互相比較，但耦合（κ_ext）依端口而不同，不能直接相加。",
           "Yes, as long as they are complex channels of the same sweep; the meaning depends on the port: "
           "transmission (S21) shows dips and stop bands, reflection (S11) absorption and phase. Linewidths of "
           "different ports can be compared, but the couplings (κ_ext) depend on the port and cannot simply be "
           "added.")),
    ]


def _bic_faq() -> list[tuple[str, str]]:
    return [
        (T("暗態／BIC 候選怎麼判定？", "How is a dark-state / BIC candidate decided?"),
         T("每條 trace 用兩個模態的 notch 模型 S = a·[1 − Σ κ_ext e^{iθ}/(κ + 2i(f − f₀))] 擬合，追蹤上下兩分支的"
           "輻射線寬 κ_ext。某分支的 κ_ext 降到它典型值（中位數）的 20 % 以下，就標為候選；也就是輻射通道在那裡幾乎關閉。",
           "Each trace is fitted with a two-mode notch model S = a·[1 − Σ κ_ext e^{iθ}/(κ + 2i(f − f₀))], and the "
           "radiative width κ_ext of the lower and upper branches is followed. A branch whose κ_ext falls below 20 % "
           "of its typical (median) value is marked as a candidate: the radiation channel is nearly closed there.")),
        (T("為什麼只叫「候選」？", "Why only a \"candidate\"?"),
         T("只有一個複數通道時，κ_rad 只能給上限（候選值 + 2σ）；訊號變弱時也可能只是看不到，而不是真的不輻射。"
           "要升級為證據，需要單顆線寬基準（κ_int）、候選兩側的重測、另一個端口或對稱破缺的擾動。",
           "With one complex channel κ_rad has only an upper bound (candidate value + 2σ); a weak signal may simply be "
           "invisible rather than truly non-radiating. Evidence needs a single-element linewidth reference (κ_int), "
           "repeated measurements on both sides, another port, or a symmetry-breaking perturbation.")),
        (T("可見度門檻是什麼？", "What is the visibility threshold?"),
         T("可見度 = 凹陷深度相對背景的比例。候選位置的可見度低於門檻（預設 0.15）時，結果會註明訊號太弱，"
           "κ_rad 只能當上限看。",
           "Visibility is the dip depth relative to the background. When it is below the threshold (0.15 by default) "
           "at the candidate, the result notes that the signal is too weak and κ_rad is only an upper bound.")),
        (T("填了 κ_int 有什麼用？", "What does entering κ_int do?"),
         T("κ_int 是單顆（不耦合）時的內部損耗線寬。填了之後會算 κ − κ_int，看總線寬是否降到只剩內部損耗：降到 κ_int "
           "附近才符合「輻射完全關閉」。",
           "κ_int is the internal-loss linewidth of a single, uncoupled element. With it, κ − κ_int is computed to see "
           "whether the total width falls to the internal loss alone; only near κ_int does it match \"radiation fully "
           "closed\".")),
        (T("交叉點（最小分裂）是怎麼找的？", "How is the crossing (minimum splitting) found?"),
         T("取兩個模態頻率差最小的 trace 當交叉點，X 軸以它為 0；填了每單位對應的 MHz 時改用失諧 δ (MHz)。"
           "兩模態重疊（例如 EP 附近）時雙模模型不適用，那些 trace 會因 κ_ext > κ 被剔除。",
           "The trace with the smallest frequency difference between the two modes is the crossing and the X axis is "
           "zero there; with MHz per unit entered, the axis is the detuning δ (MHz). Where the modes overlap (e.g. near "
           "an EP) the two-mode model does not apply and those traces are dropped because κ_ext > κ.")),
    ]


def _gse_faq() -> list[tuple[str, str]]:
    return [
        (T("GSE 擬合的模型是什麼？", "What model does the GSE fit use?"),
         T("把每條 trace 擬合出的輻射線寬 κ_rad 對頻率作圖，用巨原子多點干涉 κ_rad(f) = |Σ a_k e^{i(2πfτ_k + φ_k)}|² 擬合："
           "每個耦合點 k 有強度 a_k、延遲 τ_k 與相位 φ_k。κ_rad 隨頻率的週期性起伏就是點與點之間延遲差造成的干涉。",
           "The radiative width κ_rad fitted on each trace is plotted against frequency and fitted with giant-atom "
           "multi-point interference κ_rad(f) = |Σ a_k e^{i(2πfτ_k + φ_k)}|²: each coupling point k has a strength "
           "a_k, a delay τ_k and a phase φ_k. The periodic ripple of κ_rad with frequency is the interference caused "
           "by the delay differences between points.")),
        (T("耦合點數 N 怎麼決定？", "How is the number of points N chosen?"),
         T("在 1 到上限（預設 5）之間逐一擬合，用 AICc 選：多一個點必須讓殘差明顯變小才會被採用，避免用太多點去貼噪聲。"
           "也可以自己固定 N。",
           "Each N from 1 to the limit (5 by default) is fitted and AICc picks one: an extra point is kept only if it "
           "clearly lowers the residuals, so noise is not fitted with too many points. N can also be fixed by hand.")),
        (T("為什麼延遲只給相對值？順序能決定嗎？", "Why are delays relative? Can the order be told?"),
         T("|Σ a_k e^{iφ_k}|² 只和延遲「差」有關，所以延遲以第一個點為 0 回報；一條線寬曲線也分不出點的先後順序與鏡像"
           "（整組反過來）。延遲解析度約 1／B（B 是擬合涵蓋的頻寬），比它更接近的兩點分不開。",
           "|Σ a_k e^{iφ_k}|² depends only on delay differences, so delays are reported relative to the first point; "
           "one linewidth curve cannot tell the order of the points or its mirror image either. The delay resolution "
           "is about 1/B (B the fitted bandwidth); points closer than that cannot be separated.")),
        (T("延遲可以換成實際位置嗎？", "Can delays be turned into positions?"),
         T("可以，給了波導的群速度（光速的比例）就換成 mm。若擬合出的延遲遠大於樣品尺寸，常見原因是波導末端或接頭的"
           "多次反射，而不是真的耦合點。",
           "Yes: with the group velocity (fraction of c) the delays become mm. A delay much longer than the sample "
           "usually comes from multiple reflections at the waveguide end or a connector, not a real coupling point.")),
        (T("耦合模型（g、Γ_coll）是什麼？", "What is the coupling model (g, Γ_coll)?"),
         T("兩個巨原子經同一條波導交換虛光子（Kockum 等, PRL 120, 140404）：交換交互作用 g 與集體耗散 Γ_coll 都由各耦合點"
           "之間的相位決定。點的拓撲（分開、巢狀、交織）決定能否在 Γ_coll = 0 時仍保有 g（無退相干交互作用）。"
           "g 的正負與整組鏡像從透射量測無法決定，報告只給大小。",
           "Two giant atoms exchange virtual photons through one waveguide (Kockum et al., PRL 120, 140404): the "
           "exchange interaction g and the collective decay Γ_coll follow from the phases between coupling points. The "
           "topology (separate, nested, braided) decides whether g can stay while Γ_coll = 0 (decoherence-free "
           "interaction). The sign of g and the mirror image cannot be fixed from transmission; the report gives the "
           "magnitude.")),
    ]


def _gap_faq() -> list[tuple[str, str]]:
    return [
        (T("阻帶（Band Gap）怎麼判定？", "How is a stop band decided?"),
         T("透射以 20·log₁₀|S21／S_ref| (dB) 表示，連續低於門檻（預設 −10 dB）且寬度大於最小寬度的頻段算一個阻帶；"
           "邊界用線性內插到門檻交點。可以選單一 trace 或全部 trace 的功率平均。",
           "Transmission is 20·log₁₀|S21/S_ref| (dB); a band continuously below the threshold (−10 dB by default) and "
           "wider than the minimum width is a stop band, with edges interpolated to the threshold. One trace or the "
           "power average of all traces can be used.")),
        (T("門檻怎麼選？", "How do I choose the threshold?"),
         T("門檻是相對參考線的衰減，太淺會把雜訊或接頭漣漪當成阻帶，太深會漏掉淺的禁帶。先看透射圖的通帶起伏，"
           "門檻要明顯低於起伏。",
           "The threshold is the attenuation relative to the reference: too shallow takes noise or connector ripple "
           "for a stop band, too deep misses shallow gaps. Look at the passband ripple first and set the threshold well "
           "below it.")),
        (T("Bloch 單胞模型在做什麼？", "What does the Bloch unit-cell model do?"),
         T("把週期結構的一個單胞寫成 ABCD 矩陣（傳輸線段與並聯元件），色散 cos(k·a) = (A + D)/2；|(A + D)/2| > 1 的頻段"
           "就是禁帶。用 N 個單胞串接後的 |S21| (dB) 擬合量測，R² ≥ 0.9 且模型禁帶對上量測阻帶時，才判為「符合」。",
           "One cell of the periodic structure is an ABCD matrix (line sections and shunt elements); the dispersion is "
           "cos(k·a) = (A + D)/2 and bands with |(A + D)/2| > 1 are gaps. The |S21| (dB) of N cascaded cells is fitted "
           "to the measurement; only with R² ≥ 0.9 and model gaps matching the measured stop bands is it "
           "\"consistent\".")),
        (T("這裡為什麼用 R²？", "Why R² here?"),
         T("Bloch 擬合比較的是 dB 透射的整體形狀，沒有逐點噪聲估計可以算 χ²，所以用 R² 判斷形狀像不像；"
           "它只說明單胞模型能否重現禁帶位置，不是統計檢定。",
           "The Bloch fit compares the overall shape of the dB transmission and has no per-point noise estimate for "
           "χ², so R² judges whether the shapes agree; it shows whether the cell model reproduces the gap positions "
           "and is not a statistical test.")),
        (T("從 S11 直接算 Bloch 相位是什麼？", "What is the Bloch phase straight from S11?"),
         T("同時有 S11 與 S21 時，可以把整段樣品換算成 ABCD，再開 N 次根得到每個單胞的 k·a，不需要假設單胞模型；"
           "但它對校正誤差很敏感，接頭反射會造成假的跳動。",
           "With both S11 and S21 the whole sample is converted to ABCD and the N-th root gives k·a per cell, with no "
           "cell model assumed; it is sensitive to calibration errors, and connector reflections cause false jumps.")),
    ]


def _combo_faq() -> list[tuple[str, str]]:
    return [
        (T("組合分析檢查什麼？", "What does the combined analysis check?"),
         T("把同一份校正資料上跑過的分析（至少兩項）互相對照：暗態候選在阻帶內（帶隙束縛態）或傳播頻帶內（BIC 候選）；"
           "阻帶內的輻射線寬是否被抑制（< 30 % 視為抑制）；暗態候選是否靠近 GSE 的干涉相消頻率；Bloch 禁帶是否涵蓋量測阻帶；"
           "耦合交叉頻率在禁帶內時，波導媒介的 g 與 Γ_coll 不適用。",
           "The analyses run on the same calibrated data (two or more) are compared: a dark-state candidate inside a "
           "stop band (bound state in the gap) or in a passband (BIC candidate); whether the radiative width inside the "
           "stop bands is suppressed (< 30 % counts as suppressed); whether the candidate sits near a GSE interference "
           "zero; whether the Bloch gaps cover the measured stop bands; and, when the coupling crossing lies in a gap, "
           "that the waveguide-mediated g and Γ_coll do not apply.")),
        (T("組合結果可以當結論嗎？", "Is the combined result a conclusion?"),
         T("它是一致性檢查：每一項都只說「互相符合」或「互相矛盾」。符合不代表證明，矛盾則表示至少一項分析的設定或"
           "解讀需要再看。",
           "It is a consistency check: each item only says \"agree\" or \"contradict\". Agreement is not proof; a "
           "contradiction means the settings or reading of at least one analysis need another look.")),
    ]


TOPIC_FAQ = {"calib": _calibration_faq, "bic": _bic_faq, "gse": _gse_faq, "gap": _gap_faq, "combo": _combo_faq}


def topic_faq(kind: str) -> list[tuple[str, str]]:
    """Questions for one Topic analysis (``calib``, ``bic``, ``gse``, ``gap``, ``combo``); calibration ones included."""
    own = TOPIC_FAQ.get(kind)
    return (own() if own and kind != "calib" else []) + _calibration_faq()


# -- EP Scaling refinement ----------------------------------------------------------------------------------------
def scaling_faq() -> list[tuple[str, str]]:
    return [
        (T("EP Scaling 精調和 EP 標準分析差在哪？", "How does EP Scaling refinement differ from the standard EP analysis?"),
         T("精調只看「一條」trace、你選的頻率範圍：用二次、四次、自由指數、二次 + 四次四個模型擬合線性功率，"
           "並做窗口敏感度與複數 Taylor 檢查。標準分析看整張二維圖並合併多項檢定。精調是放大鏡，不取代標準分析。",
           "Refinement looks at one trace in the range you pick: quadratic, quartic, free-exponent and quadratic + "
           "quartic models are fitted to linear power, with window sensitivity and a complex Taylor check. The standard "
           "analysis uses the whole 2D map and combines several tests. Refinement is a magnifier, not a replacement.")),
        (T("AICc 與 BIC 怎麼看？", "How do I read AICc and BIC?"),
         T("兩者都是「殘差 + 參數數懲罰」，越小越好；BIC 對多參數罰得更重。兩者都選同一個模型時較可信；"
           "只差一點時視為分不出來，要看帶正負號的殘差有沒有結構。",
           "Both are residuals plus a penalty for parameters, smaller is better; BIC penalises extra parameters more. "
           "The choice is more reliable when both pick the same model; a small difference means they cannot tell, and "
           "the signed residuals must be checked for structure.")),
        (T("什麼時候判為「符合四次方」？", "When is it \"consistent with quartic scaling\"?"),
         T("自由指數 n 在 4 ± 0.5、95 % 區間含 4 且寬度 ≤ 1.5，AICc 與 BIC 都偏向四次或自由模型，並且窗口敏感度中"
           "至少連續 3 個窗口都滿足同樣條件。即使符合，也只是功率的冪次，單憑它不能證明 EP。",
           "The free exponent n is within 4 ± 0.5, its 95 % interval contains 4 and is at most 1.5 wide, AICc and BIC "
           "both favour the quartic or free model, and at least 3 adjacent windows meet the same conditions. Even then "
           "it is only a power law; on its own it does not establish an EP.")),
        (T("窗口敏感度在看什麼？", "What does window sensitivity show?"),
         T("以中心為準取 15 個由窄到寬的窗口，各自重擬 n。真正的冪次律在一段窗口內 n 應穩定；n 隨窗口持續漂移，"
           "表示線型不是單一冪次（例如稍微偏離 EP 或底噪影響）。點數太少或只有一側的窗口標為無效。",
           "Fifteen windows from narrow to wide around the center each refit n. A real power law keeps n steady over "
           "a range of windows; n drifting with the window means the line is not a single power (slightly off the EP, "
           "or the floor). Windows with too few points or only one side are marked invalid.")),
        (T("為什麼要求線性功率？", "Why linear power?"),
         T("冪次 n 的意義來自 |S|² ∝ |δ|ⁿ。用 dB、相位或套了公式的 Y 去擬合，數字仍算得出來，但不能當作 EP 的冪次；"
           "報告會註明這只是對顯示值的數值擬合。",
           "The meaning of n comes from |S|² ∝ |δ|ⁿ. Fitting dB, phase or a Y with formulas still gives numbers, but "
           "they are not the EP exponent; the report notes that it is a numerical fit of the displayed values.")),
        (T("複數 Taylor 檢查是什麼？", "What is the complex Taylor check?"),
         T("在功率擬合得到的中心附近，把複數 S 展開成 C0 + C1δ + C2δ² + …，看 C0、C1 是否和 0 分不開："
           "雙重零點要求兩者都接近 0。不確定度是在「中心已知」的前提下算的，所以是近似的 95 % 範圍。",
           "Around the center from the power fit, the complex S is expanded as C0 + C1δ + C2δ² + …, checking whether "
           "C0 and C1 are indistinguishable from 0; a double zero needs both near 0. The uncertainties assume the "
           "center is known, so the 95 % bounds are approximate.")),
    ]


# -- Continuous fit and phase / Node ------------------------------------------------------------------------------
def continuous_faq() -> list[tuple[str, str]]:
    return [
        (T("參數曲線突然跳一下是物理現象嗎？", "Is a sudden jump in a parameter curve physical?"),
         T("通常不是：多半是視窗跳到旁邊的模式或雜訊。用「預覽選取切片」看那一片；若擬合抓錯，調窄視窗、把 Stride 設 1，"
           "或從另一端開始。",
           "Usually not: the window most often jumped to a neighbouring mode or to noise. Preview that slice; if the "
           "fit caught the wrong feature, narrow the window, set Stride to 1 or start from the other end.")),
        (T("失敗的切片會影響後面嗎？", "Do failed slices affect the following ones?"),
         T("失敗（R² 低於門檻、點數不足或擬合失敗）的切片不會用來移動視窗，也不會當下一片的初值；下一片沿用最後一個成功"
           "的切片。勾「失敗即停止」則在第一個失敗處停下。",
           "A failed slice (R² below the threshold, too few points, or a failed fit) does not move the window and is "
           "not used as the next start; the next slice continues from the last successful one. With Stop on failure "
           "the run stops at the first failure.")),
        (T("Node 附近 kappa、phi 誤差很大正常嗎？", "Are large kappa / phi errors near a Node normal?"),
         T("正常。Node 附近有效耦合 κ_eff → 0，訊號幾乎消失，參數無法被資料決定。要穿過 Node 請用相位連結擬合"
           "或略過 Node 附近的切片。",
           "Yes. Near a Node the effective coupling κ_eff → 0 and the signal nearly vanishes, so the data cannot fix "
           "the parameters. Use the phase-linked fit or skip the slices near Nodes to cross it.")),
        (T("三種初值來源怎麼選？", "Which initial-guess source should I use?"),
         T("「沿用上一片」最穩定、曲線最連續；「表格初值（隨視窗平移）」讓每片從同一組初值出發，不會累積錯誤；"
           "「每片自動估計」適合各片差異很大的資料，但結果較容易不連續。",
           "Previous Fit is the most stable and gives the smoothest curves; Table Initial Guess starts every slice "
           "from the same values (shifted with the window) so errors do not accumulate; Auto Guess per Slice suits "
           "very different slices but is more likely to be discontinuous.")),
    ]


def phase_faq() -> list[tuple[str, str]]:
    return [
        (T("相位線 T 是什麼？為什麼一定是正的？", "What is the phase line T, and why is it always positive?"),
         T("φ(f_m) = φ_ref + 2π·T·(f_m − f_ref)，T = x／v_g（YIG 位置除以群速度，單位 ns），Node 間距 = 1／(2T)。"
           "κ_eff = κ_b·sin²φ 對 φ → −φ 對稱，所以從 κ_eff 分不出 T 的正負，程式慣例回報 T > 0。",
           "φ(f_m) = φ_ref + 2π·T·(f_m − f_ref), with T = x / v_g (YIG position over group velocity, in ns); the Node "
           "spacing is 1/(2T). κ_eff = κ_b·sin²φ is symmetric under φ → −φ, so the sign of T cannot be told from κ_eff; "
           "by convention T > 0 is reported.")),
        (T("Physical 和 Coarse 的 Node 差在哪？可以混用嗎？", "Physical vs Coarse Nodes: can they be mixed?"),
         T("Physical 由相位線算出 φ = nP（Node）與 (n + ½)P（Antinode），只在模型宣告 κ_m = κ_b·sin²φ 時才有，可寫進報告；"
           "Coarse 是由凹陷深度找出的經驗候選。兩者不能混用，Coarse 只適合當作估計相位線的輸入或大略位置。",
           "Physical Nodes come from the phase line, φ = nP (Node) and (n + ½)P (Antinode), only when the model declares "
           "κ_m = κ_b·sin²φ, and can be reported; Coarse ones are empirical candidates from dip depth. Do not mix them; "
           "Coarse is only a rough position or an input for estimating the phase line.")),
        (T("Node 位置對不上 2D 圖怎麼辦？", "The Nodes do not line up with the 2D map. What now?"),
         T("T 可能挑到倍數或分數週期。調整 T 搜尋上限（先設小一點），或用凹陷候選頻率交叉比對；"
           "頻率範圍太短、看不到 κ_eff 起伏時，T 基本上無法決定。",
           "T may have picked a multiple or fraction of the period. Change the T search maximum (start smaller) or "
           "cross-check with dip-candidate frequencies; when the range is too short to show the κ_eff ripple, T cannot "
           "be determined.")),
        (T("Hard link 和 Soft link 怎麼選？", "Hard link or soft link?"),
         T("Hard link 的 φ 完全由相位線決定，適合相位線已可靠時；Soft link 讓 φ 在預測值 ± 範圍內仍可擬合，"
           "適合相位線還不確定時。若每片同時放開 κ_b 與 γ_0，f_m 會無法辨識，建議固定共用參數。",
           "A hard link sets φ entirely from the phase line, for a reliable phase line; a soft link still fits φ "
           "within ± a range of the prediction, for an uncertain one. Freeing κ_b and γ_0 on every slice makes f_m "
           "unidentifiable, so fix the shared parameters.")),
        (T("全域連結擬合的誤差為什麼比較小？", "Why are global-fit errors smaller?"),
         T("共用參數（κ_b、α_r 等）由所有切片一起決定，資料量多很多，而且相位依 T 連結，參數間的取捨被限制住。"
           "代價是一片壞資料會影響全部；請確認每片 R² 的最小值與中位數都不低。",
           "Shared parameters (κ_b, α_r …) are fixed by all slices together, with far more data, and the phase is "
           "linked through T, which limits the trade-offs between parameters. The cost is that one bad slice affects "
           "all; check that the minimum and median per-slice R² are not low.")),
    ]
