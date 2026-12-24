"""1.0.45：循環器漏訊校正（leak）、零點擬合（zeros）、四個 S 參數（four_s）——用已知答案的模擬資料。"""
import numpy as np
import pytest

from labcontrol.analysis import batch, four_s, zeros
from labcontrol.analysis.ep.synth import response
from labcontrol.analysis.leak import BARE, LOAD, OPEN, SHORT, LeakCal, LeakError, cal_files
from labcontrol.data.dataset import AxisSpec, ChannelSpec, Dataset, PointRecord

F0 = 5.02e9
f = F0 + np.linspace(-8e6, 8e6, 801)
ZEROS, POLES = (F0 - 1e5 + 1e5j, F0 + 1e5 + 1e5j), (F0 - 0.9e6 + 1.5e6j, F0 + 0.9e6 + 1.6e6j)


class Bench:
    """VNA → 循環器 → 樣品：S = L + T·Γ ÷ (1 − M·Γ)，有線路延遲。"""

    def __init__(self, leak_db=-20.0, match_db=-20.0, noise=1e-5):
        self.leak, self.match, self.noise = 10 ** (leak_db / 20), 10 ** (match_db / 20), noise
        self.rng = np.random.default_rng(5)

    def measure(self, gamma, x=f):
        d = x - F0
        T = 0.2 * np.exp(-2j * np.pi * d * 40e-9)
        L = self.leak * 0.2 * np.exp(1j * (0.7 - 2 * np.pi * d * 25e-9))
        M = self.match * np.exp(1j * (2.0 + d / 30e6))
        n = self.noise * (self.rng.normal(size=x.size) + 1j * self.rng.normal(size=x.size))
        return L + T * gamma / (1 - M * gamma) + n

    def cal(self, *kinds, x=f):
        c = LeakCal()
        for k in kinds:
            c.add(k, x, self.measure({LOAD: 0, SHORT: -1, OPEN: 1, BARE: np.exp(1j * (x - F0) / 40e6)}[k] * np.ones(x.size), x))
        return c


# ---- 漏訊 -----------------------------------------------------------------------------------
def test_leak_pulls_the_zeros_apart_and_calibration_puts_them_back():
    b, true = Bench(), response(f, ZEROS, POLES)
    raw = b.measure(true)
    assert zeros.fit_zeros(f, raw).gap > 1e6                             # 原本相距 0.2 MHz，漏訊把它拉開好幾倍
    for kinds, tol in (((LOAD, SHORT, OPEN), 5e4), ((LOAD,), 2e5)):       # 只量 50 Ω：來源匹配沒扣，誤差大一點
        r = zeros.fit_zeros(f, b.cal(*kinds).apply(f, raw))
        gap = r.gap if r.apart else 0.0
        assert abs(gap - 2e5) < tol + 2e5 * (not r.apart) and abs(r.center - (F0 + 1e5j)) < tol
    full = b.cal(LOAD, SHORT, OPEN)
    assert np.abs(full.apply(f, raw) - true).max() < 2e-3 and full.absolute
    med, worst = full.isolation_db()
    assert med == pytest.approx(20.0, abs=0.1) and worst <= med
    assert "都校正" in full.how() and "20.0 dB" in full.summary()


def test_leak_with_a_bare_line():
    """樣品本身放在一條會轉相位的線上：除以「沒有 YIG」之後只剩 YIG。"""
    b, yig = Bench(match_db=-60), response(f, ZEROS, POLES)
    line = np.exp(1j * (f - F0) / 40e6)
    raw = b.measure(line * yig)
    for kinds in ((LOAD, BARE), (LOAD, SHORT, BARE), (LOAD, SHORT, OPEN, BARE)):
        assert np.abs(b.cal(*kinds).apply(f, raw) - yig).max() < 5e-3, kinds


