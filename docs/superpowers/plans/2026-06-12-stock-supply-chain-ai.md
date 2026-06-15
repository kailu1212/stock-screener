# Stock Supply Chain AI Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在個股詳情頁新增 AI 預生成的供應鏈分析（一句話、概念標籤、上中下游）與即時量化評分（技術面 / 籌碼面），ETF 自動切換為投資主題 + 成分股版面。

**Architecture:** LLM 內容（NVIDIA NIM `qwen/qwen3.5-122b-a10b`）季度批次預生成存入 `stock_supply_chain` 表，讀取時零 LLM 呼叫；量化評分用本地 `stock_prices` / `chips` 表即時規則計算，無 LLM 依賴。ETF（symbol 開頭 `00`）走獨立 prompt 與版面，個股走上中下游三欄。

**Tech Stack:** FastAPI、SQLAlchemy 2.x（`Mapped`/`mapped_column`）、pandas + pandas_ta、requests（NVIDIA NIM）、React 18、TypeScript、TailwindCSS

---

## File Structure

### 新建
| 檔案 | 職責 |
|------|------|
| `backend/scoring/__init__.py` | 模組入口 |
| `backend/scoring/technical.py` | `calc_technical_score(symbol, db)` |
| `backend/scoring/chips.py` | `calc_chips_score(symbol, db)` |
| `backend/llm/__init__.py` | 模組入口 |
| `backend/llm/nvidia_nim.py` | NVIDIA NIM client + prompt 模板 |
| `scripts/build_supply_chain_data.py` | 季度批次腳本（直接執行，非 FastAPI） |
| `backend/tests/test_scoring.py` | 技術面 / 籌碼面評分單元測試 |
| `backend/tests/test_supply_chain_api.py` | supply-chain + scores endpoint 整合測試 |
| `frontend/src/components/stock-detail/OneLinerCard.tsx` | 一句話 + 標籤顯示 |
| `frontend/src/components/stock-detail/SupplyChainMap.tsx` | 上中下游三欄（個股） |
| `frontend/src/components/stock-detail/HoldingsList.tsx` | 成分股清單（ETF） |
| `frontend/src/components/stock-detail/SupplyChainPanel.tsx` | 主入口，根據 asset_type 切換 |
| `frontend/src/components/stock-detail/TechnicalScoreCard.tsx` | 技術面評分卡 |
| `frontend/src/components/stock-detail/ChipsScoreCard.tsx` | 籌碼面評分卡（ETF 時不顯示） |
| `frontend/src/hooks/useSupplyChain.ts` | supply-chain API hook |
| `frontend/src/hooks/useStockScores.ts` | scores API hook |

### 修改
| 檔案 | 改動 |
|------|------|
| `backend/models.py` | 新增 `StockSupplyChain`、`StockTag`、`Stock.is_etf` |
| `backend/database.py` | `init_db()` import 新 models |
| `backend/routers/stocks.py` | 新增 `GET /{symbol}/supply-chain` 和 `GET /{symbol}/scores` |
| `backend/main.py` | import `StockSupplyChain`、`StockTag` migration 檢查 |
| `backend/scheduler.py` | 新增四個季度 cron job |
| `backend/screener/pipeline.py` | `ScreenerParams` 加 `tags`；篩選邏輯加 tag AND 查詢 |
| `frontend/src/api/client.ts` | 新增 `SupplyChainData`、`StockScores` 型別與 API 函式 |
| `frontend/src/pages/StockDetail.tsx` | 插入 `<SupplyChainPanel>` 與評分卡 |
| `frontend/src/pages/Scanner.tsx` | 加入 tags 篩選 UI |

---

## Task 1: DB Models — StockSupplyChain、StockTag、Stock.is_etf

**Files:**
- Modify: `backend/models.py`
- Modify: `backend/database.py`

- [ ] **Step 1: 在 `backend/models.py` 末尾加入三個新定義**

```python
# 在 AnalystRating class 之後加入
from sqlalchemy import JSON, Index, ForeignKey

class StockSupplyChain(Base):
    __tablename__ = "stock_supply_chain"
    symbol: Mapped[str] = mapped_column(String(10), primary_key=True)
    asset_type: Mapped[str] = mapped_column(String(10), nullable=False)  # 'stock' | 'etf'
    one_liner: Mapped[Optional[str]] = mapped_column(Text)
    tags: Mapped[Optional[list]] = mapped_column(JSON)
    upstream: Mapped[Optional[list]] = mapped_column(JSON)
    midstream: Mapped[Optional[list]] = mapped_column(JSON)
    downstream: Mapped[Optional[list]] = mapped_column(JSON)
    holdings: Mapped[Optional[list]] = mapped_column(JSON)
    generated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    model_version: Mapped[Optional[str]] = mapped_column(String(50))


class StockTag(Base):
    __tablename__ = "stock_tags"
    __table_args__ = (
        UniqueConstraint("symbol", "tag"),
        Index("idx_stock_tags_tag", "tag"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    symbol: Mapped[str] = mapped_column(String(10), nullable=False)
    tag: Mapped[str] = mapped_column(String(50), nullable=False)
```

同時在 `Stock` class 內加 `is_etf` property（緊接在 `updated_at` 欄位之後）：

```python
    @property
    def is_etf(self) -> bool:
        return self.symbol.startswith("00")
```

- [ ] **Step 2: 更新 `backend/database.py` 的 `init_db()`**

```python
def init_db():
    from backend.models import (
        Stock, StockPrice, Fundamental, Chip, Watchlist, SyncLog,
        AnalystRating, StockSupplyChain, StockTag,
    )
    Base.metadata.create_all(bind=engine)
```

- [ ] **Step 3: 重啟 backend 確認 table 建立**

```bash
docker compose restart backend
sleep 3
docker compose exec backend python -c "
from sqlalchemy import create_engine, text
e = create_engine('sqlite:////data/stock_screener.db')
with e.connect() as c:
    tables = c.execute(text(\"SELECT name FROM sqlite_master WHERE type='table' ORDER BY name\")).fetchall()
    print([t[0] for t in tables])
"
```

Expected 輸出包含 `stock_supply_chain` 和 `stock_tags`。

- [ ] **Step 4: Commit**

```bash
git add backend/models.py backend/database.py
git commit -m "feat(supply-chain): add StockSupplyChain, StockTag models and Stock.is_etf"
```

---

## Task 2: NVIDIA NIM Client

**Files:**
- Create: `backend/llm/__init__.py`
- Create: `backend/llm/nvidia_nim.py`

- [ ] **Step 1: 建立 `backend/llm/__init__.py`（空檔）**

```python
```

- [ ] **Step 2: 建立 `backend/llm/nvidia_nim.py`**

