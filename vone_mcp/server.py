"""FastMCP server exposing read-only Veeam ONE monitoring/reporting tools.

Configuration is taken entirely from environment variables (no secrets in
code or config files):

    VONE_HOST          Veeam ONE server hostname/IP or full base URL
    VONE_PORT          REST port (default 1239; ignored if VONE_HOST is a URL)
    VONE_USER          Veeam ONE account username
    VONE_PASSWORD      Veeam ONE account password
    VONE_VERIFY_TLS    "true" (default) / "false" for self-signed certificates
    VONE_API_VERSION   API version (default 2.4)

A local .env file is loaded automatically when present.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

try:  # optional convenience: load .env from the project root if present
    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
except ImportError:  # pragma: no cover
    pass

from fastmcp import FastMCP

from .client import VoneAPIError, VoneAuthError, VoneClient, build_base_url

mcp = FastMCP("veone")


def _client() -> VoneClient:
    host = os.environ.get("VONE_HOST", "").strip()
    user = os.environ.get("VONE_USER", "").strip()
    password = os.environ.get("VONE_PASSWORD", "")

    missing = [
        name
        for name, value in (
            ("VONE_HOST", host),
            ("VONE_USER", user),
            ("VONE_PASSWORD", password),
        )
        if not value
    ]
    if missing:
        raise RuntimeError(
            "Missing configuration: " + ", ".join(missing)
            + ". Set them as environment variables or in a .env file "
            "(see .env.example)."
        )

    port_raw = os.environ.get("VONE_PORT", "").strip()
    port = int(port_raw) if port_raw else None
    verify = os.environ.get("VONE_VERIFY_TLS", "true").strip().lower() not in (
        "false",
        "0",
        "no",
    )
    api_version = os.environ.get("VONE_API_VERSION", "2.4").strip()

    return VoneClient(
        base_url=build_base_url(host, port),
        username=user,
        password=password,
        verify_tls=verify,
        api_version=api_version,
    )


def _items(data: Any) -> list:
    """Normalize Veeam ONE collection responses (list or {items, totalCount})."""
    if isinstance(data, dict):
        return data.get("items", data.get("data", []))
    return data if isinstance(data, list) else [data]


def _filter(
    property: str | None = None,
    operation: str = "equals",
    value: Any = None,
    collation: str = "ignorecase",
) -> str | None:
    """Build a Veeam ONE REST Filter parameter (JSON object format).

    Operations: in, contains, subset, superset, equals, notEquals,
    lessThan, lessThanOrEqual, greaterThan, greaterThanOrEqual.
    Collation: ordinal, ignorecase (default), lexicographic.
    """
    import json

    if property is None:
        return None
    return json.dumps(
        {"property": property, "operation": operation, "collation": collation, "value": value}
    )


# ------------------------------------------------------------------- tools


@mcp.tool
def vone_connection_test() -> dict:
    """Test connectivity and authentication against the Veeam ONE server.

    Probes the triggered-alarms collection (allowed for every Veeam ONE role),
    so a successful result only proves credentials and reachability.
    """
    try:
        client = _client()
        client.get("alarms/triggeredAlarms", params={"Limit": 1})
        return {"status": "ok", "server": client.base_url, "api_version": client.api_version}
    except (VoneAuthError, VoneAPIError, RuntimeError, ValueError) as exc:
        return {"status": "error", "message": str(exc)}


@mcp.tool
def vone_triggered_alarms(
    limit: int = 50,
    filter: str | None = None,
    sort: str | None = None,
) -> list[dict]:
    """List currently triggered alarms from Veeam ONE monitoring.

    Args:
        limit: Maximum number of alarms to return (default 50).
        filter: Optional raw Veeam ONE Filter JSON, e.g.
            '{"property": "status", "operation": "equals", "value": "Critical"}'.
        sort: Optional sort expression (e.g. "triggeredTime desc").
    """
    params: dict[str, Any] = {"Limit": limit}
    if filter:
        params["Filter"] = filter
    if sort:
        params["Sort"] = sort

    data = _client().get("alarms/triggeredAlarms", params=params)
    alarms = []
    for alarm in _items(data):
        source = alarm.get("alarmSource") or {}
        alarms.append(
            {
                "id": alarm.get("triggeredAlarmId"),
                "name": alarm.get("name"),
                "status": alarm.get("status"),
                "triggeredTime": alarm.get("triggeredTime"),
                "object": source.get("objectName"),
                "objectType": source.get("objectType"),
                "repeatCount": alarm.get("repeatCount"),
                "description": alarm.get("description"),
            }
        )
    return alarms


@mcp.tool
def vone_data_collection_status() -> dict:
    """Return the current data collection status of the Veeam ONE server
    (whether monitoring data collection is running and when it last ran)."""
    data = _client().get("dataCollection/status")
    return data if isinstance(data, dict) else {"status": data}


@mcp.tool
def vone_vm_backup_jobs(limit: int = 50) -> list[dict]:
    """List VMware vSphere VM backup jobs as monitored by Veeam ONE
    (job name, state, last result, and other monitored properties)."""
    data = _client().get("vbrJobs/vmBackupJobs", params={"Limit": limit})
    return _items(data)


@mcp.tool
def vone_vsphere_vms(
    limit: int = 100,
    filter: str | None = None,
    property: str | None = None,
    operation: str = "equals",
    value: Any = None,
) -> list[dict]:
    """List virtual machines monitored by Veeam ONE in vSphere infrastructure.

    Args:
        limit: Maximum number of VMs to return (default 100).
        filter: Optional raw Veeam ONE Filter JSON (overrides property/operation/value).
        property: Property name to filter on, e.g. "powerState", "memorySizeMb".
        operation: One of equals, notEquals, greaterThan, greaterThanOrEqual,
            lessThan, lessThanOrEqual, in, contains, subset, superset.
        value: Comparison value (e.g. "powerOn", 49152).
    """
    params: dict[str, Any] = {"Limit": limit}
    effective = filter or _filter(property, operation, value)
    if effective:
        params["Filter"] = effective
    data = _client().get("vSphere/vms", params=params)
    return _items(data)


@mcp.tool
def vone_license_usage() -> dict:
    """Return current Veeam license usage as reported by Veeam ONE.

    NOTE: requires a Veeam ONE Administrator account (the Licensing tag is
    restricted); read-only and power-user accounts will receive a 403.
    """
    data = _client().get("license/currentUsage")
    return data if isinstance(data, dict) else {"usage": data}


@mcp.tool
def vone_business_categories(limit: int = 50) -> list[dict]:
    """List Business View categories (SLA tiers, departments, custom groupings).

    Use category IDs from this tool with vone_business_group to inspect what
    a category contains.
    """
    data = _client().get("businessview/categories", params={"Limit": limit})
    return _items(data)


@mcp.tool
def vone_business_group(group_id: int | str) -> dict:
    """Return one Business View group by ID (membership of a category/grouping)."""
    return _client().get(f"businessview/groups/{group_id}")


@mcp.tool
def vone_vsphere_hosts(limit: int = 50) -> list[dict]:
    """List ESXi hosts monitored by Veeam ONE with state and sensors."""
    return _items(_client().get("vSphere/hosts", params={"Limit": limit}))


@mcp.tool
def vone_vsphere_datastores(limit: int = 50) -> list[dict]:
    """List vSphere datastores monitored by Veeam ONE (capacity/health)."""
    return _items(_client().get("vSphere/datastores", params={"Limit": limit}))


@mcp.tool
def vone_vsphere_host_clusters(limit: int = 50) -> list[dict]:
    """List vSphere host clusters monitored by Veeam ONE."""
    return _items(_client().get("vSphere/hostClusters", params={"Limit": limit}))


@mcp.tool
def vone_object_relations(object_id: int | str) -> dict:
    """Return relations of one vSphere object (VM/host/datastore) — dependency
    tracing for root-cause analysis. IDs come from the vSphere tools."""
    return _client().get(f"vSphere/objectRelations/{object_id}")


@mcp.tool
def vone_vbr_backup_servers(limit: int = 50) -> list[dict]:
    """List Veeam Backup & Replication servers monitored by Veeam ONE."""
    return _items(_client().get("vbr/backupServers", params={"Limit": limit}))


@mcp.tool
def vone_vbr_repositories(limit: int = 50) -> list[dict]:
    """List backup repositories across the estate as monitored by Veeam ONE."""
    return _items(_client().get("vbr/repositories", params={"Limit": limit}))


@mcp.tool
def vone_vbr_proxies(limit: int = 50) -> list[dict]:
    """List backup proxies as monitored by Veeam ONE."""
    return _items(_client().get("vbr/backupProxies", params={"Limit": limit}))


@mcp.tool
def vone_protected_vms(limit: int = 100) -> list[dict]:
    """List protected VMs with their backup status (protected? last backup?)."""
    return _items(_client().get("protectedData/virtualMachines", params={"Limit": limit}))


@mcp.tool
def vone_vm_backups(vm_uid: str | None = None, limit: int = 50) -> list[dict]:
    """List VM backup history, optionally filtered to one VM (UID in VBR)."""
    params: dict[str, Any] = {"Limit": limit}
    if vm_uid:
        effective = _filter("virtualMachineUid", "equals", vm_uid)
        if effective:
            params["Filter"] = effective
    return _items(_client().get("protectedData/virtualMachines/backups", params=params))


@mcp.tool
def vone_cloud_vms(limit: int = 50) -> list[dict]:
    """List public-cloud VMs (Azure/AWS) monitored by Veeam ONE."""
    return _items(_client().get("publicCloud/cloudVms", params={"Limit": limit}))


@mcp.tool
def vone_cloud_file_shares(limit: int = 50) -> list[dict]:
    """List public-cloud file shares monitored by Veeam ONE."""
    return _items(_client().get("publicCloud/cloudFileShares", params={"Limit": limit}))


@mcp.tool
def vone_cloud_databases(limit: int = 50) -> list[dict]:
    """List public-cloud databases monitored by Veeam ONE."""
    return _items(_client().get("publicCloud/cloudDatabases", params={"Limit": limit}))


def main() -> None:
    """Console entry point: run the server over stdio (default) or streamable HTTP.

    Set MCP_TRANSPORT=http to serve Streamable HTTP instead of stdio; the
    endpoint is then at http://MCP_HOST:MCP_PORT + MCP_PATH (default /mcp).
    """
    transport = os.environ.get("MCP_TRANSPORT", "stdio").strip().lower()
    if transport in ("http", "streamable-http"):
        mcp.run(
            transport="http",
            host=os.environ.get("MCP_HOST", "127.0.0.1"),
            port=int(os.environ.get("MCP_PORT", "8802")),
            path=os.environ.get("MCP_PATH", "/mcp"),
        )
    else:
        mcp.run()


if __name__ == "__main__":
    main()