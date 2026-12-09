#!/usr/bin/env python3
"""Moved from LabLogViewer/phase_compare_tool_claude/delay_analysis.py (unchanged calculation).

Does a KNOWN group-delay difference explain the phase difference between two runs?

Input: the two delays (ns) that were set for the first / second run.
Convention: S21 ~ exp(-j*2*pi*f*tau); delta_tau = tau_second - tau_first, so the
predicted phase difference is  -2*pi*f*delta_tau  (f = absolute frequency).

Procedure (builds on compare_phase.analyze output; nothing is fitted for delay):
  1. phase difference map  phi(f0, detuning)  between runs, matched per resonance
     (so power-cycle frequency shifts are already removed)
  2. subtract the predicted delay phase at every absolute frequency
  3. remove only an unknown constant offset (power cycles may add one):
       - one GLOBAL offset for all traces   (strict)
       - one offset PER TRACE               (lenient, hides trace-to-trace offsets)
  4. report how much phase variation is left, and a sign check (+/- delta_tau)

Residual = what the delay does NOT explain (temperature/humidity drift, gain,
resonance-shape change, noise...). It is a descriptive number, not a confidence
interval; cable-length drift from temperature acts like delay and cannot be split.
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

import numpy as np


def _wrap(x):
    return np.angle(np.exp(1j * x))


def _circ_mean(angle, weight, axis=None):
    return np.angle(np.sum(weight * np.exp(1j * angle), axis=axis))


def _wstats(res_deg, w):
    """Weighted RMS, plus median / p90 / max of |residual| (degrees)."""
    m = np.isfinite(res_deg) & (w > 0)
    if not m.any():
        return {'n': 0}
    x, ww = res_deg[m], w[m]
    return {'n': int(m.sum()), 'rms_deg': float(np.sqrt(np.sum(ww * x**2) / np.sum(ww))),
            'abs_median_deg': float(np.median(np.abs(x))), 'abs_p90_deg': float(np.quantile(np.abs(x), .9)),
            'abs_max_deg': float(np.max(np.abs(x)))}


def evaluate(result, delta_tau_s):
    f0, det = result['f0'], result['detuning']
    absf = f0[None, :] + det[:, None]
    valid = result['mask'] & np.isfinite(result['phase'])
    if valid.sum() < 20:
        raise ValueError('通過篩選的點太少（<20），無法做 delay 比較。請放寬敏感度上限或最小振幅。')
    w = np.where(valid, np.minimum(np.abs(result['first']), np.abs(result['second'])) ** 2, 0.)
    phi = np.deg2rad(result['phase'])

    def residuals(dt):
        r = _wrap(phi - (-2 * np.pi * absf * dt))
        r = np.where(valid, r, np.nan)
        glob = _circ_mean(np.where(valid, r, 0), w)
        per = _circ_mean(np.where(valid, r, 0), w, axis=0)
        per_ok = (w > 0).any(axis=0)
        r_glob = np.where(valid, _wrap(r - glob), np.nan)
        r_per = np.where(valid, _wrap(r - per[None, :]), np.nan)
        return r, glob, per, per_ok, r_glob, r_per

    # baseline: no delay removal, only an offset per trace / global
    b_glob = np.where(valid, _wrap(phi - _circ_mean(np.where(valid, phi, 0), w)), np.nan)
    b_per_c = _circ_mean(np.where(valid, phi, 0), w, axis=0)
    b_per = np.where(valid, _wrap(phi - b_per_c[None, :]), np.nan)

    r, glob, per, per_ok, r_glob, r_per = residuals(delta_tau_s)
    _, _, _, _, rm_glob, rm_per = residuals(-delta_tau_s)

    deg = np.rad2deg
    stats = {
        'no_delay_removed_global_offset': _wstats(deg(b_glob), w),
        'no_delay_removed_per_trace_offset': _wstats(deg(b_per), w),
        'delay_removed_global_offset': _wstats(deg(r_glob), w),
        'delay_removed_per_trace_offset': _wstats(deg(r_per), w),
        'sign_check_opposite_delay_global_offset': _wstats(deg(rm_glob), w),
        'sign_check_opposite_delay_per_trace_offset': _wstats(deg(rm_per), w),
    }

    def explained(before, after):
        if not before.get('n') or not after.get('n') or before['rms_deg'] == 0:
            return float('nan')
        return float(1 - (after['rms_deg'] / before['rms_deg']) ** 2)

    # per-trace offset after delay removal: constant in f0 if delay explains the centre phase
    off = np.where(per_ok & (w.sum(axis=0) > 0), per, np.nan)
    off_dev = _wrap(off - _circ_mean(off[np.isfinite(off)], np.ones(np.isfinite(off).sum())))
    off_sigma = float(1.4826 * np.median(np.abs(deg(off_dev[np.isfinite(off_dev)]))))
    n = len(det) // 2
    return {
        'f0': f0, 'detuning': det, 'valid': valid, 'weights': w, 'dtau_s': delta_tau_s,
        'residual_global': r_glob, 'residual_per_trace': r_per, 'phase_deg': result['phase'],
        'global_offset_deg': float(deg(glob)), 'per_trace_offset': off, 'offset_scatter_deg': off_sigma,
        'stats': stats,
        'explained_global': explained(stats['no_delay_removed_global_offset'], stats['delay_removed_global_offset']),
        'explained_per_trace': explained(stats['no_delay_removed_per_trace_offset'], stats['delay_removed_per_trace_offset']),
        'predicted_span_deg': float(360 * abs(delta_tau_s) * (f0[-1] - f0[0])),
        'predicted_window_deg': float(360 * abs(delta_tau_s) * (det[-1] - det[0])),
        'n_valid_traces': int((w > 0).any(axis=0).sum()), 'n_total': int(len(f0)),
        'center_row': n,
    }


def make_figure(d, cfg, path):
    # v1.0.11: no pyplot / matplotlib.use (that would switch the backend of the whole Viewer)
    from matplotlib import colormaps
    from matplotlib.figure import Figure
    f, det = d['f0'] / 1e9, d['detuning'] / 1e6
    zero = d['center_row']
    s = d['stats']
    fig = Figure(figsize=(13.5, 8.4), layout='constrained'); ax = fig.subplots(2, 2)

    pred = np.rad2deg(_wrap(-2 * np.pi * d['f0'] * d['dtau_s'] + np.deg2rad(d['global_offset_deg'])))
    meas = np.where(d['valid'][zero], d['phase_deg'][zero], np.nan)
    zoom = f <= f[0] + max(0.1, (f[-1] - f[0]) * 0.06)      # phase winds many turns: show a zoom
    ax[0, 0].plot(f[zoom], meas[zoom], 'o', ms=4, color='#23795b', label='measured (screened)')
    ax[0, 0].plot(f[zoom], pred[zoom], '-', lw=1, color='#ae6342', alpha=.7,
                  label=f"predicted from Δτ = {d['dtau_s']*1e9:g} ns (+ global offset)")
    ax[0, 0].set(title='Centre phase difference vs known delay (zoom, low-frequency end)', ylabel='Phase (deg)',
                 ylim=(-180, 230))
    ax[0, 0].legend(frameon=False, fontsize=8, loc='upper right', ncol=1)
    ax[0, 0].set_xlim(f[zoom][0], f[zoom][-1])

    res_c = np.where(d['valid'][zero], np.rad2deg(d['residual_global'][zero]), np.nan)
    ax[0, 1].plot(f, res_c, '.', ms=3.5, color='#34658c')
    ax[0, 1].axhline(0, color='#929ba4', lw=.8)
    ax[0, 1].set(title='Centre residual after removing known delay (global offset)', ylabel='Residual (deg)',
                 ylim=(-max(5, 1.2 * np.nanmax(np.abs(res_c))) if np.isfinite(res_c).any() else -5,
                       max(5, 1.2 * np.nanmax(np.abs(res_c))) if np.isfinite(res_c).any() else 5))

    im = ax[1, 0].pcolormesh(f, det, np.where(d['valid'], d['phase_deg'], np.nan), shading='nearest',
                             cmap='twilight', vmin=-180, vmax=180)
    fig.colorbar(im, ax=ax[1, 0], label='deg')
    ax[1, 0].set(title='Screened phase difference map (delay included)', ylabel='Detuning (MHz)')

    lim = float(np.clip(3 * s['delay_removed_global_offset'].get('rms_deg', 5), 2, 60))
    cmap = colormaps['RdBu_r'].copy()
    cmap.set_bad('#eeeeee')
    im2 = ax[1, 1].pcolormesh(f, det, np.rad2deg(d['residual_global']), shading='nearest', cmap=cmap, vmin=-lim, vmax=lim)
    fig.colorbar(im2, ax=ax[1, 1], label='deg', extend='both')
    ax[1, 1].set(title=(f"Residual map: RMS {s['no_delay_removed_global_offset']['rms_deg']:.3g}° → "
                        f"{s['delay_removed_global_offset']['rms_deg']:.3g}°"), ylabel='Detuning (MHz)')
    for a in ax.flat:
        a.set_xlabel('Matched resonance frequency (GHz)')
        if a is not ax[0, 0]:
            a.set_xlim(f[0], f[-1])
        a.grid(alpha=.12)
    fig.suptitle(f'Known group delay vs phase: {cfg.second_label} − {cfg.first_label}', fontsize=16)
    fig.supxlabel('Residual = phase NOT explained by the given delay. Descriptive only, not a confidence interval; '
                  'temperature-driven cable drift looks like delay.', fontsize=9)
    fig.savefig(path, dpi=160)


def make_report(d, cfg, tau_first_ns, tau_second_ns):
    s = d['stats']
    g0, g1, gm = (s['no_delay_removed_global_offset'], s['delay_removed_global_offset'],
                  s['sign_check_opposite_delay_global_offset'])
    p0, p1, pm = (s['no_delay_removed_per_trace_offset'], s['delay_removed_per_trace_offset'],
                  s['sign_check_opposite_delay_per_trace_offset'])
    pct = lambda x: 'n/a' if not np.isfinite(x) else f'{100*x:.3g}%'
    sign_ok = g1['rms_deg'] < gm['rms_deg']
    return f"""# 已知 group delay 對相位差的影響

