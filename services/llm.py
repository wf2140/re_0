# LLM 调用封装
from loguru import logger
from langchain_openai import ChatOpenAI
from config import settings

llm = ChatOpenAI(
    model=settings.qwen_model,
    temperature=settings.llm_temperature,
    api_key=settings.qwen_api_key,
    base_url=settings.qwen_base_url,
)
def get_llm()->ChatOpenAI:
    """获取 LLM 实例
    写成函数的原因:
    1.未来可以加逻辑(如改变场景时,temperature也可根据场景修改)
    2.便于测试
    """
    logger.debug(f"获取 llm: model={settings.qwen_model},temp={settings.llm_temperature}")
    return llm