"""SQL 文本清洗的单元测试。

背景：r4 回归时 B12 真实失败——模型返回了 ```sql ... ``` 围栏包裹的 SQL，
执行节点未剥离，MySQL 报 1064 语法错误，用户收到「查询出错了」。
Prompt 已要求「不加代码块标记」，但模型仍会偶发违反，必须在代码层兜底。
"""

from services.sql_sanitizer import strip_code_fence


def test_strips_fence_with_language_tag():
    raw = "```sql\nSELECT 1;\n```"
    assert strip_code_fence(raw) == "SELECT 1;"


def test_strips_fence_without_language_tag():
    raw = "```\nSELECT 1;\n```"
    assert strip_code_fence(raw) == "SELECT 1;"


def test_strips_fence_without_trailing_newline():
    assert strip_code_fence("```sql\nSELECT 2") == "SELECT 2"


def test_keeps_plain_sql_untouched():
    assert strip_code_fence("SELECT 1;") == "SELECT 1;"


def test_keeps_multiline_sql_untouched():
    sql = "SELECT `o`.`order_id`\nFROM `orders` `o`\nLIMIT 1;"
    assert strip_code_fence(sql) == sql


def test_strips_fence_around_multiline_sql():
    raw = "```sql\nSELECT `o`.`order_id`\nFROM `orders` `o`\nLIMIT 1;\n```"
    assert strip_code_fence(raw) == "SELECT `o`.`order_id`\nFROM `orders` `o`\nLIMIT 1;"


def test_empty_input():
    assert strip_code_fence("") == ""
    assert strip_code_fence(None) == ""
