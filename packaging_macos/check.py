"""Exercise the packaged executable with an empty account and a real MCP client."""
import asyncio
import json
import os
from pathlib import Path
import subprocess
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def check():
    exe = Path(sys.argv[1]).resolve()
    home = Path(os.environ["MAILPILOT_HOME"])
    assert not (home/"gmail.enc").exists()
    subprocess.run([exe, "--ui-test"], check=True, timeout=35)
    subprocess.run([exe, "--diagnostics"], check=True, timeout=55)
    spec = json.loads((home/"configs"/"mcp.json").read_text())["mcpServers"]["mailpilot"]
    assert Path(spec["command"]).samefile(exe) and spec["args"] == ["stdio"]
    params = StdioServerParameters(**spec, env={"MAILPILOT_HOME": str(home)}, cwd=str(home))
    async with stdio_client(params) as pipes:
        async with ClientSession(*pipes) as client:
            await client.initialize()
            tools = (await client.list_tools()).tools
            assert len(tools) == 10
            result = await client.call_tool("mail_health", {})
            assert json.loads(result.content[0].text)["reason"] == "LOGIN_REQUIRED"
    print("Installed app passed storage, configuration, MCP and Tk checks.")


asyncio.run(asyncio.wait_for(check(), timeout=150))
