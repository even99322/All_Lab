"""English for interface texts written in Chinese in the code (v1.1.0).

Most of LabLogViewer is written in English and translated into Chinese (ui_strings.UI). Topic Analysis, the EP
panel and a few plots were written in Chinese instead; in the English interface their texts are looked up here.
ZH_EN: exact Chinese text -> English. ZH_PATTERNS: Chinese with {} placeholders -> English with {} (values are
kept and translated themselves when they are Chinese).
"""

from __future__ import annotations

ZH_EN = {
    # ------------------------------------------------------------------ EP panel (cpaep_panel.py)
    "通過": "passed", "警告": "warning", "不通過": "failed", "無法判斷": "inconclusive",
    "<b>怎麼用</b><ol>\n<li>① 選通道。掃描可自動選擇、手動勾選，或從 Viewer 帶入。目前選取多條時，§4 會逐條擬合。</li>\n"
    "<li>② 背景：檔名含 <i>debg</i> 的資料選「已去背景」；否則選參考線檔（兩顆 YIG 都失諧的 _bg 檔）；\n都沒有才用「側翼基線」。</li>\n"
    "<li>③ §4 四次方擬合一定會做。整張圖擬合（§5）與 W 形合併（§6）需要二維掃描，較慢。\n"
    "自動選擇時，§5 可用擬合結果選出最接近 EP 的掃描。多 Trace 擬合時，§5／§6 共用第一條成功的 Trace 進行一次整體分析。\n"
    "「預期配置」：CPAEP 選 LR、RSMEP 選 LA，不確定就用自動。</li>\n"
    "<li>④ 按「執行分析」。可用「中斷」停止本輪。完成後從結果選單切換 Trace，或匯出各條報告。</li>\n"
    "</ol>所有門檻都在「進階設定」，預設值即規格書數值。":
        "<b>How to use</b><ol>\n<li>① Choose the channel. Sweeps can be chosen automatically, ticked by hand, or taken "
        "from the Viewer. With several selected, §4 fits them one by one.</li>\n<li>② Background: for data whose "
        "file name contains <i>debg</i> choose \"Background already removed\"; otherwise a reference file (the _bg "
        "file with both YIGs detuned); use \"wing baseline\" only when there is neither.</li>\n<li>③ The §4 quartic "
        "fit always runs. The whole-map fit (§5) and W-shape merging (§6) need a 2D sweep and are slower. With "
        "automatic choice, §5 can pick the sweep closest to the EP from its fit. With several traces, §5 / §6 run "
        "once on the first trace that succeeds. \"Expected geometry\": LR for CPAEP, LA for RSMEP, automatic when "
        "unsure.</li>\n<li>④ Press \"Run analysis\". \"Stop\" ends this run. When done, switch traces in the result "
        "menu or export each report.</li>\n</ol>All thresholds are under \"Advanced settings\"; the defaults are the "
        "specification values.",
    "選取 Trace": "Choose traces", "全選": "Select all", "清除": "Clear",
    "進階設定（判斷門檻與擬合參數）": "Advanced settings (thresholds and fit parameters)",
    "① 資料": "① Data", "（只有幅度）": " (magnitude only)",
    "自動選擇（最深、最平）": "Automatic (deepest, flattest)", "跟隨 Viewer 選取": "Follow the Viewer selection",
    "指定 Trace": "Chosen traces", "選取 Trace…": "Choose traces…", "從 Viewer 帶入": "Take from Viewer",
    "精調 Viewer 的 Trace…": "Refine the Viewer's trace…", "通道": "Channel", "掃描": "Sweep",
    "② 背景歸一化": "② Background normalisation", "資料已去背景（_debg）": "Background already removed (_debg)",
    "參考線檔案 S / S_ref": "Reference file S / S_ref", "沒有參考線：用兩側翼基線": "No reference: baseline from both wings",
    "（未選擇）": "(none chosen)", "選擇…": "Choose…", "③ 分析": "③ Analyses",
    "§4 |S|² 四次方擬合（必做）": "§4 quartic fit of |S|² (always)", "§6 W 形合併（二維資料）": "§6 W-shape merging (2D data)",
    "§5 整張圖整體擬合（較慢）": "§5 global fit of the whole map (slower)",
    "自動判斷（LR 與 LA 比 AIC）": "Automatic (LR vs LA by AIC)",
    "LR：CPAEP（YIG1 在 antinode、YIG2 在 node）": "LR: CPAEP (YIG1 at an antinode, YIG2 at a node)",
    "LA：RSMEP（兩顆都在 antinode）": "LA: RSMEP (both at antinodes)",
    "§5 用哪個配置判斷 EP 條件。選定後若另一個配置明顯較好，模型比較會判 FAIL。":
        "The geometry §5 uses for the EP conditions. If the other geometry is clearly better, the model comparison "
        "fails.",
    "預期配置": "Expected geometry", "電流→頻率換算自動估計": "Estimate the current → frequency conversion automatically",
    " MHz/單位": " MHz/unit", "④ 執行分析": "④ Run analysis", "中斷": "Stop", "匯出結果資料夾…": "Export results folder…",
    "進階設定…": "Advanced settings…", "選擇 Trace 擬合結果": "Choose a trace's fit result",
    "精調這條 Trace…": "Refine this trace…", "送到動畫演示": "Send to Animation Demo", "尚未執行。": "Not run yet.", "備註": "Note", "分析": "Analysis",
    "判斷": "Verdict", "結果": "Result", "項目": "Item", "需要複數（實部+虛部）資料": "Needs complex (real + imaginary) data",
    "執行時讀取 Viewer 目前選取的 Trace。": "Reads the traces selected in the Viewer when it runs.",
    "請選取要擬合的 Trace。": "Choose the traces to fit.",
    "Viewer 目前的通道無法做頻率擬合。請在 Viewer 選擇頻率通道。":
        "The Viewer's current channel cannot be fitted over frequency. Choose a frequency channel in the Viewer.",
    "Viewer 選取中含有超出這個通道量測範圍的 Trace。":
        "The Viewer selection has traces beyond what this channel measured.",
    "選擇參考線（兩顆 YIG 都失諧）": "Choose a reference (both YIGs detuned)", "進階設定": "Advanced settings",
    "這份資料沒有以頻率為 X 軸的通道。": "This file has no channel with frequency on X.",
    "請先選取要擬合的 Trace。": "Choose the traces to fit first.",
    "請先選擇參考線檔案，或改用其他背景方式。": "Choose a reference file first, or another background method.",
    "選取中含有超出這個通道已量測範圍的 Trace。": "The selection has traces beyond what this channel measured.",
    "使用者輸入": "entered by the user", "分析中 …": "Analysing …", "正在中斷擬合 …": "Stopping the fit …",
    "已中斷擬合。": "Fit stopped.", "已中斷，保留上次完成的結果。": "Stopped; the last finished result is kept.",
    "沒有 Trace 完成擬合。": "No trace finished its fit.", " · 整體分析": " · global analysis",
    "§4 四次方": "§4 quartic", "§5 二維圖": "§5 2D map", "已加入單條精調": "single-trace refinement added",
    "log-log 斜率": "log-log slope", "四次方擬合": "Quartic fit", "W 形合併": "W-shape merging", "二維擬合": "2D fit",
    "殘差": "Residuals", "根號行為": "Square-root behaviour", "零點/極點": "Zeros / poles", "報告": "Report",
    "EP 匯出": "EP export", "匯出": "Export",
    # ------------------------------------------------------------------ EP Scaling (ep_scaling.py)
    "返回標準分析": "Back to the standard analysis", "使用 §4 背景處理後的資料": "Use the data after the §4 background step",
    "加入這條報告": "Add to this trace's report",
    "把目前的精調結果加入同通道、同一條 Trace 的 EP 標準分析報告。":
        "Add this refinement to the EP standard report of the same channel and trace.",
    "請先在 Viewer 選擇以頻率為 X 軸的通道。": "Choose a channel with frequency on X in the Viewer first.",
    "Viewer 原始資料": "Viewer raw data",
    "請先完成同一通道、同一條 Trace 的 EP 標準分析，再加入報告。":
        "Run the EP standard analysis of the same channel and trace first, then add it to the report.",
    # ------------------------------------------------------------------ phase plots (plots.py)
    "κ_eff（逐片）": "κ_eff (per slice)", "離群": "outliers", "耦合強度  κ_eff = κ_b sin²φ": "Coupling  κ_eff = κ_b sin²φ",
    "φ（逐片，mod P）": "φ (per slice, mod P)", "φ（全域擬合）": "φ (global fit)", "相位直線": "Phase line",
    "相位（週期 P 折疊；節點 = 0 / P）": "Phase (folded by period P; nodes = 0 / P)", "訊號強度": "Signal strength",
    "max||S|−中位數| / 中位數": "max||S| − median| / median", "共振頻率 (GHz)": "Resonance frequency (GHz)",
    "訊號強度（虛線 = 自動偵測的節點）": "Signal strength (dashed = detected nodes)",
    # ------------------------------------------------------------------ fitting window
    "請在 Viewer 開啟與此 EP 分頁相同的量測檔，再帶入 Trace。":
        "Open the same measurement as this EP tab in the Viewer, then take its traces.",
    # ------------------------------------------------------------------ Topic Analysis (topic/ui.py)
    "常見問題": "Frequently asked questions", "# 問：": "# Q: ", "匯出 PDF 報告…": "Export PDF report…",
    "匯出 PDF 報告": "Export PDF report",
    "已中斷。": "Stopped.", "匯出 CSV…": "Export CSV…", "複製摘要": "Copy summary", "執行中⋯": "Running…",
    "匯出 CSV": "Export CSV", "選了參考線校正，請先選擇參考線檔案。": "Reference correction is chosen; choose a reference file first.",
    "兩側翼基線": "baseline from both wings", "掃描中位數參考線": "median of the sweep as reference",
    "資料已去背景": "background already removed", "無": "none", "校正並追蹤分支": "Correct and track the branch",
    "只有大小": "magnitude only", "資料": "Data", "沒有參考線：用掃描的中位數 trace": "No reference: the median trace of the sweep",
    "每個頻點取所有 trace 的中位數當參考線：背景固定、共振隨掃描移動（例如磁通掃描）時最好用；共振一直停在同一頻率時不適用":
        "The median of all traces at each frequency is the reference: best when the background is fixed and the "
        "resonance moves with the sweep (e.g. a flux sweep); not for a resonance that stays at one frequency",
    "選擇參考線檔…": "Choose reference file…", "扣除殘餘線路延遲（側翼相位斜率）": "Remove the residual line delay (wing phase slope)",
    "背景歸一化": "Background normalisation", "例：3, 7-9（trace 編號）": "e.g. 3, 7-9 (trace numbers)",
    "每條 trace 只在上一條的共振附近找；0 = 自動：在所有 trace 上找一條連續的分支（跳到固定背景凹陷或別的模態會被排除）":
        "Each trace is searched only near the previous trace's resonance; 0 = automatic: one continuous branch over "
        "all traces (jumps to a fixed background dip or another mode are left out)",
    " MHz／掃描單位": " MHz / sweep unit",
    "把掃描值（例如電流）換成失諧 δ；0 = 不換算，直接用掃描值":
        "Converts the sweep value (e.g. current) into the detuning δ; 0 = no conversion, the sweep value is used",
    "排除與分支追蹤": "Exclusion and branch tracking", "排除 trace": "Exclude traces", "追蹤窗": "Tracking window",
    "掃描 → 失諧": "Sweep → detuning", "例：埠 2 ← 埠 1": "e.g. port 2 ← port 1", "例：無": "e.g. none",
    "物理埠與接法（匯出時記錄）": "Physical ports and wiring (recorded on export)", "裝置實體埠": "Device ports",
    "環行器接法": "Circulator wiring", "校正前後": "Before / after correction", "校正後 2D": "Corrected 2D",
    "分支追蹤": "Branch tracking", "有效點遮罩": "Valid-point mask",
    "按「校正並追蹤分支」。": "Press \"Correct and track the branch\".", "沒有": "none",
    "通道名稱不是 Sij：當成透射處理。": "The channel name is not Sij: treated as transmission.",
    "單條 trace": "single trace", "無單位": "no unit", "選擇參考線（無週期參考件／遠失諧）": "Choose a reference (no periodic part / far detuned)",
    "校正後": "corrected", "頻率 (GHz)": "Frequency (GHz)", "追蹤的分支": "Tracked branch", "共振分支 f₀": "Resonance branch f₀",
    "1 = 使用、0 = 排除": "1 = used, 0 = left out", "|S| 校正前後": "|S| before and after correction",
    "校正後 |S| (dB)": "Corrected |S| (dB)", "共振分支": "Resonance branch", "校正完成": "Correction done",
    "完成。BIC、GSE、Band Gap 會使用這份校正結果。": "Done. BIC, GSE and Band Gap use this correction.",
    "追蹤兩分支並找候選": "Track both branches and find candidates", "模型": "Model",
    "每條 trace 用兩個 notch 模態（複數振幅與相位一起擬合）。f₀ − iκ/2 為複極點，κ_ext 是輻射到波導的部分。":
        "Every trace is fitted with two notch modes (complex amplitude and phase together). f₀ − iκ/2 is the complex "
        "pole; κ_ext is the part radiated into the waveguide.",
    "單顆 YIG 的內耗線寬；0 = 沒有基準（只給 κ_rad 上限）": "Internal linewidth of a single YIG; 0 = no reference (only an upper limit on κ_rad)",
    "κ_ext 降到該分支典型值的這個比例以下，才算候選": "A candidate needs κ_ext below this fraction of the branch's typical value",
    "內耗基準與判讀": "Internal-loss reference and reading", "κ_int（單顆量測）": "κ_int (single-YIG measurement)",
    "可見度門檻": "Visibility threshold", "降幅門檻": "Drop threshold", "最低 R²": "Minimum R²",
    "f 上 (GHz)": "f upper (GHz)", "f 下 (GHz)": "f lower (GHz)", "κ 上": "κ upper", "κ 下": "κ lower",
    "κ_ext 上": "κ_ext upper", "κ_ext 下": "κ_ext lower", "可見度 上": "visibility upper", "可見度 下": "visibility lower",
    "分支頻率": "Branch frequencies", "可見度": "Visibility", "線寬 vs 失諧": "Linewidth vs detuning", "結果表": "Result table",
    "複極點": "Complex poles",
    "需要「資料與校正」：按上方按鈕會用目前的校正設定先校正。":
        "Needs \"Data and correction\": the button above corrects with the current correction settings first.",
    "下分支": "lower branch", "上分支": "upper branch", "頻率 (MHz)": "Frequency (MHz)", "κ 下（總）": "κ lower (total)",
    "κ 上（總）": "κ upper (total)", "κ_int 基準": "κ_int reference", "候選": "candidate", "線寬 (MHz)": "Linewidth (MHz)",
    "可辨識門檻": "Detection threshold", "可見度 κ_ext/κ": "Visibility κ_ext/κ", "兩分支頻率": "Frequencies of both branches",
    "線寬": "Linewidth", "耦合可見度": "Coupling visibility", "複極點 f₀ − iκ/2": "Complex poles f₀ − iκ/2", "完成。": "Done.",
    # EP analysis progress (status line while the analysis runs, v1.1.0)
    "§2 前處理：歸一化 …": "§2 preprocessing: normalisation …",
    "§2 前處理：歸一化、延遲、噪聲 …": "§2 preprocessing: normalisation, delay, noise …",
    "初步 n = 4 擬合，取得 Γ̂ …": "Preliminary n = 4 fit for Γ̂ …",
    "複數 m = 1 / m = 2 擬合 …": "Complex m = 1 / m = 2 fits …",
    "§4 改用最接近 EP 的掃描重做 …": "§4 redone on the sweep closest to the EP …",
    "§6 W 形合併與凹陷追蹤 …": "§6 W-shape merging and dip tracking …",
    "§5 由凹陷位置估計電流→頻率換算（凹陷1 + 凹陷2 = f1 + f2）…":
        "§5 current → frequency conversion from the dip positions (dip 1 + dip 2 = f1 + f2) …",
    "§5 無耦合模型與位置相位自由模型 …": "§5 no-coupling model and free-phase model …",
    "§5.1 第一階段（固定 c）…": "§5.1 first stage (c fixed) …",
    "§5.3–5.4 零點、極點、EP 位置與條件 …": "§5.3–5.4 zeros, poles, EP position and conditions …",
    "LR（CPAEP：YIG1 antinode、YIG2 node）": "LR (CPAEP: YIG1 antinode, YIG2 node)",
    "LA（RSMEP：兩顆都在 antinode）": "LA (RSMEP: both at antinodes)",
    "無耦合（YIG2 不參與）": "No coupling (YIG2 not involved)",
    "一般位置（相位 φ1、φ2 自由）": "General position (phases φ1, φ2 free)",
    "擬合線寬干涉": "Fit the linewidth interference",
    "同時出現在頻譜上的 GSE（共振）數量；每個 GSE 各自擬合自己的耦合點":
        "How many GSEs (resonances) appear in the spectrum together; each GSE fits its own coupling points",
    "每個共振在 ± 這個寬度內擬合；太靠近的共振會一起擬合": "Each resonance is fitted within ± this width; resonances closer than that are fitted together",
    "GSE 與擬合": "GSE and fit", "GSE 數量": "Number of GSEs", "擬合半寬": "Fit half-width", "τ 搜尋上限": "τ search limit",
    "最少解釋比例": "Minimum share explained", "自動（1 到上限，AICc 選擇）": "Automatic (1 to the limit, chosen by AICc)",
    "指定點數": "Fixed number of points", "自動選點數時試到這個上限；點數越多越慢": "The automatic choice tries up to this many points; more is slower",
    "任意間距": "any spacing", "等距": "equal spacing", "耦合點": "Coupling points", "點數": "Points", "上限": "Limit",
    "間距": "Spacing",
    "κ_rad(f) = |Σ a_k e^{i(2πfτ_k + φ_k)}|²。延遲是相對第一個耦合點的差，分不出順序與鏡像。":
        "κ_rad(f) = |Σ a_k e^{i(2πfτ_k + φ_k)}|². Delays are relative to the first coupling point; order and mirror "
        "image cannot be told apart.",
    "例：0, 3.2, 7.1; 0, 2.5（mm，每個 GSE 用分號隔開）": "e.g. 0, 3.2, 7.1; 0, 2.5 (mm, one GSE per semicolon)",
    "幾何（選填）": "Geometry (optional)", "耦合點位置": "Coupling point positions", "群速": "Group velocity",
    "排除阻帶內的點（用 Band Gap 最近一次的結果）": "Leave out points inside stop bands (from the last Band Gap result)",
    "擬合 GSE 之間的耦合模型": "Fit the coupling model between GSEs",
    "兩個以上 GSE、複數資料：把各自的耦合點放到同一條波導上，一起擬合整張透射（Sij）圖，求相干耦合 g、集體耗散 Γ_coll 與拓撲（分開／巢狀／交織）":
        "Two or more GSEs, complex data: their coupling points are placed on one waveguide and the whole transmission "
        "(Sij) map is fitted together for the coherent coupling g, the collective dissipation Γ_coll and the topology "
        "(separate / nested / braided)",
    "其他 GSE 相對 GSE 1 的位置搜尋範圍（延遲）；「到」不大於「自」時自動（耦合點跨度的兩倍）":
        "Search range of the other GSEs' positions relative to GSE 1 (delay); automatic (twice the coupling-point "
        "span) when \"to\" is not above \"from\"",
    "每條 trace 只用各共振 ± 這個寬度內的頻點": "Each trace uses only the frequencies within ± this width of each resonance",
    "也試鏡像排列": "Also try the mirror arrangement", "GSE 之間的耦合（巢狀／交織）": "Coupling between GSEs (nested / braided)",
    "位置範圍 自": "Position range from", "到": "to", "頻點半寬": "Frequency half-width",
    "模型：Kockum 等 PRL 120, 140404 (2018)。g = Σ√(γγ)/2·sin φ、Γ_coll = Σ√(γγ)·cos φ，φ = 2πf·|τ_jn − τ_km|。只有交織排列能有 g ≠ 0 而各自 Γ = 0（無退相干交互作用）。":
        "Model: Kockum et al., PRL 120, 140404 (2018). g = Σ√(γγ)/2·sin φ, Γ_coll = Σ√(γγ)·cos φ, φ = 2πf·|τ_jn − τ_km|. "
        "Only a braided arrangement can have g ≠ 0 with each Γ = 0 (decoherence-free interaction).",
    "輻射線寬 vs 頻率": "Radiative linewidth vs frequency", "點數比較": "Point-count comparison", "共振資料": "Resonance data",
    "耦合點表": "Coupling-point table", "週期圖": "Periodogram", "耦合係數": "Coupling coefficients", "耦合拓撲": "Coupling topology",
    "耦合模型 vs 資料": "Coupling model vs data",
    "勾選「擬合 GSE 之間的耦合模型」（GSE 數量 ≥ 2）後執行。": "Tick \"Fit the coupling model between GSEs\" (number of GSEs ≥ 2) and run.",
    "耦合模型需要 GSE 數量 ≥ 2。": "The coupling model needs at least 2 GSEs.",
    "輻射線寬 κ_ext (MHz)": "Radiative linewidth κ_ext (MHz)", "AICc（越小越好；方框 = 選用）": "AICc (lower is better; box = chosen)",
    "耦合點數 N": "Coupling points N", "相對延遲 τ (ns)（虛線 = 幾何）": "Relative delay τ (ns) (dashed = geometry)",
    "耦合強度 a (√MHz)": "Coupling strength a (√MHz)", "延遲差 τ (ns)": "Delay difference τ (ns)", "週期功率": "Periodic power",
    "輻射線寬隨共振頻率": "Radiative linewidth over resonance frequency", "耦合點數比較": "Coupling-point count comparison",
    "各耦合點的延遲與強度": "Delay and strength of each coupling point",
    "週期圖（峰 = 耦合點之間的延遲差）": "Periodogram (peaks = delay differences between coupling points)",
    "【耦合模型】": "[Coupling model]", "裸頻率交叉": "bare-frequency crossing", "沿波導的延遲 τ (ns)": "Delay along the waveguide τ (ns)",
    "耦合係數隨頻率（Kockum Eq. 2）": "Coupling coefficients over frequency (Kockum Eq. 2)",
    "耦合點排列與拓撲": "Coupling-point arrangement and topology", "（無法區分，見摘要）": " (cannot be told apart, see the summary)",
    "找阻帶": "Find stop bands", "全部平均": "average of all", "阻帶": "Stop band", "門檻": "Threshold",
    "最小連續頻寬": "Minimum continuous width", "自動（輸入端反射 S_jj）": "Automatic (input reflection S_jj)",
    "（不疊加）": "(not overlaid)",
    "透射通道 Sij（埠 j → i）的輸入端反射是 S_jj；自動會找同一台儀器的那個通道":
        "The input reflection of the transmission channel Sij (port j → i) is S_jj; automatic looks for that channel "
        "of the same instrument",
    "反射通道（選填）": "Reflection channel (optional)", "未填": "not set", "週期（選填）": "Period (optional)",
    "週期數 N": "Periods N", "週期 a": "Period a", "有 N 時畫每單胞衰減，並可做 Bloch 色散。": "With N, the attenuation per cell is drawn and the Bloch dispersion can be computed.",
    "擬合單胞模型並算 Bloch 色散": "Fit the unit-cell model and compute the Bloch dispersion",
    "用轉移矩陣（ABCD）單胞模型擬合 N 個單胞的透射大小 |Sij|；cos(k·a) = (A + D)/2 給出 Bloch 相位與禁帶":
        "Fits a transfer-matrix (ABCD) unit-cell model to the transmission magnitude |Sij| of N cells; "
        "cos(k·a) = (A + D)/2 gives the Bloch phase and the band gap",
    "起始值；擬合在 ×/÷ 範圍內做全域搜尋（損耗 0–0.05）": "Starting value; the fit searches globally within the ×/÷ range (loss 0–0.05)",
    "不用（假設互易）": "None (assume reciprocity)", "自動（S_ji）": "Automatic (S_ji)", "不用（假設對稱）": "None (assume symmetry)",
    "自動（S_ii）": "Automatic (S_ii)", "反向透射（埠 i → j）。沒有時假設互易：S_ji = S_ij": "Reverse transmission (port i → j). Without it reciprocity is assumed: S_ji = S_ij",
    "輸出端反射。沒有時假設結構對稱：S_ii = S_jj": "Output reflection. Without it the structure is assumed symmetric: S_ii = S_jj",
    "每個參數在 起始值 ÷ 這個倍數 到 × 這個倍數 之間搜尋": "Each parameter is searched from start ÷ this factor to start × this factor",
    "Bloch 色散（單胞模型）": "Bloch dispersion (unit-cell model)", "單胞模型": "Unit-cell model", "搜尋範圍": "Search range",
    "反向透射": "Reverse transmission", "輸出端反射": "Output reflection",
    "需要週期數 N 與透射通道 Sij（埠 j → i，任意兩埠）。輸入端反射 S_jj 是複數資料時，另外直接由量測求 Bloch 相位；有 S_ji、S_ii 時一起用，沒有時假設互易、對稱。參考面要在結構兩端。依據：Pozar《Microwave Engineering》第 8 章。":
        "Needs the number of periods N and a transmission channel Sij (port j → i, any two ports). When the input "
        "reflection S_jj is complex, the Bloch phase is also computed directly from the measurement; S_ji and S_ii "
        "are used when present, otherwise reciprocity and symmetry are assumed. The reference planes must be at "
        "both ends of the structure. Based on Pozar, Microwave Engineering, chapter 8.",
    "上緣 (GHz)": "Upper edge (GHz)", "下緣 (GHz)": "Lower edge (GHz)", "平均 (dB)": "Mean (dB)", "延伸到邊緣": "Reaches the edge",
    "最低 (dB)": "Minimum (dB)", "頻寬 (MHz)": "Width (MHz)", "反射／透射": "Reflection / transmission",
    "每單胞衰減": "Attenuation per cell", "Bloch 色散": "Bloch dispersion", "單胞模型擬合": "Unit-cell model fit",
    "填入週期數 N，勾選「擬合單胞模型並算 Bloch 色散」後執行。": "Enter the number of periods N, tick \"Fit the unit-cell model and compute the Bloch dispersion\" and run.",
    "Bloch 色散需要週期數 N。": "The Bloch dispersion needs the number of periods N.", "反射": "Reflection",
    "週期結構的傳輸譜": "Transmission spectrum of the periodic structure", "每單胞衰減 (dB/cell)": "Attenuation per cell (dB/cell)",
    "每單胞衰減 −T_dB / N": "Attenuation per cell −T_dB / N", "填入週期數 N 後顯示每單胞衰減。": "Enter the number of periods N to show the attenuation per cell.",
    "是": "yes", "模型 Re(k·a)/π": "Model Re(k·a)/π", "量測（由 S 參數直接求）": "Measured (directly from the S parameters)",
    "模型 Im(k·a)": "Model Im(k·a)", "量測": "Measured", "Re(k·a)/π（第一布里淵區）": "Re(k·a)/π (first Brillouin zone)",
    "Im(k·a)（Np / 單胞）": "Im(k·a) (Np / cell)", "禁帶衰減（紅 = 模型禁帶，點線 = 量測阻帶）": "Band-gap attenuation (red = model gap, dotted = measured stop band)",
    "執行組合分析": "Run the combined analysis", "組合項目": "Combined items", "BIC／暗態": "BIC / dark states",
    "GSE 擬合排除阻帶內的點": "GSE fit leaves out points inside stop bands",
    "每一項沿用它自己那一步的設定；先算 Band Gap，再把阻帶交給 GSE 與 BIC 做交叉檢查。":
        "Each item uses its own step's settings; Band Gap runs first and its stop bands are passed to GSE and BIC for cross-checks.",
    "交叉檢查": "Cross-checks", "各項結果": "Results of each item", "頻率總覽": "Frequency overview",
    "勾選兩項以上，按「執行組合分析」。": "Tick two or more items and press \"Run the combined analysis\".",
    "組合分析至少要勾選兩項。": "The combined analysis needs at least two items ticked.", "透射 (dB)": "Transmission (dB)",
    "輻射線寬 (MHz)": "Radiative linewidth (MHz)", "暗態候選": "Dark-state candidates", "頻率總覽：": "Frequency overview:",
    "等級": "Level", "校正已更新；按執行重新分析。": "The correction changed; press Run to analyse again.",
    # ------------------------------------------------------------------ Topic results (topic/core.py)
    "沒有扣除線路延遲（需要時勾選「扣除殘餘線路延遲」）。": "The line delay is not removed (tick \"Remove the residual line delay\" if needed).",
    "線路延遲：不從側翼斜率扣除": "Line delay: not removed from the wing slope",
    "中位數參考線含 0，無法相除。": "The median reference contains 0 and cannot divide.", "點數不夠": "Too few points",
    "這項分析需要複數資料（有相位）；目前的通道只有大小。": "This analysis needs complex data (with phase); the current channel has magnitude only.",
    "找不到共振": "No resonance found",
    "擬合需要很大的背景延遲（擬合窗內超過 1 rad 的相位斜率）：背景校正可能不對，建議用參考線檔或掃描中位數 trace 重新校正。":
        "The fit needs a large background delay (more than 1 rad of phase slope in the fit window): the background "
        "correction may be wrong; correct again with a reference file or the median trace of the sweep.",
    "可用的雙模擬合太少": "Too few usable two-mode fits",
    "少於 3 條 trace 的雙模擬合達到 R² 門檻，無法判讀。": "Fewer than 3 traces reached the R² threshold in the two-mode fit; nothing can be read.",
    "失諧 δ (MHz)": "Detuning δ (MHz)", "沒有找到暗態候選": "No dark-state candidate found", "暗態／BIC 候選": "Dark state / BIC candidate",
    "候選位置的可見度低於門檻：訊號太弱，κ_rad 只能給上限。": "Visibility at the candidate is below the threshold: the signal is too weak; κ_rad gets only an upper limit.",
    "只有一個複數通道：κ_rad 只給上限。要升級為「輻射通道證據」需要單顆線寬基準、候選兩側重測、另一個端口或對稱破缺擾動。":
        "Only one complex channel: κ_rad gets only an upper limit. Evidence of a radiation channel needs a single-YIG "
        "linewidth reference, repeated measurements on both sides of the candidate, another port or a "
        "symmetry-breaking perturbation.",
    "暗態／BIC 候選（可信度低：可用的擬合不到一半）": "Dark state / BIC candidate (low confidence: fewer than half the fits usable)",
    "至少要 8 個有效的共振點。": "Needs at least 8 valid resonance points.", "共振頻率沒有變化，無法看週期。": "The resonance frequency does not change; no period can be seen.",
    "沒有明顯的多點干涉": "No clear multi-point interference", "多點干涉候選": "Multi-point interference candidate",
    "沒有耦合點的距離資料：延遲只由頻譜決定。要升級為「GSE」需要耦合點沿線距離（DXF／HFSS）或一份單點對照量測。":
        "No distances between coupling points: delays come from the spectrum alone. To call it a GSE needs the "
        "distances along the line (DXF / HFSS) or a single-point comparison measurement.",
    "GSE：週期與幾何一致": "GSE: period agrees with the geometry", "週期與幾何不一致": "period does not agree with the geometry",
    "沒有可用的 trace。": "No usable trace.",
    "沒有用參考線校正：阻帶深度相對於基線估計，建議配對無週期參考件。":
        "Not corrected with a reference: stop-band depths are relative to an estimated baseline; pair it with a "
        "part without periodicity.",
    "阻帶候選": "Stop-band candidate",
    "要升級為「帶隙支持」需要：兩種以上週期數 N、單胞模擬、無週期參考件。":
        "To support a band gap needs: two or more numbers of periods N, a unit-cell simulation, and a part without periodicity.",
    "沒有低於門檻的頻帶": "No band below the threshold", "至少要 8 個有效、頻率不同的共振點。": "Needs at least 8 valid resonance points at different frequencies.",
    "沒有耦合點位置：延遲只由頻譜決定。要升級為「GSE」需要耦合點位置（DXF／HFSS）或單點對照量測。":
        "No coupling-point positions: delays come from the spectrum alone. To call it a GSE needs the positions "
        "(DXF / HFSS) or a single-point comparison measurement.",
    "單一耦合點加反射終端（鏡面、短路或開路）也給出同樣的兩項干涉：第二點是鏡像，延遲差 = 到鏡面的來回時間。要區分兩個真實耦合點與鏡像，需要幾何或拿掉終端的對照量測。":
        "A single coupling point with a reflecting termination (mirror, short or open) gives the same two-term "
        "interference: the second point is the image and the delay difference is the round trip to the mirror. "
        "Telling two real points from an image needs the geometry or a comparison without the termination.",
    "幾何延遲 τ_geo = ": "Geometric delay τ_geo = ",
    "延遲是相對第一個耦合點的差；單一線寬曲線分不出耦合點的順序與鏡像。":
        "Delays are relative to the first coupling point; one linewidth curve cannot tell the order or the mirror image.",
    "假設耦合點等距。": "Coupling points assumed equally spaced.",
    "相鄰 GSE 的最小頻率分裂 2g 反映相干耦合；分裂處兩支線寬一寬一窄則有耗散（集體輻射）耦合的跡象。這是唯象指標，完整的巢狀／交織 GSE 耦合模型還沒做。":
        "The smallest frequency splitting 2g of neighbouring GSEs reflects the coherent coupling; one wide and one "
        "narrow linewidth at the splitting hints at dissipative (collective radiative) coupling. This is a "
        "phenomenological indicator; the full nested / braided GSE coupling model is not done yet.",
    "（沒有明顯抑制）。": " (no clear suppression).", "（輻射被帶隙抑制）。": " (radiation suppressed by the band gap).",
    "位於禁帶內：波導不傳播，波導媒介的 g 與 Γ_coll 不適用（應改看帶隙束縛態的交互作用）。":
        "inside the band gap: the waveguide does not propagate, so the waveguide-mediated g and Γ_coll do not apply "
        "(look at the interaction of bound states in the gap instead).",
    "位於傳播頻帶：波導媒介耦合模型適用。": "in a pass band: the waveguide-mediated coupling model applies.",
    "耦合模型在交叉處各自的輻射寬度近乎零而 g 仍在：暗態候選可能來自巨原子干涉（無退相干交互作用）。":
        "At the crossing the coupling model has near-zero individual radiative widths while g remains: the dark-state "
        "candidate may come from giant-atom interference (decoherence-free interaction).",
    "組合分析至少要兩項。": "The combined analysis needs at least two items.",
    "這個組合目前沒有可以交叉檢查的結果（例如沒有阻帶或沒有候選）。": "This combination has nothing to cross-check yet (e.g. no stop band or no candidate).",
    # ------------------------------------------------------------------ Topic theory (topic/theory.py)
    "交織": "braided", "分開": "separate", "巢狀": "nested", "耦合模型需要複數資料。": "The coupling model needs complex data.",
    "耦合模型可用的 trace 太少（需要至少 3 條有共振的 trace）。": "Too few traces for the coupling model (needs at least 3 traces with a resonance).",
    "耦合模型擬合失敗。": "The coupling model fit failed.",
    "模型：Kockum 等 PRL 120, 140404 (2018) 的巨原子耦合係數；兩點巢狀情形與 Wang 等 Nat. Commun. 13, 7580 (2022) 一致。":
        "Model: the giant-atom coupling coefficients of Kockum et al., PRL 120, 140404 (2018); the two-point nested "
        "case agrees with Wang et al., Nat. Commun. 13, 7580 (2022).",
    "延遲從最早的耦合點起算；整體鏡像（左右對調）與差一個 1/f 週期的位置給出幾乎相同的 S21，不能單靠窄頻資料區分。":
        "Delays count from the earliest coupling point; the whole mirror image (left and right swapped) and positions "
        "one 1/f period apart give nearly the same S21 and cannot be told apart from narrow-band data alone.",
    "S21 不變於把某一個 GSE 的振幅整體反號：g 與 Γ_coll 的共同正負號無法由資料決定，兩者的相對正負號可以。":
        "S21 does not change when one GSE's amplitude flips sign: the common sign of g and Γ_coll cannot be "
        "determined from the data, their relative sign can.",
    "可觀測量是交叉處的 g、Γ_coll、各自 Γ_j（及其隨頻率的變化）；拓撲由耦合點位置推得，當不同排列給出相同的這些量時，拓撲無法單靠資料決定（需要幾何或更寬頻的資料）。":
        "The observables are g, Γ_coll and each Γ_j at the crossing (and how they change with frequency); the "
        "topology follows from the coupling-point positions, and when different arrangements give the same values "
        "the data alone cannot decide it (geometry or wider-band data is needed).",
    "交叉處各自的輻射寬度幾乎為零、相干耦合仍在：無退相干交互作用（只有交織拓撲可能）。":
        "At the crossing the individual radiative widths are almost zero while the coherent coupling remains: "
        "decoherence-free interaction (possible only for a braided topology).",
    "單一 GSE（沒有 GSE 之間的耦合）": "single GSE (no coupling between GSEs)", "耦合模型擬合不佳：": "The coupling model fits poorly: ",
    "阻抗交替（Bragg）：Z₁ 段 + Z₂ 段": "Alternating impedance (Bragg): Z₁ section + Z₂ section",
    "週期負載：傳輸線 + 並聯電容": "Periodic load: line + shunt capacitor", "週期負載：傳輸線 + 並聯諧振器": "Periodic load: line + shunt resonator",
    "損耗 (Np/rad)": "Loss (Np/rad)", "峰值導納 (mS)": "Peak admittance (mS)", "單胞模型擬合失敗。": "The unit-cell model fit failed.",
    "Bloch 條件 cos(k·a) = (A + D)/2；|(A + D)/2| > 1 的頻帶為禁帶（Pozar 第 8 章）。":
        "Bloch condition cos(k·a) = (A + D)/2; bands with |(A + D)/2| > 1 are band gaps (Pozar, chapter 8).",
    "帶隙支持：單胞模型重現阻帶，Bloch 條件給出禁帶": "Band gap supported: the unit-cell model reproduces the stop band and the Bloch condition gives a gap",
    "Bloch 模型有禁帶，但與量測不完全一致": "The Bloch model has a gap, but it does not fully agree with the measurement",
    "Bloch 模型在量測範圍內沒有禁帶": "The Bloch model has no gap within the measured range",
    "另由量測的 ": "Also, from the measured ", "（整體結構": " (whole structure", "，假設": ", assuming ",
    "）直接求出 cos(N·k·a) = (A + D)/2，分支取 k·a 隨頻率不減、f → 0 時 k·a → 0。":
        ") cos(N·k·a) = (A + D)/2 is solved directly; the branch keeps k·a non-decreasing with frequency and k·a → 0 as f → 0.",
    "沒有複數反射通道：只用透射大小擬合單胞模型；有輸入端反射（複數）時可另外直接從量測求 Bloch 相位。":
        "No complex reflection channel: the unit-cell model is fitted to the transmission magnitude only; with a "
        "complex input reflection the Bloch phase can also be computed directly from the measurement.",
    # ------------------------------------------------------------------ EP W merging (cpaep/merging.py)
    "§6 凹陷追蹤：f2 ≈ (凹陷1 + 凹陷2) − f1": "§6 dip tracking: f2 ≈ (dip 1 + dip 2) − f1",
    "雙凹陷的掃描少於 3 條，無法估計電流→頻率換算。": "Fewer than 3 two-dip sweeps; the current → frequency conversion cannot be estimated.",
    "沒有換算係數：橫軸改用 |I − I0|（指數 α 不受線性換算影響）。": "No conversion: the x axis uses |I − I0| instead (the exponent α is unaffected by a linear conversion).",
    "W 形合併：凹陷間距 ∝ |Δ21|^α": "W-shape merging: dip spacing ∝ |Δ21|^α",
    "參考線 S / S_ref": "reference S / S_ref", "資料標示為已去背景": "Data marked as background-removed",
    "多Trace": "traces", "【Bloch】": "[Bloch]",
    # pieces of sentences the code builds (used only inside a whole known sentence)
    "互易": "reciprocity", "對稱": "symmetry",
    "；非對稱單胞如 Z₁|Z₂ 會使禁帶衰減偏差": "; an asymmetric cell such as Z₁|Z₂ biases the gap attenuation",
}

