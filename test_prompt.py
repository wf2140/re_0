from prompts.sql import SQL_SYSTEM_PROMPT

prompt = SQL_SYSTEM_PROMPT.format(
    question="上个月销售额是多少？",
    entities="时间：上个月，指标：销售额，维度：未指定",
    tables_schema="orders表：order_id, order_date, price",
    chat_history="暂无历史对话",
)

assert "上个月销售额是多少？" in prompt
assert "orders表：order_id, order_date, price" in prompt
assert "{question}" not in prompt
assert "{tables_schema}" not in prompt

# JSON 示例中的大括号必须保留
assert '{"time": "近一年"' in prompt

# entities 变量必须被实际替换
assert "{entities}" not in prompt

print("✅ 变量注入和 JSON 格式检查通过！")