```python
# backend/llm/nvidia_nim.py
"""NVIDIA NIM LLM client for supply chain analysis batch generation."""
from __future__ import annotations

import json
import logging
import os
import time
from typing import Optional

import requests

logger = logging.getLogger(__name__)

_API_KEY = os.getenv("NVIDIA_API_KEY", "")
_MODEL = os.getenv("NVIDIA_NIM_MODEL", "qwen/qwen3.5-122b-a10b")
_BASE_URL = os.getenv("NVIDIA_NIM_BASE_URL", "https://integrate.api.nvidia.com/v1")

STOCK_SYSTEM_PROMPT = """你是台股產業分析師。針對給定的台股代碼與名稱，輸出嚴格 JSON：
{
  "one_liner": "<不超過 40 字的公司定位>",
  "tags": ["<概念標籤1>"],
  "upstream":   [{"symbol":"<4碼>","name":"<公司>","relation":"<供應原料/設備/IP>"}],
  "midstream":  [{"symbol":"...","name":"...","relation":"<同業競爭>"}],
  "downstream": [{"symbol":"...","name":"...","relation":"<客戶/終端應用>"}]
}
規則：
- tags 最多 5 個，例：「AI 伺服器」「CoWoS」「IP 矽智財」
- upstream/midstream/downstream 各 3-5 檔，必須是台股上市櫃公司（4 位數代碼）
- 若你不確定關聯，寧可少填也不要編造
- 只輸出 JSON，不要 markdown 圍欄、不要解釋文字"""

ETF_SYSTEM_PROMPT = """你是台股 ETF 分析師。針對給定的 ETF 代碼與名稱，輸出嚴格 JSON：
{
  "one_liner": "<不超過 40 字的 ETF 定位與選股邏輯>",
  "tags": ["<投資主題1>"],
  "holdings": [{"symbol":"<4碼>","name":"<公司>"}]
}
規則：
- tags 最多 5 個，例：「高股息」「半導體」「低波動」「ESG」
- holdings 為 Top 10 成分股，必須是台股上市櫃公司
- 只輸出 JSON，不要 markdown 圍欄"""


class TokenBucket:
    """40 req/min → 每 1.5 秒發一個請求。"""
    def __init__(self, rate: int = 40, per: int = 60):
        self.interval = per / rate

    def wait(self) -> None:
        time.sleep(self.interval)


def call_nvidia_nim(symbol: str, name: str, is_etf: bool) -> dict:
    """呼叫 NVIDIA NIM，回傳解析後的 dict。

    Raises:
        ValueError: API Key 未設定
        requests.HTTPError: HTTP 非 2xx
        json.JSONDecodeError: 回傳無法解析為 JSON
    """
    if not _API_KEY:
        raise ValueError("NVIDIA_API_KEY 未設定")

    system_prompt = ETF_SYSTEM_PROMPT if is_etf else STOCK_SYSTEM_PROMPT
    resp = requests.post(
        f"{_BASE_URL}/chat/completions",
        headers={
            "Authorization": f"Bearer {_API_KEY}",
            "Content-Type": "application/json",
        },
        json={
            "model": _MODEL,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": f"股票代碼：{symbol}，公司名稱：{name}"},
            ],
            "temperature": 0.2,
            "max_tokens": 1024,
        },
        timeout=60,
    )
    resp.raise_for_status()
    content = resp.json()["choices"][0]["message"]["content"].strip()
    return json.loads(content)
```

- [ ] **Step 3: 在容器內快速驗證（用 3014 聯陽）**

```bash
docker compose exec backend python -c "
import os
os.environ['NVIDIA_API_KEY'] = open('/app/.env').read().split('NVIDIA_API_KEY=')[1].split()[0]
from backend.llm.nvidia_nim import call_nvidia_nim
result = call_nvidia_nim('3014', '聯陽', is_etf=False)
print(result)
"
```

Expected：印出包含 `one_liner`、`tags`、`upstream` 的 dict。

- [ ] **Step 4: Commit**

```bash
git add backend/llm/
git commit -m "feat(supply-chain): add NVIDIA NIM client with stock/ETF prompts"
```

---

## Task 3: Technical Scoring

**Files:**
- Create: `backend/scoring/__init__.py`
- Create: `backend/scoring/technical.py`
- Create: `backend/tests/test_scoring.py`（部分）

- [ ] **Step 1: 建立 `backend/scoring/__init__.py`（空檔）**

```python
```

- [ ] **Step 2: 寫技術面評分的失敗測試（建立 `backend/tests/test_scoring.py`）**

```python
# backend/tests/test_scoring.py
from datetime import date, timedelta
import pytest
from backend.models import Stock, StockPrice
from backend.scoring.technical import calc_technical_score


def _make_prices(db_session, symbol: str, closes: list[float]):
    """建立 N 天價格，最後一天為今天，由舊到新。"""
    db_session.query(StockPrice).filter(StockPrice.symbol == symbol).delete()
    db_session.query(Stock).filter(Stock.symbol == symbol).delete()
    db_session.flush()
    db_session.add(Stock(symbol=symbol, name="測試股", market="TWSE"))
    today = date.today()
    for i, close in enumerate(closes):
        d = today - timedelta(days=len(closes) - 1 - i)
        db_session.add(StockPrice(symbol=symbol, date=d,
                                  open=close, high=close, low=close,
                                  close=close, volume=1000))
    db_session.flush()


def test_technical_score_insufficient_data(db_session):
    """不足 60 日資料回傳 score=None。"""
    _make_prices(db_session, "T001", [100.0] * 30)
    result = calc_technical_score("T001", db_session)
    assert result["score"] is None
    assert "資料不足" in result["reasons"][0]


def test_technical_score_bullish(db_session):
    """多頭排列（收盤 > MA20 > MA60）得分 > 50。"""
    # 先低後高：前 40 天 80，後 20 天 120 → 今收盤 120，MA20=120 > MA60≈93
    closes = [80.0] * 40 + [120.0] * 20
    _make_prices(db_session, "T002", closes)
    result = calc_technical_score("T002", db_session)
    assert result["score"] is not None
    assert result["score"] > 50


def test_technical_score_bearish(db_session):
    """空頭排列（收盤 < MA20 < MA60）得分 < 50。"""
    # 先高後低：前 40 天 120，後 20 天 80
    closes = [120.0] * 40 + [80.0] * 20
    _make_prices(db_session, "T003", closes)
    result = calc_technical_score("T003", db_session)
    assert result["score"] is not None
    assert result["score"] < 50


def test_technical_score_returns_indicators(db_session):
    """回傳 indicators 包含 k, d, rsi, ma20, ma60。"""
    closes = [100.0] * 60
    _make_prices(db_session, "T004", closes)
    result = calc_technical_score("T004", db_session)
    if result["score"] is not None:
        assert "k" in result["indicators"]
        assert "d" in result["indicators"]
        assert "rsi" in result["indicators"]
        assert "ma20" in result["indicators"]
        assert "ma60" in result["indicators"]
```

- [ ] **Step 3: 跑測試確認失敗**

```bash
docker compose exec backend pytest backend/tests/test_scoring.py::test_technical_score_insufficient_data -v
```

Expected: `FAILED` with `ModuleNotFoundError: No module named 'backend.scoring'`

