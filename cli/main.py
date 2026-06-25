"""
AgentForge CLI — manage and run agents from the terminal.

Commands:
  run      Run an agent with a task
  repl     Interactive agent REPL
  agents   List and manage agents
  tools    List available tools
  memory   Inspect agent memory
  serve    Start the API server
"""

from __future__ import annotations

import asyncio
import json
import sys
from typing import Optional

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.live import Live
from rich.text import Text
from rich.markdown import Markdown

app = typer.Typer(
    name="agentforge",
    help="Multi-agent orchestration framework CLI",
    add_completion=False,
)
console = Console()


# ── Async helper ────────────────────────────────────────────

def run_async(coro):
    """Run an async function from sync CLI context."""
    return asyncio.get_event_loop().run_until_complete(coro)


async def _get_db():
    from backend.database import get_database
    return await get_database()


async def _get_engine():
    from backend.agents.engine import get_engine
    return await get_engine()


# ── Run Command ─────────────────────────────────────────────

@app.command()
def run(
    agent: str = typer.Argument(..., help="Agent name or ID"),
    task: str = typer.Option(..., "--task", "-t", help="Task for the agent"),
    max_steps: int = typer.Option(None, "--max-steps", "-s", help="Max steps"),
    verbose: bool = typer.Option(False, "--verbose", "-v", help="Show all steps"),
):
    """Run an agent with a specific task."""

    async def _run():
        db = await _get_db()
        engine = await _get_engine()

        # Find agent by name or ID
        agents = await db.list_agents()
        agent_data = None
        for a in agents:
            if a["id"] == agent or a["name"].lower() == agent.lower():
                agent_data = a
                break

        if not agent_data:
            console.print(f"[red]Agent '{agent}' not found.[/red]")
            console.print("Available agents:")
            for a in agents:
                console.print(f"  - {a['name']} ({a['id']})")
            raise typer.Exit(1)

        console.print(
            Panel(
                f"[bold]{agent_data['name']}[/bold]\n"
                f"Provider: {agent_data['provider']} | "
                f"Tools: {', '.join(agent_data['tools']) or 'none'}",
                title="Agent",
                border_style="blue",
            )
        )
        console.print(f"\n[bold]Task:[/bold] {task}\n")

        # Create run
        run_data = await db.create_run(agent_id=agent_data["id"], task=task)
        run_id = run_data["id"]
        step_num = 0

        console.print("[dim]Running...[/dim]\n")

        async for event in engine.execute_stream(
            run_id=run_id,
            agent_id=agent_data["id"],
            task=task,
            system_prompt=agent_data["system_prompt"],
            provider_name=agent_data["provider"],
            model=agent_data["model"],
            tool_names=agent_data["tools"],
            max_steps=max_steps or agent_data["max_steps"],
            temperature=agent_data["temperature"],
        ):
            step_num += 1

            if event.step_type == "thought" and verbose:
                console.print(f"[dim]💭 Step {step_num}:[/dim] {event.content[:300]}")

            elif event.step_type == "tool_call":
                console.print(
                    f"[cyan]🔧 Tool:[/cyan] {event.tool_name} "
                    f"[dim]{json.dumps(event.tool_input or {})[:100]}[/dim]"
                )

            elif event.step_type == "tool_result":
                status = "[green]✓[/green]" if event.content and not event.content.startswith("Error") else "[red]✗[/red]"
                output = event.content[:200]
                if len(event.content) > 200:
                    output += "..."
                console.print(f"  {status} {output}")

            elif event.step_type == "final_answer":
                console.print()
                console.print(Panel(
                    Markdown(event.content),
                    title="Result",
                    border_style="green",
                ))

            elif event.step_type == "error":
                console.print(f"\n[red]❌ Error:[/red] {event.content}")

        # Summary
        run_result = await db.get_run(run_id)
        if run_result:
            console.print(
                f"\n[dim]Completed in {run_result.get('duration_ms', 0)}ms | "
                f"{run_result.get('total_steps', 0)} steps | "
                f"{run_result.get('total_tokens', 0)} tokens[/dim]"
            )

    run_async(_run())


# ── REPL Command ────────────────────────────────────────────