def test_leak_range_and_interpolation(tmp_path):
    b = Bench()
    c = b.cal(LOAD, SHORT, OPEN)
    x = F0 + np.linspace(-5e6, 5e6, 733)                                  # 換了點數與範圍：在裡面就插值
    assert np.abs(c.apply(x, b.measure(response(x, ZEROS, POLES), x)) - response(x, ZEROS, POLES)).max() < 5e-3
    with pytest.raises(LeakError, match="超出去"):
        c.apply(f + 1e6, b.measure(f * 0))
    with pytest.raises(LeakError, match="50 Ω"):
        b.cal(SHORT, OPEN).terms(f)                                       # 沒有 50 Ω 不給用
    with pytest.raises(LeakError, match="不認得"):
        c.add("through", f, f)
    with pytest.raises(LeakError, match="缺資料"):
        c.add(LOAD, f, np.full(f.size, np.nan))
    path = c.save(tmp_path / "leak_S21")
    again = LeakCal.load(path)
    assert path.suffix == ".npz" and again.parameter == "S21" and np.allclose(again.leak(f), c.leak(f))
    assert cal_files(tmp_path) == [path]
    (tmp_path / "bad.npz").write_bytes(b"not a file")
    with pytest.raises(LeakError, match="不是漏訊校正檔"):
        LeakCal.load(tmp_path / "bad.npz")


# ---- 零點 -----------------------------------------------------------------------------------
def noisy(z, s=1e-3, seed=1):
    r = np.random.default_rng(seed)
    return z + s * (r.normal(size=z.size) + 1j * r.normal(size=z.size))


def test_zero_fit_reads_out_what_matters():
    r = zeros.fit_zeros(f, 0.1 * noisy(response(f, (F0 - 6e5 + 2e5j, F0 + 6e5 + 2e5j), POLES)))
    assert r.apart and r.gap == pytest.approx(1.2e6, abs=1e4) and r.center.imag == pytest.approx(2e5, abs=5e3)
    assert not r.on_axis and not r.bad and r.residual < 0.01 and "分開" in r.verdict()
    r = zeros.fit_zeros(f, noisy(response(f, (F0 + 1e6,), (F0 + 1e6 + 9e5j,))))
    assert r.single and r.on_axis and zeros.side(r.zeros[0], r.zero_err) == "在實軸上"
    assert zeros.side(1 + 1e5j, 1e3) == "欠耦合" and zeros.side(1 - 1e5j, 1e3) == "過耦合"
    junk = zeros.fit_zeros(f, noisy(np.zeros(f.size, complex), 1.0))
    assert zeros.summary(junk) == ("幾乎只有雜訊，看不出零點",)
    for bad in (np.zeros(f.size), np.full(f.size, np.nan)):
        with pytest.raises(zeros.ZerosFailed):
            zeros.fit_zeros(f, bad)
    assert "0.00000" not in zeros.mhz(1e6, 1e-3).split("±")[1]


def test_exact_jacobian_matches_the_numerical_one():
    from labcontrol.analysis.ep import fit as epfit

    x, y = (f - F0) / 8e6, noisy(response(f, ZEROS, POLES))
    a, b = (epfit.fit_free(x, y, n_starts=3, exact=e) for e in (False, True))
    assert a.converged and b.converged and b.cost == pytest.approx(a.cost, rel=1e-6)


# ---- 四個 S 參數 ------------------------------------------------------------------------------
def two_port(tilt=0.3, phase=0.8):
    """一個模態吸光（零點在實軸上 F0）、另一個全反射，混在兩個 port 之間。"""
    c, s = np.cos(tilt), np.sin(tilt) * np.exp(1j * phase)
    U = np.array([[c, -np.conj(s)], [s, c]])
    d = np.zeros((f.size, 2, 2), complex)
    d[:, 0, 0], d[:, 1, 1] = response(f, (F0,), (F0 + 8e5j,)), 1.0
    m = U @ d @ U.T                                                       # 對稱（互易）
    want = np.conj(U)[:, 0]                                              # 全部被吸收的輸入
    return {"S11": m[:, 0, 0], "S12": m[:, 0, 1], "S21": m[:, 1, 0], "S22": m[:, 1, 1]}, want