- [ ] **Step 4: 實作 `backend/scoring/technical.py`**

```python
# backend/scoring/technical.py
from __future__ import annotations

from sqlalchemy.orm import Session
import pandas as pd

from backend.models import StockPrice
from backend.indicators.technical import calc_kd, calc_rsi


def calc_technical_score(symbol: str, db: Session) -> dict:
    """即時計算技術面量化評分（規則引擎，無 LLM）。

    Returns:
        {
            "score": int | None,   # 0-100，None = 資料不足
            "reasons": list[str],
            "indicators": dict     # k, d, rsi, ma20, ma60
        }
    """
    rows = (
        db.query(StockPrice)
        .filter(StockPrice.symbol == symbol)
        .order_by(StockPrice.date.asc())
        .all()
    )
    if len(rows) < 60:
        return {"score": None, "reasons": ["資料不足 60 日，無法計算技術面評分"], "indicators": {}}

    bars = rows[-60:]
    df = pd.DataFrame([
        {"date": b.date, "open": b.open, "high": b.high,
         "low": b.low, "close": b.close, "volume": b.volume}
        for b in bars
    ])
    df = calc_kd(df)
    df = calc_rsi(df)

    today_close = float(df["close"].iloc[-1])
    ma20 = float(df["close"].iloc[-20:].mean())
    ma60 = float(df["close"].mean())
    k = float(df["kd_k"].iloc[-1]) if df["kd_k"].iloc[-1] is not None else 50.0
    d = float(df["kd_d"].iloc[-1]) if df["kd_d"].iloc[-1] is not None else 50.0
    rsi = float(df["rsi14"].iloc[-1]) if df["rsi14"].iloc[-1] is not None else 50.0

    score = 50
    reasons: list[str] = []

    # 趨勢：均線多空位階
    if today_close > ma20 > ma60:
        score += 10
        reasons.append("趨勢：多頭排列，股價處於強勢主升段。")
    elif ma20 > today_close >= ma60:
        score += 15
        reasons.append("趨勢：多頭拉回，守穩季線防禦支撐區（波段加碼點）。")
    elif today_close < ma20 < ma60:
        score -= 15
        reasons.append("趨勢：空頭排列，股價走勢疲弱，建議觀望。")

    # 動能：KD
    if k <= 20 and d <= 20:
        score += 15
        reasons.append(f"動能：KD 嚴重超賣 (K={k:.1f})，具備技術性反彈契機。")
    elif k >= 80 and d >= 80:
        score -= 15
        reasons.append(f"動能：KD 高檔過熱 (K={k:.1f})，短期追高風險放大。")

    # 心理：RSI
    if rsi <= 30:
        score += 10
        reasons.append(f"心理：RSI 陷入恐慌超賣區 ({rsi:.1f})。")
    elif rsi >= 70:
        score -= 10
        reasons.append(f"心理：RSI 進入非理性超買區 ({rsi:.1f})。")

    return {
        "score": max(0, min(100, score)),
        "reasons": reasons,
        "indicators": {"k": round(k, 1), "d": round(d, 1), "rsi": round(rsi, 1),
                       "ma20": round(ma20, 2), "ma60": round(ma60, 2)},
    }
```

- [ ] **Step 5: 跑所有技術面測試確認全過**

```bash
docker compose exec backend pytest backend/tests/test_scoring.py::test_technical_score_insufficient_data backend/tests/test_scoring.py::test_technical_score_bullish backend/tests/test_scoring.py::test_technical_score_bearish backend/tests/test_scoring.py::test_technical_score_returns_indicators -v
```

Expected: 4 passed

- [ ] **Step 6: Commit**

```bash
git add backend/scoring/ backend/tests/test_scoring.py
git commit -m "feat(supply-chain): add technical scoring engine"
```

---

## Task 4: Chips Scoring

**Files:**
- Modify: `backend/scoring/chips.py`（新建）
- Modify: `backend/tests/test_scoring.py`（補充）

- [ ] **Step 1: 補充籌碼面測試到 `backend/tests/test_scoring.py`**

在檔案末尾加入：

```python
from backend.models import Chip
from backend.scoring.chips import calc_chips_score


def _make_chips(db_session, symbol: str, foreign_nets: list[int], trust_nets: list[int]):
    """建立最近 N 天籌碼，index 0 = 今天最新。"""
    db_session.query(Chip).filter(Chip.symbol == symbol).delete()
    db_session.flush()
    today = date.today()
    for i, (fn, tn) in enumerate(zip(foreign_nets, trust_nets)):
        d = today - timedelta(days=i)
        db_session.add(Chip(symbol=symbol, date=d,
                            foreign_net=fn, trust_net=tn,
                            dealer_net=0, margin_balance=0,
                            short_balance=0, margin_ratio=0.0))
    db_session.flush()


def test_chips_score_no_data(db_session):
    """無籌碼資料回傳 score=None。"""
    db_session.query(Chip).filter(Chip.symbol == "C000").delete()
    db_session.flush()
    result = calc_chips_score("C000", db_session)
    assert result["score"] is None


def test_chips_score_strong_foreign_buy(db_session):
    """外資 5 日買超 4 天 → 加 20 分，score > 50。"""
    _make_chips(db_session, "C001",
                foreign_nets=[10000, 8000, -1000, 5000, 6000],
                trust_nets=[0, 0, 0, 0, 0])
    result = calc_chips_score("C001", db_session)
    assert result["score"] is not None
    assert result["score"] > 50
    assert any("外資" in r for r in result["reasons"])


def test_chips_score_foreign_sell(db_session):
    """外資 5 日賣超 4 天 → 扣 15 分，score < 50。"""
    _make_chips(db_session, "C002",
                foreign_nets=[-5000, -8000, 1000, -6000, -7000],
                trust_nets=[0, 0, 0, 0, 0])
    result = calc_chips_score("C002", db_session)
    assert result["score"] is not None
    assert result["score"] < 50


def test_chips_score_trust_buy(db_session):
    """投信 5 日買超 3 天 → 加 15 分。"""
    _make_chips(db_session, "C003",
                foreign_nets=[0, 0, 0, 0, 0],
                trust_nets=[2000, -500, 1500, 1000, -200])
    result = calc_chips_score("C003", db_session)
    assert result["score"] is not None
    assert result["score"] > 50
    assert any("投信" in r for r in result["reasons"])
```

- [ ] **Step 2: 跑籌碼面測試確認失敗**

```bash
docker compose exec backend pytest backend/tests/test_scoring.py -k "chips" -v
```

Expected: FAILED with `ModuleNotFoundError`

- [ ] **Step 3: 實作 `backend/scoring/chips.py`**

