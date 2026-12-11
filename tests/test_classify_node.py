import unittest
from unittest.mock import patch
from types import SimpleNamespace

from nodes.classify import classify, _validate_classify_output


class FakeLLM:
    """模拟 LLM，返回预先指定的内容。"""

    def __init__(self, content):
        self.content = content

    async def ainvoke(self, messages):
        return SimpleNamespace(content=self.content)


class TestClassifyNode(unittest.IsolatedAsyncioTestCase):

    async def _run_classify(self, llm_output):
        """执行 classify，并替换真实 LLM。"""
        fake_llm = FakeLLM(llm_output)
        with patch(
            "nodes.classify.get_llm",
            return_value=fake_llm,
        ):
            result = await classify({
                "question": "销售额是多少？",
                "messages": [],
            })
        return result

    def _assert_valid_state(self, result):
        """检查 classify 返回结构是否符合约定。"""
        is_valid, reason = _validate_classify_output(result)
        self.assertTrue(
            is_valid,
            f"classify 返回结构不合法：{reason}",
        )
        self.assertEqual(
            set(result.keys()),
            {
                "intent",
                "entities",
                "clarified_question",
                "applied_defaults",
            },
        )

    async def test_invalid_intent_triggers_fallback(self):
        """场景1：intent 不合法，应触发 fallback。"""
        output = '''
        {
            "intent": "unknown",
            "entities": {
                "time": null,
                "metric": "销售额",
                "dimension": null
            },
            "clarified_question": "查询销售额",
            "applied_defaults": []
        }
        '''

        result = await self._run_classify(output)
        self._assert_valid_state(result)

        # fallback 应根据原始问题重新分类
        self.assertEqual(result["intent"], "data_query")
        self.assertEqual(result["entities"]["metric"], "销售额")
        self.assertEqual(result["entities"]["time"], "最近30天")

    async def test_entities_wrong_type_triggers_fallback(self):
        """场景2：entities 类型错误，应触发 fallback。"""
        output = '''
        {
            "intent": "data_query",
            "entities": "销售额",
            "clarified_question": "查询销售额",
            "applied_defaults": []
        }
        '''

        result = await self._run_classify(output)
        self._assert_valid_state(result)

        self.assertEqual(result["intent"], "data_query")
        self.assertEqual(result["entities"]["metric"], "销售额")

    async def test_truncated_json_triggers_fallback(self):
        """场景3：JSON 截断，应触发 fallback。"""
        output = '''
        {
            "intent": "data_query",
            "entities": {
                "time": null,
                "metric": "销售额",
                "dimension": null
        '''

        result = await self._run_classify(output)
        self._assert_valid_state(result)

        self.assertEqual(result["intent"], "data_query")
        self.assertEqual(result["entities"]["time"], "最近30天")

    async def test_valid_output_does_not_trigger_fallback(self):
        """场景4：合法 JSON，应直接使用 LLM 结果。"""
        output = '''
        {
            "intent": "data_query",
            "entities": {
                "time": "最近30天",
                "metric": "销售额",
                "dimension": null
            },
            "clarified_question": "查询最近30天销售额",
            "applied_defaults": [
                "时间范围：沿用上一轮的默认最近30天"
            ]
        }
        '''

        result = await self._run_classify(output)
        self._assert_valid_state(result)

        # 确认保留的是 LLM 的结果，而不是 fallback 的结果
        self.assertEqual(
            result["applied_defaults"],
            ["时间范围：沿用上一轮的默认最近30天"],
        )
        self.assertEqual(
            result["clarified_question"],
            "查询最近30天销售额",
        )


    async def test_llm_exception_triggers_fallback(self):
        """场景5：LLM 调用异常，应触发 fallback。"""

        class ErrorLLM:
            async def ainvoke(self, messages):
                raise TimeoutError("模拟 LLM 请求超时")

        with patch(
            "nodes.classify.get_llm",
            return_value=ErrorLLM(),
        ):
            result = await classify({
                "question": "销售额是多少？",
                "messages": [],
            })

        self._assert_valid_state(result)
        self.assertEqual(result["intent"], "data_query")
        self.assertEqual(result["entities"]["metric"], "销售额")
        self.assertEqual(result["entities"]["time"], "最近30天")


if __name__ == "__main__":
    unittest.main()