ZH_PATTERNS = [
    # EP panel
    ("已選 {} 條", "{} selected"), ("已選 {} 條 · {}{}", "{} selected · {}{}"),
    ("已從 Viewer 帶入 {} 條 Trace。", "Took {} traces from the Viewer."), ("數值格式錯誤：{}", "Invalid number: {}"),
    ("讀取資料失敗：{}", "Could not read the data: {}"), ("已執行 {}", "Running for {}"),
    ("　預估剩餘約 {}", "  about {} left"), ("　（這一步較久，仍在計算中：已 {} 秒）", "  (this step takes longer, still computing: {} s)"),
    ("已執行 {}　預估剩餘約 {}", "Running for {}  about {} left"),
    ("已執行 {}　（這一步較久，仍在計算中：已 {} 秒）", "Running for {}  (this step takes longer, still computing: {} s)"),
    ("已執行 {}　預估剩餘約 {}　（這一步較久，仍在計算中：已 {} 秒）",
     "Running for {}  about {} left  (this step takes longer, still computing: {} s)"),
    ("失敗：{}", "Failed: {}"), ("完成 {} 條 Trace（{} 秒）。", "Traces done: {} ({} s)."),
    ("完成 {} 條 Trace（{} 秒）。 未完成：{}", "Traces done: {} ({} s). Not finished: {}"),
    (" 未完成：{}", " Not finished: {}"), ("通過條件：{}", "Rule: {}"), ("正在匯出 {} 條 Trace …", "Exporting {} traces …"),
    ("已匯出到 {}", "Exported to {}"), ("匯出失敗：{}", "Export failed: {}"), ("沒有 Trace 完成擬合。{}", "No trace finished its fit.{}"),
    ("Trace {}：{}", "Trace {}: {}"), ("Trace {} · {}", "Trace {} · {}"),
    # EP Scaling
    ("§4 背景處理 · {}", "§4 background · {}"), ("已加入 Trace {} 的報告，下次匯出會包含這次精調。", "Added to trace {}'s report; the next export includes this refinement."),
    # EP analysis progress (status line while the analysis runs, v1.1.0)
    ("Trace {}（{}/{}）", "Trace {} ({}/{})"), ("Trace {}（{}/{}） · {}", "Trace {} ({}/{}) · {}"),
    ("⚠ 這是 Trace {}；§4 分析的是 Trace {}（n = {}）。離 EP 稍遠的 Trace，零點會分開，n 會偏離 4。",
     "⚠ This is Trace {}; §4 analysed Trace {} (n = {}). A trace a little off the EP has its zeros split apart "
     "and reads n away from 4."),
    ("這是 §4 分析的同一條 Trace {}（n = {}），但用的是原始資料，沒有 §4 的背景處理。要比對 §4，請在結果區按「精調這條 Trace…」。",
     "This is the trace §4 analysed, Trace {} (n = {}), but with the raw data, without the §4 background step. "
     "To compare with §4, press \u201cRefine this trace…\u201d in the results."),
    ("窗口 {}/{}：k = {}（±{} MHz，{} 點），三種擬合 + profile …",
     "Window {}/{}: k = {} (±{} MHz, {} points), three fits + profile …"),
    ("bootstrap（B = {}）…", "bootstrap (B = {}) …"), ("二維 bootstrap（B = {}）…", "2D bootstrap (B = {}) …"),
    ("二維 bootstrap {}/{} …", "2D bootstrap {}/{} …"),
    ("§5 {}：EP 假設起點、換算格點搜尋、整體擬合 …", "§5 {}: EP starting point, conversion grid search, global fit …"),
    ("§5.1 單顆 YIG 1 擬合（第 {} 條）與第一階段（固定 γ1、κ1、c）…",
     "§5.1 single YIG 1 fit (sweep {}) and first stage (γ1, κ1, c fixed) …"),
    # merging
    ("無法由凹陷追蹤得到換算：{}", "No conversion from dip tracking: {}"), ("α = {} ± {}（{} 條）；ΔAIC(α=1 − α自由) = {}", "α = {} ± {} ({} sweeps); ΔAIC(α=1 − α free) = {}"),
    ("α = {} ± {} 且 ΔAIC ≥ {}", "α = {} ± {} and ΔAIC ≥ {}"), ("合併成單一凹陷的掃描：{} 條", "Sweeps merged into one dip: {}"),
    ("可用於間距擬合的雙凹陷掃描只有 {} 條（需 ≥ {}）。", "Only {} two-dip sweeps for the spacing fit (needs ≥ {})."),
    # General fitting
    ("檔案中沒有函式 {}", "The file has no function {}"), ("已還原上次的操作設定（{}）", "Restored the last settings ({})"),
    # ports
    ("反射 S{}{}：埠 {}", "Reflection S{}{}: port {}"), ("透射 S{}{}：埠 {} → {}", "Transmission S{}{}: port {} → {}"),
    # Topic ui
    ("無法畫圖：{}", "Cannot draw: {}"), ("已匯出：{}", "Exported: {}"), ("PDF 報告失敗：{}", "PDF report failed: {}"), ("來源：{}", "Source: {}"),
    ("通道：{}　實體埠：{}　環行器：{}", "Channel: {}  Ports: {}  Circulator: {}"), ("校正：{}", "Correction: {}"),
    ("排除 trace：{}", "Excluded traces: {}"),
    ("{}。共振模型相同，κ_ext 是該埠看到的耦合（單埠端耦合時為 2 倍單埠耦合率）；GSE 耦合模型與 Bloch 色散需要透射通道（Sij，i ≠ j）。",
     "{}. The resonance model is the same; κ_ext is the coupling seen at that port (twice the single-port coupling "
     "rate for one-port end coupling); the GSE coupling model and the Bloch dispersion need a transmission channel (Sij, i ≠ j)."),
    ("{}。同一對埠的其他通道：{}", "{}. Other channels of the same port pair: {}"), ("{}。同一對埠的其他通道：", "{}. Other channels of the same port pair: "),
    ("{}（{}）· {} 點", "{} ({}) · {} points"), ("原始（trace {}）", "raw (trace {})"),
    ("使用 {} / {} 條 trace；追蹤到 {} 個共振點。\n{}", "Using {} / {} traces; {} resonance points tracked.\n{}"),
    ("使用 {} / {} 條 trace；追蹤到 {} 個共振點。", "Using {} / {} traces; {} resonance points tracked."),
    ("使用 {} / {} 條 trace；追蹤到 {} 個共振點。\n", "Using {} / {} traces; {} resonance points tracked.\n"),
    ("κ_tot = {} MHz；κ_ext = {} MHz（典型 {}）", "κ_tot = {} MHz; κ_ext = {} MHz (typical {})"),
    ("κ_rad 上限 < {} MHz", "κ_rad upper limit < {} MHz"),
    ("耦合模型用側耦合波導的透射：{} 是反射通道，請改用 Sij（i ≠ j）。", "The coupling model uses the transmission of a side-coupled waveguide: {} is a reflection channel; use Sij (i ≠ j)."),
    ("耦合模型：{}", "Coupling model: {}"), ("GSE {} 模型（{} 點）", "GSE {} model ({} points)"), ("GSE {}：{} 點", "GSE {}: {} points"),
    ("（可分辨 {} 個）", " ({} resolvable)"), (" ns；解釋 {}", " ns; explains {}"),
    ("GSE {}–{}：最小分裂 {} MHz（trace {}），該處線寬 {} / {} MHz", "GSE {}–{}: smallest splitting {} MHz (trace {}), linewidths there {} / {} MHz"),
    ("{}｜耦合模型：{}", "{} | coupling model: {}"), ("Γ_{}（各自輻射）", "Γ_{} (individual radiation)"),
    ("g_{}{}（相干耦合）", "g_{}{} (coherent coupling)"), ("Γ_coll,{}{}（集體耗散）", "Γ_coll,{}{} (collective dissipation)"),
    ("耦合模型（R² = {}）", "Coupling model (R² = {})"), ("資料 |{}/S_ref| (dB)", "Data |{}/S_ref| (dB)"),
    ("Trace 編號超出範圍（1–{}）。", "Trace number out of range (1–{})."),
    ("目前通道 {} 是反射：阻帶以「低於門檻」判定是針對透射的，反射通道上阻帶會是高反射。請改用透射 Sij（i ≠ j）。",
     "The current channel {} is a reflection: a stop band is judged \"below the threshold\" for transmission, while on "
     "a reflection channel it is high reflection. Use a transmission Sij (i ≠ j)."),
    ("Bloch 色散要用透射通道（Sij，i ≠ j）；{} 是反射。", "The Bloch dispersion needs a transmission channel (Sij, i ≠ j); {} is a reflection."),
    ("透射 {}", "Transmission {}"), ("反射 {}", "Reflection {}"), ("{}–{} GHz，寬 {} MHz，最低 {} dB", "{}–{} GHz, width {} MHz, minimum {} dB"),
    ("模型禁帶：{}–{} GHz，最大衰減 {} Np/cell", "Model gap: {}–{} GHz, maximum attenuation {} Np/cell"),
    ("量測 |{}/S_ref|", "Measured |{}/S_ref|"), ("單胞模型 × N = {}（R² = {}）", "Unit-cell model × N = {} (R² = {})"),
    ("單胞模型：{}", "Unit-cell model: {}"), ("透射 |{}/S_ref| (dB)", "Transmission |{}/S_ref| (dB)"), ("GSE {} 模型", "GSE {} model"),
    ("組合：{} 項、{} 項交叉檢查", "Combined: {} items, {} cross-checks"), ("（{} 項要注意）", " ({} to watch)"),
    ("組合：{} 項、{} 項交叉檢查（{} 項要注意）", "Combined: {} items, {} cross-checks ({} to watch)"),
    # Topic core
    ("沒有參考線：用 {} 條 trace 逐頻點的中位數當參考線（背景不隨掃描變、共振隨掃描移動時適用；共振在某頻率停留超過一半的 trace 時，該處會被當成背景）。",
     "No reference: the median of {} traces at each frequency is the reference (suits a background that does not "
     "change with the sweep and a resonance that moves; where the resonance stays at one frequency for more than "
     "half the traces, it is taken as background)."),
    ("警告：歸一化後的中位數是 {} dB（應接近 0 dB）：基線不可靠，請改用參考線檔或其他歸一化方式，阻帶與線寬結論要保留。",
     "Warning: the median after normalisation is {} dB (should be near 0 dB): the baseline is unreliable; use a "
     "reference file or another normalisation, and treat stop-band and linewidth conclusions with caution."),
    ("{} 條 trace 有缺測點，已自動排除。", "{} traces have missing points and were left out."), ("手動排除 {} 條 trace。", "{} traces left out by hand."),
    ("{} 條 trace 追不到同一條共振分支（共振離開頻段、太淡，或跳到另一個模態）：這些 trace 的分支標為未找到。兩個模態交會的資料（例如 EP、BIC 掃描）分支本來就會換手，這時看兩模態擬合即可，不受影響。",
     "{} traces lost the resonance branch (it left the band, was too faint, or jumped to another mode): their branch "
     "is marked not found. Where two modes meet (e.g. EP or BIC sweeps) the branch changes hands anyway; read the "
     "two-mode fit there, it is not affected."),
    ("{} 條 trace 的線寬超過擬合頻寬的一半而不採用：掃描頻寬對這些線寬太窄，或基線把背景當成了共振（沒有參考線時常見）。",
     "{} traces were not used because their linewidth exceeds half the fit width: the span is too narrow for them, or "
     "the baseline took the background for a resonance (common without a reference)."),
    ("{} 條 trace 的 κ_ext 明顯大於 κ（不物理）而不採用：常見於兩個模態重疊或交會（例如 EP 附近），兩個獨立共振的模型在那裡不適用。",
     "{} traces were not used because κ_ext is clearly above κ (unphysical): common where two modes overlap or meet "
     "(e.g. near an EP), where a model of two independent resonances does not apply."),
    ("{} 條 trace 擬合不佳（R² 與殘差都不夠好）而不採用。", "{} traces were not used because they fit poorly (R² and residuals both not good enough)."),
    ("{} − 交叉點", "{} − crossing"), ("最小分裂 {} MHz，位於第 {} 條 trace。", "Smallest splitting {} MHz, at trace {}."),
    ("沒有分支的輻射線寬降到典型值的 {} 以下。", "No branch's radiative linewidth drops below {} of its typical value."),
    ("干涉模型只解釋 {} 的線寬變化（門檻 {}）。", "The interference model explains only {} of the linewidth change (threshold {})."),
    ("幾何延遲 τ_geo = {} ns（距離 {} mm、群速 {} c）。", "Geometric delay τ_geo = {} ns (distance {} mm, group velocity {} c)."),
    ("干涉週期 1/τ ≈ {} GHz；強度比 a₂/a₁ = {}。", "Interference period 1/τ ≈ {} GHz; strength ratio a₂/a₁ = {}."),
    ("使用 {} 條 trace 的功率平均。", "Power average of {} traces."),
    ("{}–{} GHz 的阻帶延伸到量測範圍邊緣，邊界可能更寬。", "The {}–{} GHz stop band reaches the edge of the measured range; it may be wider."),
    ("排除阻帶內的 {} 個點（帶隙內沒有可傳播的通道，輻射線寬不適用干涉模型）。",
     "{} points inside stop bands left out (no propagating channel in the gap; the interference model does not apply to their linewidth)."),
    ("頻寬 {} GHz 只分辨得出相差 ≥ {} ns 的延遲；擬合的 {} 點中有些靠得更近，合起來算一個強度隨頻率緩變的耦合點：可分辨的耦合點 {} 個。",
     "A {} GHz span resolves only delays ≥ {} ns apart; some of the {} fitted points are closer and count as one "
     "coupling point whose strength varies slowly with frequency: {} resolvable coupling points."),
    ("最佳模型 {} 點，解釋 {} 的線寬變化（門檻 {}）。", "Best model {} points, explains {} of the linewidth change (threshold {})."),
    ("多點干涉候選（{} 點）", "Multi-point interference candidate ({} points)"),
    ("延遲 {} ns 接近 {} ns 的整數倍：可能是兩個反射面之間的多次反射（共振腔），不一定是更多耦合點。",
     "The delay {} ns is close to a multiple of {} ns: possibly repeated reflection between two reflecting planes (a cavity), not necessarily more coupling points."),
    ("多點干涉候選（{} 點，與幾何的 {} 點不同）", "Multi-point interference candidate ({} points, unlike the geometry's {})"),
    ("GSE：{} 點，延遲與幾何一致", "GSE: {} points, delays agree with the geometry"), ("{} 點，延遲與幾何不一致", "{} points, delays do not agree with the geometry"),
    ("暗態候選 {} GHz 位於阻帶內：沒有可傳播的連續譜，應歸為「帶隙內束縛態候選」，不是 BIC。",
     "Dark-state candidate {} GHz lies in a stop band: there is no propagating continuum, so it is a bound-state-in-the-gap candidate, not a BIC."),
    ("暗態候選 {} GHz 位於傳播頻帶：符合「連續譜中的束縛態」（BIC 候選）。", "Dark-state candidate {} GHz lies in a pass band: consistent with a bound state in the continuum (BIC candidate)."),
    ("GSE {}：阻帶內平均輻射線寬是阻帶外的 {}", "GSE {}: the mean radiative linewidth inside stop bands is {} of that outside"),
    ("GSE {}：阻帶內沒有足夠的可用共振點（共振不在阻帶內，或被帶隙抑制到擬合不出來），無法比較帶隙對輻射的抑制。",
     "GSE {}: not enough usable resonance points inside stop bands (the resonance is not there, or the gap suppresses it beyond fitting); the suppression cannot be compared."),
    ("暗態候選靠近 GSE {} 的干涉相消頻率：可能是多點干涉造成的暗態。", "The dark-state candidate is near GSE {}'s destructive-interference frequency: possibly a dark state from multi-point interference."),
    ("Bloch 單胞模型的禁帶涵蓋 {}/{} 個量測阻帶的中心。", "The Bloch unit-cell gap covers the centre of {}/{} measured stop bands."),
    ("GSE 耦合的交叉頻率 {} GHz ", "The GSE coupling crossing at {} GHz is "),
    # Topic theory
    ("擬合 {} 條 trace、{} 個頻點；R² = {}；精修 {} 個起點，其中 {} 個在雜訊內同樣吻合。",
     "Fitted {} traces, {} frequencies; R² = {}; refined {} starts, {} of them fit equally well within the noise."),
    ("GSE {}–{}：拓撲無法區分（{} 都同樣吻合）", "GSE {}–{}: topology cannot be told apart ({} fit equally well)"),
    ("交叉頻率 {} GHz：相干耦合 g = {} MHz、集體耗散 Γ_coll = {} MHz；", "Crossing at {} GHz: coherent coupling g = {} MHz, collective dissipation Γ_coll = {} MHz; "),
    ("未知的單胞模型 {}", "Unknown unit-cell model {}"), ("單胞模型：{}；N = {}；|S21| (dB) 擬合 R² = {}。", "Unit-cell model: {}; N = {}; |S21| (dB) fit R² = {}."),
    ("互易（{} = {}）", "reciprocity ({} = {})"),
    ('對稱（{} = {}；非對稱單胞如 Z₁|Z₂ 會使禁帶衰減偏差）', "symmetry ({} = {}; an asymmetric cell such as Z₁|Z₂ biases the gap attenuation)"),
    ("{}，x = {}，f = {} GHz", "{}, x = {}, f = {} GHz"), ("【{}】{}", "[{}] {}"), ("（{}）", " ({})"),
    (" MHz；κ_int = {} MHz", " MHz; κ_int = {} MHz"), ("Bloch：{}", "Bloch: {}"), ("GSE {}：τ = ", "GSE {}: τ = "),
    ("GSE {}：{}", "GSE {}: {}"), ("GSE {}–{}：{}", "GSE {}–{}: {}"),
    ("<b>{}：<span style='color:{}'>{}（{}）</span></b>", "<b>{}: <span style='color:{}'>{} ({})</span></b>"),
    ("{}（{}）", "{} ({})"),                                       # e.g. a channel and its port description ("對稱（{} = {}；非對稱單胞如 Z₁|Z₂ 會使禁帶衰減偏差）", "symmetry ({} = {}; an asymmetric cell such as Z₁|Z₂ biases the gap attenuation)"),
]