```python
# backend/scoring/chips.py
from __future__ import annotations

from sqlalchemy.orm import Session

from backend.models import Chip


def calc_chips_score(symbol: str, db: Session) -> dict:
    """即時計算籌碼面量化評分（ETF 請在 router 層跳過此呼叫）。

    Returns:
        {
            "score": int | None,
            "reasons": list[str]
        }
    """
    chips = (
        db.query(Chip)
        .filter(Chip.symbol == symbol)
        .order_by(Chip.date.desc())
        .limit(5)
        .all()
    )
    if not chips:
        return {"score": None, "reasons": ["無籌碼資料"]}

    score = 50
    reasons: list[str] = []

    foreign_5d = sum(c.foreign_net or 0 for c in chips)
    trust_5d = sum(c.trust_net or 0 for c in chips)
    foreign_buy_days = sum(1 for c in chips if (c.foreign_net or 0) > 0)
    trust_buy_days = sum(1 for c in chips if (c.trust_net or 0) > 0)

    # 外資 5 日動向
    if foreign_5d > 0 and foreign_buy_days >= 4:
        score += 20
        reasons.append(f"籌碼：外資近 5 日整體偏多布局（買超 {foreign_buy_days} 天），主力吸籌。")
    elif foreign_5d < 0 and foreign_buy_days <= 1:
        score -= 15
        reasons.append("籌碼：外資近 5 日持續流出調節，短線籌碼面承壓。")

    # 投信 5 日動向
    if trust_5d > 0 and trust_buy_days >= 3:
        score += 15
        reasons.append(f"籌碼：投信本土鎖碼積極（買超 {trust_buy_days} 天），中線具備投信保護。")
    elif trust_5d < 0:
        score -= 5

    return {"score": max(0, min(100, score)), "reasons": reasons}
```

- [ ] **Step 4: 跑所有評分測試確認全過**

```bash
docker compose exec backend pytest backend/tests/test_scoring.py -v
```

Expected: 8 passed

- [ ] **Step 5: Commit**

```bash
git add backend/scoring/chips.py backend/tests/test_scoring.py
git commit -m "feat(supply-chain): add chips scoring engine"
```

---

## Task 5: Backend API Endpoints

**Files:**
- Modify: `backend/routers/stocks.py`
- Create: `backend/tests/test_supply_chain_api.py`

- [ ] **Step 1: 建立 `backend/tests/test_supply_chain_api.py`**

```python
# backend/tests/test_supply_chain_api.py
from datetime import date, timedelta, datetime
import pytest
from backend.models import Stock, StockPrice, Chip, StockSupplyChain


@pytest.fixture
def seeded(db_session):
    db_session.query(StockSupplyChain).filter(
        StockSupplyChain.symbol.in_(["2330", "0050"])
    ).delete(synchronize_session=False)
    db_session.query(StockPrice).filter(
        StockPrice.symbol.in_(["2330", "0050"])
    ).delete(synchronize_session=False)
    db_session.query(Stock).filter(
        Stock.symbol.in_(["2330", "0050"])
    ).delete(synchronize_session=False)
    db_session.flush()

    db_session.add_all([
        Stock(symbol="2330", name="台積電", market="TWSE"),
        Stock(symbol="0050", name="元大台灣50", market="TWSE"),
    ])
    today = date.today()
    for i in range(65):
        d = today - timedelta(days=i)
        db_session.add(StockPrice(symbol="2330", date=d,
                                  open=900.0, high=910.0, low=890.0,
                                  close=900.0, volume=10000))
    db_session.add(StockSupplyChain(
        symbol="2330",
        asset_type="stock",
        one_liner="台積電是全球最大晶圓代工廠，製程技術領先同業。",
        tags=["晶圓代工", "AI 晶片", "先進封裝"],
        upstream=[{"symbol": "4543", "name": "廣越", "relation": "供應石英"}],
        midstream=[{"symbol": "2303", "name": "聯電", "relation": "同業競爭"}],
        downstream=[{"symbol": "2454", "name": "聯發科", "relation": "客戶/AP"}],
        holdings=None,
        generated_at=datetime.utcnow(),
        model_version="qwen3.5-122b-a10b",
    ))
    db_session.add(StockSupplyChain(
        symbol="0050",
        asset_type="etf",
        one_liner="追蹤台灣加權指數前 50 大市值個股。",
        tags=["大型股", "台灣市場"],
        upstream=None, midstream=None, downstream=None,
        holdings=[{"symbol": "2330", "name": "台積電"}],
        generated_at=datetime.utcnow(),
        model_version="qwen3.5-122b-a10b",
    ))
    db_session.flush()


def test_supply_chain_stock(client, seeded):
    resp = client.get("/stocks/2330/supply-chain")
    assert resp.status_code == 200
    data = resp.json()
    assert data["available"] is True
    assert data["asset_type"] == "stock"
    assert "晶圓代工" in data["tags"]
    assert len(data["upstream"]) == 1
    assert data["holdings"] is None


def test_supply_chain_etf(client, seeded):
    resp = client.get("/stocks/0050/supply-chain")
    assert resp.status_code == 200
    data = resp.json()
    assert data["available"] is True
    assert data["asset_type"] == "etf"
    assert len(data["holdings"]) == 1
    assert data["upstream"] is None


def test_supply_chain_not_found(client, seeded):
    resp = client.get("/stocks/9999/supply-chain")
    assert resp.status_code == 200
    assert resp.json()["available"] is False


def test_scores_technical_only_for_etf(client, seeded):
    resp = client.get("/stocks/0050/scores")
    assert resp.status_code == 200
    data = resp.json()
    assert "technical" in data
    assert data["chips"] is None


def test_scores_both_for_stock(client, seeded):
    resp = client.get("/stocks/2330/scores")
    assert resp.status_code == 200
    data = resp.json()
    assert "technical" in data
    assert "chips" in data
```

- [ ] **Step 2: 跑測試確認失敗**

```bash
docker compose exec backend pytest backend/tests/test_supply_chain_api.py -v
```

Expected: FAILED with `404` or `AttributeError`

- [ ] **Step 3: 在 `backend/routers/stocks.py` 末尾加兩個 endpoint**

```python
from backend.models import StockSupplyChain
from backend.scoring.technical import calc_technical_score
from backend.scoring.chips import calc_chips_score

@router.get("/{symbol}/supply-chain")
def get_supply_chain(symbol: str, db: Session = Depends(get_db)):
    """讀取預生成的 AI 供應鏈內容，read-time 不打 LLM。"""
    record = db.query(StockSupplyChain).filter_by(symbol=symbol).first()
    if not record:
        return {"available": False}
    return {
        "available": True,
        "asset_type": record.asset_type,
        "one_liner": record.one_liner,
        "tags": record.tags,
        "upstream": record.upstream,
        "midstream": record.midstream,
        "downstream": record.downstream,
        "holdings": record.holdings,
        "generated_at": record.generated_at.isoformat(),
    }


@router.get("/{symbol}/scores")
def get_scores(symbol: str, db: Session = Depends(get_db)):
    """即時計算量化評分（規則引擎，無 LLM）。"""
    stock = db.query(Stock).filter_by(symbol=symbol).first()
    if not stock:
        raise HTTPException(status_code=404, detail="Stock not found")
    return {
        "technical": calc_technical_score(symbol, db),
        "chips": None if stock.is_etf else calc_chips_score(symbol, db),
    }
```

