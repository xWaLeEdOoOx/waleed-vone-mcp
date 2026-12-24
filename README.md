# waleed-vone-mcp

**Language:** English | [العربية](README-AR.md)

A lean **Model Context Protocol (MCP)** server that gives AI assistants
read-only access to monitoring and reporting data from a **Veeam ONE** server
through its native REST API. No containers, no secrets in code.

Companion project: [waleed-vbr-mcp](https://github.com/xWaLeEdOoOx/waleed-vbr-mcp)
(covers Veeam Backup & Replication jobs and sessions).

## Why

Veeam ONE 13 ships an official REST API reference, but most community tooling
around it is thin. This server is ~250 lines of dependency-light Python that
talks directly to the documented API (`https://<one-server>:1239/api/v2.4/...`,
Bearer auth via `POST /api/token`), so you own the whole surface and can audit
every line before it touches your monitoring infrastructure.

## Tools

| Tool | Backing endpoint | Purpose |
|---|---|---|
| `vone_connection_test` | `/alarms/triggeredAlarms?Limit=1` | Verify connectivity + credentials (works for any role) |
| `vone_triggered_alarms` | `/alarms/triggeredAlarms` | Currently triggered alarms with severity, object, repeats |
| `vone_data_collection_status` | `/dataCollection/status` | Whether monitoring data collection is running |
| `vone_vm_backup_jobs` | `/vbrJobs/vmBackupJobs` | VM backup jobs as monitored by Veeam ONE |
| `vone_vsphere_vms` | `/vSphere/vms` | VMs monitored in vSphere infrastructure |
| `vone_license_usage` | `/license/currentUsage` | License usage (**Administrator role required**) |
| `vone_business_categories` | `/businessview/categories` | Business View categories (SLA tiers, departments) |
| `vone_business_group` | `/businessview/groups/{id}` | Membership of one Business View group |
| `vone_vsphere_hosts` | `/vSphere/hosts` | ESXi hosts with state and sensors |
| `vone_vsphere_datastores` | `/vSphere/datastores` | Datastore capacity/health |
| `vone_vsphere_host_clusters` | `/vSphere/hostClusters` | Host clusters |
| `vone_object_relations` | `/vSphere/objectRelations/{id}` | Dependency tracing for root-cause analysis |
| `vone_vbr_backup_servers` | `/vbr/backupServers` | Monitored VBR servers |
| `vone_vbr_repositories` | `/vbr/repositories` | Repositories across the estate |
| `vone_vbr_proxies` | `/vbr/backupProxies` | Backup proxies |
| `vone_protected_vms` | `/protectedData/virtualMachines` | Per-VM backup protection status |
| `vone_vm_backups` | `/protectedData/virtualMachines/backups` | Per-VM backup history |
| `vone_cloud_vms` | `/publicCloud/cloudVms` | Public-cloud VMs (Azure/AWS) |
| `vone_cloud_file_shares` | `/publicCloud/cloudFileShares` | Public-cloud file shares |
| `vone_cloud_databases` | `/publicCloud/cloudDatabases` | Public-cloud databases |

All tools are **read-only** by design. A `Veeam ONE Read-Only User` role covers
everything except `vone_license_usage`.

> Note: the `About` and `Licensing` API tags are restricted to the
> Veeam ONE Administrator role, which is why the connection test probes the
> alarms collection instead.

## Setup

```bash
git clone https://github.com/xWaLeEdOoOx/waleed-vone-mcp.git
cd waleed-vone-mcp
python3 -m venv .venv && source .venv/bin/activate
pip install -e .
cp .env.example .env   # then edit: host, user, password
```

Prerequisites on the Veeam ONE side:

1. Web Services component installed with the REST API enabled (port 1239 by default).
2. A Veeam ONE account — `Veeam ONE Read-Only User` is enough for all tools
   except `vone_license_usage`. Use a **dedicated** account: Veeam ONE warns
   that simultaneous sessions under the same credentials can interfere.
3. Firewall allowing the MCP host to reach TCP 1239.
4. If the server uses a self-signed certificate, set `VONE_VERIFY_TLS=false`
   (or better, install a trusted certificate).

### Choosing the API version

Set `VONE_API_VERSION` to match your Veeam ONE version:

| Veeam ONE | API version |
|---|---|
| 13.2+ | 2.4 |
| 13.1 | 2.3 |
| 13.0 | 2.2 |

If unsure, start with the version matching your release; a mismatch returns
`UnsupportedApiVersion` (400) and the server will tell you what it supports.

## MCP client configuration (stdio)

```json
{
  "mcpServers": {
    "veone": {
      "command": "/path/to/waleed-vone-mcp/.venv/bin/vone-mcp",
      "env": {
        "VONE_HOST": "one-srv.example.com",
        "VONE_PORT": "1239",
        "VONE_USER": "vone-ro",
        "VONE_PASSWORD": "***",
        "VONE_VERIFY_TLS": "true",
        "VONE_API_VERSION": "2.4"
      }
    }
  }
}
```

Or run it directly: `python -m vone_mcp.server`.

### Streamable HTTP transport

Instead of stdio, the server can serve Streamable HTTP at `http://HOST:PORT/mcp`:

```bash
MCP_TRANSPORT=http MCP_HOST=127.0.0.1 MCP_PORT=8802 .venv/bin/vone-mcp
```

The HTTP endpoint has **no authentication** — keep it bound to loopback or put
it behind an authenticating reverse proxy. Default port 8802 (8801 in the
companion VBR project) so both can run side by side.

For MetaMCP: register this stdio command alongside the VBR server, then expose
MetaMCP's aggregated endpoint to your clients as usual.

## Security notes

- Credentials come **only** from environment variables / `.env` (gitignored).
- Tokens are held in memory only, refreshed on expiry, never logged.
- The server performs GET requests only — it cannot resolve alarms, start or
  stop data collection, or change anything.

## License

MIT