第一份（{cfg.first_label}）delay = {tau_first_ns:g} ns，第二份（{cfg.second_label}）delay = {tau_second_ns:g} ns。
**Δτ = 第二 − 第一 = {d['dtau_s']*1e9:g} ns**。約定 S21 ∝ exp(−j2πfτ)，預測相位差 = −2πf·Δτ（f 為絕對頻率）。
本分析**不估計 delay**，只檢查這個已知 delay 能解釋多少實測相位差。

## 預測的 delay 效應大小

- 整個頻率範圍（{(d['f0'][-1]-d['f0'][0])/1e9:.3g} GHz）：相位累積約 {d['predicted_span_deg']:.4g}°。
- 單一共振的 ±{d['detuning'][-1]/1e6:g} MHz 視窗內：相位變化約 {d['predicted_window_deg']:.3g}°。

## 實測相位差扣掉已知 delay 之後（{d['n_valid_traces']} / {d['n_total']} 個共振頻率有可用資料）

| 殘餘相位（度） | RMS | 絕對值中位數 | 90 百分位 | 最大 |
|---|---:|---:|---:|---:|
| 未扣 delay，僅去全域偏移 | {g0['rms_deg']:.3g} | {g0['abs_median_deg']:.3g} | {g0['abs_p90_deg']:.3g} | {g0['abs_max_deg']:.3g} |
| **扣已知 delay，僅去全域偏移** | **{g1['rms_deg']:.3g}** | {g1['abs_median_deg']:.3g} | {g1['abs_p90_deg']:.3g} | {g1['abs_max_deg']:.3g} |
| 未扣 delay，每條 trace 各去偏移 | {p0['rms_deg']:.3g} | {p0['abs_median_deg']:.3g} | {p0['abs_p90_deg']:.3g} | {p0['abs_max_deg']:.3g} |
| 扣已知 delay，每條 trace 各去偏移 | {p1['rms_deg']:.3g} | {p1['abs_median_deg']:.3g} | {p1['abs_p90_deg']:.3g} | {p1['abs_max_deg']:.3g} |
| 正負號檢查：扣相反 delay（全域偏移） | {gm['rms_deg']:.3g} | {gm['abs_median_deg']:.3g} | {gm['abs_p90_deg']:.3g} | {gm['abs_max_deg']:.3g} |

