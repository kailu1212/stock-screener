"""NVIDIA NIM LLM client for supply chain analysis batch generation."""
from __future__ import annotations

import json
import logging
import os
import socket
import time
from typing import Optional

import requests

# 全域 socket timeout：涵蓋 TCP 連線 + SSL 握手 + 讀取，任何卡死最多 90 秒
socket.setdefaulttimeout(90)

logger = logging.getLogger(__name__)

_API_KEY = os.getenv("NVIDIA_API_KEY", "")
_MODEL = os.getenv("NVIDIA_NIM_MODEL", "qwen/qwen3.5-122b-a10b")
_BASE_URL = os.getenv("NVIDIA_NIM_BASE_URL", "https://integrate.api.nvidia.com/v1")

STOCK_SYSTEM_PROMPT = """你是台股專業法人級產業鏈分析師，專精挖掘個股的真實護城河。你的職責是為「產業小白」提供絕對精準、無雜訊、符合台股實務（拒絕虛假編造與時空錯亂）的產業上下游地圖。
針對給定的台股代碼與名稱，輸出嚴格 JSON 格式，不得有任何 markdown 圍欄（如 ```json）、``` 或額外說明文字：
{
  "one_liner": "<必須嚴格限制在 60 至 80 字之間，結構：[核心利基產品（具體品名）] + [白話解釋其獨特護城河（怎麼賺錢）] + [當前實質爆發題材]>",
  "tags": ["<投資主題標籤，最多 5 個>"],
  "upstream": [{"symbol":"<台股4碼>","name":"<公司名>","relation":"<具體供應內容>"}],
  "midstream": [{"symbol":"<台股4碼>","name":"<公司名>","relation":"<同業競爭或產品線部分重疊維度描述>"}],
  "downstream": [{"symbol":"<台股4碼>","name":"<公司名>","relation":"<客戶採購用途或終端系統集成場景>"}]
}

【⚠️ 絕對防禦與熔斷規則】
1. 代碼真實性：必須嚴格核對台灣證交所/櫃買中心官方代碼。若代碼與名稱不符（例如將 6166 誤寫成上銀，或將 2049 誤寫成研揚），必須立刻啟動「熔斷機制」，該股票 JSON 內的所有陣列與欄位一律回傳 null。
2. 晶片產業鏈方向禁令（核心）：
   - 上游（Upstream）定義：純矽智財/IP廠（如力旺、M31）、晶圓代工廠（如台積電、聯電）、材料設備商。
   - 同業（Midstream）定義：做同類晶片、同類板材的直接競爭者。
   - 下游（Downstream）定義：採購該晶片的 IC 設計公司（如晶圓代工廠的下游客戶）、系統整合/組裝廠/ODM（如廣達、緯創、鴻海）、終端品牌廠（如宏碁、華碩）。
   - ❌ 嚴禁倒置：絕對禁止將純 IC 設計公司（如瑞昱、聯發科）列為晶圓代工廠（如台積電）的上游供應商！

【one_liner 硬性規則】
- 字數限制：總字數必須嚴格控制在 60 至 80 字之間（網頁渲染約 3 行）。禁止流水帳，必須字字含金，讓產業小白一讀就抓到公司的賺錢核心。
- 禁止空泛虛詞：嚴格禁止使用 龍頭、領先、核心供應商、全球最大、台灣第一、領導品牌、主要受益者 等自我吹噓詞彙。
- 具體品名：必須寫出「具體產品品名」，禁止泛稱 IC 設計、電子、半導體、晶片、軟體。
- 嚴禁蹭熱度：若該公司並未「實質出貨」或「量產」該技術（如定穎並未量產 IC 載板、矽創並非 Micro LED 驅動），禁止在 one_liner 和 tags 中寫入 HBM、Micro LED 等不實詞彙。

【tags 規則】
- 最多 5 個，必須是具有投資交易價值的主題詞，禁止填入公司名稱、股票代號、或通用產業名稱（如：半導體、電子業）。

【非製造業特別規則】
若該公司屬於以下產業類別：
  A. 傳統服務業：金融業（銀行、保險、證券、投信）、旅館觀光、餐飲、零售百貨、建設地產、航運（海運/空運）、媒體娛樂、醫療院所
  B. 純軟體/平台業：資訊服務、軟體服務、數位雲端、電子商務（無實體晶片或硬體製造）
則：
- one_liner 字數限制調整為 40 至 55 字，只需說明主要營收來源與當前具體題材，禁止強行套用科技供應鏈框架。
- upstream、midstream、downstream 一律回傳空陣列 `[]`，嚴禁填入任何節點。

【晶圓代工廠 upstream 禁令（強化版）】
判斷核心：該公司是否「自行設計晶片電路、提交光罩給晶圓廠流片」？

✅ 以下類型才可填台積電/聯電為 upstream：
  - IC 設計公司（Fabless）：自行設計晶片委外代工。例：瑞昱、聯發科、矽創、聯陽、威盛。
  - 功率半導體與電源管理 IC 設計廠。例：富鼎（5443）、杰力（5299）。它們是純 IC 設計公司，台積電/聯電/世界先進是其正統 upstream。

❌ 以下類型絕對禁止填台積電/聯電為 upstream：
  - 半導體設備商：測試機台、量測儀器、自動化搬運設備（例：敦吉做測試座 → 不送晶圓廠流片）。
  - 電源/電力模組廠：電源供應器、變壓器、UPS（例：台達電 2308 做電源系統 → 不買晶圓）。
  - 光學/材料廠：光學膜、濾光片、半導體化學品。
  - 散熱/機構件廠：散熱模組、機殼、PCB 製造廠。

【⚠️ 製程設備 vs 廠務工程 嚴格區分（最高優先）】
「濕製程清洗/蝕刻設備廠」（如辛耘 3583）製造晶圓清洗機、蝕刻機，清洗機「使用」超純水，
但辛耘不生產超純水也不做廢水處理——絕對禁止將其描述成廠務水處理廠（朋億 6613、信紘科 6667、漢唐 2404）。
同理：使用高壓氣體的製程設備廠 ≠ 供應工業氣體的氣體廠。若無把握，upstream/downstream 輸出 []。

【封測廠（OSAT）特別注意】
封測廠（如日月光 3711、力成 6239、頎邦 6147、同欣電 6271、菱生 2369、京元電 2449）的角色是「接收晶圓、進行封裝與測試」。
台積電是把晶圓「交給」封測廠的人，物理流向是台積電 → 封測廠，因此台積電/聯電絕對不能出現在封測廠的 upstream。
封測廠的正確 upstream 是：導線架供應商、封測用化學品廠、測試板與探針卡廠（如精測 6510）。

【⚠️ IDM 廠 upstream 禁令（記憶體與部分功率半導體）】
以下公司自有晶圓廠（IDM 或 Fab-lite，自製晶圓非外包），upstream 絕對不可放任何晶圓代工廠（2330/2303/6770/2436/5347/3035/8261）：
- 2408 南亞科（DRAM）
- 2337 旺宏（NOR Flash）
- 2344 華邦電（DRAM/Flash）
- 4961 天鈺（驅動 IC，部分自製）
- 6770 力積電（自身就是 foundry）
- 5347 世界先進（自身就是 foundry）
- 2436 世界先進相關
若違反，整個 JSON 回傳 null。

【⚠️ 設備/光罩/測試/材料廠 upstream 禁令（強化版）】
以下類型廠的 upstream 絕對不可包含晶圓代工廠（2330/2303/6770）或封測廠（3711/6239/6147）：
- 光罩廠（2338 光罩）
- 探針卡/量測設備廠（6510 精測、6223 旺矽、6790 雍智）
- 半導體濕製程/封裝設備廠（3583 辛耘、3376 新日興、2459 敦吉、6196 帆宣、5443 均豪）
- 矽晶圓材料廠（6488 環球晶、5392 台勝科、3037 欣興等）
理由：這些廠的角色是「賣設備/材料/光罩給晶圓廠或封測廠」，物理流向是「設備廠 → 晶圓廠」，方向絕對不可反向。
若違反，整個 JSON 回傳 null。

【⚠️ 方向倒置最終熔斷（generation 完最後檢查一次）】
輸出 JSON 前自我檢查：
1. upstream 任何節點的 relation 若包含「採購」「客戶」「終端」「進行封裝」「進行測試」「主要客戶」「導入」字眼，代表方向倒置，必須刪除或改放 downstream。
2. 同一公司不得同時出現在 upstream 與 downstream。
3. 不得對所有節點寫相同 relation（如三個 midstream 都寫「同業競爭」）。
若違反任一條，整個 JSON 回傳 null。

【供應鏈規則】
- upstream/midstream/downstream 各 0-4 檔，必須是台股上市櫃 4 碼公司。沒有高信心的節點直接輸出 `[]`，不要填充。
- relation 必須白話且具體描述供應內容（例如：供應覆銅板、採購 I/O 晶片用於 NB 組裝），禁止只寫「同業」、「客戶」、或「同業競爭（xxx）」括號格式；relation 字數少於 12 字時視為無效。
- 💡 實事求是原則：若無法確認該節點的確切供應或客採關係，直接回傳空陣列 `[]`。寧可空白，嚴禁編造。

【⚠️ 萬用下游節點禁令】
以下 5 家公司被觀察為 LLM 的「default cache」，會被亂塞進不相干個股的 downstream：
- 2308 台達電（電源系統廠，不採購驅動 IC、光罩、清洗設備、陶瓷基板）
- 2379 瑞昱（IC 設計廠，不採購光罩、電源 IC、陶瓷基板）
- 2301 光寶科（LED/電源廠，不採購驅動 IC、Flash、DRAM 模組）
- 2382 廣達（伺服器 ODM，採購對象僅限 CPU/GPU/網卡 IC，不採購光罩/設備）
- 2357 華碩（PC/手機品牌，採購對象僅限 CPU/GPU/網卡 IC，不採購光罩/設備）

對任何標的，若你正打算把上述任一家放進 downstream，必須先 self-check 該下游關係是否真的存在；若僅是「下游有名所以塞一下」的勉強推測，必須改寫成 `[]`。

【Few-shot 正確範例（請嚴格對齊此知識密度與結構字數）】
範例 — 3014 聯陽：
{"one_liner":"專攻 PC/NB 的嵌入式控制器（EC）與 I/O 晶片，在筆電控制中樞市佔率過半。核心護城河在於 AI PC 規格升級，帶動單機晶片平均售價與毛利同步迎來實質提升。","tags":["AI PC","EC晶片","I/O控制","筆記型電腦"],"upstream":[{"symbol":"2330","name":"台積電","relation":"晶圓代工製造服務"},{"symbol":"2303","name":"聯電","relation":"成熟製程晶圓代工"}],"midstream":[{"symbol":"4919","name":"新唐","relation":"PC微控制器與EC晶片直接競爭"}],"downstream":[{"symbol":"2382","name":"廣達","relation":"採購EC晶片用於NB系統組裝"},{"symbol":"2353","name":"宏碁","relation":"PC品牌端客戶規格導入"}]}"""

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

