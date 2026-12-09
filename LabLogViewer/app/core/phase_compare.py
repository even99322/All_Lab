"""Resonance-matched phase comparison (Compare Traces > Resonance-matched comparison).

Moved from the standalone tool LabLogViewer/phase_compare_tool_claude/compare_phase.py (2026-10-17,
validated on the 50 ns / 25 ns Flux-dep pair: 391 resonance centres, 309 pass). The calculation below
is that tool's code unchanged, so results match it point for point; what is new:

* ``sweep_from_experiment`` reads the complex trace through LabLogViewer's reader (Labber HDF5 and
  Lab Control .nc), flattening every step axis into traces in Labber's order (first step fastest);
* ``CompareConfig`` holds the parameters the command line used to;
* ``save_outputs`` writes Labber files with the native-metadata copy for Labber sources, and with the
  built-in Labber writer for other sources.
"""
from __future__ import annotations

import csv
from dataclasses import dataclass
import json
from pathlib import Path
import tempfile

import h5py
import numpy as np
from scipy.interpolate import PchipInterpolator


@dataclass
class RawSweep:
    path: Path
    channel: str
    start_hz: float
    step_hz: float
    z: np.ndarray
    power: np.ndarray
    finite_traces: np.ndarray

    @property
    def stop_hz(self):
        return self.start_hz + (len(self.z) - 1) * self.step_hz


@dataclass
class Profiles:
    centers: np.ndarray
    z: np.ndarray
    trace_indices: np.ndarray
    ambiguous_ranges: list[tuple[float, float]]


def decode(value):
    return value.decode('utf-8') if isinstance(value, bytes) else str(value)


def phase_difference(first, second):
    """Second minus first; wrapped radians converted to degrees."""
    product = second * np.conj(first)
    return np.where(np.abs(product) > 0, np.rad2deg(np.angle(product)), np.nan)


def phase_change(reference_deg, other_deg):
    return np.rad2deg(np.angle(np.exp(1j * np.deg2rad(other_deg - reference_deg))))


def phase_stats(values):
    x = np.asarray(values)
    x = x[np.isfinite(x)]
    if not len(x):
        return {'n': 0}
    return {'n': int(len(x)),
            'circular_mean_deg': float(np.rad2deg(np.angle(np.mean(np.exp(1j*np.deg2rad(x)))))),
            'abs_median_deg': float(np.median(np.abs(x))),
            'abs_p90_deg': float(np.quantile(np.abs(x), .9)),
            'abs_max_deg': float(np.max(np.abs(x)))}


def read_sweep(path, channel):
    path = Path(path).expanduser().resolve()
    with h5py.File(path, 'r') as h:
        ds = h[f'Traces/{channel}']
        if ds.ndim != 3 or ds.shape[1] != 2 or not bool(ds.attrs.get('complex', False)):
            raise ValueError(f'{path.name}: expected complex trace shape (frequency, 2, trace).')
        meta = np.asarray(h[f'Traces/{channel}_t0dt'][()]).reshape(-1, 2)
        if not np.allclose(meta, meta[0], rtol=0, atol=1e-6):
            raise ValueError('Different frequency grids per trace are not supported.')
        start, step = map(float, meta[0])
        if not np.isfinite([start, step]).all() or step <= 0:
            raise ValueError('Expected an increasing, uniform frequency grid in Hz.')
        n = np.asarray(h[f'Traces/{channel}_N'][()]).ravel()
        if not np.all(n == ds.shape[0]):
            raise ValueError('Trace length disagrees with the native _N metadata.')
        raw = ds[()]
        z = raw[:, 0, :].astype(float) + 1j * raw[:, 1, :].astype(float)
    finite = np.isfinite(z).all(axis=0)
    if finite.sum() < 4:
        raise ValueError('At least four finite original traces are needed.')
    return RawSweep(path, channel, start, step, z, np.abs(z)**2, finite)


