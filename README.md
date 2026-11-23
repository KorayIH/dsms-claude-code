# DSMS for Claude Code, read-only and without showing the token to Claude

A [Claude Code](https://code.claude.com) plugin that lets you query a
[DSMS](https://github.com/MI-FraunhoferIWM/dsms-python-sdk) instance (Dataspace Management System,
`*.materials-data.space`) in the chat: K-Types, K-Items, attachments, SPARQL over the knowledge graph and the
ontology terms.

Two design goals:

1. **The token is not shown to Claude in normal use.** It is not in the prompt, not in a config file of the project,
   not in the environment of Claude Code and not in the tool results. A small local MCP server reads it from a file
   in your home directory and only returns query results. This protects against accidental exposure. It is a hard
   boundary only together with the sandbox settings below (`denyRead` on the credentials folder and
   `allowUnsandboxedCommands: false`), see [How far does this protection go?](#how-far-does-this-protection-go)
2. **Read-only tools.** There are no tools to create, change or delete anything. SPARQL accepts only queries
   (`SELECT`, `ASK`, `CONSTRUCT`, `DESCRIBE`, checked with the rdflib SPARQL parser), and the only `POST` requests
   the server sends are the read-only search and SPARQL endpoints. Note that the token itself carries the full
   rights of your DSMS user: read-only applies to what this server sends, not to the token.

## How it works

```mermaid
flowchart LR
    U[You] -- question --> C[Claude Code]
    C -- "tool call, e.g. sparql(query)" --> S["MCP server dsms_mcp.py<br/>(local process)"]
    F[("~/.dsms/dsms.env<br/>host + token")] -- read at start --> S
    S -- "HTTPS + Bearer token" --> D[(DSMS instance)]
    D -- JSON --> S
    S -- "results only (no token)" --> C
```

Claude Code starts the MCP server as a child process (stdio). Claude sees the tool names, its own tool calls and the
results. The server builds the HTTP requests itself. Error messages pass on 401/403 and mask the token.

## Setup

### 1. Requirements

- Claude Code
- [uv](https://docs.astral.sh/uv/) on the `PATH` (`winget install astral-sh.uv`, `brew install uv` or
  `curl -LsSf https://astral.sh/uv/install.sh | sh`). uv fetches the Python packages of the server (`mcp`, `httpx`)
  on first start.
- Access to a DSMS instance (network access to the host and a token).

### 2. Put the credentials into a file, yourself

Create `~/.dsms/dsms.env` (Windows: `%USERPROFILE%\.dsms\dsms.env`) with an editor, not through Claude:

```
DSMS_HOST_URL=https://your-instance.materials-data.space/
DSMS_TOKEN=<token from the DSMS web interface>
```

You find the token in the DSMS web interface under your profile. It expires after some days, then you put the new
one into the same file. Another path can be set with the environment variable `DSMS_ENV` (the path, not the token).

Do not put the token into an environment variable of the shell you start Claude Code from, and not into the `env`
block of a Claude Code `settings.json`: processes started by Claude Code inherit that environment, so a plain `env`
in Claude's shell would show it. This is why the server reads only the file.

### 3. Install the plugin

In Claude Code:

```
/plugin marketplace add KorayIH/dsms-claude-code
/plugin install dsms-readonly@dsms-tools
```

Restart Claude Code and check with `/mcp` that the server `dsms` is connected. Update later with
`/plugin marketplace update dsms-tools`.

Without the plugin system you can register the server directly:

```
claude mcp add dsms --scope user -- uv run --quiet --script /path/to/dsms_mcp.py
```

### 4. Keep Claude's own tools away from the file

The MCP server is one way to the file. Claude Code also has its own file tools and a shell, both running as your OS
user. Text that Claude reads through the tools (a K-Item, an attachment) could even ask it to open the file.

**Recommended (macOS, Linux, WSL2): sandbox.** Put
[`examples/settings.sandbox.json`](examples/settings.sandbox.json) into your **user** settings
`~/.claude/settings.json`:

```json
{
  "permissions": {
    "deny": ["Read(~/.dsms/**)", "Edit(~/.dsms/**)"]
  },
  "sandbox": {
    "enabled": true,
    "allowUnsandboxedCommands": false,
    "filesystem": { "denyRead": ["~/.dsms"] }
  }
}
```

`denyRead` makes the OS block every shell command that tries to read the folder, including scripts.
`allowUnsandboxedCommands: false` removes the escape hatch: without it, Claude can rerun a blocked command outside
the sandbox, and then only a permission prompt stands in the way (none in auto or bypass mode). The MCP server is
started by Claude Code itself, not through the sandboxed shell, so it can still read the file. Details:
[Claude Code sandboxing](https://code.claude.com/docs/en/sandboxing).

**Native Windows (no sandbox): deny rules only.** Use [`examples/settings.user.json`](examples/settings.user.json)
in `%USERPROFILE%\.claude\settings.json`:

```json
{
  "permissions": {
    "deny": ["Read(~/.dsms/**)", "Edit(~/.dsms/**)"]
  }
}
```

Deny rules win over allow rules from any other settings file, so a project cannot loosen them. Check with
`/permissions`. For a team, put the same rules into managed settings. Without the sandbox this is protection
against accidents, not a boundary, see the table below.

If you set `DSMS_ENV` to another path, the deny rules and `denyRead` have to name that path instead of `~/.dsms`.

## How far does this protection go?

Be precise about what each layer does:

| Layer | Stops | Does not stop |
|---|---|---|
| Token only in `~/.dsms/dsms.env`, read by the MCP server | the token ever being part of the prompt, the project or the tool results (accidental exposure) | Claude deliberately opening the file, for example because text in a K-Item or attachment tells it to |
| `permissions.deny` `Read(~/.dsms/**)` | Claude's built-in Read, Edit, Write, Grep and Glob tools, `@` mentions, and the file commands Claude Code recognizes in Bash (`cat`, `head`, `sed`, redirections) | a command that reads the file without naming it, or a Python or Node script that opens the file itself ([docs](https://code.claude.com/docs/en/permissions#read-and-edit)) |
| Sandbox: `sandbox.filesystem.denyRead` plus `allowUnsandboxedCommands: false` | every shell command and script, enforced by the OS, without a way to rerun outside the sandbox | runs on macOS, Linux and WSL2 only, not on native Windows |
| Remote MCP server with its own scoped token | the token being on your machine at all | needs a server and an auth layer in front of it |

So "Claude never gets the token" holds only with the sandbox row (or a remote server). With the first two rows
alone, the accurate claim is "the token is not shown to Claude in normal use". The skill also tells Claude never to
read the credentials file, but an instruction is not a boundary.

Whatever the setup, the token carries the full rights of your DSMS user. The tools of this server are read-only;
anything else that gets hold of the token is not.

**Remote MCP server.** The same server can be run on a host that holds a service token and be reached over HTTP
(`claude mcp add --transport http ...`). Then put an authentication layer in front of it (Claude Code supports
OAuth and `headersHelper` for remote servers). This is not part of this repo.

## Scripts and notebooks with the Python SDK

When Claude writes scripts or Jupyter notebooks with the [dsms-sdk](https://pypi.org/project/dsms-sdk/), the same
idea applies: the script loads the credentials file inside its own process at run time, Claude only writes the code
and sees what it prints. The SDK stores the token as a pydantic `SecretStr`. See
[`examples/sdk_example.py`](examples/sdk_example.py):

```python
from pathlib import Path
from dsms import DSMS

dsms = DSMS(env=str(Path.home() / ".dsms" / "dsms.env"))
rows = dsms.sparql_interface.query("SELECT ?class (COUNT(?s) AS ?n) WHERE { ?s a ?class } GROUP BY ?class")
```

**This path does not have the same protection as the MCP server.** Be aware of two cases:

- With the sandbox and `denyRead` on `~/.dsms`, the script fails when Claude runs it from the shell, because it
  cannot read the credentials file. Run such scripts yourself, outside Claude Code.
- Without the sandbox, the script reads the token as your user. Since Claude writes the script, it could also print
  the token (for example `dsms.config.token.get_secret_value()`). `SecretStr` only prevents accidental printing.

Use the MCP tools when Claude itself should query the DSMS, and the SDK for scripts you review and run yourself.

## Tools

| Tool | Purpose |
|---|---|
| `list_ktypes` | which kinds of items exist |
| `read_ktype` | fields of a K-Type with widget, unit, term (IRI) and link target |
| `list_kitems` | items, optionally of one K-Type (pages through the whole instance, flag `complete`) |
| `search_kitems` | full-text search |
| `read_kitem` | all fields, links and attachments of an item |
| `read_attachment` | CSV and text directly, images and PDF saved to a temp folder |
| `sparql` | read-only SPARQL over the graph (`SELECT`, `ASK`, `CONSTRUCT`, `DESCRIBE`) |
| `search_terms` | terms of the loaded ontologies (`kind`: class, object_property, data_property, annotation_property, property, measurement_unit, all) |

The skill `dsms-query` tells Claude how to use them (check the structure first, SPARQL for evaluations, values with
unit and source item) and sets the rules: no personal data of people in the output, no DSMS data to external
services, never ask for the token.

Example questions:

- "Which K-Types are there?"
- "Show me all items of K-Type X with field Y above 100."
- "Which item classes have the most entries? Use SPARQL."

## Files

| File | Content |
|---|---|
| `.claude-plugin/marketplace.json` | marketplace `dsms-tools` with one plugin |
| `plugins/dsms-readonly/.mcp.json` | starts the MCP server with uv |
| `plugins/dsms-readonly/server/dsms_mcp.py` | the MCP server, read-only tools, single file with inline dependencies |
| `plugins/dsms-readonly/skills/dsms-query/SKILL.md` | instructions for Claude |
| `examples/dsms.env.example` | template for the credentials file |
| `examples/settings.user.json` | deny rules for Claude's file tools |
| `examples/settings.sandbox.json` | recommended: deny rules plus sandbox without escape hatch (macOS, Linux, WSL2) |
| `examples/sdk_example.py` | SDK script that loads the token in its own process (see the limits in the SDK section) |

## Disclaimer

Not an official product of the DSMS developers or of Anthropic. The REST endpoints used are those of the DSMS web
API as of 2026 and may change. MIT license.
