# 營收黑馬 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a new "營收黑馬" quick strategy preset that filters stocks with sudden revenue YoY surges, quality gross margin, institutional first-day buying, and abnormal volume.

**Architecture:** Four backend changes (technical signals, screener data assembly, pipeline params/filtering, frontend types) and one frontend change (preset). All new signals are computed from existing DB data — no new tables or sync jobs needed. The OR logic for institutional signal is handled by a new `institutional_signal_any` param flag.

**Tech Stack:** Python (FastAPI, SQLAlchemy, pure-Python indicator math), TypeScript/React, SQLite

---

## File Structure

| File | Change |
|------|--------|
| `backend/indicators/technical.py` | Add `avg_volume_20d`, `volume_ratio_20d` to `calc_screener_signals` |
| `backend/routers/screener.py` | Extend chips query to 20 rows; compute `revenue_yoy_3m_avg`, `revenue_yoy_12m_high`, `foreign_net_20d_avg`; add new fields to `all_data` |
| `backend/screener/pipeline.py` | Add 6 new `ScreenerParams` fields; add filtering blocks |
| `frontend/src/types/stock.ts` | Add new fields to `StockResult` and `ScreenerParams` interfaces |
| `frontend/src/components/FilterPanel.tsx` | Add `EMPTY_PARAMS` defaults; add 營收黑馬 preset |

---

### Task 1: Add 20-day volume signals to `calc_screener_signals`

**Files:**
- Modify: `backend/indicators/technical.py:115-121`

- [ ] **Step 1: Replace the existing 5-day volume_ratio block**

Current code at lines 115-121:
```python
    # 量比（今日量 / 近5日均量）
    volume_ratio = None
    if n >= 6:
        vols = [float(p.volume) for p in prices if p.volume]
        if len(vols) >= 6:
            avg_vol = sum(vols[-6:-1]) / 5
            volume_ratio = round(vols[-1] / avg_vol, 2) if avg_vol > 0 else None
```

Replace with:
```python
    # 量比（今日量 / 近20日均量）& 日均量
    volume_ratio = None
    avg_volume_20d = None
    volume_ratio_20d = None
    if n >= 6:
        vols = [float(p.volume) for p in prices if p.volume]
        if len(vols) >= 6:
            avg_vol_5 = sum(vols[-6:-1]) / 5
            volume_ratio = round(vols[-1] / avg_vol_5, 2) if avg_vol_5 > 0 else None
    if n >= 21:
        vols = [float(p.volume) for p in prices if p.volume]
        if len(vols) >= 21:
            avg_vol_20 = sum(vols[-21:-1]) / 20
            avg_volume_20d = round(avg_vol_20)
            volume_ratio_20d = round(vols[-1] / avg_vol_20, 2) if avg_vol_20 > 0 else None
```

- [ ] **Step 2: Add new keys to the return dict**

Current return at lines 128-139:
```python
    return {
        "latest_close": latest,
        "price_change": price_change,
        "price_change_pct": price_change_pct,
        "volume_ratio": volume_ratio,
        "above_ma20": (latest > ma20) if ma20 is not None else None,
        "above_ma60": (latest > ma60) if ma60 is not None else None,
        "ma20_val": round(ma20, 2) if ma20 is not None else None,
        "ma60_val": round(ma60, 2) if ma60 is not None else None,
        "kd_k": kd_k,
        "rsi14": rsi14,
    }
```

Replace with:
```python
    return {
        "latest_close": latest,
        "price_change": price_change,
        "price_change_pct": price_change_pct,
        "volume_ratio": volume_ratio,
        "avg_volume_20d": avg_volume_20d,
        "volume_ratio_20d": volume_ratio_20d,
        "above_ma20": (latest > ma20) if ma20 is not None else None,
        "above_ma60": (latest > ma60) if ma60 is not None else None,
        "ma20_val": round(ma20, 2) if ma20 is not None else None,
        "ma60_val": round(ma60, 2) if ma60 is not None else None,
        "kd_k": kd_k,
        "rsi14": rsi14,
    }
```

- [ ] **Step 3: Commit**