def test_four_s_finds_the_input_that_is_absorbed():
    data, want = two_port()
    data = {k: noisy(v, 1e-4, i) for i, (k, v) in enumerate(data.items())}
    r = four_s.analyze(f, data)
    assert r.pair == (1, 2) and r.f[r.best] == pytest.approx(F0, abs=3e4) and r.absorbed > 0.9995 and not r.gain
    assert r.ratio_db[r.best] == pytest.approx(20 * np.log10(abs(want[1] / want[0])), abs=0.05)
    assert r.phase_deg[r.best] == pytest.approx(np.degrees(np.angle(want[1] / want[0])), abs=0.5)
    det = r.fits[four_s.DET]
    assert det.single and abs(det.zeros[0] - F0) < 1e4                    # det S 的零點在實軸 = CPA
    assert max(r.single[0][r.best], r.single[1][r.best]) < 0.95            # 只從一邊送吸不完
    assert any("兩邊一起輸入最多吸收" in t for t in four_s.summary(r)) and four_s.zero_rows(r)[0][0] == four_s.DET
    assert four_s.analyze(f, {k: 1.2 * v for k, v in data.items()}, names=()).gain   # 沒校正：出來比進去多


def test_four_s_needs_all_four():
    data, _ = two_port()
    assert four_s.pairs(["S11", "S12", "S21", "S22", "S33"]) == [(1, 2)]
    assert four_s.pairs(["S33", "S34", "S43", "S44", "S21"]) == [(3, 4)]
    with pytest.raises(four_s.FourSError, match="四個"):
        four_s.analyze(f, {"S21": data["S21"]})
    with pytest.raises(four_s.FourSError, match="S22"):
        four_s.analyze(f, {k: v for k, v in data.items() if k != "S22"}, (1, 2))
    with pytest.raises(four_s.FourSError, match="缺資料"):
        four_s.analyze(f, {**data, "S11": np.full(f.size, np.nan)})


# ---- 整批 -----------------------------------------------------------------------------------
def dataset(rows, names):
    chans = [ChannelSpec(n, vector=True, complex=True, x_unit="Hz", x_values=f, source="VNA1") for n in names]
    ds = Dataset("t", [AxisSpec("YIG 高度", "", "mm", np.arange(1.0, 1 + len(rows)), "mm", 1.0)], chans, {})
    for i, data in enumerate(rows):
        ds.add(PointRecord(i, {"YIG 高度": 1.0 + i}, [data]))
    return ds


def test_batch_with_leak_and_heights():
    """橫軸是手動調的 YIG 高度；每一點先扣漏訊再找零點。"""
    b = Bench()
    gaps = [1.2e6, 0.8e6]
    ds = dataset([{"S21": b.measure(response(f, (F0 - g / 2 + 1e5j, F0 + g / 2 + 1e5j), POLES))} for g in gaps], ["S21"])
    ds.axes[0].values[1] = 2.35                                           # 實際調到的高度，間隔不平均
    ds.records[1].setpoints["YIG 高度"] = 2.35
    t = batch.analyze(ds, "S21", "zeros", leak=b.cal(LOAD, SHORT, OPEN))
    assert t.col("gap").shown()[0] == pytest.approx([1.2, 0.8], abs=0.03) and t.x("YIG 高度") == pytest.approx([1, 2.35])
    assert abs(batch.analyze(ds, "S21", "zeros").col("gap").shown()[0] - [1.2, 0.8]).max() > 0.1
    other = b.cal(LOAD)
    other.parameter = "S31"
    with pytest.raises(batch.BatchFailed, match="S31"):
        batch.analyze(ds, "S21", "zeros", leak=other)
    with pytest.raises(batch.BatchFailed, match="超出去"):
        batch.analyze(ds, "S21", "zeros", leak=b.cal(LOAD, x=f[200:600]))


def test_batch_four():
    data, want = two_port()
    ds = dataset([data, {k: noisy(v, 1e-4) for k, v in data.items()}], list(data))
    assert batch.methods_for(ds.channel("S21"), list(data)) == ["zeros", "four"]
    assert batch.methods_for(ds.channel("S21"), ["S21"]) == ["zeros"]
    t = batch.analyze(ds, "S21", "four")
    assert t.col("absorb").shown()[0] == pytest.approx([100, 100], abs=0.05)
    assert t.col("ratio").shown()[0] == pytest.approx([20 * np.log10(abs(want[1] / want[0]))] * 2, abs=0.05)
    assert t.col("center").shown()[0] == pytest.approx([5.02] * 2, abs=1e-5)
    with pytest.raises(batch.BatchFailed, match="四個 S 參數"):
        batch.analyze(dataset([{"S21": data["S21"]}], ["S21"]), "S21", "four")