- [ ] **Step 4: 跑測試確認全過**

```bash
docker compose exec backend pytest backend/tests/test_supply_chain_api.py -v
```

Expected: 5 passed

- [ ] **Step 5: Commit**

```bash
git add backend/routers/stocks.py backend/tests/test_supply_chain_api.py
git commit -m "feat(supply-chain): add /supply-chain and /scores endpoints"
```

---

## Task 6: Screener Tags Filter

**Files:**
- Modify: `backend/screener/pipeline.py`

- [ ] **Step 1: 在 `backend/tests/test_supply_chain_api.py` 末尾補 screener 測試**

```python
from backend.models import StockTag
from backend.screener.pipeline import ScreenerParams, run_pipeline


def test_screener_tags_filter(db_session):
    """tags 篩選：AND 邏輯，兩個 tag 都有才回傳。"""
    db_session.query(StockTag).filter(
        StockTag.symbol.in_(["2330", "2454"])
    ).delete(synchronize_session=False)
    db_session.flush()
    db_session.add_all([
        StockTag(symbol="2330", tag="AI 晶片"),
        StockTag(symbol="2330", tag="晶圓代工"),
        StockTag(symbol="2454", tag="AI 晶片"),   # 只有一個 tag
    ])
    db_session.flush()

    stocks = [
        {"symbol": "2330", "name": "台積電"},
        {"symbol": "2454", "name": "聯發科"},
    ]
    params = ScreenerParams(tags=["AI 晶片", "晶圓代工"])
    result = run_pipeline(stocks, params, db_session)
    symbols = [r["symbol"] for r in result["results"]]
    assert "2330" in symbols
    assert "2454" not in symbols


def test_screener_no_tags_returns_all(db_session):
    """未指定 tags 不過濾。"""
    stocks = [{"symbol": "2330", "name": "台積電"}, {"symbol": "2454", "name": "聯發科"}]
    params = ScreenerParams()
    result = run_pipeline(stocks, params, db_session)
    assert len(result["results"]) == 2
```

- [ ] **Step 2: 跑測試確認失敗**

```bash
docker compose exec backend pytest backend/tests/test_supply_chain_api.py -k "screener_tags" -v
```

Expected: FAILED（`run_pipeline` 不接受 `db_session` 參數 / 無 `tags` 欄位）

- [ ] **Step 3: 修改 `backend/screener/pipeline.py`**

在 `ScreenerParams` 最後加入：

```python
    # 概念股 tag 反查（AND 邏輯，空清單 = 不限）
    tags: list[str] = []
```

`run_pipeline` 函式簽名改為接受 `db` 參數，並在最後的 pass-all 階段前加入 tag 篩選：

```python
from sqlalchemy.orm import Session
from sqlalchemy import select, func
from backend.models import StockTag

def run_pipeline(stocks: list[dict], params: ScreenerParams, db: Session | None = None) -> dict:
    # ... 現有邏輯不動 ...

    # 最後（所有現有篩選之後）：tag 反查
    if params.tags and db is not None:
        from sqlalchemy import text as sa_text
        placeholders = ",".join(f"'{t}'" for t in params.tags)
        count = len(params.tags)
        matched = {
            row[0]
            for row in db.execute(
                sa_text(
                    f"SELECT symbol FROM stock_tags "
                    f"WHERE tag IN ({placeholders}) "
                    f"GROUP BY symbol HAVING COUNT(tag) = {count}"
                )
            ).fetchall()
        }
        # 用現有 pass-all 步驟的最終 list 過濾
        # 注意：run_pipeline 原本回傳 {"results": [...], ...}，
        # 需在組裝 results 之前過濾
        stocks = [s for s in stocks if s["symbol"] in matched]

    # 注意：上面的 tag 過濾需插入在現有 step 3（技術面）之後、return 之前的 results 組裝前。
    # 參考現有 pipeline.py 的結構做插入，不要重寫整個函式。
```

> **注意**：`run_pipeline` 目前在 `backend/routers/screener.py` 被呼叫，呼叫時要補傳 `db`：
>
> ```python
> # backend/routers/screener.py 中找到 run_pipeline 呼叫，改為：
> result = run_pipeline(all_stocks, params, db)
> ```

- [ ] **Step 4: 跑 screener 相關測試確認通過**

```bash
docker compose exec backend pytest backend/tests/test_supply_chain_api.py -k "screener" -v
```

Expected: 2 passed

- [ ] **Step 5: Commit**

```bash
git add backend/screener/pipeline.py backend/routers/screener.py backend/tests/test_supply_chain_api.py
git commit -m "feat(supply-chain): add tags filter to screener pipeline"
```

---

## Task 7: Batch Script + Scheduler

**Files:**
- Create: `scripts/build_supply_chain_data.py`
- Modify: `backend/scheduler.py`

- [ ] **Step 1: 建立 `scripts/build_supply_chain_data.py`**

```python
#!/usr/bin/env python3
# scripts/build_supply_chain_data.py
"""季度批次腳本：對全市場 ~1900 檔股票呼叫 NVIDIA NIM，預生成供應鏈分析。

用法（在 backend 容器內）：
    python scripts/build_supply_chain_data.py
    python scripts/build_supply_chain_data.py --symbol 2330   # 單檔測試
    python scripts/build_supply_chain_data.py --dry-run       # 只印 prompt，不打 API

Rate limit：NVIDIA NIM 免費 tier 40 req/min → 每 1.5 秒一個請求，~1900 檔約 47 分鐘。
"""
from __future__ import annotations

import argparse
import logging
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from datetime import datetime
from sqlalchemy.dialects.sqlite import insert

from backend.database import SessionLocal
from backend.models import Stock, StockSupplyChain, StockTag
from backend.llm.nvidia_nim import call_nvidia_nim, TokenBucket

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

MODEL_VERSION = os.getenv("NVIDIA_NIM_MODEL", "qwen/qwen3.5-122b-a10b")


def upsert_supply_chain(db, symbol: str, data: dict, asset_type: str) -> None:
    now = datetime.utcnow()
    payload = {
        "symbol": symbol,
        "asset_type": asset_type,
        "one_liner": data.get("one_liner"),
        "tags": data.get("tags"),
        "upstream": data.get("upstream"),
        "midstream": data.get("midstream"),
        "downstream": data.get("downstream"),
        "holdings": data.get("holdings"),
        "generated_at": now,
        "model_version": MODEL_VERSION,
    }
    stmt = insert(StockSupplyChain).values(**payload)
    stmt = stmt.on_conflict_do_update(
        index_elements=["symbol"],
        set_={k: v for k, v in payload.items() if k != "symbol"},
    )
    db.execute(stmt)


def sync_stock_tags(db, symbol: str, tags: list[str]) -> None:
    db.query(StockTag).filter(StockTag.symbol == symbol).delete()
    db.bulk_save_objects([StockTag(symbol=symbol, tag=t) for t in (tags or [])])


def main(symbol_filter: str | None = None, dry_run: bool = False) -> None:
    db = SessionLocal()
    rate_limiter = TokenBucket(rate=40, per=60)
    success_count = 0
    failed: list[str] = []

    try:
        query = db.query(Stock)
        if symbol_filter:
            query = query.filter(Stock.symbol == symbol_filter)
        stocks = query.all()
        logger.info("共 %d 檔待處理", len(stocks))

        for i, stock in enumerate(stocks):
            is_etf = stock.is_etf
            if dry_run:
                logger.info("[dry-run] %s %s (etf=%s)", stock.symbol, stock.name, is_etf)
                continue

            rate_limiter.wait()
            try:
                result = call_nvidia_nim(stock.symbol, stock.name, is_etf=is_etf)
                upsert_supply_chain(db, stock.symbol, result, "etf" if is_etf else "stock")
                sync_stock_tags(db, stock.symbol, result.get("tags", []))
                db.commit()
                success_count += 1
                logger.info("✓ %s (%d/%d)", stock.symbol, i + 1, len(stocks))
            except Exception as e:
                db.rollback()
                logger.warning("✗ %s failed: %s", stock.symbol, e)
                failed.append(stock.symbol)

    finally:
        db.close()

    logger.info("完成：成功 %d / 共 %d", success_count, len(stocks) if not dry_run else 0)
    if failed:
        logger.warning("失敗清單：%s", failed)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--symbol", default=None, help="只跑單一股票代碼")
    parser.add_argument("--dry-run", action="store_true", help="不打 API，只印 log")
    args = parser.parse_args()
    main(symbol_filter=args.symbol, dry_run=args.dry_run)
```