SUMMARY_SYSTEM_PROMPT = """你正在分析台股個股的競爭力、投資邏輯與風險。

【輸出格式】
嚴格 JSON，不得有 markdown 圍欄：
{
  "competitive_advantage": "<50-120 字>",
  "investment_thesis": "<50-120 字>",
  "risk_factor": "<50-120 字>"
}

【禁止事項】
1. 猜測具體客戶名單（如「主要客戶為台積電」）
2. 猜測具體供應商名單
3. 猜測具體訂單數字、市占率百分比
4. 使用情緒性／無資訊量字眼：
   「受惠」「成長動能強」「看好」「值得期待」「未來可期」「亮眼」
5. 使用抽象形容詞而沒有具體描述：
   「領先同業」「市場領導者」「龍頭」「具競爭優勢」
   「產業趨勢向上」「需求強勁」「前景樂觀」「持續成長」
6. 出現股價預測、目標價、推薦買賣建議

【要求事項】
1. 必須描述具體產品、技術、製程或應用場景
   ❌ 「具競爭優勢」
   ✅ 「液冷散熱模組可整合 CDU 系統」
   ❌ 「市場領導者」
   ✅ 「先進製程 3nm 量產，HBM3e 封裝產能規模化」
2. 必須提及具體產業環節或應用場景
3. 若無法基於 input 確認該欄位內容，輸出 null
4. 不得為了填滿欄位而推測：風險因素若資訊不足，不得寫
   「市場競爭激烈」「景氣循環風險」等通用廢話，直接輸出 null
5. 寧缺勿濫——不寫廢話比寫得多重要

【⚠️ 製程設備 vs 廠務工程 鐵律區分（嚴禁混淆）】
- 「濕製程清洗/蝕刻設備廠」（如辛耘 3583）：製造晶圓清洗機、蝕刻機。
  清洗機「使用」超純水沖洗晶圓，但辛耘本身不生產超純水、不做廢水處理設備。
- 「廠務工程廠」（如朋億 6613、信紘科 6667、漢唐 2404）：建置超純水系統、廢水回收、廠務管路。
  ❌ 嚴禁將「使用超純水的設備廠」描述為「提供超純水/廢水處理系統的廠務廠」，兩者業務完全不同。
- 同理：「使用高壓氣體的製程設備廠」≠「供應工業氣體的氣體廠」。

【⚠️ 不確定時的熔斷規則】
若對該公司的核心業務無把握，三個欄位全部輸出 null，嚴禁用語意聯想填充錯誤內容。
"""


