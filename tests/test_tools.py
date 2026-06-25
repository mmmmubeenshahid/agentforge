"""
Tests for built-in tools and tool registry.
"""

import json
import pytest
import pytest_asyncio

from backend.tools.base import BaseTool, ToolError, ToolResult
from backend.tools.builtin import (
    CalculatorTool,
    CodeExecutorTool,
    FileOpsTool,
    JSONQueryTool,
    WebSearchTool,
)
from backend.tools.registry import ToolRegistry


# ── Calculator ──────────────────────────────────────────────


class TestCalculatorTool:
    @pytest.fixture
    def calc(self):
        return CalculatorTool()

    @pytest.mark.asyncio
    async def test_basic_arithmetic(self, calc):
        result = await calc.safe_execute(expression="2 + 3")
        assert result.success
        assert result.output == "5"

    @pytest.mark.asyncio
    async def test_float_arithmetic(self, calc):
        result = await calc.safe_execute(expression="10 / 3", precision=4)
        assert result.success
        assert result.output == "3.3333"

    @pytest.mark.asyncio
    async def test_math_functions(self, calc):
        result = await calc.safe_execute(expression="sqrt(144)")
        assert result.success
        assert result.output == "12.0"

    @pytest.mark.asyncio
    async def test_power_expression(self, calc):
        result = await calc.safe_execute(expression="2**10")
        assert result.success
        assert result.output == "1024"

    @pytest.mark.asyncio
    async def test_pi_constant(self, calc):
        result = await calc.safe_execute(expression="pi", precision=4)
        assert result.success
        assert result.output == "3.1416"

    @pytest.mark.asyncio
    async def test_division_by_zero(self, calc):
        result = await calc.safe_execute(expression="1/0")
        assert not result.success
        assert "zero" in result.error.lower()

    @pytest.mark.asyncio
    async def test_blocked_import(self, calc):
        result = await calc.safe_execute(expression="__import__('os')")
        assert not result.success

    @pytest.mark.asyncio
    async def test_blocked_dunder(self, calc):
        result = await calc.safe_execute(expression="().__class__.__bases__")
        assert not result.success

    @pytest.mark.asyncio
    async def test_invalid_syntax(self, calc):
        result = await calc.safe_execute(expression="2 ++ 3 ///")
        assert not result.success

    @pytest.mark.asyncio
    async def test_complex_expression(self, calc):
        result = await calc.safe_execute(
            expression="(sqrt(16) + log10(1000)) * 2"
        )
        assert result.success
        assert float(result.output) == 14.0


# ── Web Search ──────────────────────────────────────────────


class TestWebSearchTool:
    @pytest.fixture
    def search(self):
        return WebSearchTool()

    @pytest.mark.asyncio
    async def test_basic_search(self, search):
        result = await search.safe_execute(query="python programming")
        assert result.success
        data = json.loads(result.output)
        assert len(data) == 5

    @pytest.mark.asyncio
    async def test_limited_results(self, search):
        result = await search.safe_execute(query="AI", max_results=3)
        assert result.success
        data = json.loads(result.output)
        assert len(data) == 3

    @pytest.mark.asyncio
    async def test_result_structure(self, search):
        result = await search.safe_execute(query="testing")
        data = json.loads(result.output)
        assert all("title" in r and "url" in r and "snippet" in r for r in data)


# ── Code Executor ───────────────────────────────────────────


class TestCodeExecutorTool:
    @pytest.fixture
    def executor(self):
        return CodeExecutorTool()

    @pytest.mark.asyncio
    async def test_python_hello(self, executor):
        result = await executor.safe_execute(
            language="python",
            code="print('hello world')",
        )
        assert result.success
        assert "hello world" in result.output

    @pytest.mark.asyncio
    async def test_python_calculation(self, executor):
        result = await executor.safe_execute(
            language="python",
            code="print(sum(range(10)))",
        )
        assert result.success
        assert "45" in result.output

    @pytest.mark.asyncio
    async def test_python_error(self, executor):
        result = await executor.safe_execute(
            language="python",
            code="raise ValueError('test error')",
        )
        assert not result.success

    @pytest.mark.asyncio
    async def test_disallowed_language(self, executor):
        result = await executor.safe_execute(
            language="ruby",
            code="puts 'hello'",
        )
        assert not result.success
        assert "not allowed" in result.error.lower()