# Chinese punctuation left between translated pieces (used only after the table and patterns).
PUNCTUATION = [("，", ", "), ("。", ". "), ("；", "; "), ("：", ": "), ("（", " ("), ("）", ")"), ("、", ", "),
               ("「", "\""), ("」", "\""), ("　", "  "), ("…", "…"), ("⋯", "…"), ("／", " / "), ("｜", " | ")]


import re as _re
from functools import lru_cache as _lru_cache

_CJK = _re.compile("[\u4e00-\u9fff\u3000-\u303f\uff01-\uff0a\uff0c-\uff1f\u22ef\u3001]")   # characters and CJK punctuation


def has_chinese(text) -> bool:
    return isinstance(text, str) and bool(_CJK.search(text))


@_lru_cache(maxsize=1)
def _compiled():
    patterns = []
    for chinese, english in ZH_PATTERNS:
        parts = chinese.split("{}")
        regex = "^" + "(.*?)".join(_re.escape(part) for part in parts) + "$"
        generic = not _re.search("[\u4e00-\u9fff]", chinese)      # only punctuation around the values
        patterns.append((_re.compile(regex, _re.S), english, chinese.count("{}"), generic))
    patterns.sort(key=lambda item: -len(item[0].pattern))       # the most specific first
    pieces = sorted(ZH_EN.items(), key=lambda item: -len(item[0]))
    return patterns, pieces


