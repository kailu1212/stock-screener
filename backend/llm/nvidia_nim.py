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
