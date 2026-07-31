from sqlalchemy.ext.asyncio import create_async_engine,AsyncEngine,async_sessionmaker,AsyncSession
from config import settings
# 拼接url+创建引擎
DATABASE_URL = f"mysql+aiomysql://{settings.db_user}:{settings.db_password}@{settings.db_host}/{settings.db_name}"

engine: AsyncEngine = create_async_engine(
    DATABASE_URL,
    pool_size=5,
    max_overflow=10,
    pool_pre_ping=True, # 每次从池里拿链接时,先ping一下,确认链接是否还活着
    echo=False, # 设为Ture会打印所有sql 语句,调试的时候打开,生产环境关掉
)

# 提供获取session的依赖函数

async_session = async_sessionmaker(
    engine,
    expire_on_commit=False,
    class_=AsyncSession
)

async def get_session() -> AsyncSession:
    """
    获取一个数据库 session 的异步上下文管理器
    用法:
        async with async_session() as session:
            result = await session.execute("SELECT 1")

    这样写session用完直接关,归还到连接池里
    """
    async with async_session() as session:
        yield session