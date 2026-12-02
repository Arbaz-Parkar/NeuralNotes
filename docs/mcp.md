# NeuralNotes MCP server

NeuralNotes provides a local MCP server over stdio. It exposes two read-only,
workspace-scoped retrieval tools and uses the same helpers as the research
workflow.

## Start the server

From PowerShell, install the project dependencies and launch the server:

```powershell
Set-Location "C:\College Work\Projects\NeuralNotes"
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe -m neuralnotes.research.mcp_server
```

The server waits silently for an MCP host to communicate over stdin/stdout.
Keep that process running while the host is connected. Do not redirect or print
anything to stdout in a wrapper, because stdout carries the MCP protocol.

## Configure an MCP host

For a host that accepts an `mcpServers` JSON configuration, register the
project's virtual-environment interpreter and module. Replace the path if the
repository is in a different location:

```json
{
  "mcpServers": {
    "neuralnotes": {
      "command": "C:\\College Work\\Projects\\NeuralNotes\\.venv\\Scripts\\python.exe",
      "args": ["-m", "neuralnotes.research.mcp_server"],
      "env": {
        "NEURALNOTES_DATABASE_URL": "postgresql+psycopg://neuralnotes:neuralnotes-local@127.0.0.1:5432/neuralnotes"
      }
    }
  }
}
```

Start PostgreSQL before calling a tool. The server reads its database URL from
`NEURALNOTES_DATABASE_URL`; set that environment variable in the host
configuration so the connection does not depend on the host's working
directory or a `.env` file being loaded.

## Available tools

### `search_workspace_notes`

Arguments:

- `workspace_id`: workspace UUID, required for every call.
- `query`: non-empty search query.
- `top_k`: optional integer from 1 to 50; defaults to 5.

Returns ranked passages with their score and source coordinates, including the
chunk id, document id, page number, and character offsets.

### `read_workspace_passage`

Arguments:

- `workspace_id`: workspace UUID, required for every call.
- `chunk_id`: source chunk id.

Returns the passage and source coordinates when that chunk belongs to the
requested workspace. Returns `null` for a missing or out-of-workspace chunk.

Both tools are read-only. They do not generate answers, modify documents, or
allow a caller to search or read across workspaces. The workspace id is supplied
by the host on each call and is applied to the database query.
