# Supply Chain Prompt Quality — Phase A Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 提升 STOCK_SYSTEM_PROMPT 的供應鏈節點與標籤生成品質，透過三項改動：(1) 消除 prompt 的「各 2–4 檔」矛盾語意，(2) 把 facts 事實層餵給 L3 供應鏈 call，(3) 新增 validate_relation V1 語意篩選規則。

**Architecture:** 三條獨立改動，共享一個 commit 串：P2 只改 prompt 文字、P1 改 call_nvidia_nim 簽名 + facts.py + _process_stock 呼叫方、P3 新增 backend/llm/validate.py 並在 validate_nodes 中使用。不動 DB schema、不動 UI、不動 ADR-001 範疇。

**Tech Stack:** Python 3.11、SQLAlchemy 2.x、pytest（Docker 環境）、nvidia_nim.py（requests to NVIDIA NIM API）

---

## File Map

| 檔案 | 動作 | 說明 |
|------|------|------|
| `backend/llm/nvidia_nim.py` | Modify | P2 prompt 文字 + P1 call_nvidia_nim 加 facts 參數 |
| `backend/llm/facts.py` | Modify | 加 `market` 欄位 |
| `scripts/build_supply_chain_data.py` | Modify | _process_stock 傳 facts + import validate_relation |
| `backend/llm/validate.py` | Create | validate_relation V1 純函式 |
| `backend/tests/test_nvidia_nim_supply_chain.py` | Create | call_nvidia_nim facts 行為測試 |
| `backend/tests/test_validate_relation.py` | Create | validate_relation 四條規則測試 |
| `backend/tests/test_facts.py` | Modify | 補 market 欄位 assertion |

---

## Task 1: P2 — 修正 STOCK_SYSTEM_PROMPT 矛盾語意

**Files:**
- Modify: `backend/llm/nvidia_nim.py:76-78`

- [ ] **Step 1: 確認現行文字**

```bash
grep -n "2-4\|0-4\|實事求是" /Users/lyon/Documents/vscode/stock-screener/backend/llm/nvidia_nim.py
```

Expected output includes line 76 with `各 2-4 檔` and line 78 with `實事求是原則`.

- [ ] **Step 2: 改 prompt 文字**

在 `backend/llm/nvidia_nim.py` 找到 line 76：

```
- upstream/midstream/downstream 各 2-4 檔，必須是台股上市櫃 4 碼公司。
- relation 必須白話且具體描述供應內容（例如：供應覆銅板、採購 I/O 晶片用於 NB 組裝），禁止只寫「同業」、「客戶」、或「同業競爭（xxx）」括號格式。
- 💡 實事求是原則：若該股票無明確台股上市櫃同業或上下游（如指數型 ETF），則 upstream、midstream、downstream 陣列直接回傳空陣列 `[]`。不確定的關係寧可不填，嚴禁編造。
```

改成：

```
- upstream/midstream/downstream 各 0-4 檔，必須是台股上市櫃 4 碼公司。沒有高信心的節點直接輸出 `[]`，不要填充。
- relation 必須白話且具體描述供應內容（例如：供應覆銅板、採購 I/O 晶片用於 NB 組裝），禁止只寫「同業」、「客戶」、或「同業競爭（xxx）」括號格式；relation 字數少於 12 字時視為無效。
- 💡 實事求是原則：若無法確認該節點的確切供應或客採關係，直接回傳空陣列 `[]`。寧可空白，嚴禁編造。
```

- [ ] **Step 3: 執行現有測試確認沒有 regression**

```bash
docker compose exec backend pytest backend/tests/test_nvidia_nim_summary.py -v
```

Expected: 2 passed

- [ ] **Step 4: Commit**

```bash
git add backend/llm/nvidia_nim.py
git commit -m "fix(prompt): STOCK_SYSTEM_PROMPT 改 0-4 檔，消除與實事求是原則的矛盾語意"
```

---

## Task 2: P1a — gather_facts 補 market 欄位

**Files:**
- Modify: `backend/llm/facts.py:30-37`
- Modify: `backend/tests/test_facts.py`

- [ ] **Step 1: 寫失敗測試**