```bash
git add backend/indicators/technical.py
git commit -m "feat: add avg_volume_20d and volume_ratio_20d to screener signals"
```

---

### Task 2: Extend screener data assembly in `screener.py`

**Files:**
- Modify: `backend/routers/screener.py`

- [ ] **Step 1: Extend chips query from 5 to 20 rows**

Find this line at line 55:
```python
        WHERE rn <= 5
```

Change to:
```python
        WHERE rn <= 20
```

- [ ] **Step 2: Collect revenue_yoy history (12 months) from existing fund_rows**

After the existing `seen_yoy` block (around line 86-88), add a new collection. Find:
```python
    seen_fund: set[str] = set()
    seen_gm: set[str] = set()
    seen_yoy: set[str] = set()
```

Replace with:
```python
    seen_fund: set[str] = set()
    seen_gm: set[str] = set()
    seen_yoy: set[str] = set()
    yoy_history: dict[str, list[float]] = defaultdict(list)  # up to 12 months, DESC order
```

Then after the loop that sets `seen_yoy` (around lines 86-88):
```python
        if sym not in seen_yoy and r.revenue_yoy is not None:
            seen_yoy.add(sym)
            latest_yoy[sym] = r.revenue_yoy
```

Replace with:
```python
        if sym not in seen_yoy and r.revenue_yoy is not None:
            seen_yoy.add(sym)
            latest_yoy[sym] = r.revenue_yoy
        if r.revenue_yoy is not None and len(yoy_history[r.symbol]) < 12:
            yoy_history[r.symbol].append(r.revenue_yoy)
```

- [ ] **Step 3: Add new signals to calc_screener_signals unpacking and all_data**

Find lines 120-128:
```python
        signals = calc_screener_signals(prices)
        latest_close     = signals["latest_close"]
        price_change     = signals["price_change"]
        price_change_pct = signals["price_change_pct"]
        volume_ratio     = signals["volume_ratio"]
        above_ma20       = signals["above_ma20"]
        above_ma60       = signals["above_ma60"]
        kd_k             = signals["kd_k"]
        rsi14            = signals["rsi14"]
```

Replace with:
```python
        signals = calc_screener_signals(prices)
        latest_close     = signals["latest_close"]
        price_change     = signals["price_change"]
        price_change_pct = signals["price_change_pct"]
        volume_ratio     = signals["volume_ratio"]
        avg_volume_20d   = signals["avg_volume_20d"]
        volume_ratio_20d = signals["volume_ratio_20d"]
        above_ma20       = signals["above_ma20"]
        above_ma60       = signals["above_ma60"]
        kd_k             = signals["kd_k"]
        rsi14            = signals["rsi14"]
```

- [ ] **Step 4: Compute revenue YoY derived signals and foreign_net_20d_avg**

Find line 130:
```python
        latest_chip = chips_latest.get(symbol, {})
```

Before this line, add:
```python
        # Revenue YoY derived signals
        yoy_hist = yoy_history.get(symbol, [])
        revenue_yoy_3m_avg = (
            round(sum(yoy_hist[:3]) / len(yoy_hist[:3]), 1) if len(yoy_hist) >= 3 else None
        )
        latest_yoy_val = latest_yoy.get(symbol)
        revenue_yoy_12m_high = (
            (latest_yoy_val is not None and len(yoy_hist) >= 12 and latest_yoy_val >= max(yoy_hist))
            if len(yoy_hist) >= 12 else None
        )

        # Foreign net 20-day average (from extended chips_by_symbol, up to 20 rows)
        chip_recs = chips_by_symbol.get(symbol, [])
        fn_vals = [r.get("foreign_net") or 0 for r in chip_recs]
        foreign_net_20d_avg = round(sum(fn_vals) / len(fn_vals)) if len(fn_vals) >= 10 else None
```

- [ ] **Step 5: Add new fields to all_data dict**

Find `all_data.append({` block. Add these fields before the closing `})`:
```python
            "avg_volume_20d":       avg_volume_20d,
            "volume_ratio_20d":     volume_ratio_20d,
            "revenue_yoy_3m_avg":   revenue_yoy_3m_avg,
            "revenue_yoy_12m_high": revenue_yoy_12m_high,
            "foreign_net_20d_avg":  foreign_net_20d_avg,
```

