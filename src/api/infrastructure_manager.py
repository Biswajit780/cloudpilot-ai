"""Infrastructure inventory, change history, and topology."""

import hashlib
import json
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

from src.api.database import get_connection


def _now():
    return datetime.now(timezone.utc).isoformat()


def _component_id(server_id, component_type, component_key):
    raw = f"{server_id}:{component_type}:{component_key}"
    return hashlib.sha256(raw.encode()).hexdigest()


def _fingerprint(details, status):
    raw = json.dumps(
        {"details": details, "status": status},
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(raw.encode()).hexdigest()


def _record_component(
    connection,
    server_id,
    component_type,
    component_key,
    name,
    status,
    details,
):
    now = _now()
    component_id = _component_id(
        server_id, component_type, component_key
    )
    details_json = json.dumps(details, sort_keys=True)
    fingerprint = _fingerprint(details, status)

    existing = connection.execute(
        """
        SELECT fingerprint, removed_at, details_json, status
        FROM infrastructure_components
        WHERE component_id = ?
        """,
        (component_id,),
    ).fetchone()

    if existing is None:
        event_type = "ADDED"
        connection.execute(
            """
            INSERT INTO infrastructure_components (
                component_id, server_id, component_type,
                component_key, name, status, details_json,
                fingerprint, first_seen, last_seen, removed_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL)
            """,
            (
                component_id, server_id, component_type,
                component_key, name, status, details_json,
                fingerprint, now, now,
            ),
        )
    else:
        event_type = None
        if existing["removed_at"] is not None:
            event_type = "RESTORED"
        elif existing["fingerprint"] != fingerprint:
            event_type = "UPDATED"

        connection.execute(
            """
            UPDATE infrastructure_components
            SET name = ?, status = ?, details_json = ?,
                fingerprint = ?, last_seen = ?, removed_at = NULL
            WHERE component_id = ?
            """,
            (
                name, status, details_json, fingerprint,
                now, component_id,
            ),
        )

    if existing is None:
        connection.execute(
            """
            INSERT OR IGNORE INTO infrastructure_baselines (
                component_id, server_id, component_type,
                component_key, details_json, status, captured_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                component_id, server_id, component_type,
                component_key, details_json, status, now,
            ),
        )

    if event_type:
        connection.execute(
            """
            INSERT INTO infrastructure_change_events (
                event_id, component_id, server_id,
                component_type, component_key, event_type,
                name, details_json, previous_details_json, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                hashlib.sha256(
                    f"{component_id}:{event_type}:{now}".encode()
                ).hexdigest(),
                component_id, server_id, component_type,
                component_key, event_type, name,
                details_json,
                (
                    existing["details_json"]
                    if existing is not None and event_type == "UPDATED"
                    else "{}"
                ),
                now,
            ),
        )


def _mark_missing(connection, server_id, component_type, seen_keys):
    """Mark missing assets only after a non-empty, valid discovery list."""
    placeholders = ",".join("?" for _ in seen_keys)
    rows = connection.execute(
        f"""
        SELECT component_id, component_key, name, details_json
        FROM infrastructure_components
        WHERE server_id = ?
          AND component_type = ?
          AND removed_at IS NULL
          AND component_key NOT IN ({placeholders})
        """,
        (server_id, component_type, *seen_keys),
    ).fetchall()

    now = _now()
    for row in rows:
        connection.execute(
            """
            UPDATE infrastructure_components
            SET status = 'REMOVED', removed_at = ?
            WHERE component_id = ?
            """,
            (now, row["component_id"]),
        )
        connection.execute(
            """
            INSERT INTO infrastructure_change_events (
                event_id, component_id, server_id,
                component_type, component_key, event_type,
                name, details_json, created_at
            )
            VALUES (?, ?, ?, ?, ?, 'REMOVED', ?, ?, ?)
            """,
            (
                hashlib.sha256(
                    f"{row['component_id']}:REMOVED:{now}".encode()
                ).hexdigest(),
                row["component_id"], server_id, component_type,
                row["component_key"], row["name"],
                row["details_json"], now,
            ),
        )


def sync_discovered_components(server_id, inventory=None, containers=None):
    """Persist stable discovered assets; ignore incomplete/absent snapshots."""
    with get_connection() as connection:
        if isinstance(inventory, dict):
            server_details = {
                key: inventory.get(key)
                for key in (
                    "hostname", "os_name", "os_version", "os_id",
                    "kernel_version", "architecture", "cpu_model",
                    "cpu_physical_cores", "cpu_logical_cores",
                    "total_memory_mb", "total_memory_gb",
                )
            }
            _record_component(
                connection, server_id, "SERVER", server_id,
                inventory.get("hostname") or server_id,
                "DISCOVERED", server_details,
            )

            disks = inventory.get("disks")
            if isinstance(disks, list) and disks:
                # A physical/logical device can appear in multiple mount
                # entries (for example, bind mounts). Track it only once.
                grouped_disks = {}
                for disk in disks:
                    if not isinstance(disk, dict) or not disk.get("device"):
                        continue
                    key = str(disk["device"])
                    grouped_disks.setdefault(key, []).append(disk)

                seen = []
                for key, entries in grouped_disks.items():
                    seen.append(key)
                    mountpoints = sorted({
                        str(entry["mountpoint"])
                        for entry in entries
                        if entry.get("mountpoint")
                    })
                    representative = entries[0]
                    details = {
                        "device": key,
                        "mountpoint": mountpoints[0] if mountpoints else None,
                        "mountpoints": mountpoints,
                        "filesystem": representative.get("filesystem"),
                        "total_bytes": representative.get("total_bytes"),
                        "total_gb": representative.get("total_gb"),
                    }
                    _record_component(
                        connection, server_id, "DISK", key,
                        key, "DISCOVERED", details,
                    )
                if seen:
                    _mark_missing(connection, server_id, "DISK", seen)

            interfaces = inventory.get("network_interfaces")
            if isinstance(interfaces, list) and interfaces:
                seen = []
                for interface in interfaces:
                    if not isinstance(interface, dict) or not interface.get("name"):
                        continue
                    key = str(interface["name"]).strip()

                    # Docker creates and removes veth interfaces as
                    # containers start and stop. They are transient host
                    # plumbing, not stable infrastructure inventory assets.
                    if key.lower().startswith("veth"):
                        continue

                    seen.append(key)
                    details = {
                        field: interface.get(field)
                        for field in (
                            "name", "mac_address", "ipv4_addresses",
                            "ipv6_addresses", "is_up", "duplex",
                            "speed_mbps", "mtu",
                        )
                    }
                    status = "UP" if interface.get("is_up") else "DOWN"
                    _record_component(
                        connection, server_id, "NETWORK_INTERFACE",
                        key, key, status, details,
                    )
                if seen:
                    _mark_missing(
                        connection, server_id, "NETWORK_INTERFACE", seen
                    )

            gateways = inventory.get("default_gateways")
            if isinstance(gateways, list) and gateways:
                seen = []

                for gateway in gateways:
                    if not isinstance(gateway, dict):
                        continue

                    address = gateway.get("address")
                    if not address:
                        continue

                    interface = gateway.get("interface") or "unknown"
                    family = gateway.get("family") or "UNKNOWN"
                    key = f"{family}|{address}|{interface}"
                    seen.append(key)

                    details = {
                        "address": address,
                        "interface": interface,
                        "family": family,
                        "metric": gateway.get("metric"),
                        "table": gateway.get("table"),
                    }

                    _record_component(
                        connection, server_id, "NETWORK_GATEWAY",
                        key, str(address), "DISCOVERED", details,
                    )

                if seen:
                    _mark_missing(
                        connection, server_id, "NETWORK_GATEWAY", seen
                    )

            routes = inventory.get("network_routes")
            if isinstance(routes, list) and routes:
                seen = []

                for route in routes:
                    if not isinstance(route, dict):
                        continue

                    destination = route.get("destination")
                    if not destination:
                        continue

                    family = route.get("family") or "UNKNOWN"
                    interface = route.get("interface") or "unknown"
                    gateway = route.get("gateway") or ""

                    route_type = str(route.get("route_type") or "unicast")

                    key = "|".join((
                        family,
                        str(destination),
                        str(interface),
                        str(gateway),
                        str(route.get("table") or "main"),
                        route_type,
                    ))
                    seen.append(key)

                    details = {
                        "family": family,
                        "destination": destination,
                        "gateway": gateway or None,
                        "interface": route.get("interface"),
                        "metric": route.get("metric"),
                        "table": route.get("table"),
                        "protocol": route.get("protocol"),
                        "scope": route.get("scope"),
                        "route_type": route_type,
                    }

                    _record_component(
                        connection, server_id, "NETWORK_ROUTE",
                        key, str(destination), "DISCOVERED", details,
                    )

                if seen:
                    _mark_missing(
                        connection, server_id, "NETWORK_ROUTE", seen
                    )

            dns = inventory.get("dns_configuration")
            if isinstance(dns, dict) and dns:
                dns_details = {
                    "resolver_mode": dns.get("resolver_mode"),
                    "configured_nameservers": dns.get(
                        "configured_nameservers", []
                    ),
                    "upstream_nameservers": dns.get(
                        "upstream_nameservers", []
                    ),
                    "search_domains": dns.get("search_domains", []),
                }

                _record_component(
                    connection, server_id, "DNS_CONFIGURATION",
                    "resolver", "DNS Resolver Configuration",
                    "DISCOVERED", dns_details,
                )

                upstream = dns.get("upstream_nameservers")
                if isinstance(upstream, list) and upstream:
                    seen = []

                    for address in upstream:
                        if not address:
                            continue

                        key = str(address).strip()
                        if not key:
                            continue

                        seen.append(key)

                        _record_component(
                            connection, server_id, "DNS_SERVER",
                            key, key, "DISCOVERED",
                            {"address": key},
                        )

                    if seen:
                        _mark_missing(
                            connection, server_id, "DNS_SERVER", seen
                        )

        # Container snapshots are authoritative only when collector says available.
        if isinstance(containers, dict) and containers.get("available") is True:
            container_list = containers.get("containers")
            if isinstance(container_list, list):
                seen = []
                for container in container_list:
                    if not isinstance(container, dict):
                        continue
                    # Container IDs change whenever Docker recreates a
                    # container. Prefer its stable Compose/container name.
                    key = str(container.get("name") or container.get("id") or "")
                    if not key:
                        continue
                    seen.append(key)
                    # Exclude volatile Docker IDs and human-readable status
                    # strings such as "Up 20 seconds" from change detection.
                    details = {
                        "name": container.get("name") or key,
                        "image": container.get("image"),
                        "image_id": container.get("image_id"),
                    }
                    state = str(container.get("state") or "UNKNOWN").upper()
                    _record_component(
                        connection, server_id, "CONTAINER", key,
                        str(container.get("name") or key), state, details,
                    )
                if seen:
                    _mark_missing(connection, server_id, "CONTAINER", seen)
                # An available, empty container list is also authoritative.
                elif not container_list:
                    rows = connection.execute(
                        """
                        SELECT component_key
                        FROM infrastructure_components
                        WHERE server_id = ?
                          AND component_type = 'CONTAINER'
                          AND removed_at IS NULL
                        """,
                        (server_id,),
                    ).fetchall()
                    keys = [row["component_key"] for row in rows]
                    if keys:
                        _mark_missing(
                            connection, server_id, "CONTAINER", ["__none__"]
                        )


def get_infrastructure_summary():
    with get_connection() as connection:
        counts = connection.execute(
            """
            SELECT component_type, COUNT(*) AS total
            FROM infrastructure_components
            WHERE removed_at IS NULL
            GROUP BY component_type
            """
        ).fetchall()

        server_counts = connection.execute(
            """
            SELECT
                COUNT(*) AS total,
                SUM(CASE WHEN status = 'ONLINE' THEN 1 ELSE 0 END) AS online,
                SUM(CASE WHEN status != 'ONLINE' THEN 1 ELSE 0 END) AS offline
            FROM servers
            """
        ).fetchone()

        recent = connection.execute(
            """
            SELECT COUNT(*) AS total
            FROM infrastructure_change_events
            WHERE created_at >= ?
            """,
            ((datetime.now(timezone.utc) - timedelta(hours=24)).isoformat(),),
        ).fetchone()

        active = connection.execute(
            """
            SELECT COUNT(*) AS total
            FROM infrastructure_components
            WHERE removed_at IS NULL
            """
        ).fetchone()

    by_type = {row["component_type"]: row["total"] for row in counts}
    return {
        "servers": {
            "total": server_counts["total"] or 0,
            "online": server_counts["online"] or 0,
            "offline": server_counts["offline"] or 0,
        },
        "assets": {
            "total": active["total"] or 0,
            "servers": by_type.get("SERVER", 0),
            "disks": by_type.get("DISK", 0),
            "network_interfaces": by_type.get("NETWORK_INTERFACE", 0),
            "network_gateways": by_type.get("NETWORK_GATEWAY", 0),
            "network_routes": by_type.get("NETWORK_ROUTE", 0),
            "dns_configurations": by_type.get("DNS_CONFIGURATION", 0),
            "dns_servers": by_type.get("DNS_SERVER", 0),
            "containers": by_type.get("CONTAINER", 0),
        },
        "changes_last_24_hours": recent["total"] or 0,
    }


def get_infrastructure_components(server_id=None, component_type=None):
    query = """
        SELECT c.*, s.hostname, s.status AS server_status
        FROM infrastructure_components c
        JOIN servers s ON s.server_id = c.server_id
        WHERE c.removed_at IS NULL
    """
    params = []
    if server_id:
        query += " AND c.server_id = ?"
        params.append(server_id)
    if component_type:
        query += " AND c.component_type = ?"
        params.append(component_type.upper())
    query += " ORDER BY c.component_type, c.name"

    with get_connection() as connection:
        rows = connection.execute(query, params).fetchall()

    result = []
    for row in rows:
        item = dict(row)
        item["details"] = json.loads(item.pop("details_json") or "{}")
        result.append(item)
    return result


def get_infrastructure_changes(limit=100):
    with get_connection() as connection:
        rows = connection.execute(
            """
            SELECT e.*, s.hostname
            FROM infrastructure_change_events e
            JOIN servers s ON s.server_id = e.server_id
            ORDER BY e.created_at DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()

    result = []
    for row in rows:
        item = dict(row)
        item["details"] = _parse_json(item.pop("details_json", "{}"))
        item["previous_details"] = _parse_json(
            item.pop("previous_details_json", "{}")
        )
        result.append(item)
    return result


def get_infrastructure_topology():
    components = get_infrastructure_components()
    nodes = []
    edges = []

    for component in components:
        server_id = component["server_id"]
        server_node_id = f"server:{server_id}"
        if not any(node["id"] == server_node_id for node in nodes):
            nodes.append({
                "id": server_node_id,
                "type": "SERVER",
                "label": component["hostname"],
                "status": component["server_status"],
                "server_id": server_id,
            })

        node_id = f"{component['component_type'].lower()}:{component['component_id']}"
        if component["component_type"] == "SERVER":
            continue

        nodes.append({
            "id": node_id,
            "type": component["component_type"],
            "component_id": component["component_id"],
            "component_key": component["component_key"],
            "label": component["name"],
            "status": component["status"],
            "server_id": server_id,
            "details": component["details"],
        })
        edges.append({
            "id": f"{server_node_id}->{node_id}",
            "source": server_node_id,
            "target": node_id,
            "relationship": "HOSTS",
        })

    # Add network relationships only when discovery provides matching evidence.
    component_nodes = {
        (
            item["server_id"],
            item["component_type"],
            item["component_key"],
        ): f"{item['component_type'].lower()}:{item['component_id']}"
        for item in components
    }

    for item in components:
        server_id = item["server_id"]
        details = item.get("details") or {}
        item_type = item["component_type"]
        item_node = component_nodes.get((
            server_id, item_type, item["component_key"]
        ))

        if not item_node:
            continue

        if item_type == "NETWORK_GATEWAY":
            interface = details.get("interface")
            interface_node = component_nodes.get((
                server_id, "NETWORK_INTERFACE", interface
            ))

            if interface_node:
                edges.append({
                    "id": f"{interface_node}->{item_node}:gateway",
                    "source": interface_node,
                    "target": item_node,
                    "relationship": "DEFAULT_GATEWAY",
                })

        elif item_type == "NETWORK_ROUTE":
            interface = details.get("interface")
            interface_node = component_nodes.get((
                server_id, "NETWORK_INTERFACE", interface
            ))

            if interface_node:
                edges.append({
                    "id": f"{interface_node}->{item_node}:route",
                    "source": interface_node,
                    "target": item_node,
                    "relationship": "HAS_ROUTE",
                })

            gateway_address = details.get("gateway")
            if gateway_address:
                gateway = next(
                    (
                        candidate for candidate in components
                        if candidate["server_id"] == server_id
                        and candidate["component_type"] == "NETWORK_GATEWAY"
                        and candidate.get("details", {}).get("address")
                        == gateway_address
                        and candidate.get("details", {}).get("family")
                        == details.get("family")
                        and candidate.get("details", {}).get("interface")
                        == (details.get("interface") or "unknown")
                    ),
                    None,
                )

                if gateway:
                    gateway_node = component_nodes.get((
                        server_id,
                        "NETWORK_GATEWAY",
                        gateway["component_key"],
                    ))

                    if gateway_node:
                        edges.append({
                            "id": f"{item_node}->{gateway_node}:via",
                            "source": item_node,
                            "target": gateway_node,
                            "relationship": "ROUTES_VIA",
                        })

        elif item_type == "DNS_SERVER":
            server_node = f"server:{server_id}"
            edges.append({
                "id": f"{server_node}->{item_node}:dns",
                "source": server_node,
                "target": item_node,
                "relationship": "USES_DNS",
            })

    # DNS configuration -> explicitly discovered upstream resolvers.
    # This represents configuration, not resolver reachability.
    for item in components:
        if item["component_type"] != "DNS_CONFIGURATION":
            continue

        config_node = component_nodes.get((
            item["server_id"],
            "DNS_CONFIGURATION",
            item["component_key"],
        ))
        if not config_node:
            continue

        config_details = item.get("details") or {}
        upstreams = {
            str(value).strip()
            for value in (config_details.get("upstream_nameservers") or [])
            if value
        }

        for dns_item in components:
            if (
                dns_item["server_id"] != item["server_id"]
                or dns_item["component_type"] != "DNS_SERVER"
            ):
                continue

            dns_details = dns_item.get("details") or {}
            address = str(
                dns_details.get("address") or dns_item["component_key"]
            ).strip()

            if address not in upstreams:
                continue

            dns_node = component_nodes.get((
                dns_item["server_id"],
                "DNS_SERVER",
                dns_item["component_key"],
            ))
            if dns_node:
                edges.append({
                    "id": f"{config_node}->{dns_node}:configures",
                    "source": config_node,
                    "target": dns_node,
                    "relationship": "CONFIGURES_DNS",
                })

    # Monitored services are represented as live topology nodes.
    from src.api.service_manager import list_monitored_services

    with get_connection() as connection:
        server_rows = connection.execute("""
            SELECT server_id, hostname, ip_address
            FROM servers
        """).fetchall()

    server_targets = {}
    for row in server_rows:
        server_node_id = f"server:{row['server_id']}"
        for value in (row["hostname"], row["ip_address"]):
            if value:
                server_targets[str(value).strip().lower()] = server_node_id

    for service in list_monitored_services():
        parsed = urlsplit(service.get("url") or "")
        hostname = parsed.hostname or "Unknown host"
        service_id = str(service["service_id"])
        node_id = f"service:{service_id}"

        nodes.append({
            "id": node_id,
            "type": "SERVICE",
            "label": service["name"],
            "status": service.get("last_status") or "UNKNOWN",
            "details": {
                "hostname": hostname,
                "enabled": bool(service.get("enabled")),
                "last_checked_at": service.get("last_checked_at"),
            },
        })

        target_server = server_targets.get(hostname.strip().lower())
        if target_server:
            edges.append({
                "id": f"{node_id}->{target_server}",
                "source": node_id,
                "target": target_server,
                "relationship": "TARGETS",
            })

    return {"nodes": nodes, "edges": edges}


def get_infrastructure_blast_radius(component_id, max_depth=4):
    """Calculate potential downstream impact from discovered topology."""
    max_depth = max(1, min(int(max_depth), 6))
    topology = get_infrastructure_topology()
    nodes = topology.get("nodes") or []
    edges = topology.get("edges") or []

    requested_id = str(component_id or "").strip()
    root = next(
        (
            node for node in nodes
            if node.get("id") == requested_id
            or node.get("component_id") == requested_id
        ),
        None,
    )

    if root is None:
        return {
            "status": "NOT_FOUND",
            "root": None,
            "max_depth": max_depth,
            "affected_count": 0,
            "affected_servers": [],
            "affected_assets": [],
            "potential_impact_level": "NONE",
            "confidence_score": 0,
            "confidence_note": (
                "Confidence measures graph evidence strength, not failure probability."
            ),
        }

    # Direction is intentional: HOSTS is not traversed backwards.
    directions = {
        "HOSTS": "forward",
        "TARGETS": "reverse",
        "DEFAULT_GATEWAY": "forward",
        "HAS_ROUTE": "forward",
        "ROUTES_VIA": "reverse",
        "USES_DNS": "reverse",
        "CONFIGURES_DNS": "forward",
    }

    adjacency = {}
    for edge in edges:
        relationship = edge.get("relationship")
        direction = directions.get(relationship)
        if direction == "forward":
            adjacency.setdefault(edge["source"], []).append(
                (edge["target"], relationship)
            )
        elif direction == "reverse":
            adjacency.setdefault(edge["target"], []).append(
                (edge["source"], relationship)
            )

    node_by_id = {node["id"]: node for node in nodes}
    root_id = root["id"]
    visited = {root_id}
    queue = [(root_id, 0, [])]
    affected = []

    while queue:
        current_id, depth, path = queue.pop(0)
        if depth >= max_depth:
            continue

        for next_id, relationship in adjacency.get(current_id, []):
            if next_id in visited or next_id not in node_by_id:
                continue

            visited.add(next_id)
            next_depth = depth + 1
            next_path = path + [relationship]
            node = node_by_id[next_id]
            evidence_score = max(55, 100 - 15 * (next_depth - 1))

            affected.append({
                "id": next_id,
                "type": node.get("type", "UNKNOWN"),
                "component_id": node.get("component_id"),
                "label": node.get("label") or next_id,
                "status": node.get("status") or "UNKNOWN",
                "server_id": node.get("server_id"),
                "depth": next_depth,
                "relationship_path": next_path,
                "evidence_strength": (
                    "DIRECT" if next_depth == 1 else "INDIRECT"
                ),
                "confidence_score": evidence_score,
            })
            queue.append((next_id, next_depth, next_path))

    server_nodes = {
        node["id"]: node for node in nodes
        if node.get("type") == "SERVER"
    }
    server_ids = {
        item.get("server_id")
        for item in affected
        if item.get("server_id")
    }
    for item in affected:
        if item["type"] == "SERVER":
            server_ids.add(item["id"].split(":", 1)[-1])

    affected_servers = [
        {
            "server_id": server_id,
            "hostname": server_nodes.get(
                f"server:{server_id}", {}
            ).get("label", server_id),
        }
        for server_id in sorted(server_ids)
    ]

    count = len(affected)
    services = sum(item["type"] == "SERVICE" for item in affected)

    if count == 0:
        level = "NONE"
    elif services or len(affected_servers) >= 2 or count >= 6:
        level = "HIGH"
    elif count >= 3:
        level = "MEDIUM"
    else:
        level = "LOW"

    confidence = (
        round(sum(x["confidence_score"] for x in affected) / count)
        if count else 0
    )

    return {
        "status": "OK",
        "root": {
            "id": root_id,
            "type": root.get("type"),
            "component_id": root.get("component_id"),
            "label": root.get("label") or root_id,
            "status": root.get("status") or "UNKNOWN",
            "server_id": root.get("server_id"),
        },
        "max_depth": max_depth,
        "affected_count": count,
        "affected_servers": affected_servers,
        "affected_assets": affected,
        "potential_impact_level": level,
        "confidence_score": confidence,
        "confidence_note": (
            "Confidence measures the strength and directness of discovered "
            "topology paths. It is not a failure probability or proof of causation."
        ),
        "relationship": "POTENTIAL_DEPENDENCY_IMPACT_NOT_CAUSATION",
    }


def get_infrastructure_change_limit(limit=100):
    return max(1, min(int(limit), 500))


def _parse_json(value):
    try:
        return json.loads(value or "{}")
    except (TypeError, ValueError):
        return {}


def _parse_timestamp(value):
    try:
        parsed = datetime.fromisoformat(value)
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None


def get_infrastructure_drift():
    """Compare active components with their first-seen configuration baseline."""
    with get_connection() as connection:
        # Existing v1 assets receive a baseline on their first v2 inspection.
        connection.execute("""
            INSERT OR IGNORE INTO infrastructure_baselines (
                component_id, server_id, component_type,
                component_key, details_json, status, captured_at
            )
            SELECT component_id, server_id, component_type,
                   component_key, details_json, status, last_seen
            FROM infrastructure_components
            WHERE removed_at IS NULL
        """)
        connection.commit()

        rows = connection.execute("""
            SELECT c.component_id, c.server_id, s.hostname,
                   c.component_type, c.component_key, c.name,
                   c.status, c.details_json, c.last_seen,
                   b.details_json AS baseline_details_json,
                   b.status AS baseline_status,
                   b.captured_at AS baseline_captured_at
            FROM infrastructure_components c
            JOIN infrastructure_baselines b
              ON b.component_id = c.component_id
            JOIN servers s ON s.server_id = c.server_id
            WHERE c.removed_at IS NULL
            ORDER BY s.hostname, c.component_type, c.name
        """).fetchall()

    drift = []
    for row in rows:
        current = _parse_json(row["details_json"])
        baseline = _parse_json(row["baseline_details_json"])
        changed_fields = []

        for key in sorted(set(current) | set(baseline)):
            if current.get(key) != baseline.get(key):
                changed_fields.append({
                    "field": key,
                    "baseline": baseline.get(key),
                    "current": current.get(key),
                })

        if changed_fields:
            drift.append({
                "component_id": row["component_id"],
                "server_id": row["server_id"],
                "hostname": row["hostname"],
                "component_type": row["component_type"],
                "component_key": row["component_key"],
                "name": row["name"],
                "baseline_captured_at": row["baseline_captured_at"],
                "last_seen": row["last_seen"],
                "changed_fields": changed_fields,
            })

    return {
        "total_drifted_components": len(drift),
        "components": drift,
    }


def get_infrastructure_health():
    """Score servers and current assets without double-counting or stale data."""
    with get_connection() as connection:
        server_rows = connection.execute("""
            SELECT server_id, status
            FROM servers
        """).fetchall()

        component_rows = connection.execute("""
            SELECT server_id, component_type, component_key, status
            FROM infrastructure_components
            WHERE removed_at IS NULL
              AND component_type != 'SERVER'
        """).fetchall()

    healthy = 0
    unhealthy = 0
    unknown = 0
    online_server_ids = set()

    # Server availability is counted from the authoritative servers table.
    for row in server_rows:
        status = str(row["status"] or "UNKNOWN").upper()

        if status == "ONLINE":
            healthy += 1
            online_server_ids.add(row["server_id"])
        elif status == "OFFLINE":
            unhealthy += 1
        else:
            unknown += 1

    # Configuration inventory describes discovered dependencies, not
    # operational health. Discovery alone cannot prove that a gateway or
    # DNS resolver is reachable, so exclude these types from this score.
    configuration_types = {
        "NETWORK_GATEWAY",
        "NETWORK_ROUTE",
        "DNS_CONFIGURATION",
        "DNS_SERVER",
    }

    # Assets belonging to offline servers have stale status information.
    # Do not treat their last reported state as a current health measurement.
    for row in component_rows:
        if row["server_id"] not in online_server_ids:
            continue

        component_type = str(row["component_type"] or "").upper()
        if component_type in configuration_types:
            continue

        status = str(row["status"] or "UNKNOWN").upper()
        component_key = str(row["component_key"] or "").lower()

        # An unused Docker bridge can legitimately remain down.
        # It is unknown, not proof of infrastructure failure.
        if (
            component_type == "NETWORK_INTERFACE"
            and status == "DOWN"
            and (
                component_key == "docker0"
                or component_key.startswith("br-")
            )
        ):
            unknown += 1
        elif status in {
            "DISCOVERED", "UP", "RUNNING", "ONLINE", "ACTIVE"
        }:
            healthy += 1
        elif status in {
            "DOWN", "EXITED", "STOPPED", "UNHEALTHY", "FAILED"
        }:
            unhealthy += 1
        else:
            unknown += 1

    known = healthy + unhealthy
    score = round(healthy * 100 / known) if known else None

    if score is None:
        state = "UNKNOWN"
    elif score >= 90:
        state = "HEALTHY"
    elif score >= 70:
        state = "WARNING"
    else:
        state = "DEGRADED"

    return {
        "score": score,
        "status": state,
        "healthy": healthy,
        "unhealthy": unhealthy,
        "unknown": unknown,
        "total": healthy + unhealthy + unknown,
        "scoring_note": (
            "Unknown assets are excluded from the percentage. "
            "Assets on offline servers are not scored until they reconnect. "
            "Gateway, route and DNS configuration inventory is excluded "
            "because discovery does not establish operational reachability."
        ),
    }

def _incident_matches_component(change, incident):
    """Return whether an incident refers to the changed asset category."""
    component_type = str(change["component_type"] or "").upper()
    component_key = str(change["component_key"] or "").strip().lower()
    component_name = str(change["name"] or "").strip().lower()

    incident_component = str(incident["component"] or "").strip().lower()
    incident_message = str(incident["message"] or "").strip().lower()
    incident_text = f"{incident_component} {incident_message}"

    # Match complete identifiers only. Substring matching incorrectly
    # treats "lo" as a match inside words such as "upload".
    import re

    for identifier in {component_key, component_name}:
        if not identifier:
            continue

        pattern = (
            r"(?<![a-z0-9])"
            + re.escape(identifier)
            + r"(?![a-z0-9])"
        )
        if re.search(pattern, incident_text):
            return True

    # Generic network incidents are insufficient to identify a
    # particular interface. Require an explicit interface reference.
    if component_type == "NETWORK_INTERFACE":
        return False

    if component_type == "DISK":
        return any(word in incident_component for word in ("disk", "storage"))

    if component_type == "CONTAINER":
        return any(
            word in incident_component
            for word in ("container", "docker")
        )

    if component_type == "SERVER":
        return any(
            word in incident_component
            for word in ("server", "system", "host", "availability")
        )

    return False


def get_infrastructure_change_impact(window_minutes=15):
    """Correlate relevant infrastructure changes with nearby incidents."""
    window_minutes = max(1, min(int(window_minutes), 120))

    with get_connection() as connection:
        changes = connection.execute("""
            SELECT e.*, s.hostname
            FROM infrastructure_change_events e
            JOIN servers s ON s.server_id = e.server_id
            ORDER BY e.created_at DESC
            LIMIT 500
        """).fetchall()

        incidents = connection.execute("""
            SELECT incident_id, server_id, component, severity,
                   status, message, first_observed, last_observed
            FROM server_incidents
            ORDER BY first_observed DESC
            LIMIT 1000
        """).fetchall()

    incidents_by_server = {}
    for incident in incidents:
        incidents_by_server.setdefault(
            incident["server_id"], []
        ).append(dict(incident))

    impacts = []
    window = timedelta(minutes=window_minutes)

    for change in changes:
        change_time = _parse_timestamp(change["created_at"])
        if change_time is None:
            continue

        matched = []
        change_data = dict(change)

        for incident in incidents_by_server.get(change["server_id"], []):
            if not _incident_matches_component(change_data, incident):
                continue

            start = _parse_timestamp(incident["first_observed"])
            end = _parse_timestamp(incident["last_observed"])

            if start is None:
                continue

            end = end or start
            if start - window <= change_time <= end + window:
                matched.append(incident)

        if matched:
            impacts.append({
                "event_id": change["event_id"],
                "server_id": change["server_id"],
                "hostname": change["hostname"],
                "component_type": change["component_type"],
                "component_name": change["name"],
                "event_type": change["event_type"],
                "created_at": change["created_at"],
                "related_incidents": matched,
                "correlation_window_minutes": window_minutes,
                "relationship": "TEMPORAL_CORRELATION_NOT_CAUSATION",
            })

    return {
        "total_correlated_changes": len(impacts),
        "window_minutes": window_minutes,
        "impacts": impacts,
    }
