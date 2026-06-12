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
    assert validate_relation("提供晶圓代工服務給競爭同業廠商", "midstream") == "keep"