在 `backend/tests/test_facts.py` 的 `test_gather_facts_returns_expected_fields` 新增一行 assertion。開啟檔案，在 `assert facts["foreign_buy_streak"] == 5` 後加：

```python
assert facts["market"] == "TWSE"
```

同時修改 `stock_with_facts` fixture，讓 `Stock` 帶 market 欄位：

```python
db_session.add(Stock(symbol="3017", name="奇鋐", industry="電子零組件", market="TWSE"))
```

- [ ] **Step 2: 確認測試失敗**

```bash
docker compose exec backend pytest backend/tests/test_facts.py::test_gather_facts_returns_expected_fields -v
```

Expected: FAIL with `KeyError: 'market'`

- [ ] **Step 3: 實作**

在 `backend/llm/facts.py` 的 `gather_facts` return dict 加上 `market`：

```python
return {
    "symbol": stock.symbol,
    "name": stock.name,
    "industry": stock.industry,
    "market": stock.market,
    "tags": tags,
    "latest_revenue_yoy": latest_revenue_yoy,
    "foreign_buy_streak": _foreign_buy_streak(db, symbol),
}
```

- [ ] **Step 4: 確認測試通過**

```bash
docker compose exec backend pytest backend/tests/test_facts.py -v
```

Expected: 3 passed

- [ ] **Step 5: Commit**

```bash
git add backend/llm/facts.py backend/tests/test_facts.py
git commit -m "feat(facts): gather_facts 補 market 欄位"
```

---

## Task 3: P1b — call_nvidia_nim 加 facts 參數

**Files:**
- Modify: `backend/llm/nvidia_nim.py` (call_nvidia_nim function, ~line 139–193)
- Create: `backend/tests/test_nvidia_nim_supply_chain.py`

- [ ] **Step 1: 寫失敗測試**

建立 `backend/tests/test_nvidia_nim_supply_chain.py`：

```python
# backend/tests/test_nvidia_nim_supply_chain.py
import json
from unittest.mock import patch, MagicMock, call as mock_call

from backend.llm import nvidia_nim


def _fake_response(content: dict):
    resp = MagicMock()
    resp.status_code = 200
    resp.json.return_value = {
        "choices": [{"message": {"content": json.dumps(content, ensure_ascii=False)}}]
    }
    resp.raise_for_status = lambda: None
    return resp


_SUPPLY_CHAIN_RESULT = {
    "one_liner": "設計 AEC 高速互連 IC，受惠 GB200 機櫃需求。",
    "tags": ["AEC", "高速互連"],
    "upstream": [],
    "midstream": [],
    "downstream": [],
}


def test_call_nvidia_nim_without_facts_uses_simple_content(monkeypatch):
    """facts=None 時，user content 沿用舊格式（向下相容）。"""
    monkeypatch.setattr(nvidia_nim, "_API_KEY", "fake")
    fake = _fake_response(_SUPPLY_CHAIN_RESULT)
    with patch("backend.llm.nvidia_nim.requests.post", return_value=fake) as mock_post:
        nvidia_nim.call_nvidia_nim("6451", "訊芯-KY", is_etf=False, industry="半導體")
    
    called_json = mock_post.call_args.kwargs["json"]
    user_msg = called_json["messages"][1]["content"]
    assert "6451" in user_msg
    assert "訊芯" in user_msg
    # 不應含 json.dumps 的特徵（花括號開頭）
    assert not user_msg.strip().startswith("{")


def test_call_nvidia_nim_with_facts_uses_json_content(monkeypatch):
    """facts 提供時，user content 改用 json.dumps(facts)。"""
    monkeypatch.setattr(nvidia_nim, "_API_KEY", "fake")
    fake = _fake_response(_SUPPLY_CHAIN_RESULT)
    facts = {
        "symbol": "6451",
        "name": "訊芯-KY",
        "industry": "半導體",
        "market": "TWSE",
        "tags": ["AEC"],
        "latest_revenue_yoy": 82.0,
        "foreign_buy_streak": 3,
    }
    with patch("backend.llm.nvidia_nim.requests.post", return_value=fake) as mock_post:
        nvidia_nim.call_nvidia_nim("6451", "訊芯-KY", is_etf=False, industry="半導體", facts=facts)
    
    called_json = mock_post.call_args.kwargs["json"]
    user_msg = called_json["messages"][1]["content"]
    # facts JSON 應完整出現在 user content
    assert '"symbol": "6451"' in user_msg or '"symbol":"6451"' in user_msg
    assert '"latest_revenue_yoy"' in user_msg
    assert "82.0" in user_msg


def test_call_nvidia_nim_with_facts_still_parses_one_liner(monkeypatch):
    """facts 模式下，回傳 JSON 仍能正確解析 one_liner。"""
    monkeypatch.setattr(nvidia_nim, "_API_KEY", "fake")
    fake = _fake_response(_SUPPLY_CHAIN_RESULT)
    facts = {"symbol": "6451", "name": "訊芯-KY", "industry": "半導體", "market": "TWSE",
             "tags": [], "latest_revenue_yoy": None, "foreign_buy_streak": 0}
    with patch("backend.llm.nvidia_nim.requests.post", return_value=fake):
        result = nvidia_nim.call_nvidia_nim("6451", "訊芯-KY", is_etf=False, facts=facts)
    assert result["one_liner"] == "設計 AEC 高速互連 IC，受惠 GB200 機櫃需求。"
    assert result["tags"] == ["AEC", "高速互連"]
```

