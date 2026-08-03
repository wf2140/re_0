# 表结构白名单管理
# 职责：只获取被允许的表结构，过滤敏感字段，格式化为LLM 可读文本
from sqlalchemy import text
from loguru import logger
from config import settings
from services.database import engine

# 敏感字段黑名单，这些字段永远不会出现再llm的prompt里
SENSITIVE_FIELDS = {
    "password","password_hash","phone","mobile","email","id_card","address","ip","ip_address","secret","token","status"
}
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

                    if field_name.lower() in SENSITIVE_FIELDS:
                        logger.debug(f"一过滤敏感字段：{table_name}.{field_name}")
                        continue

                    lines.append(f" - {field_name} ({field_type})")
                lines.append("")
                schemas.append("\n".join(lines))
                logger.debug(f"以获取表结构{table_name}({len(rows)})个字段")

        except Exception as e:
            logger.warning(f"获取表{table_name} 结构失败：{e}")
            continue
    return "\n".join(schemas)