def extract_profiles(raw, detuning, mode='parabolic', search_band=None, ambiguity_padding=5e6):
    """Locate each dominant notch, then resample its ORIGINAL complex S21."""
    frequency = raw.start_hz + np.arange(len(raw.z)) * raw.step_hz
    search = np.arange(len(frequency))
    if search_band is not None:
        search = search[(frequency >= search_band[0]) & (frequency <= search_band[1])]
        if len(search) < 7:
            raise ValueError('The notch search band contains fewer than seven frequency samples.')
    usable_power = np.where(np.isfinite(raw.power[search]), raw.power[search], np.inf)
    k = search[np.argmin(usable_power, axis=0)]
    j = np.arange(len(k))
    kc = np.clip(k, 1, len(frequency)-2)
    ym, y0, yp = raw.power[kc-1, j], raw.power[kc, j], raw.power[kc+1, j]
    curvature = ym - 2*y0 + yp
    off = np.zeros(len(k))
    np.divide(.5*(ym-yp), curvature, out=off, where=np.isfinite(curvature) & (curvature > 0))
    off = np.clip(off, -.5, .5)
    if mode in ('quadratic5', 'quartic7'):
        radius, degree = (2, 2) if mode == 'quadratic5' else (3, 4)
        xx = np.arange(-radius, radius+1, dtype=float)
        for trace, kk in enumerate(k):
            if not raw.finite_traces[trace] or kk < radius or kk >= len(frequency)-radius:
                continue
            coef = np.polynomial.polynomial.polyfit(xx, raw.power[kk-radius:kk+radius+1, trace], degree)
            derivative = np.polynomial.polynomial.polyder(coef)
            second = np.polynomial.polynomial.polyder(derivative)
            roots = np.polynomial.polynomial.polyroots(derivative)
            candidates = [r.real for r in roots if abs(r.imag) < 1e-9 and abs(r.real) <= .75
                          and np.polynomial.polynomial.polyval(r.real, second) > 0]
            if candidates:
                off[trace] = min(candidates, key=lambda r: np.polynomial.polynomial.polyval(r, coef))
    elif mode != 'parabolic':
        raise ValueError(f'Unknown center fit: {mode}')
    c = raw.start_hz + (k+off)*raw.step_hz
    valid = (raw.finite_traces & (k > search[0]) & (k < search[-1])
             & (c+detuning[0] >= raw.start_hz) & (c+detuning[-1] <= raw.stop_hz))
    j, c = j[valid], c[valid]
    if len(c) < 4:
        raise ValueError(f'{raw.path.name}: fewer than four complete notch profiles remain.')
    ambiguous = []
    for i in np.where(np.diff(c) <= 0)[0]:
        ambiguous.append((min(c[i:i+2])-ambiguity_padding, max(c[i:i+2])+ambiguity_padding))
    order = np.argsort(c, kind='stable')
    j, c = j[order], c[order]
    if np.any(np.diff(c) <= 1e-3):
        raise ValueError('Repeated notch frequencies make the matching ambiguous. Select a single branch with --search-band-ghz.')
    q = (c[None, :] + detuning[:, None] - raw.start_hz) / raw.step_hz
    lo = np.clip(np.floor(q).astype(int), 0, len(frequency)-2)
    w = q-lo
    profiles = raw.z[lo, j[None, :]]*(1-w) + raw.z[lo+1, j[None, :]]*w
    return Profiles(c, profiles, j, ambiguous)


def interpolate_profiles(source, grid, mode='complex_linear'):
    c, z = source.centers, source.z
    if np.any(grid < c[0]) or np.any(grid > c[-1]):
        raise ValueError('Frequency interpolation would require extrapolation.')
    hi = np.clip(np.searchsorted(c, grid, side='right'), 1, len(c)-1)
    lo = hi-1
    w = (grid-c[lo])/(c[hi]-c[lo])
    if mode == 'pchip':
        result = (PchipInterpolator(c, z.real, axis=1, extrapolate=False)(grid)
                  + 1j*PchipInterpolator(c, z.imag, axis=1, extrapolate=False)(grid))
    elif mode == 'circular':
        phase = np.angle(z[:, lo]) + w[None, :]*np.angle(z[:, hi]*np.conj(z[:, lo]))
        magnitude = np.abs(z[:, lo])*(1-w) + np.abs(z[:, hi])*w
        result = magnitude*np.exp(1j*phase)
    elif mode == 'complex_linear':
        result = z[:, lo]*(1-w) + z[:, hi]*w
    else:
        raise ValueError(f'Unknown interpolation: {mode}')
    support = np.minimum(np.abs(z[:, lo]), np.abs(z[:, hi]))
    span = np.abs(np.rad2deg(np.angle(z[:, hi]*np.conj(z[:, lo]))))
    return result, support, span


def in_ranges(frequency, ranges):
    result = np.zeros(np.shape(frequency), dtype=bool)
    for low, high in ranges:
        result |= (frequency >= low) & (frequency <= high)
    return result


def reconstruction_check(source, detuning, ranges, cfg):
    c, z = source.centers, source.z
    j = np.arange(1, len(c)-1)
    padding = cfg.f0_step_mhz*1e6
    j = j[~in_ranges(c[j], [(a-padding, b+padding) for a, b in ranges])]
    if not len(j):
        return {'n': 0, 'note': 'No usable interior traces for reconstruction.'}
    w = (c[j]-c[j-1])/(c[j+1]-c[j-1])
    estimate = z[:, j-1]*(1-w) + z[:, j+1]*w
    truth = z[:, j]
    error = phase_difference(truth, estimate)
    support = np.minimum.reduce([np.abs(truth), np.abs(estimate), np.abs(z[:, j-1]), np.abs(z[:, j+1])])
    span = np.abs(np.rad2deg(np.angle(z[:, j+1]*np.conj(z[:, j-1]))))
    ok = (support >= cfg.min_amplitude) & (span <= cfg.max_neighbor_phase_deg)
    zero = len(detuning)//2
    return {'center_phase_reconstruction_error_deg': phase_stats(error[zero, ok[zero]]),
            'core_within_2MHz_phase_reconstruction_error_deg': phase_stats(error[ok & (np.abs(detuning[:, None]) <= 2e6)]),
            'all_points_phase_reconstruction_error_deg': phase_stats(error[ok]),
            'note': 'Leave-one-out brackets are about twice as wide as production brackets. This is an interpolation/sampling stress test, NOT a measured phase-noise uncertainty or confidence interval.'}