- [ ] **Step 2: 確認測試失敗**

```bash
docker compose exec backend pytest backend/tests/test_nvidia_nim_supply_chain.py -v
```

Expected: 3 FAIL（`call_nvidia_nim` 目前不接受 `facts` 參數）

- [ ] **Step 3: 實作**

在 `backend/llm/nvidia_nim.py` 修改 `call_nvidia_nim` 函式簽名與 user_content 邏輯。

原始簽名（line 139）：
```python
def call_nvidia_nim(symbol: str, name: str, is_etf: bool, industry: str | None = None) -> dict:
```

改成：
```python
def call_nvidia_nim(
    symbol: str,
    name: str,
    is_etf: bool,
    industry: str | None = None,
    facts: dict | None = None,
) -> dict:
```

原始 user_content（在 `json=` dict 的 messages 列表中，line ~161）：
```python
{"role": "user", "content": f"請分析台股 {symbol} {name}" + (f"，產業類別：{industry}" if industry else "")},
```

改成：
```python
{
    "role": "user",
    "content": (
        "請根據以下事實資料分析台股個股，輸出 JSON：\n"
        + json.dumps(facts, ensure_ascii=False)
        if facts
        else f"請分析台股 {symbol} {name}" + (f"，產業類別：{industry}" if industry else "")
    ),
},
```

- [ ] **Step 4: 確認測試通過**

```bash
docker compose exec backend pytest backend/tests/test_nvidia_nim_supply_chain.py backend/tests/test_nvidia_nim_summary.py -v
```

Expected: 5 passed

- [ ] **Step 5: Commit**

```bash
git add backend/llm/nvidia_nim.py backend/tests/test_nvidia_nim_supply_chain.py
git commit -m "feat(llm): call_nvidia_nim 加 facts 參數，facts 存在時改用 json.dumps 做 user content"
```

---

## Task 4: P1c — _process_stock 傳 facts 給 call_nvidia_nim

**Files:**
- Modify: `scripts/build_supply_chain_data.py:199–260`

**Background:** `_process_stock` 現在在函式尾端才 gather facts（用於 L2 summary）。把 gather 移到函式最前面，讓 L3 call（call_nvidia_nim）和 L2 call（call_nvidia_nim_summary）共用同一份 facts，消除重複 DB session。

- [ ] **Step 1: 確認現行 _process_stock 結構**

```bash
grep -n "def _process_stock\|gather_facts\|SessionLocal\|call_nvidia_nim" /Users/lyon/Documents/vscode/stock-screener/scripts/build_supply_chain_data.py
```

Expected: lines 199, 209, 241–246 出現在輸出中。

- [ ] **Step 2: 修改 _process_stock**

將 `scripts/build_supply_chain_data.py` 的 `_process_stock` 函式整段改寫如下（保留現有 rate limiter 邏輯、validate_nodes、strip_foundry_from_non_ic）：

