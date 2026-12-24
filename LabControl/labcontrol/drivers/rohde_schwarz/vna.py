"""Rohde & Schwarz R&S ZNA 向量網路分析儀。

指令依據：R&S ZNA User Manual 1178.6462.02 – 41，第 7 章 Command reference。
    [SENSe<Ch>:]FREQuency:STARt / STOP / CENTer / SPAN
    [SENSe<Ch>:]SWEep:POINts、[SENSe<Ch>:]SWEep:COUNt、[SENSe<Ch>:]SWEep:TIME?
    [SENSe<Ch>:]BANDwidth[:RESolution]   （儀器會把 IF 頻寬捨入到 1-1.5-2-3-5-7 級距 → 設定後讀回）
    [SENSe<Ch>:]AVERage[:STATe] / :COUNt / :CLEar
    SOURce<Ch>:POWer<Pt>[:LEVel][:IMMediate][:AMPlitude]
    OUTPut<Ch>[:STATe]
    INITiate<Ch>:CONTinuous、INITiate<Ch>[:IMMediate][:DUMMy]、*OPC / *ESR?
    CALCulate<Ch>:PARameter:CATalog?        （回傳 'Trc1,S21,Trc2,S11'，依通道）
    CALCulate:DATA:TRACe? '<Trace>', SDATa  （讀指定 trace，不改變 active trace）
    CALCulate<Chn>:DATA:STIMulus?           （實際頻率點）
    INSTrument:PORT:COUNt?                  （測試 port 數 → 可量的 S 參數 S11…Snn，例如 S31、S43）
    FORMat[:DATA] ASCii | REAL,64、FORMat:BORDer SWAPped
    SYSTem:ERRor[:NEXT]?
    [SENSe<Ch>:]CORRection:EDELay<PhyPt>[:TIME]?   （port offset 的延遲時間，只讀，記錄用）
    DISPlay[:WINDow<Wnd>]:CATalog?、DISPlay[:WINDow<Wnd>]:TRACe<WndTr>:CATalog?
    DISPlay[:WINDow<Wnd>]:TRACe<WndTr>:Y:OFFSet?  （trace 的 Mag/Phase/Real/Imag 響應偏移，只讀，記錄用）

偏移量與存檔資料的關係（手冊 Concepts › Data flow）：
  * port offset（含 EDELay）在 channel data flow 的 OFFSET 方塊，位於 SDATa（data access point 4）之前
    → 已包含在我們存的複數資料裡。
  * trace 的 Y:OFFSet（Shift Response）在 trace data flow，位於 SDATa 之後
    → 只影響 ZNA 畫面，存的資料不含它。
  兩者都只讀取、寫進資料檔的儀器設定（port_delays、trace_offsets），程式不會改它們。

與舊 RSVNA 的差異：
  * 通道號可設定（channel，預設 1），所有指令帶通道 suffix。
  * 讀資料改用 CALC:DATA:TRAC? '<trace>', SDAT（不需先 SEL 改 active trace）。
  * 平均開啟時，每次量測前送 [SENS]:AVER:CLE（手冊：starts a new average cycle），
    避免上一個電流點的掃描被平均進來。
  * x 軸使用儀器回傳的實際刺激值（CALC:DATA:STIM?），分段掃描也正確。
  * IF 頻寬、功率等設定後讀回實際值寫入檔案。
  * 可選 REAL,64 二進位傳輸（data_format: real64）；預設 ASCII。
  * *OPC 逾時丟 InstrumentTimeout（引擎會重試或暫停），不再讀回可能過期的資料。
"""
from __future__ import annotations

import time
from typing import Any, Dict, List, Optional

import numpy as np

from ...core.capabilities import TraceAcquirer, XAxis
from ...core.driverkit import ParamSpec, render
from ...core.errors import ConfigError, InstrumentBusy, InstrumentError, InstrumentTimeout
from ...core.instrument import Instrument
from ...core.registry import register_driver
from ...core import sparams as sp
from ...core import timing