def analyze(first, second, cfg):
    step = (cfg.detuning_step_mhz*1e6 if cfg.detuning_step_mhz is not None
            else max(first.step_hz, second.step_hz))
    n = int(round(cfg.window_mhz*1e6/step))
    if n < 1 or not np.isclose(n*step, cfg.window_mhz*1e6, rtol=1e-8, atol=1e-3):
        raise ValueError('The detuning half-window must be a positive integer multiple of its sampling step.')
    detuning = np.arange(-n, n+1)*step
    band = None if cfg.search_band_ghz is None else np.array(cfg.search_band_ghz)*1e9
    fits = {}
    for mode in ('parabolic', 'quadratic5', 'quartic7'):
        fits[mode] = [extract_profiles(raw, detuning, mode, band, cfg.f0_step_mhz*1e6)
                      for raw in (first, second)]
    # All fitting alternatives must support the common grid without extrapolation.
    low = max(p.centers[0] for pair in fits.values() for p in pair)
    high = min(p.centers[-1] for pair in fits.values() for p in pair)
    if cfg.f0_range_ghz is not None:
        low, high = max(low, cfg.f0_range_ghz[0]*1e9), min(high, cfg.f0_range_ghz[1]*1e9)
    spacing = cfg.f0_step_mhz*1e6
    low, high = np.ceil(low/spacing)*spacing, np.floor(high/spacing)*spacing
    if high <= low:
        raise ValueError('The two sweeps do not share at least two requested resonance frequencies.')
    grid = low + np.arange(int(round((high-low)/spacing))+1)*spacing
    sources = fits['parabolic']
    a, support_a, span_a = interpolate_profiles(sources[0], grid)
    b, support_b, span_b = interpolate_profiles(sources[1], grid)
    phase = phase_difference(a, b)
    sensitivity = np.zeros_like(phase)
    changes = {}
    for mode in ('circular', 'pchip'):
        va = interpolate_profiles(sources[0], grid, mode)[0]
        vb = interpolate_profiles(sources[1], grid, mode)[0]
        changes[mode] = phase_change(phase, phase_difference(va, vb))
    for mode in ('quadratic5', 'quartic7'):
        va = interpolate_profiles(fits[mode][0], grid)[0]
        vb = interpolate_profiles(fits[mode][1], grid)[0]
        changes[mode] = phase_change(phase, phase_difference(va, vb))
    for change in changes.values():
        sensitivity = np.maximum(sensitivity, np.abs(change))
    support = np.minimum.reduce([np.abs(a), np.abs(b), support_a, support_b])
    span = np.maximum(span_a, span_b)
    ranges = [(float(x)*1e9, float(y)*1e9) for x, y in cfg.exclude_ghz]
    if not cfg.no_auto_exclude:
        ranges += [interval for p in sources for interval in p.ambiguous_ranges]
    excluded = in_ranges(grid, ranges)
    mask = (np.isfinite(phase) & (support >= cfg.min_amplitude)
            & (span <= cfg.max_neighbor_phase_deg) & (sensitivity <= cfg.max_sensitivity_deg)
            & ~excluded[None, :])
    screened = np.where(mask, phase, np.nan)
    summary = {
        'operation': 'arg(S_second * conj(S_first)), wrapped degrees, matched by dominant-resonance frequency; current is NOT used for matching',
        'first_label': cfg.first_label, 'second_label': cfg.second_label,
        'source_files': [str(first.path), str(second.path)],
        'source_frequency_grids_Hz': [{'start': r.start_hz, 'stop': r.stop_hz, 'step': r.step_hz,
                                       'traces': r.z.shape[1], 'finite_traces': int(r.finite_traces.sum())}
                                      for r in (first, second)],
        'valid_source_trace_counts': [len(p.centers) for p in sources],
        'frequency_range_Hz': [float(grid[0]), float(grid[-1])], 'frequency_step_Hz': spacing,
        'detuning_range_Hz': [float(detuning[0]), float(detuning[-1])], 'detuning_step_Hz': step,
        'display': 'Select Phase in Labber. HDF5 stores unit complex phasors exp(i*phase_difference); its magnitude is not transmission.',
        'no_additional_delay_phase_or_gain_compensation': True,
        'screening': {'minimum_linear_amplitude': cfg.min_amplitude,
                      'maximum_neighbor_phase_span_deg': cfg.max_neighbor_phase_deg,
                      'maximum_method_sensitivity_deg': cfg.max_sensitivity_deg,
                      'excluded_frequency_ranges_GHz': [[x/1e9, y/1e9] for x, y in ranges],
                      'warning': 'Sensitivity choices, NOT statistical confidence, measured phase accuracy, or SNR-derived thresholds.'},
        'center_unfiltered': phase_stats(phase[n]),
        'screened_center': phase_stats(phase[n, mask[n]]),
        'screened_core_within_2MHz': phase_stats(phase[mask & (np.abs(detuning[:, None]) <= 2e6)]),
        'screened_center_count': int(mask[n].sum()), 'total_center_count': len(grid),
        'screened_all_points': phase_stats(phase[mask]), 'screened_fraction_all': float(mask.mean()),
        'method_changes_at_screened_centers': {name: phase_stats(change[n, mask[n]]) for name, change in changes.items()},
        'within_run_reconstruction': {label: reconstruction_check(p, detuning, ranges, cfg)
                                      for label, p in zip(('first', 'second'), sources)},
        'limitations': ['Deep minima and nearby branches can make phase unstable.',
                        'Matching removes notch-position differences and cannot assess frequency drift.',
                        'Separate runs cannot isolate delay from other changes or background references.',
                        'No repeat-measurement phase-noise estimate or calibrated confidence interval is available.']}
    return {'f0': grid, 'detuning': detuning, 'phase': phase, 'screened_phase': screened,
            'mask': mask, 'sensitivity': sensitivity, 'support': support, 'span': span,
            'first': a, 'second': b, 'summary': summary, 'excluded': excluded}


