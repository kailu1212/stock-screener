#!/usr/bin/env python3
"""人工塞入高信心度半導體龍頭的 supply chain L1/L2/L3 + one_liner + tags。

model_version="manual" 會被 build_supply_chain_data 與 on_demand 雙重保護。

用法：
    python scripts/manual_supply_chain_seed.py            # 寫入全部
    python scripts/manual_supply_chain_seed.py --dry-run  # 只印不寫
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from sqlalchemy.dialects.sqlite import insert

from backend.database import SessionLocal
from backend.models import StockSupplyChain, StockTag

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)


SEED = [
    {
        "symbol": "2330", "name": "台積電",
        "one_liner": "全球先進製程晶圓代工龍頭，獨佔 3 奈米以下製程量產能力。護城河在於 EUV 良率與客戶綁定，當前受惠 AI 晶片與 HBM 封裝（CoWoS）產能擴張帶動先進製程價量齊揚。",
        "tags": ["AI晶片", "先進製程", "CoWoS", "晶圓代工", "HBM"],
        "upstream": [
            {"symbol": "2338", "name": "光罩", "relation": "供應半導體製程光罩與光罩修復服務"},
            {"symbol": "3596", "name": "智易", "relation": "供應特殊製程化學品（少量）"},
            {"symbol": "6411", "name": "家登", "relation": "供應 EUV 光罩盒與晶圓盒"},
        ],
        "midstream": [
            {"symbol": "2303", "name": "聯電", "relation": "成熟製程晶圓代工同業競爭（28nm 以上）"},
            {"symbol": "6770", "name": "力積電", "relation": "成熟製程與利基型晶圓代工同業"},
            {"symbol": "5347", "name": "世界先進", "relation": "8 吋成熟製程晶圓代工同業"},
        ],
        "downstream": [
            {"symbol": "2454", "name": "聯發科", "relation": "採購先進製程代工製造手機 SoC 與 AI 晶片"},
            {"symbol": "2379", "name": "瑞昱", "relation": "採購先進製程代工製造網通 SoC"},
            {"symbol": "3034", "name": "聯詠", "relation": "採購代工服務製造面板驅動 IC 與 SoC"},
            {"symbol": "3711", "name": "日月光投控", "relation": "晶圓出貨送往封測（後段協作）"},
        ],
    },
    {
        "symbol": "2303", "name": "聯電",
        "one_liner": "全球第三大晶圓代工廠，專注 28nm 及以上成熟製程，主攻電源管理、顯示驅動、車用 MCU。當前受惠 AI 伺服器電源與車用半導體需求帶動產能利用率回升。",
        "tags": ["成熟製程", "晶圓代工", "車用半導體", "電源管理", "顯示驅動"],
        "upstream": [
            {"symbol": "2338", "name": "光罩", "relation": "供應半導體製程光罩"},
            {"symbol": "6488", "name": "環球晶", "relation": "供應 12 吋與 8 吋矽晶圓基板"},
        ],
        "midstream": [
            {"symbol": "2330", "name": "台積電", "relation": "晶圓代工同業競爭（領先製程世代）"},
            {"symbol": "6770", "name": "力積電", "relation": "成熟製程晶圓代工同業"},
            {"symbol": "5347", "name": "世界先進", "relation": "8 吋成熟製程同業"},
        ],
        "downstream": [
            {"symbol": "8016", "name": "矽創", "relation": "採購成熟製程代工製造面板驅動 IC"},
            {"symbol": "3034", "name": "聯詠", "relation": "採購成熟製程代工製造驅動 IC"},
            {"symbol": "5443", "name": "均豪", "relation": "（無關，刪除）"},  # placeholder
        ],
    },
    {
        "symbol": "6770", "name": "力積電",
        "one_liner": "專注 12 吋成熟與利基製程晶圓代工，主攻 DRAM 代工、Power IC 與面板驅動 IC。受惠記憶體價格回升與車用功率元件需求，產能利用率明顯改善。",
        "tags": ["晶圓代工", "成熟製程", "記憶體代工", "電源管理", "面板驅動"],
        "upstream": [
            {"symbol": "2338", "name": "光罩", "relation": "供應半導體製程光罩"},
            {"symbol": "6488", "name": "環球晶", "relation": "供應 12 吋矽晶圓基板"},
        ],
        "midstream": [
            {"symbol": "2330", "name": "台積電", "relation": "晶圓代工同業競爭（領先製程）"},
            {"symbol": "2303", "name": "聯電", "relation": "成熟製程晶圓代工同業"},
            {"symbol": "5347", "name": "世界先進", "relation": "8 吋特色製程同業"},
        ],
        "downstream": [
            {"symbol": "2337", "name": "旺宏", "relation": "委外代工 NOR Flash 部分產能"},
            {"symbol": "6531", "name": "愛普*", "relation": "委外代工利基型 DRAM"},
            {"symbol": "8016", "name": "矽創", "relation": "委外代工面板驅動 IC"},
        ],
    },
    {
        "symbol": "2454", "name": "聯發科",
        "one_liner": "全球第二大手機 SoC 設計商，天璣系列整合 5G 數據機與 NPU。當前受惠 AI 手機規格升級與 AIoT 邊緣運算晶片放量，旗艦級 ASP 與毛利同步提升。",
        "tags": ["AI手機", "5G SoC", "邊緣AI", "手機SoC", "AIoT"],
        "upstream": [
            {"symbol": "2330", "name": "台積電", "relation": "委外晶圓代工製造旗艦 SoC（4nm/3nm）"},
            {"symbol": "2303", "name": "聯電", "relation": "委外成熟製程製造週邊 IC"},
            {"symbol": "3711", "name": "日月光投控", "relation": "委外封測高階 SoC"},
        ],
        "midstream": [
            {"symbol": "2379", "name": "瑞昱", "relation": "在部分網通與 Wi-Fi SoC 市場直接競爭"},
        ],
        "downstream": [
            {"symbol": "2382", "name": "廣達", "relation": "採購 SoC 用於筆電與 Chromebook 平台"},
            {"symbol": "2353", "name": "宏碁", "relation": "採購 SoC 用於 Chromebook 與平板"},
        ],
    },
    {
        "symbol": "2379", "name": "瑞昱",
        "one_liner": "專攻乙太網路晶片、Wi-Fi 與 Audio Codec，在企業網通交換器晶片市佔過半。當前受惠 AI 伺服器 800G 高速網路升級，單機晶片價值量明顯擴張。",
        "tags": ["AI伺服器", "乙太網路", "Wi-Fi", "Audio Codec", "高速傳輸"],
        "upstream": [
            {"symbol": "2330", "name": "台積電", "relation": "委外晶圓代工製造網通 SoC"},
            {"symbol": "2303", "name": "聯電", "relation": "委外成熟製程製造週邊 IC"},
            {"symbol": "3711", "name": "日月光投控", "relation": "委外封測網通晶片"},
        ],
        "midstream": [
            {"symbol": "2454", "name": "聯發科", "relation": "在 Wi-Fi 與低階網通 SoC 市場部分競爭"},
        ],
        "downstream": [
            {"symbol": "2382", "name": "廣達", "relation": "採購乙太網路晶片用於伺服器網卡"},
            {"symbol": "2356", "name": "英業達", "relation": "採購網通晶片用於伺服器組裝"},
            {"symbol": "3035", "name": "智原", "relation": "（無）"},  # placeholder removed
        ],
    },
    {
        "symbol": "3711", "name": "日月光投控",
        "one_liner": "全球最大 OSAT 封測服務商，主攻覆晶（FCBGA）與系統級封裝（SiP）。當前受惠 AI 伺服器先進封裝（2.5D/3D）與 HBM 整合產能擴充，高階封裝營收占比提升。",
        "tags": ["AI伺服器", "先進封裝", "封測", "FCBGA", "SiP"],
        "upstream": [
            {"symbol": "6510", "name": "精測", "relation": "採購探針卡與測試板用於晶圓電性測試"},
            {"symbol": "3037", "name": "欣興", "relation": "採購 IC 載板用於覆晶封裝"},
        ],
        "midstream": [
            {"symbol": "6239", "name": "力成", "relation": "記憶體與邏輯 IC 封測同業競爭"},
            {"symbol": "6147", "name": "頎邦", "relation": "驅動 IC 封測同業（差異化在 TDDI）"},
            {"symbol": "2449", "name": "京元電", "relation": "晶圓測試與成品測試同業"},
        ],
        "downstream": [
            {"symbol": "2454", "name": "聯發科", "relation": "客戶委託手機 SoC 封測服務"},
            {"symbol": "2379", "name": "瑞昱", "relation": "客戶委託網通 IC 封測服務"},
        ],
    },
    {
        "symbol": "6239", "name": "力成",
        "one_liner": "記憶體封測領導廠，主攻 DRAM 與 NAND Flash 封裝測試。當前受惠 AI 伺服器 HBM3 / DDR5 記憶體放量，高階記憶體封測訂單可見度延伸至下半年。",
        "tags": ["記憶體封測", "DRAM", "NAND Flash", "AI伺服器", "HBM"],
        "upstream": [
            {"symbol": "6510", "name": "精測", "relation": "採購記憶體測試用探針卡"},
        ],
        "midstream": [
            {"symbol": "3711", "name": "日月光投控", "relation": "記憶體與邏輯 IC 封測同業競爭"},
            {"symbol": "6147", "name": "頎邦", "relation": "封測同業（頎邦差異化在驅動 IC）"},
        ],
        "downstream": [
            {"symbol": "2408", "name": "南亞科", "relation": "客戶委託 DRAM 後段封測"},
            {"symbol": "2337", "name": "旺宏", "relation": "客戶委託 NOR Flash 封測"},
        ],
    },
    {
        "symbol": "6147", "name": "頎邦",
        "one_liner": "驅動 IC 封測龍頭，掌握全球最大 TDDI（觸控顯示整合）封裝產能。當前受惠中小尺寸 OLED 滲透率提升與車用顯示器規格升級，單顆 ASP 明顯改善。",
        "tags": ["驅動IC封測", "TDDI", "OLED", "車用顯示", "COF"],
        "upstream": [
            {"symbol": "6510", "name": "精測", "relation": "採購驅動 IC 測試用探針卡"},
        ],
        "midstream": [
            {"symbol": "3711", "name": "日月光投控", "relation": "驅動 IC 封測同業競爭"},
            {"symbol": "6239", "name": "力成", "relation": "後段封測同業（力成主力在記憶體）"},
        ],
        "downstream": [
            {"symbol": "3034", "name": "聯詠", "relation": "客戶委託驅動 IC 後段封測"},
            {"symbol": "8016", "name": "矽創", "relation": "客戶委託驅動 IC 後段封測"},
        ],
    },
    {
        "symbol": "2408", "name": "南亞科",
        "one_liner": "台塑集團旗下利基型 DRAM 廠（IDM 自有晶圓），主攻消費型 DDR3/DDR4 與利基型 DRAM。當前受惠 PC 與消費電子記憶體價格觸底回升，毛利率改善。",
        "tags": ["DRAM", "利基型記憶體", "DDR4", "IDM", "記憶體週期"],
        "upstream": [
            {"symbol": "6488", "name": "環球晶", "relation": "供應 12 吋矽晶圓基板"},
        ],
        "midstream": [
            {"symbol": "2344", "name": "華邦電", "relation": "利基型 DRAM 同業競爭"},
            {"symbol": "6531", "name": "愛普*", "relation": "利基型 DRAM 設計同業"},
        ],
        "downstream": [
            {"symbol": "6239", "name": "力成", "relation": "委外 DRAM 後段封測"},
        ],
    },
    {
        "symbol": "2337", "name": "旺宏",
        "one_liner": "全球 NOR Flash 領導廠（IDM 自有晶圓），主攻車用、工控與利基型 NAND。當前受惠電動車電子架構複雜化，車規 NOR Flash 單車用量與認證進入門檻雙重提升。",
        "tags": ["NOR Flash", "車用半導體", "工控半導體", "IDM", "利基型NAND"],
        "upstream": [
            {"symbol": "6488", "name": "環球晶", "relation": "供應 12 吋矽晶圓基板"},
        ],
        "midstream": [
            {"symbol": "2344", "name": "華邦電", "relation": "NOR Flash 直接同業競爭"},
        ],
        "downstream": [
            {"symbol": "6239", "name": "力成", "relation": "委外 NOR Flash 後段封測"},
        ],
    },
    {
        "symbol": "2344", "name": "華邦電",
        "one_liner": "台塑集團旗下利基型記憶體 IDM，主攻 NOR Flash、利基型 DRAM 與 MCU。當前受惠車用與工控市場規格升級，車規記憶體 ASP 提升帶動毛利改善。",
        "tags": ["NOR Flash", "利基型DRAM", "MCU", "車用半導體", "IDM"],
        "upstream": [
            {"symbol": "6488", "name": "環球晶", "relation": "供應 12 吋矽晶圓基板"},
        ],
        "midstream": [
            {"symbol": "2337", "name": "旺宏", "relation": "NOR Flash 直接同業競爭"},
            {"symbol": "2408", "name": "南亞科", "relation": "利基型 DRAM 同業競爭"},
        ],
        "downstream": [
            {"symbol": "6239", "name": "力成", "relation": "委外 NOR Flash 後段封測"},
        ],
    },
    {
        "symbol": "2338", "name": "光罩",
        "one_liner": "台灣唯一專業半導體光罩製造商，提供晶圓廠成熟製程光罩與光罩修復服務。當前受惠車用半導體與成熟製程擴產，光罩需求量與修復服務同步成長。",
        "tags": ["光罩", "半導體材料", "成熟製程", "車用半導體"],
        "upstream": [],
        "midstream": [],
        "downstream": [
            {"symbol": "2330", "name": "台積電", "relation": "供應成熟製程光罩與光罩修復服務"},
            {"symbol": "2303", "name": "聯電", "relation": "供應成熟製程光罩"},
            {"symbol": "6770", "name": "力積電", "relation": "供應成熟製程光罩"},
        ],
    },
    {
        "symbol": "6510", "name": "精測",
        "one_liner": "台灣最大半導體探針卡與測試板廠，提供晶圓電性測試關鍵介面。當前受惠 AI 晶片世代切換與先進封裝（CoWoS）測試介面複雜度提升，高階探針卡 ASP 明顯擴張。",
        "tags": ["探針卡", "晶圓測試", "AI晶片", "先進封裝", "半導體設備"],
        "upstream": [],
        "midstream": [
            {"symbol": "6223", "name": "旺矽", "relation": "探針卡與晶圓測試介面同業競爭"},
            {"symbol": "6790", "name": "雍智", "relation": "探針卡同業競爭"},
        ],
        "downstream": [
            {"symbol": "2330", "name": "台積電", "relation": "供應晶圓測試用探針卡"},
            {"symbol": "3711", "name": "日月光投控", "relation": "供應封測用探針卡"},
            {"symbol": "6239", "name": "力成", "relation": "供應記憶體測試探針卡"},
        ],
    },
    {
        "symbol": "3711", "name": "日月光投控",  # 已在前面，這條會被去重略過
        "one_liner": "全球最大 OSAT 封測服務商，主攻覆晶（FCBGA）與系統級封裝（SiP）。當前受惠 AI 伺服器先進封裝（2.5D/3D）與 HBM 整合產能擴充，高階封裝營收占比提升。",
        "tags": ["AI伺服器", "先進封裝", "封測", "FCBGA", "SiP"],
        "upstream": [
            {"symbol": "6510", "name": "精測", "relation": "採購探針卡與測試板用於晶圓電性測試"},
        ],
        "midstream": [
            {"symbol": "6239", "name": "力成", "relation": "記憶體與邏輯 IC 封測同業競爭"},
            {"symbol": "6147", "name": "頎邦", "relation": "驅動 IC 封測同業競爭"},
        ],
        "downstream": [
            {"symbol": "2454", "name": "聯發科", "relation": "客戶委託手機 SoC 封測服務"},
            {"symbol": "2379", "name": "瑞昱", "relation": "客戶委託網通 IC 封測服務"},
        ],
    },
    {
        "symbol": "6531", "name": "愛普*",
        "one_liner": "利基型 DRAM IC 設計廠（fabless，向力積電代工），主攻 PSRAM 與低密度 DRAM。當前受惠車用、工控與 IoT 利基記憶體需求穩定，車規認證帶動 ASP 提升。",
        "tags": ["利基型DRAM", "PSRAM", "車用記憶體", "工控半導體", "Fabless"],
        "upstream": [
            {"symbol": "6770", "name": "力積電", "relation": "委外晶圓代工製造利基型 DRAM"},
        ],
        "midstream": [
            {"symbol": "2408", "name": "南亞科", "relation": "利基型 DRAM 同業競爭"},
            {"symbol": "2344", "name": "華邦電", "relation": "利基型 DRAM 同業競爭"},
        ],
        "downstream": [],
    },
    {
        "symbol": "8016", "name": "矽創",
        "one_liner": "中小尺寸面板驅動 IC 設計廠，主攻智慧手機 TDDI 與 AMOLED 驅動。當前受惠國產手機品牌規格升級與車用顯示器滲透率提升，TDDI 出貨量擴張。",
        "tags": ["面板驅動IC", "TDDI", "AMOLED", "智慧手機", "車用顯示"],
        "upstream": [
            {"symbol": "2303", "name": "聯電", "relation": "委外成熟製程晶圓代工製造驅動 IC"},
            {"symbol": "6770", "name": "力積電", "relation": "委外晶圓代工部分驅動 IC 產能"},
            {"symbol": "6147", "name": "頎邦", "relation": "委外驅動 IC 後段封測"},
        ],
        "midstream": [
            {"symbol": "3034", "name": "聯詠", "relation": "面板驅動 IC 同業競爭"},
            {"symbol": "4961", "name": "天鈺", "relation": "中小尺寸驅動 IC 同業"},
        ],
        "downstream": [],
    },
    {
        "symbol": "3034", "name": "聯詠",
        "one_liner": "全球第二大顯示驅動 IC 廠，產品線涵蓋大尺寸 LCD、AMOLED 與電視 SoC。當前受惠車用顯示器與 OLED 電視驅動 IC 升級，高階 ASP 與出貨量同步擴張。",
        "tags": ["顯示驅動IC", "TV SoC", "AMOLED", "車用顯示", "OLED"],
        "upstream": [
            {"symbol": "2330", "name": "台積電", "relation": "委外晶圓代工製造高階驅動 IC"},
            {"symbol": "2303", "name": "聯電", "relation": "委外成熟製程製造驅動 IC"},
            {"symbol": "6147", "name": "頎邦", "relation": "委外驅動 IC 後段封測"},
        ],
        "midstream": [
            {"symbol": "8016", "name": "矽創", "relation": "面板驅動 IC 同業競爭（中小尺寸）"},
            {"symbol": "4961", "name": "天鈺", "relation": "驅動 IC 同業"},
        ],
        "downstream": [],
    },
    {
        "symbol": "3583", "name": "辛耘",
        # 已 manual，這條只是備份；下面 dedupe 會跳過已存在的 manual
        "one_liner": "台灣半導體前段與後段先進封裝（CoWoS）濕製程設備大廠。核心產品為自製單晶圓及批次晶圓清洗機（Wet Cleaning）與蝕刻機，是台積電 CoWoS 先進封裝產線的關鍵設備供應商；同時兼營晶圓再生服務（測試片化學拋光再生）及高階半導體分析儀器代理。",
        "tags": ["CoWoS設備", "濕製程清洗", "晶圓再生", "台積電供應鏈", "先進封裝"],
        "upstream": [],
        "midstream": [],
        "downstream": [
            {"symbol": "2330", "name": "台積電", "relation": "供應晶圓清洗機與蝕刻機用於 CoWoS 先進封裝產線"},
            {"symbol": "2303", "name": "聯電", "relation": "供應濕製程清洗設備用於成熟製程產線"},
        ],
    },
    # ───────── 第二批 manual：方向倒置 / 主業誤判修正 ─────────
    {
        "symbol": "5347", "name": "世界",
        "one_liner": "8 吋成熟製程晶圓代工龍頭（IDM/foundry），主攻電源管理與利基型 IC 製造。受惠車用、工業電源與 PMIC 持續滿載產能利用率，毛利率穩定。",
        "tags": ["8吋晶圓代工", "PMIC", "車用半導體", "成熟製程", "電源管理"],
        "upstream": [
            {"symbol": "6488", "name": "環球晶", "relation": "供應 8 吋矽晶圓基板用於成熟製程晶圓代工"},
            {"symbol": "2338", "name": "光罩", "relation": "供應成熟製程光罩與光罩維護服務"},
        ],
        "midstream": [
            {"symbol": "2303", "name": "聯電", "relation": "成熟製程晶圓代工同業競爭（8 吋與 12 吋）"},
            {"symbol": "6770", "name": "力積電", "relation": "8 吋與利基型晶圓代工同業競爭"},
        ],
        "downstream": [
            {"symbol": "6138", "name": "茂達", "relation": "fabless 委外代工製造電源管理 IC"},
            {"symbol": "5443", "name": "富鼎", "relation": "fabless 委外代工製造 MOSFET 功率元件"},
            {"symbol": "5299", "name": "杰力", "relation": "fabless 委外代工製造電源管理晶片"},
        ],
    },
    {
        "symbol": "2351", "name": "順德",
        "one_liner": "專精 IC 導線架（lead frame）與散熱片金屬零件，提供半導體封裝關鍵金屬基材。護城河在於精密沖壓技術與鍍層良率，受惠 AI 伺服器先進封裝需求帶動高階導線架訂單成長。",
        "tags": ["IC導線架", "散熱片", "半導體封裝材料", "精密沖壓", "AI伺服器"],
        "upstream": [],
        "midstream": [],
        "downstream": [
            {"symbol": "6239", "name": "力成", "relation": "供應 IC 導線架用於記憶體與邏輯 IC 封裝"},
            {"symbol": "3711", "name": "日月光投控", "relation": "供應導線架與散熱片用於後段封裝製程"},
            {"symbol": "6147", "name": "頎邦", "relation": "供應 IC 導線架用於驅動 IC 封測"},
        ],
    },
    {
        "symbol": "3686", "name": "達能",
        "one_liner": "專精半導體濕製程清洗與蝕刻設備，本土化替代趨勢下成為晶圓廠擴產國產設備供應商。受惠台積電與聯電擴產帶動製程設備資本支出激增。",
        "tags": ["濕製程設備", "晶圓清洗", "蝕刻機", "國產替代", "半導體設備"],
        "upstream": [],
        "midstream": [
            {"symbol": "3583", "name": "辛耘", "relation": "同為半導體濕製程清洗設備供應商直接競爭"},
            {"symbol": "6937", "name": "天虹", "relation": "同為晶圓清洗設備本土供應商競爭關係"},
        ],
        "downstream": [
            {"symbol": "2330", "name": "台積電", "relation": "供應濕製程清洗與蝕刻機台用於晶圓製造產線"},
            {"symbol": "2303", "name": "聯電", "relation": "供應清洗設備用於成熟製程晶圓產線"},
        ],
    },
    {
        "symbol": "3317", "name": "尼克森",
        "one_liner": "專精半導體晶圓廠廠務工程，提供超純水製造與廢水回收處理系統。護城河在於 24/7 不停機維運能力與大廠長期合約，受惠晶圓廠擴產帶動廠務訂單持續成長。",
        "tags": ["半導體廠務", "超純水系統", "廢水處理", "晶圓廠工程", "潔淨室"],
        "upstream": [],
        "midstream": [
            {"symbol": "2404", "name": "漢唐", "relation": "半導體廠務工程與潔淨室系統直接競爭同業"},
            {"symbol": "6196", "name": "帆宣", "relation": "晶圓廠廠務系統整合工程同業競爭"},
        ],
        "downstream": [
            {"symbol": "2330", "name": "台積電", "relation": "供應超純水與廢水回收系統用於先進製程廠務"},
            {"symbol": "2303", "name": "聯電", "relation": "供應廠務工程用於成熟製程晶圓廠"},
            {"symbol": "6770", "name": "力積電", "relation": "供應晶圓廠廠務工程與潔淨室建置"},
        ],
    },
    {
        "symbol": "6937", "name": "天虹",
        "one_liner": "專精半導體濕製程清洗與蝕刻設備，本土化替代趨勢下成為晶圓廠擴產首選國產設備供應商。受惠台積電與聯電擴產帶動清洗設備訂單持續攀升。",
        "tags": ["濕製程設備", "晶圓清洗", "國產替代", "半導體設備", "本土供應鏈"],
        "upstream": [],
        "midstream": [
            {"symbol": "3583", "name": "辛耘", "relation": "同為半導體濕製程清洗設備供應商直接競爭"},
            {"symbol": "3686", "name": "達能", "relation": "同為晶圓清洗設備本土供應商競爭關係"},
        ],
        "downstream": [
            {"symbol": "2330", "name": "台積電", "relation": "供應濕製程清洗機台用於先進製程晶圓產線"},
            {"symbol": "2303", "name": "聯電", "relation": "供應清洗設備用於成熟製程晶圓產線"},
        ],
    },
    {
        "symbol": "8277", "name": "商丞",
        "one_liner": "專營半導體測試治具與測試座（test socket），提供 IC 終測關鍵介面零件。受惠先進製程封測測試需求量價齊揚，車用與 AI 晶片測試訂單顯著放量。",
        "tags": ["測試治具", "test socket", "IC終測", "車用半導體", "封測介面"],
        "upstream": [],
        "midstream": [
            {"symbol": "6510", "name": "精測", "relation": "同為半導體測試治具與探針卡供應商直接競爭"},
            {"symbol": "6790", "name": "雍智", "relation": "測試座與測試治具同業競爭關係"},
        ],
        "downstream": [
            {"symbol": "6239", "name": "力成", "relation": "供應測試治具用於記憶體與邏輯 IC 終測"},
            {"symbol": "3711", "name": "日月光投控", "relation": "供應 test socket 用於封裝後段測試製程"},
        ],
    },
    {
        "symbol": "8088", "name": "品安",
        "one_liner": "專精半導體 IC 測試 handler 與分類機台，提供封測廠終測自動化解決方案。受惠先進製程測試需求增加帶動高速 handler 訂單。",
        "tags": ["IC測試Handler", "分類機台", "封測設備", "終測自動化", "測試設備"],
        "upstream": [],
        "midstream": [
            {"symbol": "7769", "name": "鴻勁", "relation": "同為 IC 測試 handler 設備供應商直接競爭"},
            {"symbol": "6510", "name": "精測", "relation": "半導體測試設備領域同業競爭"},
        ],
        "downstream": [
            {"symbol": "6239", "name": "力成", "relation": "供應測試 handler 用於 IC 終測產線"},
            {"symbol": "6147", "name": "頎邦", "relation": "供應分類機台用於驅動 IC 封測製程"},
            {"symbol": "3711", "name": "日月光投控", "relation": "供應測試自動化設備用於封測終測站"},
        ],
    },
    {
        "symbol": "7769", "name": "鴻勁",
        "one_liner": "全球 IC 測試 handler 龍頭，提供高速分類與測試自動化機台。護城河在於高精度溫控與穩定性，受惠 AI 晶片與車用 IC 測試需求爆發。",
        "tags": ["測試Handler龍頭", "IC測試設備", "AI晶片測試", "車用半導體", "高速分類機"],
        "upstream": [],
        "midstream": [
            {"symbol": "8088", "name": "品安", "relation": "同為 IC 測試 handler 設備供應商直接競爭"},
            {"symbol": "6510", "name": "精測", "relation": "半導體測試設備與治具同業競爭"},
        ],
        "downstream": [
            {"symbol": "6239", "name": "力成", "relation": "供應高速測試 handler 用於 IC 終測自動化"},
            {"symbol": "3711", "name": "日月光投控", "relation": "供應測試機台用於封裝後段測試製程"},
            {"symbol": "6147", "name": "頎邦", "relation": "供應分類機台用於驅動 IC 終測"},
        ],
    },
    {
        "symbol": "4951", "name": "精拓科",
        "one_liner": "專精半導體製程用高純度氣體輸送管路系統，提供晶圓廠關鍵廠務基礎設施。受惠台積電先進製程擴產帶動氣體系統訂單持續成長。",
        "tags": ["半導體廠務", "氣體管路", "高純度氣體", "晶圓廠基礎設施", "本土供應鏈"],
        "upstream": [],
        "midstream": [
            {"symbol": "6196", "name": "帆宣", "relation": "半導體廠務系統整合工程同業競爭"},
            {"symbol": "2404", "name": "漢唐", "relation": "晶圓廠廠務工程與管路系統同業競爭"},
        ],
        "downstream": [
            {"symbol": "2330", "name": "台積電", "relation": "供應高純度氣體管路系統用於先進製程晶圓廠"},
            {"symbol": "2303", "name": "聯電", "relation": "供應氣體輸送系統用於成熟製程晶圓廠"},
            {"symbol": "6770", "name": "力積電", "relation": "供應廠務氣體管路用於晶圓廠製程"},
        ],
    },
    {
        "symbol": "5443", "name": "均豪",
        "one_liner": "提供半導體封裝與顯示器面板製程設備，整合機械與自動化系統。受惠 AI 伺服器先進封裝與 Mini LED 需求帶動設備訂單成長。",
        "tags": ["半導體設備", "面板設備", "Mini LED設備", "封裝自動化", "AI伺服器"],
        "upstream": [],
        "midstream": [
            {"symbol": "6196", "name": "帆宣", "relation": "半導體設備整合與系統工程同業競爭"},
            {"symbol": "3583", "name": "辛耘", "relation": "半導體製程設備領域部分產品線重疊"},
        ],
        "downstream": [
            {"symbol": "3711", "name": "日月光投控", "relation": "供應封裝自動化設備用於後段封測產線"},
            {"symbol": "6239", "name": "力成", "relation": "供應半導體封裝設備用於記憶體封測製程"},
        ],
    },
    {
        "symbol": "6789", "name": "采鈺",
        "one_liner": "台積電轉投資 CMOS 影像感測器（CIS）封裝廠，提供高階 CIS 晶圓後段封裝服務。受惠手機相機升級與車用 ADAS 影像感測需求帶動訂單持續成長。",
        "tags": ["CIS封裝", "影像感測器", "車用ADAS", "手機相機", "台積電轉投資"],
        "upstream": [
            {"symbol": "2330", "name": "台積電", "relation": "供應 CIS 晶圓進行後段 wafer level packaging 封裝"},
        ],
        "midstream": [],
        "downstream": [],
    },
    {
        "symbol": "2369", "name": "菱生",
        "one_liner": "專精記憶體 IC 封裝與測試，提供 DRAM 與 Flash 後段封測服務。受惠消費型記憶體價格回升與車用記憶體需求帶動產能利用率提升。",
        "tags": ["記憶體封測", "DRAM封裝", "Flash封測", "車用記憶體", "後段封裝"],
        "upstream": [
            {"symbol": "2408", "name": "南亞科", "relation": "代工封測 DRAM 晶圓提供後段封裝測試服務"},
            {"symbol": "2337", "name": "旺宏", "relation": "代工封測 NOR Flash 晶圓提供後段封裝服務"},
            {"symbol": "2344", "name": "華邦電", "relation": "代工封測 DRAM 與 Flash 晶圓提供後段測試"},
        ],
        "midstream": [
            {"symbol": "6239", "name": "力成", "relation": "記憶體封測同業競爭（DRAM 與 Flash 後段）"},
            {"symbol": "3711", "name": "日月光投控", "relation": "半導體封測同業競爭關係（部分記憶體業務重疊）"},
        ],
        "downstream": [],
    },
    # ───────── 第三批 manual：LLM 持續回空節點，改人工補建 ─────────
    {
        "symbol": "2441", "name": "超豐",
        "one_liner": "成熟製程 IC 封裝廠，主攻功率元件（MOSFET/IGBT）與顯示驅動 IC 後段封裝。受惠車用功率半導體與工控 PMIC 封裝需求帶動產能利用率回升。",
        "tags": ["IC封裝", "功率元件封裝", "顯示驅動IC", "車用半導體", "成熟製程封裝"],
        "upstream": [
            {"symbol": "6488", "name": "環球晶", "relation": "供應矽晶圓基板用於成熟製程 IC 製造"},
            {"symbol": "2351", "name": "順德", "relation": "供應 IC 導線架用於功率元件後段封裝"},
        ],
        "midstream": [
            {"symbol": "6239", "name": "力成", "relation": "半導體後段封測同業競爭（部分產品線重疊）"},
            {"symbol": "2369", "name": "菱生", "relation": "成熟製程 IC 封裝同業競爭關係"},
        ],
        "downstream": [
            {"symbol": "5299", "name": "杰力", "relation": "採購成熟製程封裝服務用於電源管理晶片"},
            {"symbol": "8016", "name": "矽創", "relation": "採購封裝服務用於面板驅動 IC 後段"},
            {"symbol": "3034", "name": "聯詠", "relation": "採購成熟製程封裝用於顯示驅動 IC"},
        ],
    },
    {
        "symbol": "5299", "name": "杰力",
        "one_liner": "專精藍牙（BT）與 IoT 低功耗電源管理 IC 設計（fabless），主攻穿戴裝置、TWS 耳機與智慧家電 PMIC。受惠 TWS 耳機滲透率提升與 IoT 應用擴張，單顆 ASP 持續成長。",
        "tags": ["藍牙PMIC", "IoT電源管理", "TWS耳機", "穿戴裝置", "Fabless"],
        "upstream": [
            {"symbol": "5347", "name": "世界先進", "relation": "委外 8 吋成熟製程晶圓代工製造電源管理晶片"},
            {"symbol": "2303", "name": "聯電", "relation": "委外成熟製程代工製造部分 PMIC 產品線"},
        ],
        "midstream": [
            {"symbol": "6138", "name": "茂達", "relation": "電源管理 IC 同業競爭（車用與消費型 MOSFET）"},
            {"symbol": "5443", "name": "富鼎", "relation": "MOSFET 功率元件 IC 同業競爭關係"},
        ],
        "downstream": [
            {"symbol": "2441", "name": "超豐", "relation": "委外成熟製程封裝服務用於 PMIC 後段"},
            {"symbol": "2382", "name": "廣達", "relation": "採購低功耗 PMIC 用於 IoT 與穿戴裝置模組"},
        ],
    },
    {
        "symbol": "3090", "name": "日電貿",
        "one_liner": "台達電（2308）台灣區授權代理商，主攻電源供應器、風扇與工業自動化零組件通路銷售。護城河在於台達電獨家授權與長期客戶關係，受惠伺服器電源與工業自動化採購成長。",
        "tags": ["電源零組件通路", "台達電代理", "工業自動化", "伺服器電源", "電子通路"],
        "upstream": [
            {"symbol": "2308", "name": "台達電", "relation": "台灣授權代理商，代銷電源供應器與工業自動化產品"},
        ],
        "midstream": [
            {"symbol": "2361", "name": "旺玖", "relation": "電子零組件通路同業競爭關係"},
        ],
        "downstream": [
            {"symbol": "2382", "name": "廣達", "relation": "採購台達電電源模組用於伺服器與網通設備"},
            {"symbol": "2356", "name": "英業達", "relation": "採購電源供應器用於伺服器組裝製造"},
        ],
    },
    {
        "symbol": "3207", "name": "耀勝",
        "one_liner": "專精工業級電源供應器（AC/DC、DC/DC）設計製造，主攻工業自動化、醫療設備與網通設備市場。受惠工業自動化升級與醫療電源認證壁壘帶動高毛利率訂單成長。",
        "tags": ["工業電源供應器", "AC/DC電源", "醫療電源", "工業自動化", "電源模組"],
        "upstream": [
            {"symbol": "2308", "name": "台達電", "relation": "採購電源模組關鍵零組件（功率元件與磁性元件）"},
            {"symbol": "2317", "name": "鴻海", "relation": "採購標準化電子零件用於電源供應器生產"},
        ],
        "midstream": [
            {"symbol": "6121", "name": "新普", "relation": "工業與特殊用途電源模組同業競爭關係"},
        ],
        "downstream": [
            {"symbol": "2356", "name": "英業達", "relation": "採購工業電源供應器用於伺服器與設備組裝"},
            {"symbol": "2382", "name": "廣達", "relation": "採購電源模組用於工業計算與網通設備"},
        ],
    },
    {
        "symbol": "6217", "name": "中探針",
        "one_liner": "半導體探針卡與測試治具製造商，提供 IC 晶圓測試關鍵介面零件。受惠先進製程與 AI 晶片世代切換帶動高階探針卡需求增加，切入封測廠與晶圓廠供應鏈。",
        "tags": ["探針卡", "晶圓測試", "測試治具", "半導體設備", "IC測試介面"],
        "upstream": [],
        "midstream": [
            {"symbol": "6510", "name": "精測", "relation": "探針卡與測試介面同業直接競爭（精測規模較大）"},
            {"symbol": "6223", "name": "旺矽", "relation": "晶圓測試介面同業競爭關係"},
        ],
        "downstream": [
            {"symbol": "3711", "name": "日月光投控", "relation": "供應探針卡用於封裝後段晶圓電性測試製程"},
            {"symbol": "6239", "name": "力成", "relation": "供應測試治具用於記憶體封測終測製程"},
            {"symbol": "2330", "name": "台積電", "relation": "供應探針卡用於晶圓廠製程中電性測試"},
        ],
    },
    {
        "symbol": "6274", "name": "台燿",
        "one_liner": "高階覆銅板（CCL）製造商，主攻高頻高速 PCB 用低損耗覆銅板與 IC 載板基材。受惠 AI 伺服器高速網路基板與 5G 毫米波 PCB 需求帶動高階覆銅板出貨量成長。",
        "tags": ["覆銅板", "高頻高速CCL", "PCB基材", "AI伺服器", "5G基板"],
        "upstream": [
            {"symbol": "2338", "name": "光罩", "relation": "採購精密化學材料用於覆銅板製程（少量）"},
        ],
        "midstream": [
            {"symbol": "6598", "name": "台光電", "relation": "高頻高速覆銅板同業直接競爭"},
            {"symbol": "6213", "name": "聯茂", "relation": "高階覆銅板同業競爭（聯茂主力在伺服器）"},
        ],
        "downstream": [
            {"symbol": "2368", "name": "金像電", "relation": "採購高頻覆銅板製造 HDI 與高階 PCB"},
            {"symbol": "3037", "name": "欣興", "relation": "採購高速覆銅板製造 IC 載板基材"},
            {"symbol": "6598", "name": "台光電", "relation": "採購覆銅板原料加工生產高階基板"},
        ],
    },
    {
        "symbol": "6584", "name": "南俊國際",
        "one_liner": "被動元件（電容、電感、電阻）授權代理商，代理村田（Murata）、國巨（2327）等日系與台系一線品牌。受惠 AI 伺服器與車用電子被動元件用量擴增帶動通路銷售成長。",
        "tags": ["被動元件通路", "村田代理", "電容電感", "車用電子", "電子零組件通路"],
        "upstream": [
            {"symbol": "2327", "name": "國巨", "relation": "授權代理國巨 MLCC、電阻等被動元件通路銷售"},
        ],
        "midstream": [
            {"symbol": "3019", "name": "亞電", "relation": "電子零組件通路同業競爭關係"},
            {"symbol": "3020", "name": "凌通", "relation": "被動元件與電子零組件通路同業"},
        ],
        "downstream": [
            {"symbol": "2382", "name": "廣達", "relation": "採購被動元件用於伺服器與筆電製造"},
            {"symbol": "2356", "name": "英業達", "relation": "採購電容電感用於伺服器組裝生產"},
        ],
    },
    {
        "symbol": "6821", "name": "聯寶",
        "one_liner": "聯想集團（Lenovo）旗下核心 PC 與筆電 ODM 廠，負責聯想品牌 ThinkPad 與 IdeaPad 設計代工。護城河在於聯想深度整合供應鏈與模具共用優勢，幾乎為聯想獨家 ODM 供應商。",
        "tags": ["筆電ODM", "聯想供應鏈", "ThinkPad", "PC製造", "ODM"],
        "upstream": [
            {"symbol": "2454", "name": "聯發科", "relation": "採購 SoC 與 WiFi 晶片用於筆電與平板平台"},
            {"symbol": "2308", "name": "台達電", "relation": "採購電源供應器與散熱風扇用於筆電生產"},
        ],
        "midstream": [
            {"symbol": "2382", "name": "廣達", "relation": "筆電 ODM 同業競爭（廣達亦為聯想供應商）"},
            {"symbol": "2356", "name": "英業達", "relation": "筆電與伺服器 ODM 同業競爭關係"},
        ],
        "downstream": [
            {"symbol": "2317", "name": "鴻海", "relation": "聯想集團下游品牌商，聯寶為聯想唯一核心 ODM 廠"},
        ],
    },
    {
        "symbol": "5488", "name": "松普",
        "one_liner": "高壓工業電源模組製造商，主攻太陽能逆變器、電動車（EV）充電模組與工業電源系統。受惠全球 EV 基礎設施建設加速與工業節能需求帶動高壓電源模組訂單成長。",
        "tags": ["高壓電源模組", "EV充電", "太陽能逆變器", "工業電源", "綠能設備"],
        "upstream": [
            {"symbol": "2308", "name": "台達電", "relation": "採購功率模組與控制 IC 用於高壓電源系統"},
            {"symbol": "2327", "name": "國巨", "relation": "採購 MLCC 等被動元件用於電源模組製造"},
        ],
        "midstream": [
            {"symbol": "6121", "name": "新普", "relation": "工業與特殊用途電源模組同業競爭關係"},
            {"symbol": "3207", "name": "耀勝", "relation": "工業電源供應器同業競爭關係"},
        ],
        "downstream": [
            {"symbol": "3481", "name": "群創", "relation": "採購工業電源模組用於顯示器與工業設備"},
        ],
    },
]


def main(dry_run: bool = False, symbols: list[str] | None = None) -> None:
    db = SessionLocal()
    try:
        # 去重：同 symbol 只保留第一個
        seen = set()
        unique_seed = []
        for s in SEED:
            if s["symbol"] in seen:
                continue
            seen.add(s["symbol"])
            if symbols and s["symbol"] not in symbols:
                continue
            unique_seed.append(s)

        logger.info("待寫入 %d 檔 manual 記錄", len(unique_seed))

        now = datetime.utcnow()
        for s in unique_seed:
            # 過濾 relation 字數 < 12 的填充節點
            for key in ("upstream", "midstream", "downstream"):
                s[key] = [n for n in s[key] if len(n.get("relation", "")) >= 12]

            payload = {
                "symbol": s["symbol"],
                "asset_type": "stock",
                "one_liner": s["one_liner"],
                "tags": s["tags"],
                "upstream": s["upstream"],
                "midstream": s["midstream"],
                "downstream": s["downstream"],
                "holdings": None,
                "competitive_advantage": None,
                "investment_thesis": None,
                "risk_factor": None,
                "generated_at": now,
                "model_version": "manual",
            }
            logger.info(
                "%s %s | L1=%d L2=%d L3=%d",
                s["symbol"], s["name"],
                len(s["upstream"]), len(s["midstream"]), len(s["downstream"]),
            )

            if dry_run:
                continue

            stmt = insert(StockSupplyChain).values(**payload)
            # 不覆蓋已有的 AI 分析欄位（competitive_advantage / investment_thesis / risk_factor）
            update_keys = [k for k in payload if k not in ("symbol", "competitive_advantage", "investment_thesis", "risk_factor")]
            stmt = stmt.on_conflict_do_update(
                index_elements=["symbol"],
                set_={k: stmt.excluded[k] for k in update_keys},
            )
            db.execute(stmt)

            db.query(StockTag).filter(StockTag.symbol == s["symbol"]).delete()
            db.bulk_save_objects([
                StockTag(symbol=s["symbol"], tag=t) for t in s["tags"]
            ])

        if not dry_run:
            db.commit()
            logger.info("已寫入 %d 筆 manual 記錄", len(unique_seed))
        else:
            logger.info("[dry-run] 未寫入 DB")
    finally:
        db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--symbols", type=str, default=None, help="逗號分隔的 symbol 清單，只處理指定檔")
    args = parser.parse_args()
    sym_filter = [s.strip() for s in args.symbols.split(",")] if args.symbols else None
    main(dry_run=args.dry_run, symbols=sym_filter)