- 已知 delay 解釋的相位變化（以方差計）：全域偏移 {pct(d['explained_global'])}；每條 trace 各去偏移 {pct(d['explained_per_trace'])}。
- 正負號檢查：{'扣預期方向的殘餘較小，符號與預期一致。' if sign_ok else '**扣相反方向反而殘餘較小或相當，請確認第一/第二份的 delay 與符號約定。**'}
- 扣 delay 後，各 trace 的偏移量隨頻率的散佈約 {d['offset_scatter_deg']:.3g}°（MAD）。
  若 delay 解釋了一切，這個偏移應該是常數；全域偏移估得 {d['global_offset_deg']:.3g}°。

## 解讀與限制

- 殘餘小：實測相位差與已知 delay 一致，delay 是主因。殘餘大：還有 delay 以外的因素（共振形狀、增益、模態混合、環境漂移、雜訊）。
- 兩次量測之間固定的相位偏移已被去除；共振頻率每次不同已用各 trace 谷底頻率配對處理。
- **溫度、濕度造成的線長變化本身就像 delay，這裡無法分開**；其隨時間的緩慢漂移若與 trace 順序/頻率相關，會留在殘餘裡。
- 殘餘是描述性的數字，不是信賴區間；相鄰頻點由內插產生、並非獨立樣本，也沒有重複量測可估相位雜訊。
- 以上只用通過敏感度篩選的點；被標記的點（NaN）不計入。
"""


def run(result, cfg):
    t1, t2 = cfg.delay_first_ns, cfg.delay_second_ns
    if t1 is None or t2 is None:
        raise ValueError('需要同時提供第一、第二份資料的 delay (ns)。')
    d = evaluate(result, (t2 - t1) * 1e-9)
    out = Path(cfg.output_dir).expanduser().resolve()
    out.mkdir(parents=True, exist_ok=True)
    names = {'delay_csv': 'delay_residual_by_frequency.csv', 'delay_summary': 'delay_summary.json',
             'delay_report': 'delay_report.md'}
    if not cfg.no_plots:
        names['delay_preview'] = 'delay_preview.png'
    paths = {k: out / f'{cfg.prefix}_{v}' for k, v in names.items()}
    existing = [p.name for p in paths.values() if p.exists()]
    if existing and not cfg.overwrite:
        raise FileExistsError('Delay 輸出已存在，請換輸出資料夾或勾選覆蓋: ' + ', '.join(existing))
    z = d['center_row']
    with paths['delay_csv'].open('w', newline='', encoding='utf-8') as fh:
        wr = csv.writer(fh)
        wr.writerow(['f0_GHz', 'center_phase_diff_deg', 'predicted_delay_phase_deg', 'center_residual_global_deg',
                     'trace_offset_after_delay_deg', 'trace_rms_residual_deg'])
        for i, f in enumerate(d['f0']):
            ok = d['valid'][z, i]
            col = d['residual_per_trace'][:, i]
            rms = np.nan if not np.isfinite(col).any() else np.sqrt(np.nanmean(np.rad2deg(col)**2))
            wr.writerow([f'{f/1e9:.6f}',
                         f"{d['phase_deg'][z, i]:.4f}" if ok else '',
                         f"{np.rad2deg(_wrap(-2*np.pi*f*d['dtau_s'])):.4f}",
                         f"{np.rad2deg(d['residual_global'][z, i]):.4f}" if ok else '',
                         '' if not np.isfinite(d['per_trace_offset'][i]) else f"{np.rad2deg(d['per_trace_offset'][i]):.4f}",
                         '' if not np.isfinite(rms) else f'{rms:.4f}'])
    summary = {'convention': 'delta_tau = tau_second - tau_first; S21 ~ exp(-j 2 pi f tau); predicted dphi = -2 pi f delta_tau',
               'delay_first_ns': t1, 'delay_second_ns': t2, 'delta_tau_ns': (t2 - t1),
               'global_offset_deg': d['global_offset_deg'], 'offset_scatter_deg_after_delay': d['offset_scatter_deg'],
               'variance_explained_global_offset': d['explained_global'],
               'variance_explained_per_trace_offset': d['explained_per_trace'],
               'residual_stats_deg': d['stats'],
               'warning': 'Descriptive, not a confidence interval. Temperature/humidity cable drift acts like delay and is not separable.'}
    paths['delay_summary'].write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding='utf-8')
    paths['delay_report'].write_text(make_report(d, cfg, t1, t2), encoding='utf-8')
    if not cfg.no_plots:
        make_figure(d, cfg, paths['delay_preview'])
    return d, paths