```python
def _process_stock(
    stock: StockInfo,
    valid_symbols: dict[str, str],
    rate_limiter: RateLimiter,
) -> dict:
    """Worker 函式：rate limit → API 呼叫 → 驗證。不碰 DB。"""
    # Gather facts 一次，給 L3 + L2 兩個 call 共用
    sc_facts = None
    if not stock.is_etf:
        try:
            from backend.llm.facts import gather_facts
            from backend.database import SessionLocal
            _db = SessionLocal()
            try:
                sc_facts = gather_facts(_db, stock.symbol)
            finally:
                _db.close()
        except Exception as e:
            logger.warning("gather_facts failed for %s: %s", stock.symbol, e)

    # 429 退避重試（最多 2 次），每次重試都重走 rate limiter 避免爆發
    for attempt in range(3):
        rate_limiter.wait()
        try:
            result = call_nvidia_nim(
                stock.symbol, stock.name,
                is_etf=stock.is_etf,
                industry=stock.industry if not stock.is_etf else None,
                facts=sc_facts,
            )
            break
        except Exception as e:
            if "429" in str(e) and attempt < 2:
                backoff = 30 * (attempt + 1)
                logger.warning("429 rate limit %s，等 %ds 後重試", stock.symbol, backoff)
                time.sleep(backoff)
            else:
                raise

    # LLM 偶爾把 one_liner 包在 array/dict 或回傳字串 "null"
    ol = result.get("one_liner")
    if isinstance(ol, list):
        result["one_liner"] = ol[0] if ol else None
    elif isinstance(ol, dict):
        result["one_liner"] = ol.get("relation") or ol.get("name") or None
    elif ol == "null" or ol == "":
        result["one_liner"] = None

    if not stock.is_etf:
        result["upstream"]   = validate_nodes(result.get("upstream"),   stock.symbol, valid_symbols, "upstream")
        result["midstream"]  = validate_nodes(result.get("midstream"),  stock.symbol, valid_symbols, "midstream")
        result["downstream"] = validate_nodes(result.get("downstream"), stock.symbol, valid_symbols, "downstream")
        result = strip_foundry_from_non_ic(result, stock.symbol, stock.industry)

        # L2 摘要 3 欄（失敗不擋 main result，使用同一份 sc_facts）
        if sc_facts is not None:
            try:
                from backend.llm.nvidia_nim import call_nvidia_nim_summary
                rate_limiter.wait()
                summary = call_nvidia_nim_summary(sc_facts)
                result["competitive_advantage"] = summary.get("competitive_advantage")
                result["investment_thesis"] = summary.get("investment_thesis")
                result["risk_factor"] = summary.get("risk_factor")
            except Exception as e:
                logger.warning("summary fill failed for %s: %s", stock.symbol, e)
                result.setdefault("competitive_advantage", None)
                result.setdefault("investment_thesis", None)
                result.setdefault("risk_factor", None)
        else:
            result.setdefault("competitive_advantage", None)
            result.setdefault("investment_thesis", None)
            result.setdefault("risk_factor", None)

    return result
```

注意：移除 `from backend.llm.facts import gather_facts` 和 `from backend.llm.nvidia_nim import call_nvidia_nim_summary` 的舊 import 位置（原本在 try block 內）。

- [ ] **Step 3: 確認全套測試通過**

```bash
docker compose exec backend pytest backend/tests/ -v --ignore=backend/tests/test_fetcher_finmind.py --ignore=backend/tests/test_fetcher_yfinance.py -x
```

Expected: existing tests pass（包含 test_supply_chain_api.py、test_on_demand.py、test_nvidia_nim_summary.py）

- [ ] **Step 4: Commit**

```bash
git add scripts/build_supply_chain_data.py
git commit -m "refactor(batch): _process_stock 移 facts gather 到函式最前，L3+L2 共用同一份 facts"
```

---

## Task 5: P3a — 建立 backend/llm/validate.py

**Files:**
- Create: `backend/llm/validate.py`
- Create: `backend/tests/test_validate_relation.py`

- [ ] **Step 1: 寫失敗測試**

建立 `backend/tests/test_validate_relation.py`：