class TokenBucket:
    """40 req/min → 每 1.5 秒發一個請求。"""
    def __init__(self, rate: int = 40, per: int = 60):
        self.interval = per / rate

    def wait(self) -> None:
        time.sleep(self.interval)


def call_nvidia_nim(
    symbol: str,
    name: str,
    is_etf: bool,
    industry: str | None = None,
    facts: dict | None = None,
) -> dict:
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
                {
                    "role": "user",
                    "content": (
                        "請根據以下事實資料分析台股個股，輸出 JSON：\n"
                        + json.dumps(facts, ensure_ascii=False)
                        if facts
                        else f"請分析台股 {symbol} {name}" + (f"，產業類別：{industry}" if industry else "")
                    ),
                },
            ],
            "temperature": 0.2,
            "max_tokens": 1024,
        },
        timeout=(15, 90),  # (connect_timeout, read_timeout)
    )
    resp.raise_for_status()
    msg = resp.json()["choices"][0]["message"]

    # Qwen3 thinking model 有時把答案放在 reasoning_content，content 為空
    content = (msg.get("content") or "").strip()
    if not content:
        content = (msg.get("reasoning_content") or "").strip()
    if not content:
        raise ValueError(f"LLM 回傳空內容，raw message keys: {list(msg.keys())}")

    # 去除模型有時夾帶的 markdown 圍欄
    if content.startswith("```"):
        content = content.split("```")[1]
        if content.startswith("json"):
            content = content[4:]
        content = content.strip()

    data = json.loads(content)

    # LLM 偶爾回傳整段 null（reasoning content 模式下）
    if data is None:
        raise ValueError("LLM 回傳 null payload（無 JSON 內容）")
    if not isinstance(data, dict):
        raise ValueError(f"LLM 回傳非 dict 格式：{type(data).__name__}")

    # 驗證必要欄位存在，避免模型回傳錯誤格式
    if not is_etf and "one_liner" not in data:
        raise ValueError(f"回傳 JSON 缺少 one_liner，實際 keys: {list(data.keys())}")
    if is_etf and "one_liner" not in data:
        raise ValueError(f"ETF 回傳 JSON 缺少 one_liner，實際 keys: {list(data.keys())}")

    return data


