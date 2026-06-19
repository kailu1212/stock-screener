# backend/llm/on_demand.py
"""On-demand background fill for L2 AI summary fields.

ADR-001（與 .claude/context/db.md 同步）：
    本模組產出的 competitive_advantage / investment_thesis / risk_factor 為 L2 分析資料，
    僅供前端展示。任何 scoring / ranking / 推薦邏輯不得 import 這三欄。

並發保護：同 symbol 同時最多 1 個 thread 真正執行 LLM 呼叫。
"""
from __future__ import annotations

import logging
import threading
from datetime import datetime

from backend.database import SessionLocal
from backend.llm.facts import gather_facts
from backend.llm.nvidia_nim import call_nvidia_nim_summary
from backend.models import StockSupplyChain

logger = logging.getLogger(__name__)

_in_flight: set[str] = set()
_in_flight_lock = threading.Lock()


def trigger_fill(symbol: str) -> None:
    """非阻塞：啟動 daemon thread 補 AI 摘要。重複呼叫同 symbol 安全。"""
    threading.Thread(target=_fill_ai_summary, args=(symbol,), daemon=True).start()


def _fill_ai_summary(symbol: str) -> None:
    with _in_flight_lock:
        if symbol in _in_flight:
            return
        _in_flight.add(symbol)
    try:
        db = SessionLocal()
        try:
            facts = gather_facts(db, symbol)
            if facts is None:
                return
            result = call_nvidia_nim_summary(facts)
            _upsert_summary(db, symbol, result)
        finally:
            db.close()
    except Exception as e:
        logger.warning("on_demand fill failed for %s: %s", symbol, e)
    finally:
        with _in_flight_lock:
            _in_flight.discard(symbol)


def _upsert_summary(db, symbol: str, result: dict) -> None:
    ca = result.get("competitive_advantage")
    it = result.get("investment_thesis")
    rf = result.get("risk_factor")
    if not (ca and it and rf):
        logger.warning("on_demand %s LLM 三欄不全 (ca=%s it=%s rf=%s)，不寫入", symbol, bool(ca), bool(it), bool(rf))
        return

    rec = db.query(StockSupplyChain).filter_by(symbol=symbol).first()
    now = datetime.utcnow()
    if rec is None:
        rec = StockSupplyChain(
            symbol=symbol,
            asset_type="stock",
            competitive_advantage=ca,
            investment_thesis=it,
            risk_factor=rf,
            generated_at=now,
            model_version="on_demand",
        )
        db.add(rec)
    else:
        rec.competitive_advantage = ca
        rec.investment_thesis = it
        rec.risk_factor = rf
        rec.generated_at = now
        if not rec.model_version:
            rec.model_version = "on_demand"
    db.commit()