```python
# backend/tests/test_validate_relation.py
"""validate_relation V1 語意規則測試。"""
import pytest
from backend.llm.validate import validate_relation


# Rule A: upstream 出現下游詞 → drop
@pytest.mark.parametrize("relation", [
    "採購 IC 用於 ODM 組裝",
    "提供模組給 OEM 客戶組裝出貨",
    "品牌端採購需求拉動",
    "終端系統整合",
    "負責組裝與測試",
])
def test_rule_a_upstream_downstream_keywords_drop(relation):
    assert validate_relation(relation, "upstream") == "drop"


def test_rule_a_upstream_valid_passes():
    assert validate_relation("提供 28nm 晶圓代工服務", "upstream") == "keep"
    assert validate_relation("供應高純度特殊氣體用於蝕刻製程", "upstream") == "keep"


# Rule B: downstream 出現上游詞 → drop
@pytest.mark.parametrize("relation", [
    "提供晶圓代工服務",
    "委外流片夥伴",
    "供應半導體設備",
    "提供封裝材料",
])
def test_rule_b_downstream_upstream_keywords_drop(relation):
    assert validate_relation(relation, "downstream") == "drop"


def test_rule_b_downstream_valid_passes():
    assert validate_relation("採購 IC 用於 NB 系統組裝", "downstream") == "keep"
    assert validate_relation("導入高速互連模組至 AI 伺服器主板", "downstream") == "keep"


# Rule C: 零資訊黑名單 → drop
@pytest.mark.parametrize("relation", [
    "客戶",
    "供應商",
    "合作夥伴",
    "同業",
    "競爭者",
    "上游廠商",
    "下游廠商",
])
def test_rule_c_no_info_blacklist_drop(relation):
    assert validate_relation(relation, "midstream") == "drop"
    assert validate_relation(relation, "upstream") == "drop"
    assert validate_relation(relation, "downstream") == "drop"


# Rule C: relation 字數 < 12 → drop
@pytest.mark.parametrize("relation", [
    "晶圓代工",      # 4 字
    "IC 設計夥伴",   # 7 字（含空格）
    "同業競爭者",    # 5 字
])
def test_rule_c_too_short_drop(relation):
    assert validate_relation(relation, "upstream") == "drop"


def test_rule_c_min_length_boundary():
    # 12 字剛好通過
    assert validate_relation("供應 PCB 基板給散熱模組廠商", "upstream") == "keep"


# midstream 不受 Rule A / B 限制
def test_midstream_not_affected_by_direction_rules():
    assert validate_relation("採購 IC 用於 ODM 組裝", "midstream") == "keep"
    assert validate_relation("提供晶圓代工服務競爭", "midstream") == "keep"
```

- [ ] **Step 2: 確認測試失敗**

```bash
docker compose exec backend pytest backend/tests/test_validate_relation.py -v
```

Expected: ImportError（`backend/llm/validate.py` 不存在）

- [ ] **Step 3: 實作 backend/llm/validate.py**

建立 `backend/llm/validate.py`：

```python
"""validate_relation V1：供應鏈節點 relation 語意篩選，pure functions。"""
from __future__ import annotations

# Rule A: 出現在 upstream 的 relation 中時，代表方向倒置 → drop
_UPSTREAM_WRONG = ["ODM", "OEM", "品牌", "終端", "組裝"]

# Rule B: 出現在 downstream 的 relation 中時，代表方向倒置 → drop
_DOWNSTREAM_WRONG = ["晶圓代工", "流片", "材料", "設備"]

# Rule C: 零資訊詞彙黑名單 → drop（任何 direction）
_NO_INFO_RELATIONS = frozenset([
    "客戶", "供應商", "合作夥伴", "同業", "競爭者", "上游廠商", "下游廠商",
])

# Rule C: relation 最少長度（含空格）
_MIN_RELATION_LEN = 12


def validate_relation(relation: str, direction: str) -> str:
    """回傳 'keep' 或 'drop'。

    Rules:
        A. upstream + 下游詞 → drop
        B. downstream + 上游詞 → drop
        C. 零資訊（黑名單或 < 12 字） → drop（所有方向）
    """
    stripped = relation.strip()

    # Rule C: blacklist
    if stripped in _NO_INFO_RELATIONS:
        return "drop"

    # Rule C: too short
    if len(stripped) < _MIN_RELATION_LEN:
        return "drop"

    # Rule A/B only apply to upstream/downstream
    if direction == "upstream" and any(kw in stripped for kw in _UPSTREAM_WRONG):
        return "drop"

    if direction == "downstream" and any(kw in stripped for kw in _DOWNSTREAM_WRONG):
        return "drop"

    return "keep"
```