@app.command()
def repl(
    agent: str = typer.Argument(..., help="Agent name or ID"),
):
    """Interactive agent REPL — type tasks and see results."""

    async def _repl():
        db = await _get_db()
        engine = await _get_engine()

        agents = await db.list_agents()
        agent_data = None
        for a in agents:
            if a["id"] == agent or a["name"].lower() == agent.lower():
                agent_data = a
                break

        if not agent_data:
            console.print(f"[red]Agent '{agent}' not found.[/red]")
            raise typer.Exit(1)

        console.print(
            Panel(
                f"[bold]{agent_data['name']}[/bold] — Interactive Mode\n"
                f"Type a task and press Enter. Type 'exit' or 'quit' to leave.",
                border_style="blue",
            )
        )

        while True:
            try:
                task = console.input("\n[bold cyan]>>> [/bold cyan]").strip()
            except (EOFError, KeyboardInterrupt):
                break

            if not task:
                continue
            if task.lower() in ("exit", "quit", "q"):
                break

            run_data = await db.create_run(agent_id=agent_data["id"], task=task)

            async for event in engine.execute_stream(
                run_id=run_data["id"],
                agent_id=agent_data["id"],
                task=task,
                system_prompt=agent_data["system_prompt"],
                provider_name=agent_data["provider"],
                model=agent_data["model"],
                tool_names=agent_data["tools"],
                max_steps=agent_data["max_steps"],
                temperature=agent_data["temperature"],
            ):
                if event.step_type == "tool_call":
                    console.print(f"  [cyan]🔧 {event.tool_name}[/cyan]")
                elif event.step_type == "final_answer":
                    console.print(f"\n{event.content}")
                elif event.step_type == "error":
                    console.print(f"  [red]❌ {event.content}[/red]")

        console.print("\n[dim]Goodbye![/dim]")

    run_async(_repl())


# ── Agents Commands ─────────────────────────────────────────

agents_app = typer.Typer(help="Manage agents")
app.add_typer(agents_app, name="agents")


@agents_app.command("list")
def agents_list():
    """List all configured agents."""

    async def _list():
        db = await _get_db()
        agents = await db.list_agents()

        if not agents:
            console.print("[dim]No agents configured.[/dim]")
            return

        table = Table(title="Agents", border_style="blue")
        table.add_column("ID", style="dim")
        table.add_column("Name", style="bold")
        table.add_column("Provider")
        table.add_column("Model")
        table.add_column("Tools")
        table.add_column("Max Steps", justify="right")

        for a in agents:
            table.add_row(
                a["id"],
                a["name"],
                a["provider"],
                a["model"] or "default",
                ", ".join(a["tools"]) or "—",
                str(a["max_steps"]),
            )

        console.print(table)

    run_async(_list())


@agents_app.command("show")
def agents_show(agent_id: str = typer.Argument(..., help="Agent ID")):
    """Show agent details."""

    async def _show():
        db = await _get_db()
        agent = await db.get_agent(agent_id)
        if not agent:
            console.print(f"[red]Agent '{agent_id}' not found.[/red]")
            raise typer.Exit(1)

        console.print(Panel(
            f"[bold]{agent['name']}[/bold]\n\n"
            f"ID: {agent['id']}\n"
            f"Provider: {agent['provider']}\n"
            f"Model: {agent['model'] or 'default'}\n"
            f"Tools: {', '.join(agent['tools']) or 'none'}\n"
            f"Max Steps: {agent['max_steps']}\n"
            f"Temperature: {agent['temperature']}\n\n"
            f"[dim]System Prompt:[/dim]\n{agent['system_prompt'][:500]}",
            title="Agent Details",
            border_style="blue",
        ))

    run_async(_show())


@agents_app.command("delete")
def agents_delete(
    agent_id: str = typer.Argument(..., help="Agent ID"),
    force: bool = typer.Option(False, "--force", "-f"),
):
    """Delete an agent."""

    async def _delete():
        db = await _get_db()
        agent = await db.get_agent(agent_id)
        if not agent:
            console.print(f"[red]Agent '{agent_id}' not found.[/red]")
            raise typer.Exit(1)

        if not force:
            confirm = typer.confirm(f"Delete agent '{agent['name']}'?")
            if not confirm:
                raise typer.Abort()

        await db.delete_agent(agent_id)
        console.print(f"[green]Deleted agent '{agent['name']}'.[/green]")

    run_async(_delete())


# ── Tools Commands ──────────────────────────────────────────

tools_app = typer.Typer(help="Manage tools")
app.add_typer(tools_app, name="tools")


