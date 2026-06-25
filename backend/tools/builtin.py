"""
Built-in tool implementations for AgentForge.

Provides calculator, web search, code executor, file operations,
and JSON query tools out of the box.
"""

from __future__ import annotations

import asyncio
import json
import logging
import math
import os
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from backend.config import get_settings
from backend.tools.base import BaseTool, ToolError, ToolResult

logger = logging.getLogger(__name__)


# ── Calculator Tool ─────────────────────────────────────────


class CalculatorTool(BaseTool):
    """Safe mathematical expression evaluator."""

    @property
    def name(self) -> str:
        return "calculator"

    @property
    def description(self) -> str:
        return (
            "Evaluate mathematical expressions safely. Supports arithmetic, "
            "trigonometry, logarithms, exponents, and common math functions. "
            "Use this for any numerical computation."
        )

    @property
    def parameters(self) -> dict[str, Any]:
        return {
            "expression": {
                "type": "string",
                "description": "Mathematical expression to evaluate (e.g., '2**10 + sqrt(144)')",
            },
            "precision": {
                "type": "integer",
                "description": "Decimal places for rounding (default: 6)",
            },
        }

    @property
    def required_params(self) -> list[str]:
        return ["expression"]

    @property
    def category(self) -> str:
        return "computation"

    # Allowed names in eval scope
    SAFE_NAMES: dict[str, Any] = {
        "abs": abs,
        "round": round,
        "min": min,
        "max": max,
        "sum": sum,
        "len": len,
        "int": int,
        "float": float,
        "pow": pow,
        # math module functions
        "sqrt": math.sqrt,
        "log": math.log,
        "log2": math.log2,
        "log10": math.log10,
        "exp": math.exp,
        "sin": math.sin,
        "cos": math.cos,
        "tan": math.tan,
        "asin": math.asin,
        "acos": math.acos,
        "atan": math.atan,
        "atan2": math.atan2,
        "ceil": math.ceil,
        "floor": math.floor,
        "factorial": math.factorial,
        "gcd": math.gcd,
        "degrees": math.degrees,
        "radians": math.radians,
        "pi": math.pi,
        "e": math.e,
        "tau": math.tau,
        "inf": math.inf,
    }

    # Patterns that should be blocked
    BLOCKED_PATTERNS = [
        r"__",          # dunder access
        r"import",      # imports
        r"exec",        # code execution
        r"eval",        # nested eval
        r"compile",     # code compilation
        r"open",        # file access
        r"os\.",        # os module
        r"sys\.",       # sys module
        r"subprocess",  # subprocess
        r"getattr",     # attribute access
        r"setattr",     # attribute setting
        r"delattr",     # attribute deletion
        r"globals",     # global scope
        r"locals",      # local scope
        r"dir\(",       # directory listing
        r"type\(",      # type inspection
        r"class",       # class definition
        r"lambda",      # lambda functions
    ]

    async def execute(self, **kwargs) -> ToolResult:
        expression = kwargs["expression"].strip()
        precision = kwargs.get("precision", 6)

        # Security validation
        for pattern in self.BLOCKED_PATTERNS:
            if re.search(pattern, expression, re.IGNORECASE):
                return ToolResult(
                    output="",
                    success=False,
                    error=f"Expression contains blocked pattern: {pattern}",
                )

        try:
            result = eval(expression, {"__builtins__": {}}, self.SAFE_NAMES)

            if isinstance(result, float):
                if math.isnan(result):
                    return ToolResult(output="NaN (undefined result)")
                if math.isinf(result):
                    return ToolResult(output="Infinity")
                result = round(result, precision)

            return ToolResult(
                output=str(result),
                metadata={"expression": expression, "type": type(result).__name__},
            )
        except ZeroDivisionError:
            return ToolResult(output="", success=False, error="Division by zero")
        except (ValueError, TypeError) as e:
            return ToolResult(output="", success=False, error=f"Math error: {e}")
        except SyntaxError:
            return ToolResult(output="", success=False, error="Invalid expression syntax")
        except Exception as e:
            return ToolResult(output="", success=False, error=f"Evaluation error: {e}")


# ── Web Search Tool ─────────────────────────────────────────


