# 表结构白名单管理
# 职责：只获取被允许的表结构，过滤敏感字段，格式化为LLM 可读文本
from sqlalchemy import text
from loguru import logger
from config import settings
from services.database import engine

# 敏感字段关键词，命中即从 prompt 和查询结果中剔除
# 注意：不要放业务字段（如 status），否则会连带误伤 order_status / products.status
SENSITIVE_FIELDS = {
    "password","password_hash","phone","mobile","email","id_card","address","ip","ip_address","secret","token"
}

def is_sensitive_field(field_name: str) -> bool:
    """字段名与关键词完全相等，或以「_关键词」结尾，视为敏感字段。

    - address            -> 命中（完全相等）
    - shipping_address   -> 命中（以 _address 结尾）
    - order_status       -> 不命中（status 已移出名单）
    """
    name = (field_name or "").lower()
    return any(name == kw or name.endswith("_" + kw) for kw in SENSITIVE_FIELDS)
def get_allowed_tables()->list[str]:
    """从配置读取允许查询的表名列表"""
    if not settings.allowed_tables:
        logger.warning("未配置ALLOWED_TABLES,LLM将无法生成sql")
        return []
    return [t.strip() for t in settings.allowed_tables.split(",")]

async def get_table_schemas()->str:
    """获取白名单表的结构信息，自动过滤敏感字段"""
    allowed = get_allowed_tables()
    if not allowed:
        return "无可用表，请联系系统管理员配置ALLOWED_TABLE"
    schemas = []
    for table_name in allowed:
        try:
            async with engine.connect() as conn:
                result = await conn.execute(text(f"DESCRIBE {table_name}"))
                rows = result.fetchall()

                if not rows:
                    logger.warning(f"表 {table_name} 不存在或无法访问")
                    continue
                lines = [f"{table_name} 表"]
                for row in rows:
                    field_name = row[0]
                    field_type = row[1]
                    column_key = row[3] if len(row) > 3 else ""

                    if is_sensitive_field(field_name):
                        logger.debug(f"一过滤敏感字段：{table_name}.{field_name}")
                        continue

                    # 把主键标记一并写进 schema，否则模型只能靠字段名猜关联键
                    mark = "  [主键]" if column_key == "PRI" else ""
                    lines.append(f" - {field_name} ({field_type}){mark}")
                # 商品名称不唯一（500 个商品仅 318 个不同名称），必须显式告知模型
                if table_name == "products":
                    lines.append(" 注意：product_name 可能重复，商品唯一标识是 product_id")
                lines.append("")
                schemas.append("\n".join(lines))
                logger.debug(f"以获取表结构{table_name}({len(rows)})个字段")

        except Exception as e:
            logger.warning(f"获取表{table_name} 结构失败：{e}")
            continue
    return "\n".join(schemas)