@tools_app.command("list")
def tools_list():
    """List all available tools."""
    from backend.tools.registry import get_tool_registry

    registry = get_tool_registry()
    tools = registry.list_tools()

    table = Table(title="Available Tools", border_style="cyan")
    table.add_column("Name", style="bold cyan")
    table.add_column("Category")
    table.add_column("Description")

    for t in tools:
        desc = t["description"][:80]
        if len(t["description"]) > 80:
            desc += "..."
        table.add_row(t["name"], t["category"], desc)

    console.print(table)


@tools_app.command("test")
def tools_test(
    tool_name: str = typer.Argument(..., help="Tool name"),
    args: str = typer.Option("{}", "--args", "-a", help="JSON arguments"),
):
    """Test a tool with given arguments."""

    async def _test():
        from backend.tools.registry import get_tool_registry

        registry = get_tool_registry()
        try:
            parsed = json.loads(args)
        except json.JSONDecodeError:
            console.print("[red]Invalid JSON arguments.[/red]")
            raise typer.Exit(1)

        try:
            result = await registry.execute_tool(tool_name, parsed)
            status = "[green]✓ Success[/green]" if result.success else "[red]✗ Failed[/red]"
            console.print(f"\n{status}")
            if result.output:
                console.print(Panel(result.output[:2000], title="Output"))
            if result.error:
                console.print(f"[red]Error: {result.error}[/red]")
            if result.metadata.get("duration_ms"):
                console.print(f"[dim]{result.metadata['duration_ms']}ms[/dim]")
        except Exception as e:
            console.print(f"[red]Error: {e}[/red]")

    run_async(_test())


# ── Memory Commands ─────────────────────────────────────────

memory_app = typer.Typer(help="Inspect agent memory")
app.add_typer(memory_app, name="memory")


@memory_app.command("show")
def memory_show(
    agent_id: str = typer.Argument(..., help="Agent ID"),
    limit: int = typer.Option(20, "--limit", "-n"),
):
    """Show memory entries for an agent."""

    async def _show():
        db = await _get_db()
        entries = await db.get_memories(agent_id, limit=limit)
        count = await db.count_memories(agent_id)

        if not entries:
            console.print("[dim]No memories stored.[/dim]")
            return

        console.print(f"[dim]Showing {len(entries)} of {count} entries[/dim]\n")

        for entry in entries:
            color = {"conversation": "magenta", "knowledge": "cyan"}.get(
                entry["entry_type"], "white"
            )
            console.print(
                f"[{color}][{entry['entry_type']}][/{color}] "
                f"{entry['content'][:150]}"
            )

    run_async(_show())


@memory_app.command("clear")
def memory_clear(
    agent_id: str = typer.Argument(..., help="Agent ID"),
    force: bool = typer.Option(False, "--force", "-f"),
):
    """Clear all memories for an agent."""

    async def _clear():
        db = await _get_db()
        if not force:
            count = await db.count_memories(agent_id)
            confirm = typer.confirm(f"Clear {count} memory entries?")
            if not confirm:
                raise typer.Abort()

        cleared = await db.clear_memories(agent_id)
        console.print(f"[green]Cleared {cleared} entries.[/green]")

    run_async(_clear())


# ── Serve Command ───────────────────────────────────────────

@app.command()
def serve(
    host: str = typer.Option("0.0.0.0", "--host", "-h"),
    port: int = typer.Option(8000, "--port", "-p"),
    reload: bool = typer.Option(False, "--reload", "-r"),
):
    """Start the AgentForge API server."""
    import uvicorn

    console.print(
        Panel(
            f"Starting AgentForge server on [bold]{host}:{port}[/bold]",
            border_style="green",
        )
    )
    uvicorn.run(
        "backend.main:app",
        host=host,
        port=port,
        reload=reload,
        log_level="info",
    )


# ── Stats Command ───────────────────────────────────────────

@app.command()
def stats():
    """Show system statistics."""

    async def _stats():
        db = await _get_db()
        s = await db.get_stats()

        console.print(Panel(
            f"Agents: [bold]{s['total_agents']}[/bold]\n"
            f"Total Runs: [bold]{s['total_runs']}[/bold]\n"
            f"Tokens Used: [bold]{s['total_tokens']:,}[/bold]\n"
            f"Estimated Cost: [bold]${s['total_cost']:.4f}[/bold]\n\n"
            f"Runs by Status:\n" +
            "\n".join(f"  {k}: {v}" for k, v in s.get("runs_by_status", {}).items()),
            title="AgentForge Stats",
            border_style="green",
        ))

    run_async(_stats())


if __name__ == "__main__":
    app()