class WebSearchTool(BaseTool):
    """Simulated web search (returns mock results for development)."""

    @property
    def name(self) -> str:
        return "web_search"

    @property
    def description(self) -> str:
        return (
            "Search the web for current information. Returns a list of relevant "
            "results with titles, snippets, and URLs. Use for researching topics, "
            "finding recent information, or fact-checking."
        )

    @property
    def parameters(self) -> dict[str, Any]:
        return {
            "query": {
                "type": "string",
                "description": "Search query string",
            },
            "max_results": {
                "type": "integer",
                "description": "Maximum number of results to return (default: 5)",
            },
        }

    @property
    def required_params(self) -> list[str]:
        return ["query"]

    @property
    def category(self) -> str:
        return "research"

    # Mock search result templates
    MOCK_RESULTS = [
        {
            "title": "Introduction to {topic}",
            "url": "https://example.com/intro-{slug}",
            "snippet": "A comprehensive guide covering the fundamentals of {topic}, "
                       "including key concepts, best practices, and real-world applications.",
        },
        {
            "title": "{topic} - Wikipedia",
            "url": "https://en.wikipedia.org/wiki/{slug}",
            "snippet": "{topic} refers to a broad category of techniques and methodologies "
                       "that have evolved significantly over the past decade.",
        },
        {
            "title": "Latest Research on {topic} (2024)",
            "url": "https://arxiv.org/papers/{slug}-2024",
            "snippet": "Recent advances in {topic} have shown promising results, "
                       "with several breakthroughs reported in leading conferences.",
        },
        {
            "title": "Best Practices for {topic} | Tech Blog",
            "url": "https://techblog.example.com/{slug}-best-practices",
            "snippet": "Industry experts share their top recommendations for working "
                       "with {topic}, drawing from years of practical experience.",
        },
        {
            "title": "{topic} Tutorial - Getting Started",
            "url": "https://docs.example.com/tutorials/{slug}",
            "snippet": "Step-by-step tutorial for beginners looking to understand "
                       "and implement {topic} in their projects.",
        },
    ]

    async def execute(self, **kwargs) -> ToolResult:
        query = kwargs["query"]
        max_results = min(kwargs.get("max_results", 5), 10)

        # In production, this would call a real search API
        slug = re.sub(r"[^a-z0-9]+", "-", query.lower()).strip("-")
        topic = query.title()

        results = []
        for template in self.MOCK_RESULTS[:max_results]:
            results.append({
                "title": template["title"].format(topic=topic),
                "url": template["url"].format(slug=slug),
                "snippet": template["snippet"].format(topic=topic),
            })

        output = json.dumps(results, indent=2)
        return ToolResult(
            output=output,
            metadata={"query": query, "num_results": len(results)},
        )


# ── Code Executor Tool ──────────────────────────────────────


class CodeExecutorTool(BaseTool):
    """Execute code snippets in a sandboxed subprocess."""

    @property
    def name(self) -> str:
        return "code_executor"

    @property
    def description(self) -> str:
        return (
            "Execute code in Python, JavaScript, or Bash. The code runs in an "
            "isolated subprocess with a timeout. Use for data processing, "
            "calculations, or testing code snippets. Returns stdout/stderr."
        )

    @property
    def parameters(self) -> dict[str, Any]:
        return {
            "language": {
                "type": "string",
                "description": "Programming language (python, javascript, bash)",
                "enum": ["python", "javascript", "bash"],
            },
            "code": {
                "type": "string",
                "description": "Code to execute",
            },
        }

    @property
    def required_params(self) -> list[str]:
        return ["language", "code"]

    @property
    def category(self) -> str:
        return "computation"

    LANGUAGE_COMMANDS = {
        "python": ["python3", "-c"],
        "javascript": ["node", "-e"],
        "bash": ["bash", "-c"],
    }

    async def execute(self, **kwargs) -> ToolResult:
        language = kwargs["language"]
        code = kwargs["code"]

        settings = get_settings()
        timeout = settings.tools.code_executor.timeout
        max_output = settings.tools.code_executor.max_output_length
        allowed = settings.tools.code_executor.allowed_languages

        if language not in allowed:
            return ToolResult(
                output="",
                success=False,
                error=f"Language '{language}' not allowed. Allowed: {allowed}",
            )

        cmd_prefix = self.LANGUAGE_COMMANDS.get(language)
        if not cmd_prefix:
            return ToolResult(
                output="",
                success=False,
                error=f"Unsupported language: {language}",
            )

        try:
            proc = await asyncio.create_subprocess_exec(
                *cmd_prefix, code,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
            )

            try:
                stdout, stderr = await asyncio.wait_for(
                    proc.communicate(), timeout=timeout
                )
            except asyncio.TimeoutError:
                proc.kill()
                await proc.communicate()
                return ToolResult(
                    output="",
                    success=False,
                    error=f"Execution timed out after {timeout}s",
                )

            stdout_str = stdout.decode("utf-8", errors="replace")[:max_output]
            stderr_str = stderr.decode("utf-8", errors="replace")[:max_output]

            if proc.returncode != 0:
                return ToolResult(
                    output=stdout_str,
                    success=False,
                    error=stderr_str or f"Process exited with code {proc.returncode}",
                    metadata={
                        "language": language,
                        "exit_code": proc.returncode,
                    },
                )

            combined = stdout_str
            if stderr_str:
                combined += f"\n--- stderr ---\n{stderr_str}"

            return ToolResult(
                output=combined,
                metadata={
                    "language": language,
                    "exit_code": 0,
                    "stdout_length": len(stdout_str),
                },
            )

        except FileNotFoundError:
            return ToolResult(
                output="",
                success=False,
                error=f"Runtime for '{language}' not found on this system",
            )
        except Exception as e:
            return ToolResult(
                output="",
                success=False,
                error=f"Execution error: {e}",
            )