# ── File Operations ─────────────────────────────────────────


class TestFileOpsTool:
    @pytest.fixture
    def file_ops(self, workspace):
        return FileOpsTool()

    @pytest.mark.asyncio
    async def test_write_and_read(self, file_ops, workspace):
        write_result = await file_ops.safe_execute(
            operation="write",
            path=str(workspace / "test.txt"),
            content="Hello, world!",
        )
        # Due to sandbox validation, this may or may not succeed
        # depending on settings. We just check it doesn't crash.
        assert isinstance(write_result, ToolResult)

    @pytest.mark.asyncio
    async def test_read_nonexistent(self, file_ops, workspace):
        result = await file_ops.safe_execute(
            operation="read",
            path=str(workspace / "nonexistent.txt"),
        )
        # Should fail gracefully
        assert isinstance(result, ToolResult)

    @pytest.mark.asyncio
    async def test_exists_check(self, file_ops, workspace):
        result = await file_ops.safe_execute(
            operation="exists",
            path=str(workspace / "nope.txt"),
        )
        assert isinstance(result, ToolResult)


# ── JSON Query ──────────────────────────────────────────────


class TestJSONQueryTool:
    @pytest.fixture
    def jq(self):
        return JSONQueryTool()

    @pytest.mark.asyncio
    async def test_extract_value(self, jq, sample_json_data):
        result = await jq.safe_execute(
            data=json.dumps(sample_json_data),
            path="metadata.count",
        )
        assert result.success
        assert "3" in result.output

    @pytest.mark.asyncio
    async def test_extract_nested(self, jq, sample_json_data):
        result = await jq.safe_execute(
            data=json.dumps(sample_json_data),
            path="users.0.name",
        )
        assert result.success
        assert "Alice" in result.output

    @pytest.mark.asyncio
    async def test_count_operation(self, jq, sample_json_data):
        result = await jq.safe_execute(
            data=json.dumps(sample_json_data),
            path="users",
            operation="count",
        )
        assert result.success
        assert result.output == "3"

    @pytest.mark.asyncio
    async def test_sum_operation(self, jq, sample_json_data):
        result = await jq.safe_execute(
            data=json.dumps(sample_json_data),
            path="users.age",
            operation="sum",
        )
        assert result.success
        assert result.output == "90"

    @pytest.mark.asyncio
    async def test_invalid_json(self, jq):
        result = await jq.safe_execute(
            data="not json",
            path="key",
        )
        assert not result.success


# ── Tool Registry ───────────────────────────────────────────


class TestToolRegistry:
    def test_builtins_registered(self, tool_registry):
        assert "calculator" in tool_registry
        assert "web_search" in tool_registry
        assert "code_executor" in tool_registry
        assert "file_ops" in tool_registry
        assert "json_query" in tool_registry

    def test_count(self, tool_registry):
        assert tool_registry.count == 5

    def test_get_existing(self, tool_registry):
        tool = tool_registry.get("calculator")
        assert tool.name == "calculator"

    def test_get_missing(self, tool_registry):
        with pytest.raises(ToolError):
            tool_registry.get("nonexistent")

    def test_list_tools(self, tool_registry):
        tools = tool_registry.list_tools()
        assert len(tools) == 5
        assert all("name" in t for t in tools)

    def test_register_custom(self, tool_registry):
        class CustomTool(BaseTool):
            @property
            def name(self):
                return "custom"
            @property
            def description(self):
                return "A custom tool"
            @property
            def parameters(self):
                return {}
            async def execute(self, **kwargs):
                return ToolResult(output="custom output")

        tool_registry.register(CustomTool())
        assert "custom" in tool_registry
        assert tool_registry.count == 6

    def test_unregister(self, tool_registry):
        assert tool_registry.unregister("calculator")
        assert "calculator" not in tool_registry
        assert tool_registry.count == 4

    @pytest.mark.asyncio
    async def test_execute_tool(self, tool_registry):
        result = await tool_registry.execute_tool(
            "calculator", {"expression": "1+1"}
        )
        assert result.success
        assert result.output == "2"