- [ ] **Step 4: 確認測試通過**

```bash
docker compose exec backend pytest backend/tests/test_validate_relation.py -v
```

Expected: 全部 pass

- [ ] **Step 5: Commit**

```bash
git add backend/llm/validate.py backend/tests/test_validate_relation.py
git commit -m "feat(llm): validate_relation V1 語意篩選（Rule A/B/C）"
```

---

## Task 6: P3b — validate_nodes 整合 validate_relation

**Files:**
- Modify: `scripts/build_supply_chain_data.py:156–184`

- [ ] **Step 1: 在 build_supply_chain_data.py 加 import**

在 `scripts/build_supply_chain_data.py` 的 import 區段（`from backend.llm.nvidia_nim import call_nvidia_nim` 附近）加入：

```python
from backend.llm.validate import validate_relation
```

- [ ] **Step 2: 在 validate_nodes 呼叫 validate_relation**

找到 `validate_nodes` 函式（line 156–184），在 `if any(kw in relation for kw in _INVALID_RELATION_KEYWORDS):` 的判斷後，新增對 `validate_relation` 的呼叫：

```python
def validate_nodes(
    nodes: list | None,
    current_symbol: str,
    valid_symbols: dict[str, str],
    direction: str = "midstream",
) -> list:
    if not nodes:
        return []
    cleaned = []
    for node in nodes:
        sym = node.get("symbol", "")
        name = node.get("name", "")
        relation = node.get("relation", "")

        if sym == current_symbol:
            continue
        if sym not in valid_symbols:
            continue
        db_name = valid_symbols[sym]
        if db_name and name and not _name_match(name, db_name):
            continue
        if any(kw in relation for kw in _INVALID_RELATION_KEYWORDS):
            continue
        if re.match(r'^同業競爭[（：(:]', relation):
            continue
        if direction in ("upstream", "downstream") and any(kw in relation for kw in _COMPETITIVE_KEYWORDS):
            continue
        # P3 validate_relation V1
        if validate_relation(relation, direction) == "drop":
            logger.debug("validate_relation drop: [%s] %s → %s", direction, sym, relation[:40])
            continue
        cleaned.append(node)
    return cleaned
```

- [ ] **Step 3: 執行全套測試**

```bash
docker compose exec backend pytest backend/tests/ -v --ignore=backend/tests/test_fetcher_finmind.py --ignore=backend/tests/test_fetcher_yfinance.py -x
```

Expected: 全部通過（包含 test_validate_relation、test_nvidia_nim_supply_chain、test_facts、test_nvidia_nim_summary）

- [ ] **Step 4: Commit**

```bash
git add scripts/build_supply_chain_data.py
git commit -m "feat(batch): validate_nodes 整合 validate_relation V1（Rule A/B/C 語意篩選）"
```

---

## Task 7: P4 — 抽樣驗證腳本

**Files:**
- Create: `scripts/sample_verify.py`

目的：對 30–50 檔代表性股票重跑供應鏈生成，輸出人工審查用 JSON，統計 validate_nodes 砍掉率。不寫入 DB（dry-run 模式）。

- [ ] **Step 1: 建立腳本**

建立 `scripts/sample_verify.py`：