def replace_dataset(group, name, values):
    old = group[name]
    attrs, dtype = dict(old.attrs), old.dtype
    compression, options = old.compression, old.compression_opts
    del group[name]
    kw = {'compression': compression, 'compression_opts': options} if compression else {}
    ds = group.create_dataset(name, data=values, dtype=dtype, **kw)
    for key, value in attrs.items():
        ds.attrs[key] = value
    return ds


def write_labber(template, destination, channel, phasors, x_axis, x_name, sweep, sweep_name, description):
    """Fresh copy of native metadata, with consistent derived axes and I/Q data."""
    if destination.resolve() == template.resolve():
        raise ValueError('An input file must never be used as an output path.')
    if phasors.shape != (len(x_axis), len(sweep)) or np.isinf(phasors).any():
        raise ValueError('Invalid output shape or infinite data.')
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(prefix='.phase-', suffix='.hdf5', dir=destination.parent, delete=False) as stream:
            temporary = Path(stream.name)
        with h5py.File(template, 'r') as src, h5py.File(temporary, 'w') as out:
            required = ('Channels', 'Data', 'Step list', 'Step config', 'Log list', 'Traces')
            if any(name not in src for name in required):
                raise ValueError('The native Labber metadata needed to write output are missing.')
            for key, value in src.attrs.items():
                out.attrs[key] = value
            for key in src:
                if key != 'Traces':
                    src.copy(key, out)
            logs = src['Log list'][()]
            selected = np.array([decode(v) == channel for v in logs['channel_name']])
            if selected.sum() != 1:
                raise ValueError(f'Cannot find a unique {channel!r} log channel.')
            replace_dataset(out, 'Log list', logs[selected])
            source_ds = src[f'Traces/{channel}']
            packed = np.stack([phasors.real, phasors.imag], axis=1).astype(source_ds.dtype)
            group = out.create_group('Traces')
            for key, value in src['Traces'].attrs.items():
                group.attrs[key] = value
            ds = group.create_dataset(channel, data=packed, chunks=(len(x_axis), 2, 1), compression='gzip', compression_opts=4)
            for key, value in source_ds.attrs.items():
                ds.attrs[key] = value
            ds.attrs['complex'], ds.attrs['x, name'], ds.attrs['x, unit'] = True, x_name, 'Hz'
            group.create_dataset(channel+'_N', data=np.array([len(x_axis)], dtype=src[f'Traces/{channel}_N'].dtype))
            group.create_dataset(channel+'_t0dt', data=np.array([[x_axis[0], x_axis[1]-x_axis[0]]]))
            group.create_dataset('Time stamp', data=np.zeros(len(sweep)), compression='gzip')

            data = out['Data']
            old_indices = np.asarray(data.attrs['Step index'], dtype=int)
            primary = int(old_indices[0])
            steps = out['Step list'][()]
            original_name = decode(steps['channel_name'][primary])
            original_names = src['Data/Channel names'][()]
            original_values = np.asarray(src['Data/Data'][0]).reshape(len(original_names), -1)[:, 0]
            inherited = {decode(row['name']): float(value) for row, value in zip(original_names, original_values)}
            fixed = {int(i): float(v) for i, v in zip(data.attrs['Fixed step index'], data.attrs['Fixed step values'])}
            for i, row in enumerate(steps):
                if i == primary or i in fixed:
                    continue
                name = decode(row['channel_name'])
                if name in inherited:
                    fixed[i] = inherited[name]
                else:
                    items = src[f'Step config/{name}/Step items'][()]
                    fixed[i] = float(items['single'][0])
            names = original_names[:1].copy()
            names['name'][0] = sweep_name
            if 'info' in names.dtype.names:
                names['info'][0] = 'Derived coordinate; matched by resonance frequency, not current'
            replace_dataset(data, 'Channel names', names)
            replace_dataset(data, 'Data', sweep[:, None, None])
            for key, value in [('Step index', np.array([primary], np.int32)),
                               ('Fixed step index', np.array(sorted(fixed), np.int32)),
                               ('Fixed step values', np.array([fixed[i] for i in sorted(fixed)], float))]:
                del data.attrs[key]
                data.attrs[key] = value
            for g in (out, data):
                dims = np.ones_like(g.attrs['Step dimensions'])
                dims[primary] = len(sweep)
                g.attrs.modify('Step dimensions', dims)
            channels = out['Channels'][()]
            rows = np.array([decode(v) == original_name for v in channels['name']])
            if rows.sum() != 1:
                raise ValueError('Cannot identify the native scalar sweep channel.')
            index = np.flatnonzero(rows)[0]
            unit = 'Hz' if sweep_name == 'Resonance frequency' else ''
            for key, value in {'name': sweep_name, 'instrument': '', 'quantity': sweep_name,
                               'unitPhys': unit, 'unitInstr': unit, 'highLim': np.inf, 'lowLim': -np.inf}.items():
                channels[index][key] = value
            for i, row in enumerate(channels):
                if decode(row['name']) == channel:
                    channels[i]['unitPhys'] = channels[i]['unitInstr'] = ''
            out['Channels'][...] = channels
            steps['channel_name'][primary] = sweep_name
            if 'use_relations' in steps.dtype.names:
                steps['use_relations'] = False
            out['Step list'][...] = steps
            config = out['Step config']
            if original_name != sweep_name:
                if sweep_name in config:
                    raise ValueError('Derived sweep channel name already exists in the source.')
                config.move(original_name, sweep_name)
            ds = config[sweep_name]['Step items']
            values = ds[()]
            updates = {'range_type': 1 if len(sweep) > 1 else 0, 'single': sweep[0],
                       'start': sweep[0], 'stop': sweep[-1], 'center': (sweep[0]+sweep[-1])/2,
                       'span': sweep[-1]-sweep[0], 'step': sweep[1]-sweep[0] if len(sweep) > 1 else 0,
                       'n_pts': len(sweep), 'sweep_rate': 0.}
            for key, value in updates.items():
                if key in values.dtype.names:
                    values[key] = value
            ds[...] = values
            if 'Optimizer' in config[sweep_name] and 'Start value' in config[sweep_name]['Optimizer'].attrs:
                config[sweep_name]['Optimizer'].attrs.modify('Start value', sweep[0])
            for item in config.values():
                if 'Relation parameters' in item:
                    parameters = item['Relation parameters'][()]
                    mask = np.array([decode(v) == original_name for v in parameters['channel_name']])
                    if mask.any():
                        parameters['channel_name'][mask] = sweep_name
                        item['Relation parameters'][...] = parameters
            out.attrs['log_name'] = destination.stem
            out.attrs['comment'] = description + ' Source instrument settings are inherited metadata; trace time stamps are synthetic zeros, not a new acquisition.'

        # Reopen and check the actual native viewer values before replacing output.
        with h5py.File(temporary, 'r') as out:
            stored = out[f'Traces/{channel}'][()]
            if not np.array_equal(stored, packed, equal_nan=True):
                raise ValueError('Stored I/Q values failed verification.')
            if not np.array_equal(out['Data/Data'][:, 0, 0], sweep):
                raise ValueError('Stored sweep coordinates failed verification.')
            if decode(out['Data/Channel names'][0]['name']) != sweep_name:
                raise ValueError('Native sweep labels failed verification.')
            x0, dx = out[f'Traces/{channel}_t0dt'][0]
            if not np.allclose(x0+dx*np.arange(len(x_axis)), x_axis, rtol=0, atol=1e-5):
                raise ValueError('Stored frequency coordinates failed verification.')
            z = stored[:, 0, :] + 1j*stored[:, 1, :]
            good = np.isfinite(phasors)
            error = phase_difference(phasors[good], z[good])
            if error.size and np.max(np.abs(error)) > 1e-4:
                raise ValueError('Stored phase display failed verification.')
        temporary.replace(destination)
    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink()


