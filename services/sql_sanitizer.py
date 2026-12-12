# services/sql_sanitizer.py
# 职责：清洗 LLM 返回的 SQL 文本，去掉模型偶尔附带的 Markdown 代码围栏。
#
# 为什么需要：Prompt 里已明确要求「不加代码块标记」，但模型仍会偶发返回
# ```sql ... ``` 形式。这类 SQL 直接交给 MySQL 会报 1064 语法错误，
# 用户只会看到「查询出错」，属于提示词无法 100% 约束、必须代码兜底的情况。

import re

# 完整围栏： ```sql\n ... \n```
_FENCE_FULL = re.compile(r"^```[a-zA-Z]*\s*\n(.*?)\n?```\s*$", re.S)
# 只有开头围栏、没有结尾
_FENCE_OPEN = re.compile(r"^```[a-zA-Z]*\s*\n(.*)$", re.S)
# 残留的结尾围栏
_FENCE_TAIL = re.compile(r"\n?```\s*$")


def strip_code_fence(text: str) -> str:
    """去掉 SQL 外层的 ``` / ```sql 围栏；没有围栏时原样返回（仅去首尾空白）。

    >>> strip_code_fence("```sql\\nSELECT 1;\\n```")
    'SELECT 1;'
    """
    s = (text or "").strip()
    if not s:
        return ""

    m = _FENCE_FULL.match(s)
    if m:
        return m.group(1).strip()

    m = _FENCE_OPEN.match(s)
    if m:
        inner = _FENCE_TAIL.sub("", m.group(1))
        return inner.strip()

    return s