- [ ] **Step 6: Verify the endpoint starts without errors**

```bash
docker exec stock-screener-backend-1 python -c "from backend.routers.screener import router; print('OK')"
```

Expected: `OK`

- [ ] **Step 7: Commit**

```bash
git add backend/routers/screener.py
git commit -m "feat: add revenue YoY history, foreign 20d avg, volume 20d to screener assembly"
```

---

### Task 3: Extend ScreenerParams and pipeline filtering

**Files:**
- Modify: `backend/screener/pipeline.py`

- [ ] **Step 1: Add 6 new fields to ScreenerParams**

After line 38 (`min_activity_score: int = 0`), add:
```python

    # 營收黑馬專用條件
    min_revenue_yoy_3m_avg: float = 0.0        # 近三月YoY均值下限（0=不限）
    revenue_yoy_12m_high: bool = False          # 最新YoY必須創12個月新高
    trust_net_today_positive: bool = False      # 投信今日買超 > 0
    min_foreign_net_ratio_vs_20d: float = 0.0  # 外資今日買超 ≥ N倍20日均值（0=不限）
    institutional_signal_any: bool = False      # True = 上兩條改為 OR 邏輯
    min_avg_volume: float = 0.0                 # 日均量下限（張，0=不限）
    min_volume_ratio_20d: float = 0.0           # 量比下限（今日/20日均，0=不限）
```

- [ ] **Step 2: Add filtering for new revenue conditions in Step 1 block**

Find the Step 1 filter (lines 65-74):
```python
    # Step 1: 基本面（無資料時放行）
    step1 = [
        s for s in stocks
        if _passes_num(s.get("eps_forecast"), params.min_eps_forecast, "gte")
        and _passes_num(s.get("gross_margin"), params.min_gross_margin, "gte")
        and _passes_num(s.get("revenue_yoy"), params.min_revenue_yoy, "gte")
        and _passes_num(s.get("pe"), params.max_pe, "lte")
        and _passes_num(s.get("dividend_yield"), params.min_dividend_yield, "gte")
        and _passes_num(s.get("pb_ratio"), params.max_pb, "lte")
    ]
```

Replace with:
```python
    # Step 1: 基本面（無資料時放行）
    step1 = []
    for s in stocks:
        if not _passes_num(s.get("eps_forecast"), params.min_eps_forecast, "gte"):
            continue
        if not _passes_num(s.get("gross_margin"), params.min_gross_margin, "gte"):
            continue
        if not _passes_num(s.get("revenue_yoy"), params.min_revenue_yoy, "gte"):
            continue
        if not _passes_num(s.get("pe"), params.max_pe, "lte"):
            continue
        if not _passes_num(s.get("dividend_yield"), params.min_dividend_yield, "gte"):
            continue
        if not _passes_num(s.get("pb_ratio"), params.max_pb, "lte"):
            continue
        # 近三月YoY均值
        if params.min_revenue_yoy_3m_avg > 0:
            avg3 = s.get("revenue_yoy_3m_avg")
            if avg3 is not None and avg3 < params.min_revenue_yoy_3m_avg:
                continue
        # 12個月YoY新高
        if params.revenue_yoy_12m_high:
            is_high = s.get("revenue_yoy_12m_high")
            if is_high is False:
                continue
        step1.append(s)
```

- [ ] **Step 3: Add institutional OR logic after existing Step 2 block**

Find the end of the Step 2 block (around line 91):
```python
        step2.append(s)
```