@register_driver("rs.zna")
class RohdeSchwarzZNA(Instrument, TraceAcquirer):
    sim_driver = "sim.vna"
    MEASURE_KIND = "vna"
    TRACES = ["S21", "S11", "S12", "S22"]
    IDN_PATTERN = r"Rohde.*ZNA"
    default_timeout_ms = 10000
    ERROR_QUERY = "SYST:ERR?"

    PARAMS = [
        ParamSpec("start_freq", label="起始頻率", unit="Hz", display_unit="GHz",
                  get=":SENS{ch}:FREQ:STAR?", set=":SENS{ch}:FREQ:STAR {value}",
                  default="5.0198 GHz", measure_setting=True, sweepable=True),
        ParamSpec("stop_freq", label="終止頻率", unit="Hz", display_unit="GHz",
                  get=":SENS{ch}:FREQ:STOP?", set=":SENS{ch}:FREQ:STOP {value}",
                  default="5.0298 GHz", measure_setting=True, sweepable=True),
        ParamSpec("center_freq", label="中心頻率", unit="Hz", display_unit="GHz",
                  get=":SENS{ch}:FREQ:CENT?", set=":SENS{ch}:FREQ:CENT {value}", sweepable=True, snapshot=False),
        ParamSpec("span", label="頻寬(span)", unit="Hz", display_unit="MHz",
                  get=":SENS{ch}:FREQ:SPAN?", set=":SENS{ch}:FREQ:SPAN {value}", sweepable=True, snapshot=False),
        ParamSpec("points", label="點數", kind="int", limits=(1, 100001),
                  get=":SENS{ch}:SWE:POIN?", set=":SENS{ch}:SWE:POIN {value}", default=501, measure_setting=True),
        ParamSpec("power", label="功率", unit="dBm", display_unit="dBm",
                  get=":SOUR{ch}:POW?", set=":SOUR{ch}:POW {value}", default="-10 dBm", readback=True,
                  measure_setting=True, sweepable=True, doc="可用範圍與頻率有關（見 data sheet），請在 instruments.yaml 設 limits"),
        ParamSpec("if_bw", label="IF 頻寬", unit="Hz", display_unit="kHz", limits=(1, 30e6),
                  get=":SENS{ch}:BAND?", set=":SENS{ch}:BAND {value}", default="10 kHz", readback=True,
                  measure_setting=True, sweepable=True, doc="儀器會捨入到 1-1.5-2-3-5-7 級距"),
        ParamSpec("averages", label="平均次數", kind="int", limits=(0, 1000), default=1, measure_setting=True,
                  doc="0 = 關閉平均；n ≥ 1 = 開啟並設 AVER:COUN 與 SWE:COUN"),
        ParamSpec("output", label="RF 輸出", kind="bool", get=":OUTP?", set=":OUTP {value}", snapshot=True),
        ParamSpec("sweep_time", label="掃描時間", unit="s", display_unit="s", limits=(0, 1e5),
                  get=":SENS{ch}:SWE:TIME?", set=":SENS{ch}:SWE:TIME {value}",
                  doc="設定後儀器改用固定掃描時間（自動關閉）；低於儀器最短時間會被調成最短"),
        ParamSpec("sweep_time_auto", label="自動掃描時間", kind="bool",
                  get=":SENS{ch}:SWE:TIME:AUTO?", set=":SENS{ch}:SWE:TIME:AUTO {value}",
                  doc="ON = 儀器依點數 / IF 頻寬自動用最短掃描時間"),
        # 只讀、只做記錄（量測開始時寫進資料檔的儀器設定）；讀法見 _get_port_delays / _get_trace_offsets
        ParamSpec("port_delays", label="Port 延遲（offset，已含在資料內）", kind="str", default="",
                  doc="各 port 的 offset 延遲時間 [SENS<ch>:CORR:EDEL<port>?]。位於 SDATa 之前，已包含在存檔的複數資料裡"),
        ParamSpec("trace_offsets", label="Trace 響應偏移（不含在資料內）", kind="str", default="",
                  doc="各 trace 的 Mag(dB)/Phase(deg)/Real/Imag 偏移 [DISP:WIND<w>:TRAC<n>:Y:OFFS?]。"
                      "位於 SDATa 之後，只影響 ZNA 畫面，存檔資料不含"),
    ]

    def __init__(self, name: str, **kw: Any) -> None:
        super().__init__(name, **kw)
        self.channel = int(self.options.get("channel", 1))
        self.opc_timeout_s = float(self.options.get("opc_timeout_s", 120))
        self.poll_s = float(self.options.get("opc_poll_s", 0.05))
        self.data_format = str(self.options.get("data_format", "ascii")).lower()
        self.clear_average = bool(self.options.get("clear_average_each_point", True))
        self.restore_continuous = bool(self.options.get("restore_continuous", True))
        self._averages: Optional[int] = None
        self._stimulus: Dict[str, np.ndarray] = {}
        #: 偵測到的 port 資訊（detect_ports；連線時自動偵測一次）
        self.ports: Optional[Dict[str, Any]] = None

    def scpi_context(self) -> Dict[str, Any]:
        return {"ch": self.channel}

    def _w(self, tpl: str, **kw: Any) -> None:
        self.transport.write(render(tpl, self.scpi_context(), **kw))

    def _q(self, tpl: str, **kw: Any) -> str:
        return self.transport.query(render(tpl, self.scpi_context(), **kw))

    def on_connect(self) -> None:
        errs = self.check_errors()
        if errs and self.station is not None:
            self.station.bus.log(f"⚠️ [{self.name}] 連線前儀器錯誤佇列：{errs}", "warning")
        if self.data_format == "real64":
            self._w("FORM:BORD SWAP")
        try:
            self._averages = int(float(self._q(":SENS{ch}:AVER:COUN?"))) if \
                self._q(":SENS{ch}:AVER?").strip() in ("1", "ON") else 0
        except Exception:  # noqa: BLE001
            self._averages = None
        if self.options.get("detect_ports", True):
            try:
                self.detect_ports()
            except Exception as e:  # noqa: BLE001 - 偵測失敗不影響連線
                self.ports = None
                if self.station is not None:
                    self.station.bus.log(f"⚠️ [{self.name}] 偵測 port 失敗：{e}", "warning")

    # ---- port / S 參數 -----------------------------------------------------------
    def port_count(self) -> tuple:
        """(port 數, 來源說明)。依序：instruments.yaml ports → INST:PORT:COUN? → *IDN? 型號 → 現有 trace → 2。"""
        if self.options.get("ports"):
            return int(self.options["ports"]), "instruments.yaml ports"
        with self.transport.lock:
            try:
                ans = self.transport.query("INST:PORT:COUN?").strip()
                n = int(float(ans)) if ans else 0
            except Exception:  # noqa: BLE001
                n = 0
            if n > 0:
                return n, "INST:PORT:COUN?"
            self.check_errors()                      # 不支援的指令留下的錯誤，清掉
        n = sp.ports_from_idn(self._idn or "")
        if not n:
            try:
                n = sp.ports_from_idn(self.idn())
            except Exception:  # noqa: BLE001
                n = None
        if n:
            return n, "*IDN? 型號"
        try:
            n = sp.ports_from_params(self.trace_catalog())
        except Exception:  # noqa: BLE001
            n = 0
        return (n, "ZNA 上現有的 trace") if n else (2, "預設")

    def detect_ports(self) -> Dict[str, Any]:
        """偵測 port 數與 ZNA 上現有的 trace → {ports, sparams:[S11…], traces:{S21:[Trc1]}, source}。"""
        n, how = self.port_count()
        try:
            cat = self.trace_catalog()
        except Exception:  # noqa: BLE001
            cat = {}
        self.ports = sp.detection(n, cat, how)
        if how != "預設" and not (self.station is not None and self.station.simulate):
            try:
                from ...core import vna_ports

                vna_ports.remember_ports(self.name, n)
            except Exception:  # noqa: BLE001
                pass
        return self.ports

    def known_ports(self) -> int:
        """沒連線也知道的 port 數（見 core/vna_ports.known_ports）；0 = 不知道。"""
        from ...core import vna_ports

        return vna_ports.known_ports(self)

    def trace_list(self) -> List[str]:
        """量測清單：instruments.yaml traces → 偵測到的 → 已知 port 數的全部 S 參數 → 預設四個。"""
        from ...core import vna_ports

        return vna_ports.trace_list(self, self.TRACES)

    # ---- 平均（組合指令）--------------------------------------------------------
    def _get_averages(self) -> Optional[int]:
        return self._averages

    def _set_averages(self, n: int) -> None:
        n = int(n)
        if n >= 1:
            self._w(":SENS{ch}:AVER:COUN {n}", n=n)
            self._w(":SENS{ch}:AVER ON")
            self._w(":SENS{ch}:SWE:COUN {n}", n=n)
        else:
            self._w(":SENS{ch}:AVER OFF")
            self._w(":SENS{ch}:SWE:COUN 1")
        self._averages = n

    # ---- 設定 --------------------------------------------------------------------
    def configure(self, **settings: Any) -> None:
        """依參數表設定（未知 key → ConfigError）。output 預設開啟。"""
        settable = {k for k, p in self.parameters.items() if p.settable}
        unknown = set(settings) - settable
        if unknown:
            raise ConfigError(f"[{self.name}] 不認得的 VNA 設定：{sorted(unknown)}（可用：{sorted(settable)}）")
        self.guard_write()
        order = ["start_freq", "stop_freq", "center_freq", "span", "points", "if_bw", "power", "averages", "output"]
        for k in sorted(settings, key=lambda k: order.index(k) if k in order else 99):
            if settings[k] is not None:
                self.parameters[k].set(settings[k])
        if "output" not in settings and self.options.get("output_on_configure", True):
            self.parameters["output"].set(True)
        self._stimulus.clear()
        errs = self.check_errors()
        if errs:
            raise InstrumentError(f"[{self.name}] 設定後儀器回報錯誤：{'; '.join(errs)}")
        self._baseline = self.settings_readback()

    # ---- 1.0.36：開始量測時，VNA 的設定跟流程圖不同（例如前面板 go to local 改過）→ 記一行提示 ----------
    #: 回讀比對的項目（名稱, 查詢, 型別）；儀器會捨入的值（IF 頻寬、功率）比的是「套用後讀回」的值
    VERIFY = (("points", ":SENS{ch}:SWE:POIN?", int), ("start_freq", ":SENS{ch}:FREQ:STAR?", float),
              ("stop_freq", ":SENS{ch}:FREQ:STOP?", float), ("if_bw", ":SENS{ch}:BAND?", float),
              ("power", ":SOUR{ch}:POW?", float))
    VERIFY_LABEL = {"points": "點數", "start_freq": "起始頻率", "stop_freq": "終止頻率", "if_bw": "IF 頻寬",
                    "power": "功率", "averages": "平均"}

    def settings_readback(self) -> Dict[str, Any]:
        """目前儀器上的點數、頻率、IF 頻寬、功率、平均（0 = 關）。"""
        out: Dict[str, Any] = {}
        with self.transport.lock:
            for key, q, typ in self.VERIFY:
                try:
                    out[key] = typ(float(self._q(q)))
                except Exception:  # noqa: BLE001 - 讀不到的項目不比
                    pass
            try:
                on = self._q(":SENS{ch}:AVER?").strip().upper() in ("1", "ON")
                out["averages"] = int(float(self._q(":SENS{ch}:AVER:COUN?"))) if on else 0
            except Exception:  # noqa: BLE001
                pass
        return out

    def settings_changed_from(self, before: Dict[str, Any]) -> List[str]:
        """套用前讀回的 before 跟這次套用後讀回的值（_baseline）比；不同的項目 → ['點數 501 → 2001', ...]。
        1.0.36：只在開始量測時用一次（量測途中不再回讀，避免每一筆多送查詢、拖慢量測）。"""
        base = getattr(self, "_baseline", None)
        if not base or not before:
            return []
        out = []
        for k, now in base.items():
            old = before.get(k)
            if old is None:
                continue
            if isinstance(now, float):
                same = abs(old - now) <= max(abs(now) * 1e-9, 1e-6)
            else:
                same = old == now
            if not same:
                out.append(f"{self.VERIFY_LABEL.get(k, k)} {_fmt_setting(k, old)} → {_fmt_setting(k, now)}")
        return out

    def troubleshoot_info(self) -> Dict[str, Any]:
        """1.0.41 排錯模式（開始量測時一次）：儀器回報的掃描時間、這個 channel 上所有 trace（含隱藏的）。
        {"sweep_time": 秒或 None, "catalog": {"S21": ["Trc1"], "S42": ["Trc3"], ...}}"""
        out: Dict[str, Any] = {"sweep_time": None, "catalog": {}}
        with self.transport.lock:
            try:
                out["sweep_time"] = float(self._q(":SENS{ch}:SWE:TIME?"))
            except Exception:  # noqa: BLE001
                pass
            try:
                out["catalog"] = self.trace_catalog()
            except Exception:  # noqa: BLE001
                pass
        return out

    def settings_not_given(self, before: Dict[str, Any], given: Dict[str, Any]) -> List[str]:
        """1.0.41：流程圖沒指定的項目（不會改，沿用儀器目前的值）→ ['平均 關', '功率 -10 dBm', ...]。
        before = 開始量測時讀回的值。中心 / 寬度 與 起始 / 終止 是同一件事：給了其中一組，頻率就算有指定。"""
        if not before:
            return []
        keys = set(given or {})
        if keys & {"center_freq", "span"}:
            keys |= {"start_freq", "stop_freq"}
        out = []
        for k in [k for k, _q, _t in self.VERIFY] + ["averages"]:
            if k not in keys and before.get(k) is not None:
                out.append(f"{self.VERIFY_LABEL.get(k, k)} {_fmt_setting(k, before[k])}")
        return out

    # ---- TraceAcquirer -------------------------------------------------------------
    def trace_catalog(self) -> Dict[str, List[str]]:
        """量測參數 → trace 名稱（CALC<Ch>:PAR:CAT? → 'Trc1,S21,Trc2,S11'）。"""
        cat = self._q("CALC{ch}:PAR:CAT?").strip().strip("'\"")
        items = [x.strip() for x in cat.split(",") if x.strip()]
        out: Dict[str, List[str]] = {}
        for i in range(0, len(items) - 1, 2):
            out.setdefault(items[i + 1].upper(), []).append(items[i])
        return out

    # ---- 只讀的偏移量記錄（不寫入儀器）---------------------------------------------
    def _port_count_for_offsets(self) -> int:
        if self.ports and self.ports.get("ports"):
            return int(self.ports["ports"])
        try:
            return int(self.known_ports()) or 2
        except Exception:  # noqa: BLE001
            return 2

    def _get_port_delays(self) -> str:
        """'P1=0 s; P2=4e-09 s'：各 port 的 offset 延遲（SENS<ch>:CORR:EDEL<port>?）。"""
        with self.transport.lock:
            parts = []
            for port in range(1, self._port_count_for_offsets() + 1):
                value = float(self._q(":SENS{ch}:CORR:EDEL{p}?", p=port))
                parts.append(f"P{port}={value:.6g} s")
        return "; ".join(parts)

    @staticmethod
    def _pairs(answer: str) -> List[tuple]:
        """'1,Trc1,2,Trc2' → [('1','Trc1'), ('2','Trc2')]（DISP:CAT? / DISP:WIND:TRAC:CAT? 的格式）。"""
        items = [x.strip() for x in answer.strip().strip("'\"").split(",") if x.strip()]
        return [(items[i], items[i + 1]) for i in range(0, len(items) - 1, 2)]

    def _get_trace_offsets(self) -> str:
        """'Trc1(S21): mag 0 dB, phase 0 deg, re 0, im 0; …'：每個顯示中的 trace 的響應偏移。"""
        with self.transport.lock:
            try:
                params = {n: p for p, names in self.trace_catalog().items() for n in names}
            except Exception:  # noqa: BLE001
                params = {}
            parts = []
            for wnd, _title in self._pairs(self._q("DISP:CAT?")):
                for num, tname in self._pairs(self._q("DISP:WIND{w}:TRAC:CAT?", w=wnd)):
                    vals = [float(x) for x in self._q("DISP:WIND{w}:TRAC{n}:Y:OFFS?", w=wnd, n=num).split(",")
                            if x.strip()]
                    mag, phase, re, im = (vals + [0.0] * 4)[:4]
                    parts.append(f"{tname}({params.get(tname, '?')}): mag {mag:g} dB, phase {phase:g} deg, "
                                 f"re {re:g}, im {im:g}")
        return "; ".join(parts) if parts else "（沒有顯示中的 trace）"

    def trace_names(self) -> List[str]:
        return self.trace_list()

    def _trace_name(self, param: str) -> str:
        mapping = self.options.get("trace_map") or {}
        if param in mapping:
            return mapping[param]
        cat = self.trace_catalog()
        if param.upper() not in cat:
            auto = self.options.get("auto_create_trace")
            if auto is None:              # 沒設定：偵測到的 port 範圍內的 S 參數（例如 S31）自動建立
                auto = bool(self.ports) and param.upper() in {x.upper() for x in self.ports.get("sparams") or []}
            if auto:
                tname = f"LC_{param}"
                self._w("CALC{ch}:PAR:SDEF '{t}', '{p}'", t=tname, p=param)
                return tname
            raise InstrumentError(f"[{self.name}] 通道 {self.channel} 上沒有 {param} 的 trace（目前：{cat}）；"
                                  f"請在 ZNA 上建立，或在 instruments.yaml 設 auto_create_trace: true"
                                  + (f"（偵測到 {self.ports['ports']} port：可量 {', '.join(self.ports['sparams'])}）"
                                     if self.ports else ""))
        return cat[param.upper()][-1]

    def x_axis(self, name: Optional[str] = None) -> XAxis:
        name = name or self.trace_list()[0]
        if name not in self._stimulus:
            with self.transport.lock:
                t = self._trace_name(name)
                self._w("CALC{ch}:PAR:SEL '{t}'", t=t)
                self._stimulus[name] = self._read_numbers("CALC{ch}:DATA:STIM?")
        return XAxis(self._stimulus[name], "Frequency", "Hz")

    def _read_numbers(self, tpl: str, **kw: Any) -> np.ndarray:
        """讀數值陣列。每次都先送 FORMat：儀器的資料格式是全域設定，可能被其他程式 / 前面板改成二進位
        （0.0.5 實機報告：FORM 停在 REAL 時 CALC:DATA:STIM? 回傳二進位 → 'ascii' codec can't decode）。"""
        cmd = render(tpl, self.scpi_context(), **kw)
        with self.transport.lock:
            if self.data_format == "real64":
                res = getattr(self.transport, "resource", None)
                if res is None:
                    raise ConfigError("real64 需要 VISA transport")
                self._w("FORM REAL,64")
                self._w("FORM:BORD SWAP")
                return np.asarray(res.query_binary_values(cmd, datatype="d", is_big_endian=False,
                                                          container=np.array))
            self._w("FORM ASC")
            return np.array(self.transport.query(cmd).split(","), dtype=float)

    def _sweep_once(self) -> None:
        """單次掃描並等完成（呼叫端要拿著 transport.lock）。"""
        t = self.transport
        self._w("INIT{ch}:CONT OFF")
        if self.clear_average and (self._averages or 0) >= 1:
            self._w(":SENS{ch}:AVER:CLE")
        t.write("*CLS")
        self._w("INIT{ch}:IMM")
        t.write("*OPC")
        t0 = time.monotonic()
        while True:
            try:
                esr = t.query("*ESR?").strip()
                if esr.lstrip("+").isdigit() and (int(esr) & 1):
                    break
            except Exception:  # noqa: BLE001 - 掃描中查詢可能暫時逾時
                pass
            if self.taken_by_other():
                # 主視窗的即時圖一直在讀：量測開始時不必等它這一條掃完（慢掃描可能要一兩分鐘），中止並讓出儀器
                t.write("ABOR")
                raise InstrumentBusy(f"[{self.name}] 量測開始，即時曲線先讓出儀器")
            if time.monotonic() - t0 > self.opc_timeout_s:
                if self.restore_continuous:
                    self._w("INIT{ch}:CONT ON")
                raise InstrumentTimeout(f"[{self.name}] 等待掃描完成超過 {self.opc_timeout_s:.0f} s")
            time.sleep(self.poll_s)

    def _read_sdata(self, trace: str) -> np.ndarray:
        arr = self._read_numbers("CALC:DATA:TRAC? '{t}', SDAT", t=trace)
        if arr.size % 2:
            raise InstrumentError(f"[{self.name}] SDATa 資料長度 {arr.size} 不是偶數")
        return arr[0::2] + 1j * arr[1::2]

    def acquire(self, name: Optional[str] = None) -> np.ndarray:
        name = name or self.trace_list()[0]
        t_wait = time.perf_counter()
        with self.transport.lock:   # 整個量測序列不可被其他執行緒插入指令
            timing.add("等通訊（VNA 被其他視窗使用中）", time.perf_counter() - t_wait)   # 1.0.41 排錯模式才會累計
            trace = self._trace_name(name)
            with timing.span("VNA 掃描（等儀器掃完）"):
                self._sweep_once()
            with timing.span("VNA 讀數據"):
                z = self._read_sdata(trace)
            if self.restore_continuous:
                self._w("INIT{ch}:CONT ON")
        return z

    def acquire_many(self, names: List[str], temporary: bool = False) -> Dict[str, np.ndarray]:
        """1.0.10：一次掃描讀好幾個 S 參數（即時數據多條 trace、連線時掃 n×n 個 port 組合）。
        temporary=True：為了這次建立的 trace（LC_Sxx）讀完就刪掉，不留在 ZNA 畫面上。"""
        names = list(dict.fromkeys(names))
        with self.transport.lock:
            before = set(self.trace_catalog()) if temporary else set()
            old = self.options.get("auto_create_trace")
            if temporary:
                self.options["auto_create_trace"] = True
            try:
                traces = {n: self._trace_name(n) for n in names}
            finally:
                if temporary:
                    self.options["auto_create_trace"] = old
            try:
                self._sweep_once()
                out = {n: self._read_sdata(t) for n, t in traces.items()}
            finally:
                if temporary:
                    for n, t in traces.items():
                        if n.upper() not in before and t.startswith("LC_"):
                            try:
                                self._w("CALC{ch}:PAR:DEL '{t}'", t=t)
                            except Exception:  # noqa: BLE001
                                pass
                if self.restore_continuous:
                    self._w("INIT{ch}:CONT ON")
        return out

    #: Labber 匯出的儀器設定名稱（與舊 save_labber.py 相同）；instruments.yaml labber_setting_names 可覆寫
    LABBER_NAMES = {"enabled": "{trace} - Enabled", "output": "Output enabled", "power": "Output power",
                    "if_bw": "IF bandwidth", "average": "Average", "averages": "# of averages",
                    "start_freq": "Start frequency", "stop_freq": "Stop frequency", "points": "# of points"}

    def labber_settings(self, name: Optional[str] = "S21") -> List[list]:
        values = {k: p.cache for k, p in self.parameters.items()}
        values["averages"] = self._averages
        return self.labber_settings_for(name, values, self._stimulus.get(name), self.options)

    @classmethod
    def labber_settings_for(cls, name: Optional[str], values: Dict[str, Any], x: Optional[np.ndarray],
                            options: Dict[str, Any]) -> List[list]:
        """由參數值產生 Labber 設定列（模擬 driver 也用這個，確保輸出檔結構與實機相同）。"""
        names = {k: v.replace("{trace}", str(name)) for k, v in
                 {**cls.LABBER_NAMES, **(options.get("labber_setting_names") or {})}.items()}
        c = values.get  # noqa: E731
        avg = int(values.get("averages") or 0)
        return [
            [names["enabled"], 1.0, ""],
            [names["output"], 1.0 if c("output") in (None, True) else 0.0, ""],
            [names["power"], _f(c("power")), "dBm"],
            [names["if_bw"], _f(c("if_bw")), "Hz"],
            [names["average"], 1.0 if avg >= 1 else 0.0, ""],
            [names["averages"], float(max(avg, 1)), ""],
            [names["start_freq"], float(x[0]) if x is not None else _f(c("start_freq")), "Hz"],
            [names["stop_freq"], float(x[-1]) if x is not None else _f(c("stop_freq")), "Hz"],
            [names["points"], float(len(x)) if x is not None else _f(c("points")), ""],
        ]

    # ---- 維護 ------------------------------------------------------------------
    def recover(self) -> None:
        """舊 unlock_vna.py：device clear、*CLS、ABOR、恢復連續掃描。"""
        t = self.transport
        t.set_timeout(2000)
        try:
            t.clear()
            t.write("*CLS")
            t.write(":ABOR")
            self._w("INIT{ch}:CONT ON")
        finally:
            t.set_timeout(int(self.options.get("timeout_ms", self.default_timeout_ms)))

    def close(self) -> None:
        if self.transport is not None and self.connected and self.restore_continuous:
            try:
                self.transport.write("*CLS")
                self._w("INIT{ch}:CONT ON")
            except Exception:  # noqa: BLE001
                pass
        super().close()


def _f(v: Any) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return float("nan")


# 舊設定檔相容：driver: rs.vna
register_driver("rs.vna")(type("RohdeSchwarzVNA", (RohdeSchwarzZNA,), {"__doc__": "rs.zna 的別名（相容舊設定）"}))


def _fmt_setting(key: str, v: Any) -> str:
    """回讀比對訊息用：5.0198 GHz、10 kHz、-10 dBm、平均 關 / 4 次。"""
    if key in ("start_freq", "stop_freq"):
        return f"{v / 1e9:.9g} GHz"
    if key == "if_bw":
        return f"{v / 1e3:.6g} kHz"
    if key == "power":
        return f"{v:.4g} dBm"
    if key == "averages":
        return "關" if not v else f"{v} 次"
    return str(v)