- [ ] **Step 2: 單檔測試腳本**

```bash
docker compose exec backend python scripts/build_supply_chain_data.py --symbol 3014
```

Expected：log 顯示 `✓ 3014 (1/1)`，DB 寫入成功。

```bash
docker compose exec backend python -c "
from sqlalchemy import create_engine, text
e = create_engine('sqlite:////data/stock_screener.db')
with e.connect() as c:
    r = c.execute(text(\"SELECT symbol, one_liner, tags FROM stock_supply_chain WHERE symbol='3014'\")).fetchone()
    print(r)
"
```

- [ ] **Step 3: 在 `backend/scheduler.py` 加入季度 cron jobs**

在 `start_scheduler()` 中，`_scheduler.start()` 之前加入：

```python
    # 供應鏈 AI 批次：對齊台股財報揭露時程（Q4年報4/1、Q1季報5/16、Q2半年報8/15、Q3季報11/15）
    for _month, _day in [(4, 1), (5, 16), (8, 15), (11, 15)]:
        _scheduler.add_job(
            _run_supply_chain_batch,
            CronTrigger(month=_month, day=_day, hour=2, minute=0),
            id=f"supply_chain_{_month:02d}{_day:02d}",
            misfire_grace_time=86400,
            coalesce=True,
        )
```

並在 `scheduler.py` 頂部加入 helper：

```python
def _run_supply_chain_batch():
    """季度批次：呼叫 NVIDIA NIM 預生成全市場供應鏈分析。"""
    import subprocess, sys
    subprocess.run(
        [sys.executable, "scripts/build_supply_chain_data.py"],
        cwd="/app",
    )
```

- [ ] **Step 4: Commit**

```bash
git add scripts/build_supply_chain_data.py backend/scheduler.py
git commit -m "feat(supply-chain): add batch script and quarterly scheduler jobs"
```

---

## Task 8: Frontend API Types + Hooks

**Files:**
- Modify: `frontend/src/api/client.ts`
- Create: `frontend/src/hooks/useSupplyChain.ts`
- Create: `frontend/src/hooks/useStockScores.ts`

- [ ] **Step 1: 在 `frontend/src/api/client.ts` 末尾加入新型別與 API 函式**

```typescript
// Supply Chain
export interface SupplyChainNode {
  symbol: string;
  name: string;
  relation?: string;
}

export interface SupplyChainData {
  available: boolean;
  asset_type?: 'stock' | 'etf';
  one_liner?: string;
  tags?: string[];
  upstream?: SupplyChainNode[];
  midstream?: SupplyChainNode[];
  downstream?: SupplyChainNode[];
  holdings?: SupplyChainNode[];
  generated_at?: string;
}

export interface TechnicalScore {
  score: number | null;
  reasons: string[];
  indicators: {
    k?: number;
    d?: number;
    rsi?: number;
    ma20?: number;
    ma60?: number;
  };
}

export interface ChipsScore {
  score: number | null;
  reasons: string[];
}

export interface StockScores {
  technical: TechnicalScore;
  chips: ChipsScore | null;
}

export const stocksApi = {
  supplyChain: (symbol: string) =>
    api.get<SupplyChainData>(`/stocks/${symbol}/supply-chain`).then(r => r.data),
  scores: (symbol: string) =>
    api.get<StockScores>(`/stocks/${symbol}/scores`).then(r => r.data),
};
```

- [ ] **Step 2: 建立 `frontend/src/hooks/useSupplyChain.ts`**

```typescript
import { useState, useEffect } from 'react';
import { stocksApi } from '../api/client';
import type { SupplyChainData } from '../api/client';

export function useSupplyChain(symbol: string) {
  const [data, setData] = useState<SupplyChainData | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    stocksApi.supplyChain(symbol)
      .then(setData)
      .catch(() => setData({ available: false }))
      .finally(() => setLoading(false));
  }, [symbol]);

  return { data, loading };
}
```

- [ ] **Step 3: 建立 `frontend/src/hooks/useStockScores.ts`**

```typescript
import { useState, useEffect } from 'react';
import { stocksApi } from '../api/client';
import type { StockScores } from '../api/client';

export function useStockScores(symbol: string) {
  const [data, setData] = useState<StockScores | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    stocksApi.scores(symbol)
      .then(setData)
      .catch(() => setData(null))
      .finally(() => setLoading(false));
  }, [symbol]);

  return { data, loading };
}
```

- [ ] **Step 4: 驗證型別正確（TypeScript 編譯）**

```bash
docker compose exec frontend npx tsc --noEmit
```

Expected: 無錯誤輸出

- [ ] **Step 5: Commit**

```bash
git add frontend/src/api/client.ts frontend/src/hooks/useSupplyChain.ts frontend/src/hooks/useStockScores.ts
git commit -m "feat(supply-chain): add frontend API types and data hooks"
```

---

## Task 9: SupplyChainPanel Components

**Files:**
- Create: `frontend/src/components/stock-detail/OneLinerCard.tsx`
- Create: `frontend/src/components/stock-detail/SupplyChainMap.tsx`
- Create: `frontend/src/components/stock-detail/HoldingsList.tsx`
- Create: `frontend/src/components/stock-detail/SupplyChainPanel.tsx`

- [ ] **Step 1: 建立 `frontend/src/components/stock-detail/OneLinerCard.tsx`**