def _report_pairs() -> list[tuple[str, str]]:
    """Sentences the fitting reports wrote (checks, notes) with their recorded English twins."""
    try:
        from app.analysis.yig_fitting.report_lang import _pairs
    except Exception:  # noqa: BLE001 - reports not loaded
        return []
    return list(_pairs.items())


_LONG_PIECE = 4          # a piece-by-piece translation needs at least one known phrase this long


def _pieces(text: str) -> str:
    """A sentence the code built from several known pieces: used only when it is translated completely and
    one of the pieces is a real phrase (so a file name or tag made of a common word is never touched)."""
    patterns, pieces = _compiled()
    candidates = sorted([*pieces, *_report_pairs()], key=lambda item: -len(item[0]))
    result, longest = text, 0
    for chinese, english in candidates:
        if chinese and chinese in result:
            result = result.replace(chinese, english)
            longest = max(longest, len(_CJK.findall(chinese)))
    for mark, replacement in PUNCTUATION:
        result = result.replace(mark, replacement)
    return result if longest >= _LONG_PIECE and not has_chinese(result) else text


_WORD = _re.compile("[\u4e00-\u9fff]")


def _value(value: str) -> str:
    """A value inside a known sentence: translated only when it is itself a known text; a list joined with
    Chinese punctuation (e.g. "S12、S11") gets English punctuation; anything else stays as it is."""
    translated = zh_to_en(value, pieces=False)
    if translated == value and has_chinese(value) and not _WORD.search(value):
        for mark, replacement in PUNCTUATION:
            translated = translated.replace(mark, replacement)
    return translated