Add after this line, before the Step 3 comment:
```python

    # Step 2b: 法人首買訊號（支援 OR 邏輯）
    step2b = []
    for s in step2:
        if params.institutional_signal_any:
            tnt = s.get("trust_net_today")
            fnt = s.get("foreign_net_today")
            fn20avg = s.get("foreign_net_20d_avg")
            ok_trust = (tnt is not None and tnt > 0)
            ok_foreign = (
                params.min_foreign_net_ratio_vs_20d > 0
                and fnt is not None
                and fn20avg is not None
                and fn20avg > 0
                and fnt >= fn20avg * params.min_foreign_net_ratio_vs_20d
            )
            if not (ok_trust or ok_foreign):
                continue
        else:
            if params.trust_net_today_positive:
                tnt = s.get("trust_net_today")
                if tnt is not None and tnt <= 0:
                    continue
            if params.min_foreign_net_ratio_vs_20d > 0:
                fnt = s.get("foreign_net_today")
                fn20avg = s.get("foreign_net_20d_avg")
                if fnt is not None and fn20avg is not None and fn20avg > 0:
                    if fnt < fn20avg * params.min_foreign_net_ratio_vs_20d:
                        continue
        step2b.append(s)
```

- [ ] **Step 4: Update Step 3 to iterate over step2b instead of step2**

Find:
```python
    # Step 3: 技術面（None 表示資料不足，放行；False 表示明確不符合，過濾）
    step3 = []
    for s in step2:
```

Replace `for s in step2:` with `for s in step2b:`.

- [ ] **Step 5: Add volume filtering at the end of Step 3 loop**

Find inside the Step 3 loop, before `step3.append(s)`:
```python
        step3.append(s)
```

Replace with:
```python
        # 日均量 & 量比
        if params.min_avg_volume > 0:
            avol = s.get("avg_volume_20d")
            if avol is not None and avol < params.min_avg_volume:
                continue
        if params.min_volume_ratio_20d > 0:
            vr20 = s.get("volume_ratio_20d")
            if vr20 is not None and vr20 < params.min_volume_ratio_20d:
                continue
        step3.append(s)
```

- [ ] **Step 6: Update step counts in return dict**

Find:
```python
    return {
        "step1_count": len(step1),
        "step2_count": len(step2),
        "step3_count": len(step3),
        "results": step3,
    }
```

Replace with:
```python
    return {
        "step1_count": len(step1),
        "step2_count": len(step2b),
        "step3_count": len(step3),
        "results": step3,
    }
```

- [ ] **Step 7: Smoke test the pipeline import**

```bash
docker exec stock-screener-backend-1 python -c "from backend.screener.pipeline import ScreenerParams, run_pipeline; p = ScreenerParams(min_revenue_yoy_3m_avg=30, revenue_yoy_12m_high=True, institutional_signal_any=True, trust_net_today_positive=True, min_foreign_net_ratio_vs_20d=2.0, min_avg_volume=1000, min_volume_ratio_20d=1.5); print('OK', p)"
```

Expected: `OK ScreenerParams(...)`

- [ ] **Step 8: Commit**

```bash
git add backend/screener/pipeline.py
git commit -m "feat: add 營收黑馬 params and filtering to screener pipeline"
```

---

### Task 4: Update frontend TypeScript types

**Files:**
- Modify: `frontend/src/types/stock.ts`

- [ ] **Step 1: Add new fields to StockResult interface**

After `volume_ratio: number | null;` (line 26), add:
```typescript
  avg_volume_20d: number | null;
  volume_ratio_20d: number | null;
  revenue_yoy_3m_avg: number | null;
  revenue_yoy_12m_high: boolean | null;
  foreign_net_20d_avg: number | null;
```

- [ ] **Step 2: Add new fields to ScreenerParams interface**

After `min_activity_score: number;` (line 57), add:
```typescript
  min_revenue_yoy_3m_avg: number;
  revenue_yoy_12m_high: boolean;
  trust_net_today_positive: boolean;
  min_foreign_net_ratio_vs_20d: number;
  institutional_signal_any: boolean;
  min_avg_volume: number;
  min_volume_ratio_20d: number;
```

- [ ] **Step 3: Commit**

```bash
git add frontend/src/types/stock.ts
git commit -m "feat: add 營收黑馬 fields to StockResult and ScreenerParams types"
```

---

### Task 5: Add 營收黑馬 preset to FilterPanel

**Files:**
- Modify: `frontend/src/components/FilterPanel.tsx`

- [ ] **Step 1: Add new fields to EMPTY_PARAMS**