```tsx
import { useNavigate } from 'react-router-dom';

interface Props {
  oneLiner: string;
  tags: string[];
}

export function OneLinerCard({ oneLiner, tags }: Props) {
  const navigate = useNavigate();
  return (
    <div className="bg-[#1a1a2e] rounded-xl p-4 space-y-3">
      <p className="text-sm text-gray-200 leading-relaxed">{oneLiner}</p>
      <div className="flex flex-wrap gap-2">
        {tags.map(tag => (
          <button
            key={tag}
            onClick={() => navigate(`/screener?tags=${encodeURIComponent(tag)}`)}
            className="px-2 py-0.5 rounded-full bg-[#7c83fd]/20 text-[#7c83fd] text-xs hover:bg-[#7c83fd]/30 transition-colors"
          >
            {tag}
          </button>
        ))}
      </div>
    </div>
  );
}
```

- [ ] **Step 2: 建立 `frontend/src/components/stock-detail/SupplyChainMap.tsx`**

```tsx
import { useNavigate } from 'react-router-dom';
import type { SupplyChainNode } from '../../api/client';

interface Props {
  upstream: SupplyChainNode[];
  midstream: SupplyChainNode[];
  downstream: SupplyChainNode[];
}

function NodeList({ title, nodes, color }: { title: string; nodes: SupplyChainNode[]; color: string }) {
  const navigate = useNavigate();
  return (
    <div className="flex-1">
      <h4 className={`text-xs font-semibold mb-2 ${color}`}>{title}</h4>
      <div className="space-y-1.5">
        {nodes.map(n => (
          <button
            key={n.symbol}
            onClick={() => navigate(`/stocks/${n.symbol}`)}
            className="w-full text-left bg-[#1a1a2e] rounded-lg px-3 py-2 hover:bg-[#252547] transition-colors"
          >
            <div className="flex items-center gap-1.5">
              <span className="text-xs font-mono text-gray-400">{n.symbol}</span>
              <span className="text-xs text-white">{n.name}</span>
            </div>
            {n.relation && (
              <p className="text-[10px] text-gray-500 mt-0.5">{n.relation}</p>
            )}
          </button>
        ))}
      </div>
    </div>
  );
}

export function SupplyChainMap({ upstream, midstream, downstream }: Props) {
  return (
    <div className="flex gap-3">
      <NodeList title="上游" nodes={upstream ?? []} color="text-blue-400" />
      <NodeList title="同業" nodes={midstream ?? []} color="text-yellow-400" />
      <NodeList title="下游" nodes={downstream ?? []} color="text-green-400" />
    </div>
  );
}
```

- [ ] **Step 3: 建立 `frontend/src/components/stock-detail/HoldingsList.tsx`**

```tsx
import { useNavigate } from 'react-router-dom';
import type { SupplyChainNode } from '../../api/client';

interface Props {
  holdings: SupplyChainNode[];
}

export function HoldingsList({ holdings }: Props) {
  const navigate = useNavigate();
  return (
    <div className="bg-[#1a1a2e] rounded-xl p-4">
      <h4 className="text-xs font-semibold text-gray-400 mb-3">Top 10 成分股</h4>
      <div className="space-y-1.5">
        {holdings.map((h, idx) => (
          <button
            key={h.symbol}
            onClick={() => navigate(`/stocks/${h.symbol}`)}
            className="w-full flex items-center gap-3 text-left hover:bg-[#252547] rounded-lg px-2 py-1.5 transition-colors"
          >
            <span className="text-xs text-gray-500 w-4">{idx + 1}</span>
            <span className="text-xs font-mono text-gray-400">{h.symbol}</span>
            <span className="text-sm text-white">{h.name}</span>
          </button>
        ))}
      </div>
    </div>
  );
}
```

- [ ] **Step 4: 建立 `frontend/src/components/stock-detail/SupplyChainPanel.tsx`**

```tsx
import { useSupplyChain } from '../../hooks/useSupplyChain';
import { OneLinerCard } from './OneLinerCard';
import { SupplyChainMap } from './SupplyChainMap';
import { HoldingsList } from './HoldingsList';

interface Props {
  symbol: string;
}

function Skeleton() {
  return (
    <div className="space-y-3 animate-pulse">
      <div className="h-12 bg-[#1a1a2e] rounded-xl" />
      <div className="h-32 bg-[#1a1a2e] rounded-xl" />
    </div>
  );
}

export function SupplyChainPanel({ symbol }: Props) {
  const { data, loading } = useSupplyChain(symbol);

  if (loading) return <Skeleton />;
  if (!data?.available) return null;

  return (
    <div className="space-y-4">
      <h3 className="text-sm font-semibold text-gray-300">
        {data.asset_type === 'etf' ? 'ETF 資訊' : '產業供應鏈'}
      </h3>
      <OneLinerCard
        oneLiner={data.one_liner ?? ''}
        tags={data.tags ?? []}
      />
      {data.asset_type === 'stock' ? (
        <SupplyChainMap
          upstream={data.upstream ?? []}
          midstream={data.midstream ?? []}
          downstream={data.downstream ?? []}
        />
      ) : (
        <HoldingsList holdings={data.holdings ?? []} />
      )}
    </div>
  );
}
```

- [ ] **Step 5: TypeScript 編譯確認**

```bash
docker compose exec frontend npx tsc --noEmit
```

Expected: 無錯誤

- [ ] **Step 6: Commit**

```bash
git add frontend/src/components/stock-detail/
git commit -m "feat(supply-chain): add SupplyChainPanel and sub-components"
```

---

## Task 10: Score Card Components

**Files:**
- Create: `frontend/src/components/stock-detail/TechnicalScoreCard.tsx`
- Create: `frontend/src/components/stock-detail/ChipsScoreCard.tsx`

- [ ] **Step 1: 建立 `frontend/src/components/stock-detail/TechnicalScoreCard.tsx`**

```tsx
import type { TechnicalScore } from '../../api/client';

interface Props {
  data: TechnicalScore | null;
  loading: boolean;
}

function ScoreRing({ score }: { score: number }) {
  const color =
    score >= 70 ? 'text-green-400' :
    score >= 40 ? 'text-yellow-400' :
    'text-red-400';
  return (
    <div className={`text-3xl font-bold ${color}`}>{score}</div>
  );
}

export function TechnicalScoreCard({ data, loading }: Props) {
  if (loading) return <div className="h-28 bg-[#1a1a2e] rounded-xl animate-pulse" />;
  if (!data) return null;

  return (
    <div className="bg-[#1a1a2e] rounded-xl p-4 space-y-3">
      <div className="flex items-center justify-between">
        <span className="text-sm font-semibold text-gray-300">技術面</span>
        {data.score !== null ? <ScoreRing score={data.score} /> : <span className="text-gray-500 text-sm">—</span>}
      </div>
      {data.reasons.length > 0 && (
        <ul className="space-y-1">
          {data.reasons.map((r, i) => (
            <li key={i} className="text-[11px] text-gray-400 leading-snug">• {r}</li>
          ))}
        </ul>
      )}
      {data.indicators && data.score !== null && (
        <div className="flex gap-3 text-[10px] text-gray-500">
          <span>K {data.indicators.k}</span>
          <span>D {data.indicators.d}</span>
          <span>RSI {data.indicators.rsi}</span>
        </div>
      )}
    </div>
  );
}
```