def make_preview(result, cfg, path):
    # v1.0.11: no pyplot / matplotlib.use (that would switch the backend of the whole Viewer)
    from matplotlib import colormaps
    from matplotlib.figure import Figure
    r = result
    f, detuning = r['f0']/1e9, r['detuning']/1e6
    zero = len(detuning)//2
    fig = Figure(figsize=(13.5, 8.2), layout='constrained'); axes = fig.subplots(2, 2)
    gray, green = '#929ba4', '#23795b'
    axes[0, 0].plot(f, r['phase'][zero], color=gray, lw=.8, label='All computed values')
    axes[0, 0].plot(f, r['screened_phase'][zero], '.', color=green, ms=3, label='Pass sensitivity screen')
    axes[0, 0].set(title='Center phase difference: full range', ylabel='Second minus first (deg)', ylim=(-180, 180))
    axes[0, 0].legend(frameon=False, fontsize=9)
    axes[0, 1].plot(f, r['phase'][zero], '.', color=gray, ms=2.5)
    axes[0, 1].plot(f, r['screened_phase'][zero], '.', color=green, ms=3)
    axes[0, 1].axhline(0, color=gray, lw=.7)
    axes[0, 1].set(title='Center phase difference: zoom', ylabel='Second minus first (deg)', ylim=(-1, 1))
    axes[0, 1].text(.02, .97, f"{r['mask'][zero].sum()} / {len(f)} centers pass screen\n"
                            f"{(np.abs(r['phase'][zero]) > 1).sum()} values outside this zoom",
                      va='top', transform=axes[0, 1].transAxes, fontsize=9)
    cmap = colormaps['RdBu_r'].copy()
    cmap.set_bad('#eeeeee')
    image = axes[1, 0].pcolormesh(f, detuning, r['screened_phase'], shading='nearest', cmap=cmap, vmin=-1, vmax=1)
    axes[1, 0].set(title='Screened phase map; gray cells are flagged', ylabel='Detuning (MHz)',
                    ylim=(max(-5, detuning[0]), min(5, detuning[-1])))
    fig.colorbar(image, ax=axes[1, 0], label='Phase difference (deg)', extend='both')
    axes[1, 1].plot(f, np.maximum(r['sensitivity'][zero], 1e-4), color='#34658c')
    axes[1, 1].axhline(cfg.max_sensitivity_deg, color='#ae6342', ls='--', lw=1)
    axes[1, 1].set(title='Sensitivity to fitting / interpolation', ylabel='Maximum phase change (deg)', yscale='log')
    for ax in axes.flat:
        ax.set_xlabel('Matched resonance frequency (GHz)')
        ax.set_xlim(f[0], f[-1])
        ax.grid(alpha=.12)
    fig.suptitle(f'Phase difference: {cfg.second_label} minus {cfg.first_label}', fontsize=16)
    fig.supxlabel('Wrapped phase: arg(S_second * conjugate(S_first)). Screening is NOT statistical confidence.', fontsize=9)
    fig.savefig(path, dpi=160)