Find `EMPTY_PARAMS` (around lines 23-45). After `min_activity_score: 0,`, add:
```typescript
  min_revenue_yoy_3m_avg: 0,
  revenue_yoy_12m_high: false,
  trust_net_today_positive: false,
  min_foreign_net_ratio_vs_20d: 0,
  institutional_signal_any: false,
  min_avg_volume: 0,
  min_volume_ratio_20d: 0,
```

- [ ] **Step 2: Add 營收黑馬 preset to PRESETS array**

After the last preset entry (before the closing `];` of PRESETS), add:
```typescript
  {
    label: '營收黑馬',
    desc: '最新月營收 YoY ≥ 35% 且創 12 個月新高、近三月均值 ≥ 30%（排除一次性）、毛利率 ≥ 30%、投信今日第一天轉買或外資今日買超 ≥ 20 日均值 2 倍、成交量 > 20 日均量 150% 且日均量 ≥ 1000 張。鎖定基本面突然出現極端利多爆發、法人第一天剛開始認錯回補的強勢瘋狗股。',
    params: {
      min_revenue_yoy: 35,
      min_revenue_yoy_3m_avg: 30,
      revenue_yoy_12m_high: true,
      min_gross_margin: 30,
      trust_net_today_positive: true,
      min_foreign_net_ratio_vs_20d: 2.0,
      institutional_signal_any: true,
      min_avg_volume: 1000,
      min_volume_ratio_20d: 1.5,
    },
    tags: ['YoY ≥ 35%', '近3月均值≥30%', 'YoY 12月新高', '毛利率≥30%', '法人首買', '爆量 >150%', '均量≥1000張'],
  },
```

- [ ] **Step 3: Verify TypeScript compiles without errors**

```bash
docker exec stock-screener-frontend-1 sh -c "cd /app && npx tsc --noEmit 2>&1 | head -20"
```

Expected: no output (no errors)

- [ ] **Step 4: Commit**

```bash
git add frontend/src/components/FilterPanel.tsx
git commit -m "feat: add 營收黑馬 quick strategy preset"
```

---

### Task 6: End-to-end smoke test

- [ ] **Step 1: Call the screener API with 營收黑馬 params**

```bash
docker exec stock-screener-backend-1 python -c "
import urllib.request, json
payload = json.dumps({
    'markets': ['TWSE'],
    'sectors': [],
    'min_eps_forecast': 0,
    'min_gross_margin': 30,
    'min_revenue_yoy': 35,
    'max_pe': 9999,
    'min_dividend_yield': 0,
    'max_pb': 9999,
    'foreign_net_positive': False,
    'trust_net_positive': False,
    'max_margin_ratio': 9999,
    'max_margin_change_pct': 9999,
    'above_ma20': False,
    'above_ma60': False,
    'ma20_range_pct': 9999,
    'ma60_range_pct': 9999,
    'max_kd_k': 100,
    'min_rsi': 0,
    'max_rsi': 100,
    'min_quality_score': 0,
    'min_activity_score': 0,
    'min_revenue_yoy_3m_avg': 30,
    'revenue_yoy_12m_high': True,
    'trust_net_today_positive': True,
    'min_foreign_net_ratio_vs_20d': 2.0,
    'institutional_signal_any': True,
    'min_avg_volume': 1000,
    'min_volume_ratio_20d': 1.5,
}).encode()
req = urllib.request.Request('http://localhost:8000/screener/run', data=payload, headers={'Content-Type': 'application/json'}, method='POST')
r = urllib.request.urlopen(req)
data = json.loads(r.read())
print(f'step1={data[\"step1_count\"]} step2={data[\"step2_count\"]} step3={data[\"step3_count\"]} results={len(data[\"results\"])}')
for s in data['results'][:3]:
    print(f'  {s[\"symbol\"]} {s[\"name\"]} yoy={s.get(\"revenue_yoy\")} 3m={s.get(\"revenue_yoy_3m_avg\")} vr20={s.get(\"volume_ratio_20d\")}')
"
```

Expected: No errors. `step1`, `step2`, `step3` counts printed (may be 0 results if today has no qualifying stocks — that's normal).

- [ ] **Step 2: Open browser and verify preset button appears**

Navigate to `http://localhost` → Scanner page → confirm "營收黑馬" button appears in the quick strategy list → click it → verify it runs without error.
