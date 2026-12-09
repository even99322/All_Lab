"""離線讀檔（報告第 05 節）：labcontrol-nc/1 與 Labber HDF5。只讀；不執行檔內任何設定或腳本欄位。

方向由 shape、座標與 channel mapping 驗證，不靠副檔名或檔名。電流單位由 metadata 核對：
- labcontrol-nc/1：座標存顯示單位（例如 mA），attrs 的 si_scale 是「顯示值 = SI 值 × si_scale」
- Labber：Data/Channel names ＋ Channels 表的單位；找不到單位時不換算（I_node_A = None），旗標
  CURRENT_UNIT_UNVERIFIED，原始值留在 source。
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from .background import Background
from .frame import MeasurementFrame


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def detect(path: Path) -> str:
    import h5py

    with h5py.File(path, "r") as h:
        if str(h.attrs.get("schema", "")).startswith("labcontrol-nc/"):
            return "labcontrol-nc"
        if "Traces" in h and "Data" in h:
            return "labber"
    raise ValueError(f"{path.name}：不是 labcontrol-nc/1，也不是 Labber HDF5（看 schema 屬性與 Traces / Data 群組）")


def _pre_bg(path: Path, meta: Dict[str, Any]) -> str:
    """資料是否已在別處做過背景相除：檔名 _debg 或 metadata 記錄 → 'pre:<檔名雜湊>'（無法核對背景版本）。"""
    blob = json.dumps(meta, ensure_ascii=False, default=str).lower() if meta else ""
    if "_debg" in path.stem.lower() or "debackground" in blob:
        return "pre:" + hashlib.sha256(path.name.encode()).hexdigest()[:12]
    return "none"


# ---- labcontrol-nc/1 -------------------------------------------------------------------------------
def read_labcontrol_nc(path: str | Path, channel: str = "S21", current_axis: Optional[str] = None,
                       **frame_kw: Any) -> Tuple[List[MeasurementFrame], Dict[str, Any]]:
    import xarray as xr

    from ...data.writers.netcdf import var_name

    path = Path(path)
    info: Dict[str, Any] = {"format": "labcontrol-nc/1", "file": path.name, "sha256": file_sha256(path)}
    ds = xr.open_dataset(path, engine="h5netcdf")
    try:
        if ds.attrs.get("schema") != "labcontrol-nc/1":
            raise ValueError(f"schema = {ds.attrs.get('schema')!r}，不是 labcontrol-nc/1")
        try:
            meta = json.loads(ds.attrs.get("labcontrol") or "{}")
        except ValueError:
            meta = {}
        v = var_name(channel)
        if v not in ds:
            cands = [k for k in ds.data_vars if ds[k].attrs.get("channel") == channel]
            if not cands:
                raise ValueError(f"找不到通道 {channel}（有：{', '.join(map(str, ds.data_vars))}）")
            v = cands[0]
        da = ds[v]
        xdim = da.dims[-1]
        xunit = str(ds[xdim].attrs.get("units", ""))
        if xunit not in ("Hz", ""):
            raise ValueError(f"頻率座標單位是 {xunit!r}，不是 Hz（不默默換尺度）")
        freq = np.asarray(ds[xdim].values, dtype=np.float64)
        vals = da.values
        dtype = str(vals.dtype)
        info.update(channel=channel, variable=v, dims=list(da.dims), shape=list(vals.shape), source_dtype=dtype)
        axes = list(da.dims[:-1])
        cur = current_axis or next((a for a in axes if "point" != a), None)
        flat = vals.reshape((-1, vals.shape[-1]))
        ts = ds["timestamp"].values.reshape(-1) if "timestamp" in ds else np.full(flat.shape[0], np.nan)
        grids = np.meshgrid(*[ds[a].values for a in axes], indexing="ij") if axes else []
        frames = []
        pre = _pre_bg(path, meta)
        for k in range(flat.shape[0]):
            row = flat[k]
            if not np.any(np.isfinite(row)):
                continue                                    # 沒量到的格子
            I_A = None
            src = {"file": path.name, "sha256": info["sha256"], "index": k, "source_dtype": dtype}
            for a, g in zip(axes, grids):
                src[a] = float(g.reshape(-1)[k])
            if cur in axes:
                attrs = ds[cur].attrs
                sc = float(attrs.get("si_scale", 1.0) or 1.0)
                if attrs.get("si_units") in ("A",):
                    I_A = src[cur] / sc
            t = ts[k] if k < ts.size else np.nan
            import datetime as _dt

            acq = _dt.datetime.fromtimestamp(float(t), _dt.timezone.utc).astimezone().isoformat() if np.isfinite(t) else ""
            frames.append(MeasurementFrame(
                frequency_Hz=freq, S_raw=row, source_dtype=dtype, channel_name=channel, I_node_A=I_A,
                current_axis=cur or "", acquired_at=acq, background_id=pre, source=src,
                complete=bool(np.all(np.isfinite(row))), **frame_kw))
        info["n_frames"] = len(frames)
        info["background"] = pre
        return frames, info
    finally:
        ds.close()


# ---- Labber HDF5 -----------------------------------------------------------------------------------
def _names(arr) -> List[str]:
    a = np.asarray(arr)
    if a.dtype.names:
        a = a[a.dtype.names[0]]
    return [x.decode() if isinstance(x, bytes) else str(x) for x in a.reshape(-1)]


def _channel_units(h) -> Dict[str, str]:
    units: Dict[str, str] = {}
    if "Channels" in h:
        tab = h["Channels"][()]
        if tab.dtype.names:
            ucol = next((n for n in tab.dtype.names if "unitphys" in n.lower()), None) or \
                next((n for n in tab.dtype.names if "unit" in n.lower()), None)
            ncol = next((n for n in tab.dtype.names if n.lower() == "name"), tab.dtype.names[0])
            if ucol:
                for row in tab:
                    n = row[ncol].decode() if isinstance(row[ncol], bytes) else str(row[ncol])
                    u = row[ucol].decode() if isinstance(row[ucol], bytes) else str(row[ucol])
                    units[n] = u
    return units


def read_labber(path: str | Path, channel: str = "VNA - S21", current_channel: Optional[str] = None,
                **frame_kw: Any) -> Tuple[List[MeasurementFrame], Dict[str, Any]]:
    import h5py

    path = Path(path)
    info: Dict[str, Any] = {"format": "labber-hdf5", "file": path.name, "sha256": file_sha256(path), "flags": []}
    with h5py.File(path, "r") as h:
        tr = h["Traces"]
        if channel not in tr:
            raise ValueError(f"Traces 裡沒有 {channel!r}（有：{', '.join(k for k in tr if not k.endswith(('_t0dt', '_N')))}）")
        raw = tr[channel][()]
        dtype = str(raw.dtype)
        if raw.ndim == 2:
            raw = raw[:, :, None]
        if raw.ndim != 3 or raw.shape[1] != 2:
            raise ValueError(f"{channel} 的 shape {raw.shape} 不是 [N_freq, 2, N_trace]（需要實虛兩欄；只有 dB 不接受）")
        t0dt = np.asarray(tr[channel + "_t0dt"][()], dtype=float).reshape(-1, 2)
        n_freq, _, n_tr = raw.shape
        if t0dt.shape[0] not in (1, n_tr):
            raise ValueError(f"t0dt 有 {t0dt.shape[0]} 列，跟 trace 數 {n_tr} 不符")
        names = _names(h["Data"]["Channel names"][()]) if "Channel names" in h["Data"] else []
        data = np.asarray(h["Data"]["Data"][()], dtype=float) if "Data" in h["Data"] else np.zeros((0, 0, 0))
        units = _channel_units(h)
        meta = {k: (v.decode() if isinstance(v, bytes) else v) for k, v in h.attrs.items()
                if isinstance(v, (str, bytes, int, float))}
    info.update(channel=channel, shape=list(raw.shape), source_dtype=dtype, channel_names=names, units=units)
    # 電流：指定或找名稱含 Current 的通道
    cur_names = [n for n in names if "current" in n.lower()]
    cur = current_channel or (cur_names[0] if len(cur_names) == 1 else None)
    info["current_candidates"] = cur_names
    cur_vals = None
    if cur is not None and cur in names and data.ndim == 3:
        ci = names.index(cur)
        n_in, _, n_out = data.shape
        flat = data[:, ci, :].reshape(-1, order="F")       # inner 最快
        if flat.size == n_tr:
            cur_vals = flat
        else:
            info["flags"].append("TRACE_STEP_MAPPING_UNVERIFIED")
    unit = units.get(cur or "", "")
    scale = {"A": 1.0, "mA": 1e-3, "uA": 1e-6, "µA": 1e-6}.get(unit)
    if cur is not None and scale is None:
        info["flags"].append("CURRENT_UNIT_UNVERIFIED")
    info["current_channel"] = cur
    info["current_unit"] = unit or "unknown"
    pre = _pre_bg(path, meta)
    frames = []
    for k in range(n_tr):
        t0, dt = t0dt[k if t0dt.shape[0] > 1 else 0]
        f = t0 + dt * np.arange(n_freq)
        S = raw[:, 0, k].astype(np.float64) + 1j * raw[:, 1, k].astype(np.float64)
        src = {"file": path.name, "sha256": info["sha256"], "trace": k, "source_dtype": dtype}
        I_A = None
        if cur_vals is not None:
            src["current_raw"] = float(cur_vals[k])
            src["current_unit"] = unit or "unknown"
            if scale is not None:
                I_A = float(cur_vals[k]) * scale
        frames.append(MeasurementFrame(frequency_Hz=f, S_raw=S, source_dtype=dtype, channel_name=channel,
                                       I_node_A=I_A, current_axis=cur or "", background_id=pre, source=src,
                                       **frame_kw))
    info["n_frames"] = len(frames)
    info["background"] = pre
    return frames, info


def read_any(path: str | Path, channel: Optional[str] = None, **kw: Any) -> Tuple[List[MeasurementFrame], Dict[str, Any]]:
    path = Path(path)
    kind = detect(path)
    if kind == "labcontrol-nc":
        return read_labcontrol_nc(path, channel or "S21", **kw)
    return read_labber(path, channel or "VNA - S21", **kw)


def read_background(path: str | Path, channel: Optional[str] = None, index: int = 0) -> Background:
    frames, info = read_any(path, channel)
    if not frames:
        raise ValueError(f"{Path(path).name} 沒有可用的背景 trace")
    fr = frames[min(index, len(frames) - 1)]
    if not np.iscomplexobj(fr.S_raw):
        raise ValueError("背景沒有複數 I/Q")
    return Background(fr.frequency_Hz, fr.S_raw, source=f"{info['file']}#{index} sha256={info['sha256'][:16]}")
