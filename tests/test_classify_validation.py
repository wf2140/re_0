from nodes.classify import (
    _parse_classify_output,
    _validate_classify_output,
    _format_classify,
)


def test_valid_output():
    data = {
        "intent": "data_query",
        "entities": {
            "time": "最近30天",
            "metric": "销售额",
            "dimension": None,
        },
        "clarified_question": "查询最近30天销售额",
        "applied_defaults": [],
    }
    assert _validate_classify_output(data)[0] is True


def test_invalid_intent():
    data = {
        "intent": "unknown",
        "entities": {
            "time": None,
            "metric": None,
            "dimension": None,
        },
        "clarified_question": "测试",
        "applied_defaults": [],
    }
    assert _validate_classify_output(data)[0] is False


def test_entities_missing_field():
    data = {
        "intent": "data_query",
        "entities": {
            "metric": "销售额",
        },
        "clarified_question": "查询销售额",
        "applied_defaults": [],
    }
    assert _validate_classify_output(data)[0] is False


def test_metric_wrong_type():
    data = {
        "intent": "data_query",
        "entities": {
            "time": None,
            "metric": ["销售额"],
            "dimension": None,
        },
        "clarified_question": "查询销售额",
        "applied_defaults": [],
    }
    assert _validate_classify_output(data)[0] is False


def test_applied_defaults_wrong_type():
    data = {
        "intent": "data_query",
        "entities": {
            "time": None,
            "metric": "销售额",
            "dimension": None,
        },
        "clarified_question": "查询销售额",
        "applied_defaults": "最近30天",
    }
    assert _validate_classify_output(data)[0] is False


def test_markdown_json():
    raw = '''```json
    {
        "intent": "data_query",
        "entities": {
            "time": null,
            "metric": "销售额",
            "dimension": null
        },
        "clarified_question": "查询销售额",
        "applied_defaults": []
    }
    ```'''
    result = _parse_classify_output(raw)
    assert result["intent"] == "data_query"


def test_fallback_sales():
    result = _format_classify("销售额是多少？")
    assert result["intent"] == "data_query"
    assert result["entities"]["time"] == "最近30天"
    assert result["entities"]["metric"] == "销售额"
    assert len(result["applied_defaults"]) == 2


def test_fallback_inventory():
    result = _format_classify("现在库存有多少？")
    assert result["intent"] == "data_query"
    assert result["entities"]["metric"] == "库存"
    assert result["entities"]["time"] is None
    assert result["applied_defaults"] == []


def test_fallback_profit():
    result = _format_classify("利润是多少？")
    assert result["intent"] == "chat"
    assert result["entities"]["metric"] == "利润"


def test_fallback_greeting():
    result = _format_classify("你好")
    assert result["intent"] == "other"
    assert result["applied_defaults"] == []