# ── File Operations Tool ────────────────────────────────────


class FileOpsTool(BaseTool):
    """Read and write files within a sandboxed workspace directory."""

    @property
    def name(self) -> str:
        return "file_ops"

    @property
    def description(self) -> str:
        return (
            "Read, write, list, and delete files in the workspace directory. "
            "All paths are relative to the sandbox. Use for saving results, "
            "reading input data, or managing intermediate files."
        )

    @property
    def parameters(self) -> dict[str, Any]:
        return {
            "operation": {
                "type": "string",
                "description": "Operation to perform",
                "enum": ["read", "write", "append", "list", "delete", "exists"],
            },
            "path": {
                "type": "string",
                "description": "File path relative to workspace",
            },
            "content": {
                "type": "string",
                "description": "Content to write (for write/append operations)",
            },
        }

    @property
    def required_params(self) -> list[str]:
        return ["operation", "path"]

    @property
    def category(self) -> str:
        return "filesystem"

    async def execute(self, **kwargs) -> ToolResult:
        operation = kwargs["operation"]
        rel_path = kwargs["path"]
        content = kwargs.get("content", "")

        settings = get_settings()
        sandbox = Path(settings.tools.file_ops.sandbox_dir).resolve()
        max_size = settings.tools.file_ops.max_file_size_mb * 1024 * 1024

        # Ensure sandbox exists
        sandbox.mkdir(parents=True, exist_ok=True)

        # Resolve and validate path stays within sandbox
        target = (sandbox / rel_path).resolve()
        if not str(target).startswith(str(sandbox)):
            return ToolResult(
                output="",
                success=False,
                error="Path traversal detected — access denied",
            )

        try:
            if operation == "read":
                return await self._read(target, max_size)
            elif operation == "write":
                return await self._write(target, content, max_size)
            elif operation == "append":
                return await self._append(target, content, max_size)
            elif operation == "list":
                return await self._list(target, sandbox)
            elif operation == "delete":
                return await self._delete(target)
            elif operation == "exists":
                return ToolResult(output=str(target.exists()))
            else:
                return ToolResult(
                    output="",
                    success=False,
                    error=f"Unknown operation: {operation}",
                )
        except PermissionError:
            return ToolResult(output="", success=False, error="Permission denied")
        except Exception as e:
            return ToolResult(output="", success=False, error=str(e))

    async def _read(self, path: Path, max_size: int) -> ToolResult:
        if not path.exists():
            return ToolResult(output="", success=False, error="File not found")
        if path.stat().st_size > max_size:
            return ToolResult(output="", success=False, error="File exceeds size limit")
        content = path.read_text(encoding="utf-8", errors="replace")
        return ToolResult(
            output=content,
            metadata={"path": str(path.name), "size": len(content)},
        )

    async def _write(self, path: Path, content: str, max_size: int) -> ToolResult:
        if len(content.encode("utf-8")) > max_size:
            return ToolResult(output="", success=False, error="Content exceeds size limit")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return ToolResult(
            output=f"Written {len(content)} chars to {path.name}",
            metadata={"path": str(path.name), "size": len(content)},
        )

    async def _append(self, path: Path, content: str, max_size: int) -> ToolResult:
        existing = path.read_text() if path.exists() else ""
        total = len((existing + content).encode("utf-8"))
        if total > max_size:
            return ToolResult(output="", success=False, error="File would exceed size limit")
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write(content)
        return ToolResult(
            output=f"Appended {len(content)} chars to {path.name}",
            metadata={"path": str(path.name)},
        )

    async def _list(self, path: Path, sandbox: Path) -> ToolResult:
        target = path if path.is_dir() else sandbox
        entries = []
        for item in sorted(target.iterdir()):
            kind = "dir" if item.is_dir() else "file"
            size = item.stat().st_size if item.is_file() else 0
            entries.append({
                "name": item.name,
                "type": kind,
                "size": size,
            })
        return ToolResult(
            output=json.dumps(entries, indent=2),
            metadata={"count": len(entries)},
        )

    async def _delete(self, path: Path) -> ToolResult:
        if not path.exists():
            return ToolResult(output="", success=False, error="File not found")
        path.unlink()
        return ToolResult(output=f"Deleted {path.name}")