def write_report(summary, path):
    c = summary['screened_center']
    value = lambda data, key: '無可用值' if key not in data else f'{data[key]:.4g}'
    rows = []
    for name, data in summary['method_changes_at_screened_centers'].items():
        rows.append(f"| {name} | {value(data, 'abs_median_deg')}° | {value(data, 'abs_p90_deg')}° |")
    for label, data in summary['within_run_reconstruction'].items():
        error = data.get('center_phase_reconstruction_error_deg', {})
        rows.append(f"| {label} 留一重建 | {value(error, 'abs_median_deg')}° | {value(error, 'abs_p90_deg')}° |")
    path.write_text(f'''# 相位差結果與使用方式

相減順序：**{summary['second_label']} 減 {summary['first_label']}**。

`Δφ = arg(S_second × conj(S_first))`，包裹在 −180° 到 +180°。
以各條原始 trace 的主共振谷底頻率配對，不要求兩次量測的電流相同。
實部與虛部分別插值；沒有額外扣除相位常數、delay 斜率或調整增益。

## HDF5 開啟

檔案沿用第一份原始 Labber 的結構。選原通道的 **Phase** 顯示。
儲存值為 `exp(i Δφ)`：Phase 是相位差；Magnitude 固定 1，不代表傳輸振幅。
`by_frequency` 是中心曲線；`frequency_matched` 是頻率／detuning 二維圖；
`unfiltered` 保留未篩選計算值。NaN／空白表示被標記，不是 0°。

## 篩選及可信度

中心頻點共 {summary['total_center_count']} 個，通過敏感度篩選 {summary['screened_center_count']} 個。
通過頻點的相位差絕對值中位數約 {value(c, 'abs_median_deg')}°，90 百分位約 {value(c, 'abs_p90_deg')}°。
門檻、排除頻帶及來源檔完整記錄於 JSON。保留比例不是可信機率。

| 中心相位的敏感度檢查 | 絕對值中位數 | 90 百分位 |
|---|---:|---:|
{chr(10).join(rows)}

留一重建會用相鄰兩條 trace 重建被抽掉的資料；頻率跨度約為正常插值的兩倍。
這是較粗取樣的壓力測試，不是測量誤差棒，也不是儀器相位雜訊。
中心定位使用 3 點功率拋物線，並用 5 點二次式、7 點四次式交叉檢查。
另以圓周相位插值與 PCHIP 實虛部插值檢查方法敏感度。

這些門檻尚未由相位雜訊或重複量測校準；通過不代表誤差必定小於門檻。
深谷、快速相位轉動和多模態分支需保守解讀。兩次獨立量測的差異，不能全部歸因 delay。
配對刻意移除共振位置差異，因此不能拿這個結果評估峰位漂移。
原儀器設定為繼承的來源中繼資料；輸出時間戳記為零，並非另一次量測。
程式已重新開檔驗證相位與座標，但不會啟動你的 Labber 軟體。
''', encoding='utf-8')