def zh_to_en(text: str, pieces: bool = True) -> str:
    """Chinese interface text -> English: the table, patterns, line by line, then (whole sentences only) pieces.

    Text that cannot be translated completely is returned unchanged: it is someone's own text (a file name, a
    comment, a tag, a language name).
    """
    if not has_chinese(text):
        return text
    if text in ZH_EN:
        return ZH_EN[text]
    stripped = text.strip()
    if stripped in ZH_EN:
        return text.replace(stripped, ZH_EN[stripped])
    for zh, en in _report_pairs():
        if text == zh:
            return en
    patterns, _ = _compiled()
    for regex, english, count, generic in patterns:
        match = regex.match(text)
        if match:
            values = [_value(value) for value in match.groups()]   # values: exact only
            if generic and any(_WORD.search(value) for value in values):
                continue                 # e.g. "{}（{}）" on someone's own text such as 中文（繁體）: leave it
            try:
                return english.format(*values)
            except (IndexError, KeyError):
                break
    if "\n" in text:
        return "\n".join(zh_to_en(line, pieces) for line in text.split("\n"))
    if "<br>" in text:                                            # rich text: one message per line too
        return "<br>".join(zh_to_en(line, pieces) for line in text.split("<br>"))
    return _pieces(text) if pieces else text