# ── JSON Query Tool ──────────────────────────────────────────


class JSONQueryTool(BaseTool):
    """Query and transform JSON data using dot-notation paths."""

    @property
    def name(self) -> str:
        return "json_query"

    @property
    def description(self) -> str:
        return (
            "Query JSON data using dot-notation paths. Supports extracting "
            "nested values, filtering arrays, counting items, and basic "
            "aggregations (sum, avg, min, max). Pass JSON data directly "
            "or reference a key from the conversation context."
        )

    @property
    def parameters(self) -> dict[str, Any]:
        return {
            "data": {
                "type": "string",
                "description": "JSON string to query",
            },
            "path": {
                "type": "string",
                "description": "Dot-notation path (e.g., 'users.0.name', 'items.*.price')",
            },
            "operation": {
                "type": "string",
                "description": "Aggregation operation (extract, count, sum, avg, min, max)",
                "enum": ["extract", "count", "sum", "avg", "min", "max"],
            },
        }

    @property
    def required_params(self) -> list[str]:
        return ["data", "path"]

    @property
    def category(self) -> str:
        return "data"

    async def execute(self, **kwargs) -> ToolResult:
        raw_data = kwargs["data"]
        path = kwargs["path"]
        operation = kwargs.get("operation", "extract")

        try:
            data = json.loads(raw_data) if isinstance(raw_data, str) else raw_data
        except json.JSONDecodeError as e:
            return ToolResult(output="", success=False, error=f"Invalid JSON: {e}")

        try:
            result = self._traverse(data, path)

            if operation == "extract":
                output = json.dumps(result, indent=2, default=str)
            elif operation == "count":
                output = str(len(result) if isinstance(result, list) else 1)
            elif operation in ("sum", "avg", "min", "max"):
                output = str(self._aggregate(result, operation))
            else:
                output = json.dumps(result, indent=2, default=str)

            return ToolResult(
                output=output,
                metadata={"path": path, "operation": operation},
            )
        except (KeyError, IndexError, TypeError) as e:
            return ToolResult(
                output="",
                success=False,
                error=f"Path traversal error at '{path}': {e}",
            )

    def _traverse(self, data: Any, path: str) -> Any:
        """Navigate JSON using dot-notation with wildcard support."""
        parts = path.split(".")
        current = data

        for part in parts:
            if part == "*":
                if not isinstance(current, list):
                    raise TypeError(f"Wildcard '*' used on non-list: {type(current)}")
                # Continue traversal not needed if last part
                continue
            elif part == "*" and isinstance(current, list):
                # Handled in next iteration
                pass
            elif isinstance(current, list):
                if part == "*":
                    remaining = ".".join(parts[parts.index(part) + 1:])
                    if remaining:
                        return [self._traverse(item, remaining) for item in current]
                    return current
                else:
                    try:
                        idx = int(part)
                        current = current[idx]
                    except ValueError:
                        # Apply to all items
                        current = [item.get(part) if isinstance(item, dict) else None
                                   for item in current]
            elif isinstance(current, dict):
                current = current[part]
            else:
                raise TypeError(f"Cannot traverse into {type(current)} with key '{part}'")

        return current

    def _aggregate(self, data: Any, operation: str) -> float:
        """Apply aggregation to numeric data."""
        if isinstance(data, list):
            nums = [x for x in data if isinstance(x, (int, float))]
        elif isinstance(data, (int, float)):
            nums = [data]
        else:
            raise TypeError(f"Cannot aggregate non-numeric data: {type(data)}")

        if not nums:
            raise ValueError("No numeric values to aggregate")

        ops = {
            "sum": sum,
            "min": min,
            "max": max,
            "avg": lambda x: sum(x) / len(x),
        }

        fn = ops.get(operation)
        if fn is None:
            raise ValueError(f"Unknown aggregation: {operation}")

        result = fn(nums)
        return round(result, 6) if isinstance(result, float) else result