- [ ] **Step 2: 建立 `frontend/src/components/stock-detail/ChipsScoreCard.tsx`**

```tsx
import type { ChipsScore } from '../../api/client';

interface Props {
  data: ChipsScore | null;
  loading: boolean;
}

export function ChipsScoreCard({ data, loading }: Props) {
  if (loading) return <div className="h-24 bg-[#1a1a2e] rounded-xl animate-pulse" />;
  if (!data) return null;

  const color =
    data.score !== null && data.score >= 70 ? 'text-green-400' :
    data.score !== null && data.score >= 40 ? 'text-yellow-400' :
    'text-red-400';

  return (
    <div className="bg-[#1a1a2e] rounded-xl p-4 space-y-3">
      <div className="flex items-center justify-between">
        <span className="text-sm font-semibold text-gray-300">籌碼面</span>
        {data.score !== null
          ? <span className={`text-3xl font-bold ${color}`}>{data.score}</span>
          : <span className="text-gray-500 text-sm">—</span>}
      </div>
      {data.reasons.length > 0 && (
        <ul className="space-y-1">
          {data.reasons.map((r, i) => (
            <li key={i} className="text-[11px] text-gray-400 leading-snug">• {r}</li>
          ))}
        </ul>
      )}
    </div>
  );
}
```

- [ ] **Step 3: TypeScript 編譯確認**

```bash
docker compose exec frontend npx tsc --noEmit
```

Expected: 無錯誤

- [ ] **Step 4: Commit**

```bash
git add frontend/src/components/stock-detail/TechnicalScoreCard.tsx frontend/src/components/stock-detail/ChipsScoreCard.tsx
git commit -m "feat(supply-chain): add TechnicalScoreCard and ChipsScoreCard components"
```

---

## Task 11: StockDetail Integration

**Files:**
- Modify: `frontend/src/pages/StockDetail.tsx`

- [ ] **Step 1: 在 `StockDetail.tsx` 中加入 import**

找到現有 import 區塊，加入：

```tsx
import { SupplyChainPanel } from '../components/stock-detail/SupplyChainPanel';
import { TechnicalScoreCard } from '../components/stock-detail/TechnicalScoreCard';
import { ChipsScoreCard } from '../components/stock-detail/ChipsScoreCard';
import { useStockScores } from '../hooks/useStockScores';
```

- [ ] **Step 2: 在元件內加入 scores hook**

在 `StockDetail` 元件函式頂部（與其他 hook 一起），加入：

```tsx
const { data: scores, loading: scoresLoading } = useStockScores(symbol);
```

- [ ] **Step 3: 在 desktop 版面插入元件**

找到 desktop 版面的 `<ChartPanel>` 之後加入 `<SupplyChainPanel>`，右側 sidebar 加入評分卡：

```tsx
{/* ChartPanel 之後加入 */}
<SupplyChainPanel symbol={symbol} />

{/* 右側 sidebar 的 MetricCards 之後加入 */}
<TechnicalScoreCard data={scores?.technical ?? null} loading={scoresLoading} />
{scores?.chips !== undefined && (
  <ChipsScoreCard data={scores.chips} loading={scoresLoading} />
)}
```

- [ ] **Step 4: 在 mobile 版面加入 '供應鏈' tab**

找到 mobile tab 定義（目前有 `'基本'`、`'技術'`、`'籌碼'`、`'外資'` 等），加入：

```tsx
<button onClick={() => setTab('supply')}>供應鏈</button>

{/* tab 內容區加入 */}
{tab === 'supply' && <SupplyChainPanel symbol={symbol} />}
```

- [ ] **Step 5: 在瀏覽器驗證**

```
http://localhost/stocks/2330
```

確認：
- ChartPanel 下方出現 SupplyChainPanel（若 3014 等有資料的股票）
- 右側 sidebar 出現技術面 / 籌碼面評分卡
- ETF（如 `/stocks/0050`）籌碼面卡不顯示

- [ ] **Step 6: Commit**

```bash
git add frontend/src/pages/StockDetail.tsx
git commit -m "feat(supply-chain): integrate panels into StockDetail page"
```

---

## Task 12: Scanner Tags Integration

**Files:**
- Modify: `frontend/src/pages/Scanner.tsx`

- [ ] **Step 1: 在 Scanner.tsx 加入 tags state 與 URL 解析**

找到 Scanner 元件 state 區塊，加入：

```tsx
const [searchParams] = useSearchParams();
const [tags, setTags] = useState<string[]>(() => {
  const t = searchParams.get('tags');
  return t ? t.split(',').map(s => s.trim()).filter(Boolean) : [];
});
```

- [ ] **Step 2: 加入 tag 輸入 UI（簡單 text input + tag chip 清單）**

在篩選區塊加入：

```tsx
<div className="space-y-2">
  <label className="text-xs text-gray-400">概念股標籤（AND 邏輯）</label>
  <input
    type="text"
    placeholder="輸入標籤後按 Enter，如：AI 伺服器"
    className="w-full bg-[#1a1a2e] text-sm text-white rounded-lg px-3 py-2 outline-none"
    onKeyDown={e => {
      if (e.key === 'Enter') {
        const val = (e.target as HTMLInputElement).value.trim();
        if (val && !tags.includes(val)) {
          setTags(prev => [...prev, val]);
          (e.target as HTMLInputElement).value = '';
        }
      }
    }}
  />
  {tags.length > 0 && (
    <div className="flex flex-wrap gap-1.5">
      {tags.map(t => (
        <span key={t} className="flex items-center gap-1 px-2 py-0.5 bg-[#7c83fd]/20 text-[#7c83fd] text-xs rounded-full">
          {t}
          <button onClick={() => setTags(prev => prev.filter(x => x !== t))}>×</button>
        </span>
      ))}
    </div>
  )}
</div>
```

- [ ] **Step 3: 在送出篩選時帶入 tags 參數**

找到 Scanner 呼叫 API 的地方（通常是 `screenerApi.run(params)` 或類似），加入 `tags`：

```tsx
const params = {
  // ... 現有篩選參數
  tags: tags.length > 0 ? tags : undefined,
};
```

- [ ] **Step 4: 在瀏覽器驗證**

```
http://localhost/screener
```

輸入標籤「AI 晶片」後按 Enter，確認篩選結果只顯示有該標籤的股票（需先跑過 batch script 才有 tag 資料）。

- [ ] **Step 5: Commit**

```bash
git add frontend/src/pages/Scanner.tsx
git commit -m "feat(supply-chain): add tags filter to Scanner page"
```

---

## 全部完成後

```bash
# 跑所有測試
docker compose exec backend pytest backend/tests/ -v

# push
git push origin master
```

確認測試數量較實作前新增 13+ 個測試。