def _save_outputs_native(result, first, second, cfg, writer=None):
    writer = writer or write_labber
    output = Path(cfg.output_dir).expanduser().resolve()
    output.mkdir(parents=True, exist_ok=True)
    suffixes = {'center': 'difference_by_frequency.hdf5', 'map': 'difference_frequency_matched.hdf5',
                'unfiltered': 'difference_frequency_matched_unfiltered.hdf5',
                'csv': 'difference_by_frequency.csv', 'summary': 'summary.json',
                'arrays': 'arrays.npz', 'report': 'method.md'}
    if not cfg.no_plots:
        suffixes['preview'] = 'preview.png'
    paths = {key: output/f'{cfg.prefix}_{suffix}' for key, suffix in suffixes.items()}
    if any(path.resolve() in (first.path, second.path) for path in paths.values()):
        raise ValueError('Output filenames collide with an input file.')
    existing = [path.name for path in paths.values() if path.exists()]
    if existing and not cfg.overwrite:
        raise FileExistsError('Outputs already exist. Choose another --output-dir or add --overwrite: '+', '.join(existing))
    r, grid, detuning = result, result['f0'], result['detuning']
    zero = len(detuning)//2
    unit = np.exp(1j*np.deg2rad(r['phase']))
    screened_unit = np.where(r['mask'], unit, complex(np.nan, np.nan))
    description = ('DERIVED PHASE DIFFERENCE: arg(S_second*conj(S_first)), wrapped to [-180,180] degrees. '
                   'Matched by dominant resonance frequency, NOT current. No additional phase/delay/gain correction. '
                   'Stored as unit complex phasor exp(i*DeltaPhase). Select PHASE display, not Real or Log Magnitude. ')
    writer(first.path, paths['center'], cfg.channel, screened_unit[zero, :, None], grid,
                 'Resonance frequency', np.array([0.]), 'Comparison index', description+'Screened center curve; flagged points are NaN.')
    writer(first.path, paths['map'], cfg.channel, screened_unit, detuning,
                 'Detuning from resonance', grid, 'Resonance frequency', description+'Screened phase map; flagged points are NaN.')
    writer(first.path, paths['unfiltered'], cfg.channel, unit, detuning,
                 'Detuning from resonance', grid, 'Resonance frequency', description+'UNFILTERED diagnostic phase map; sensitive points are retained.')
    with paths['csv'].open('w', newline='', encoding='utf-8-sig') as stream:
        writer = csv.writer(stream)
        writer.writerow(['resonance_frequency_GHz', 'phase_difference_deg_unfiltered', 'phase_difference_deg_screened',
                         'passes_sensitivity_screen', 'minimum_support_amplitude', 'neighbor_phase_span_deg', 'method_sensitivity_deg'])
        for j, f in enumerate(grid):
            writer.writerow([f/1e9, r['phase'][zero, j], r['screened_phase'][zero, j], int(r['mask'][zero, j]),
                             r['support'][zero, j], r['span'][zero, j], r['sensitivity'][zero, j]])
    np.savez_compressed(paths['arrays'], resonance_frequency_Hz=grid, detuning_Hz=detuning,
                        phase_difference_deg=r['phase'], screened_phase_difference_deg=r['screened_phase'],
                        passes_sensitivity_screen=r['mask'], method_sensitivity_deg=r['sensitivity'],
                        first_aligned_complex_S21=r['first'], second_aligned_complex_S21=r['second'])
    result['summary']['outputs'] = {key: str(path) for key, path in paths.items()}
    paths['summary'].write_text(json.dumps(result['summary'], ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    write_report(result['summary'], paths['report'])
    if not cfg.no_plots:
        make_preview(result, cfg, paths['preview'])
    return paths




# ---- LabLogViewer adapters ---------------------------------------------------------------

@dataclass
class CompareConfig:
    """Parameters of one comparison (the standalone tool's command-line options)."""
    f0_step_mhz: float = 5.0
    window_mhz: float = 20.0
    detuning_step_mhz: float | None = None
    f0_range_ghz: tuple | None = None
    search_band_ghz: tuple | None = None
    min_amplitude: float = 0.05
    max_neighbor_phase_deg: float = 60.0
    max_sensitivity_deg: float = 2.0
    exclude_ghz: list = None
    no_auto_exclude: bool = False
    first_label: str = "first"
    second_label: str = "second"
    channel: str = ""                 # the complex trace channel; the panel fills it in
    prefix: str = "phase"
    output_dir: str = "phase_results"
    no_plots: bool = False
    overwrite: bool = False
    delay_first_ns: float | None = None
    delay_second_ns: float | None = None

    def __post_init__(self):
        if self.exclude_ghz is None:
            self.exclude_ghz = []

    def validate(self) -> None:
        if not self.channel:
            raise ValueError("The reference file has no complex trace channel to compare.")
        for key in ("f0_step_mhz", "window_mhz", "min_amplitude", "max_neighbor_phase_deg", "max_sensitivity_deg"):
            value = getattr(self, key)
            if not np.isfinite(value) or value <= 0:
                raise ValueError(f"{key} must be positive and finite.")
        if self.detuning_step_mhz is not None and (not np.isfinite(self.detuning_step_mhz)
                                                   or self.detuning_step_mhz <= 0):
            raise ValueError("detuning_step_mhz must be positive and finite.")
        for band in [self.f0_range_ghz, self.search_band_ghz, *self.exclude_ghz]:
            if band is not None and (len(band) != 2 or not np.isfinite(band).all() or band[0] >= band[1]):
                raise ValueError("Each frequency band must contain finite increasing lower and upper bounds.")


def complex_channels(experiment) -> list[str]:
    """Trace channels that hold complex data (the ones a phase comparison can use)."""
    names = []
    for name, info in experiment.channels.items():
        if name in getattr(experiment, "vector_traces", {}) and (info.is_complex or info.is_vector):
            names.append(name)
    return names


def sweep_from_experiment(experiment, channel: str) -> RawSweep:
    """RawSweep (frequency x trace) from an open Experiment: the trace axis must be a uniform frequency in Hz;
    every step axis is flattened into traces, first step fastest, as Labber stores them."""
    from app.core.cache import CachedExperiment  # noqa: F401  (callers may pass a CachedExperiment)

    dims, array = experiment.get_full_nd_array(channel, transform="raw")
    array = np.asarray(array)
    if not np.iscomplexobj(array):
        raise ValueError(f"{channel}: a phase comparison needs complex data (an S-parameter).")
    frequency = dims[0]
    values = np.asarray(frequency.values, dtype=float)
    unit = (frequency.unit or "").strip().lower()
    scale = {"hz": 1.0, "khz": 1e3, "mhz": 1e6, "ghz": 1e9}.get(unit, 1.0)
    if values.size < 7 or not frequency.is_uniform or not np.all(np.diff(values) > 0):
        raise ValueError("Expected an increasing, uniform frequency grid on the trace axis.")
    z = array.reshape(array.shape[0], -1, order="F") if array.ndim > 1 else array[:, None]
    finite = np.isfinite(z).all(axis=0)
    if finite.sum() < 4:
        raise ValueError("At least four finite original traces are needed.")
    source = Path(str(getattr(experiment, "source_path", "") or "experiment"))
    start, step = float(values[0]) * scale, float(values[1] - values[0]) * scale
    return RawSweep(source, channel, start, step, z.astype(complex), np.abs(z) ** 2, finite)


def native_labber(path: Path) -> bool:
    try:
        with h5py.File(path, "r") as h:
            return all(name in h for name in ("Channels", "Data", "Step list", "Step config", "Log list", "Traces"))
    except OSError:
        return False


def write_builtin(destination: Path, channel: str, phasors, x_axis, x_name, sweep, sweep_name, description):
    """Labber file through LabLogViewer's own writer (sources that are not native Labber files)."""
    from app.core.labber_convert import Axis, Chan, Sweep, write_labber_builtin

    data = np.asarray(phasors).T                                   # (sweep, x)
    sweep_axis = Axis(sweep_name, "Hz" if sweep_name == "Resonance frequency" else "", np.asarray(sweep, float))
    chan = Chan(channel, "", data, "", x_name, "Hz", np.asarray(x_axis, float))
    temporary = destination.with_name("." + destination.name + ".tmp")
    write_labber_builtin(Sweep(destination.stem, [sweep_axis], [chan], comment=description), temporary)
    temporary.replace(destination)


def save_outputs(result, first, second, cfg):
    """The standalone tool's outputs; Labber files keep the first source's metadata when it is a Labber file."""
    if native_labber(first.path):
        return _save_outputs_native(result, first, second, cfg)
    return _save_outputs_native(result, first, second, cfg,
                                writer=lambda template, destination, channel, *rest: write_builtin(
                                    destination, channel, *rest))