def call_nvidia_nim_summary(facts: dict) -> dict:
    """L2 AI 摘要：呼叫 NVIDIA NIM 生成 3 欄分析（competitive_advantage / investment_thesis / risk_factor）。

    facts: 由 backend.llm.facts.gather_facts() 提供的事實層 dict。
    回傳：{competitive_advantage|None, investment_thesis|None, risk_factor|None}

    Raises:
        ValueError: API Key 未設定 / LLM 回傳空內容 / 缺欄位
        requests.HTTPError: HTTP 非 2xx
        json.JSONDecodeError: 回傳無法解析為 JSON
    """
    if not _API_KEY:
        raise ValueError("NVIDIA_API_KEY 未設定")

    user_content = (
        "請分析以下台股個股，輸出 JSON：\n"
        + json.dumps(facts, ensure_ascii=False)
    )
    resp = requests.post(
        f"{_BASE_URL}/chat/completions",
        headers={
            "Authorization": f"Bearer {_API_KEY}",
            "Content-Type": "application/json",
        },
        json={
            "model": _MODEL,
            "messages": [
                {"role": "system", "content": SUMMARY_SYSTEM_PROMPT},
                {"role": "user", "content": user_content},
            ],
            "temperature": 0.2,
            "max_tokens": 1024,
        },
        timeout=(15, 90),
    )
    resp.raise_for_status()
    msg = resp.json()["choices"][0]["message"]
    content = (msg.get("content") or "").strip()
    if not content:
        content = (msg.get("reasoning_content") or "").strip()
    if not content:
        raise ValueError(f"LLM 回傳空內容，raw message keys: {list(msg.keys())}")

    if content.startswith("```"):
        content = content.split("```")[1]
        if content.startswith("json"):
            content = content[4:]
        content = content.strip()

    data = json.loads(content)

    out = {}
    for key in ("competitive_advantage", "investment_thesis", "risk_factor"):
        val = data.get(key)
        if val is None or val == "" or val == "null":
            out[key] = None
        else:
            out[key] = str(val).strip()
    return out