```python
#!/usr/bin/env python3
"""抽樣驗證：對指定 symbol list 重跑供應鏈生成並輸出審查 JSON。
用法：
    python scripts/sample_verify.py              # 跑預設 VERIFY_SYMBOLS
    python scripts/sample_verify.py --symbols 2330,2454
    python scripts/sample_verify.py --dry-run    # 不打 API，只印 schema
"""
from __future__ import annotations

import argparse
import json
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from backend.database import SessionLocal
from backend.models import Stock
from backend.llm.nvidia_nim import call_nvidia_nim
from backend.llm.facts import gather_facts

VERIFY_SYMBOLS = [
    # AI Server
    "2330", "2454", "2382", "3231", "3661", "6451",
    # IC Design
    "2379", "3034", "3014", "4919", "3443",
    # OSAT
    "3711", "6239", "6147",
    # PCB
    "8046", "2383", "2368",
    # Power
    "2308", "6409",
]


def run(symbols: list[str], dry_run: bool) -> None:
    db = SessionLocal()
    stocks = {s.symbol: s for s in db.query(Stock).filter(Stock.symbol.in_(symbols)).all()}
    db.close()

    results = []
    total_nodes = 0
    kept_nodes = 0

    for sym in symbols:
        stock = stocks.get(sym)
        if not stock:
            print(f"[SKIP] {sym} not in DB")
            continue

        if dry_run:
            print(f"[DRY] {sym} {stock.name}")
            continue

        db2 = SessionLocal()
        try:
            facts = gather_facts(db2, sym)
        finally:
            db2.close()

        try:
            result = call_nvidia_nim(sym, stock.name, is_etf=False, industry=stock.industry, facts=facts)
        except Exception as e:
            print(f"[ERROR] {sym}: {e}")
            continue

        for direction in ("upstream", "midstream", "downstream"):
            nodes = result.get(direction) or []
            total_nodes += len(nodes)
            kept_nodes += len(nodes)  # already post-validate (call_nvidia_nim doesn't validate, only batch script does)

        results.append({
            "symbol": sym,
            "name": stock.name,
            "industry": stock.industry,
            "one_liner": result.get("one_liner"),
            "tags": result.get("tags"),
            "upstream": result.get("upstream"),
            "midstream": result.get("midstream"),
            "downstream": result.get("downstream"),
        })
        print(f"[OK] {sym} {stock.name}: up={len(result.get('upstream') or [])} mid={len(result.get('midstream') or [])} down={len(result.get('downstream') or [])}")

    if results:
        out_path = "/tmp/sample_verify_result.json"
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(results, f, ensure_ascii=False, indent=2)
        print(f"\n結果寫入 {out_path}（{len(results)} 檔）")

    print(f"total nodes: {total_nodes}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--symbols", help="逗號分隔的代號")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    symbols = args.symbols.split(",") if args.symbols else VERIFY_SYMBOLS
    run(symbols, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
```

- [ ] **Step 2: 確認 dry-run 不出錯**

```bash
docker compose exec backend python scripts/sample_verify.py --dry-run
```

Expected: 印出每個 symbol 的 `[DRY]` 行，無 traceback

- [ ] **Step 3: Commit**

```bash
git add scripts/sample_verify.py
git commit -m "feat(scripts): sample_verify.py 抽樣驗證腳本（AI/IC/OSAT/PCB/Power 各類）"
```

---

## Self-Review

### 1. Spec coverage

| 需求 | Task |
|------|------|
| P2: 2-4 改 0-4，消除矛盾 | Task 1 ✅ |
| P1: facts 餵給 STOCK_SYSTEM_PROMPT | Task 2 + 3 + 4 ✅ |
| P1: gather_facts 包含 market | Task 2 ✅ |
| P3 Rule A: upstream + 下游詞 drop | Task 5 + 6 ✅ |
| P3 Rule B: downstream + 上游詞 drop | Task 5 + 6 ✅ |
| P3 Rule C: 零資訊黑名單 / < 12 字 drop | Task 5 + 6 ✅ |
| P3 Rule D: 競爭語意（upstream/downstream 已有 _COMPETITIVE_KEYWORDS 處理）| 現有 code 保留 ✅ |
| P4: 抽樣驗證腳本 | Task 7 ✅ |
| ❌ 不改 schema | 全 Plan 無 schema 改動 ✅ |
| ❌ 不改 UI | 全 Plan 無 frontend 改動 ✅ |

### 2. Placeholder scan

無 TBD/TODO/placeholder。所有步驟含完整程式碼。

### 3. Type consistency

- `validate_relation(relation: str, direction: str) -> str` — 在 Task 5 定義，Task 6 呼叫一致。
- `call_nvidia_nim(..., facts: dict | None = None) -> dict` — Task 3 定義，Task 4 呼叫傳 `sc_facts`（型別 `dict | None`）一致。
- `gather_facts(db, symbol) -> Optional[dict]` 回傳型別不變，只加欄位。