# 1.1.2 (2026-12-13): Topic calibration — environment term by default, the wings only for EP
ZH_EN.update({
    "沒有參考線：背景振幅、相位與線路延遲（建議）": "No reference: background amplitude, phase and line delay (recommended)",
    "沒有參考線：用兩側翼基線（EP 用，這裡不建議）": "No reference: baseline from both wings (for EP; not recommended here)",
    "背景振幅、相位與線路延遲": "background amplitude, phase and line delay",
    "每條 trace 除以整體的 a·e^{iα}·e^{−2πifτ}（Probst et al. 2015 的環境模型），不做兩翼多項式；共振擬合會再擬合剩下的 a 與 τ。共振移動或阻帶很寬時也適用。":
        "Each trace is divided by one overall a·e^{iα}·e^{−2πifτ} (the environment model of Probst et al. 2015), "
        "with no wing polynomial; the resonance fit then fits the remaining a and τ. Also suitable when the "
        "resonance moves or the stop band is wide.",
    "沒有參考線：每條 trace 只除以整體的背景振幅、相位與線路延遲 a·e^{iα}·e^{−2πifτ}（Probst et al., Rev. Sci. Instrum. 86, 024706 (2015) 的環境模型），不做兩翼多項式；剩下的背景由共振擬合中的 a、τ 處理。":
        "No reference: each trace is divided only by its overall background amplitude, phase and line delay "
        "a·e^{iα}·e^{−2πifτ} (the environment model of Probst et al., Rev. Sci. Instrum. 86, 024706 (2015)), with no "
        "wing polynomial; the remaining background is handled by a and τ in the resonance fit.",
    "注意：兩側翼基線是 EP 分析用的做法（共振在頻段中央、兩翼離共振夠遠）。BIC、GSE、Band Gap 的共振會移動、阻帶可能延伸到兩翼，建議改用參考線或「背景振幅、相位與線路延遲」。":
        "Note: the wing baseline is the EP method (resonance in the middle, wings far from it). In BIC, GSE and Band "
        "Gap the resonance moves and a stop band may reach the wings; use a reference or \"background amplitude, "
        "phase and line delay\" instead.",
    "沒有用參考線校正：阻帶深度是相對於這份資料自己的背景估計，阻帶本身可能拉低估計的背景；要報告絕對衰減請配對參考線（沒有週期結構的同一條傳輸線，或磁場飽和／失諧時的量測）。":
        "Not calibrated with a reference: the stop-band depth is relative to this data's own background estimate, "
        "which the stop band itself can pull down; for an absolute attenuation pair it with a reference (the same "
        "line without the periodic structure, or a measurement with the field saturated / detuned).",
})

ZH_PATTERNS.append(("配置：{}", "Geometry: {}"))                      # 1.1.2: EP summary line
