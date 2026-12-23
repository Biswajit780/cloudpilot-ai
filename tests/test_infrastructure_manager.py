import pytest

from src.api import database
from src.api.infrastructure_manager import (
    sync_discovered_components,
    get_infrastructure_summary,
    get_infrastructure_components,
    get_infrastructure_changes,
    get_infrastructure_topology,
)


@pytest.fixture
def isolated_database(tmp_path, monkeypatch):
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    monkeypatch.setattr(database, "DATA_DIR", data_dir)
    monkeypatch.setattr(database, "DB_FILE", data_dir / "test.db")
    database.initialize_database()

    from src.api.database import get_connection
    with get_connection() as connection:
        connection.execute(
            """
            INSERT INTO servers (
                server_id, hostname, ip_address, platform,
                agent_version, registered_at, last_seen, status
            )
            VALUES (
                'server-1', 'test-server', '127.0.0.1',
                'Linux', 'test', '2026-01-01', '2026-01-01', 'ONLINE'
            )
            """
        )
    return True


def sample_inventory():
    return {
        "hostname": "test-server",
        "os_name": "Ubuntu",
        "os_version": "24.04",
        "kernel_version": "test-kernel",
        "architecture": "x86_64",
        "cpu_model": "Test CPU",
        "cpu_physical_cores": 2,
        "cpu_logical_cores": 4,
        "total_memory_mb": 4096,
        "total_memory_gb": 4,
        "disks": [
            {
                "device": "/dev/sda1",
                "mountpoint": "/",
                "filesystem": "ext4",
                "total_bytes": 1000,
                "total_gb": 1,
                "used_bytes": 100,
                "usage_percent": 10,
            }
        ],
        "network_interfaces": [
            {
                "name": "eth0",
                "mac_address": "00:11:22:33:44:55",
                "ipv4_addresses": [{"address": "10.0.0.2"}],
                "ipv6_addresses": [],
                "is_up": True,
                "speed_mbps": 1000,
                "mtu": 1500,
                "bytes_sent": 100,
            }
        ],
    }


def test_initial_discovery_records_components_and_events(isolated_database):
    sync_discovered_components("server-1", sample_inventory())

    components = get_infrastructure_components("server-1")
    types = {item["component_type"] for item in components}

    assert {"SERVER", "DISK", "NETWORK_INTERFACE"} <= types
    assert len(get_infrastructure_changes()) == 3


def test_repeated_heartbeat_does_not_duplicate_events(isolated_database):
    inventory = sample_inventory()

    sync_discovered_components("server-1", inventory)
    first_count = len(get_infrastructure_changes())

    # Traffic counters and disk utilization are deliberately volatile.
    inventory["network_interfaces"][0]["bytes_sent"] = 9000
    inventory["disks"][0]["used_bytes"] = 500
    inventory["disks"][0]["usage_percent"] = 50
    sync_discovered_components("server-1", inventory)

    assert len(get_infrastructure_changes()) == first_count


def test_stable_asset_change_creates_update_event(isolated_database):
    inventory = sample_inventory()
    sync_discovered_components("server-1", inventory)

    inventory["network_interfaces"][0]["mtu"] = 9000
    sync_discovered_components("server-1", inventory)

    changes = get_infrastructure_changes()
    assert any(
        item["component_type"] == "NETWORK_INTERFACE"
        and item["event_type"] == "UPDATED"
        for item in changes
    )


def test_empty_partial_discovery_does_not_remove_assets(isolated_database):
    sync_discovered_components("server-1", sample_inventory())

    sync_discovered_components(
        "server-1",
        {"hostname": "test-server", "disks": [], "network_interfaces": []},
    )

    components = get_infrastructure_components("server-1")
    assert any(item["component_type"] == "DISK" for item in components)
    assert any(
        item["component_type"] == "NETWORK_INTERFACE"
        for item in components
    )


def test_available_container_snapshot_is_tracked(isolated_database):
    sync_discovered_components(
        "server-1",
        sample_inventory(),
        {
            "available": True,
            "containers": [
                {
                    "id": "abc123",
                    "name": "test-api",
                    "image": "test:latest",
                    "state": "running",
                    "status": "Up",
                    "cpu_percent": "10%",
                }
            ],
        },
    )

    containers = get_infrastructure_components(
        "server-1", "CONTAINER"
    )
    assert len(containers) == 1
    assert containers[0]["name"] == "test-api"


def test_unavailable_container_snapshot_does_not_remove_assets(isolated_database):
    sync_discovered_components(
        "server-1",
        sample_inventory(),
        {
            "available": True,
            "containers": [
                {"id": "abc123", "name": "test-api", "state": "running"}
            ],
        },
    )

    sync_discovered_components(
        "server-1",
        sample_inventory(),
        {"available": False, "containers": [], "error": "RuntimeError"},
    )

    containers = get_infrastructure_components(
        "server-1", "CONTAINER"
    )
    assert len(containers) == 1


def test_summary_and_topology_include_server_assets(isolated_database):
    sync_discovered_components("server-1", sample_inventory())

    summary = get_infrastructure_summary()
    topology = get_infrastructure_topology()

    assert summary["servers"]["total"] == 1
    assert summary["assets"]["disks"] == 1
    assert any(node["type"] == "SERVER" for node in topology["nodes"])
    assert any(edge["relationship"] == "HOSTS" for edge in topology["edges"])


def test_same_disk_device_with_multiple_mountpoints_is_recorded_once(
    isolated_database,
):
    inventory = sample_inventory()
    inventory["disks"] = [
        {
            "device": "/dev/sda2",
            "mountpoint": mountpoint,
            "filesystem": "ext4",
            "total_bytes": 1000,
            "total_gb": 1,
        }
        for mountpoint in ("/", "/boot", "/etc", "/usr")
    ]

    sync_discovered_components("server-1", inventory)

    disks = get_infrastructure_components("server-1", "DISK")
    assert len(disks) == 1
    assert disks[0]["details"]["mountpoints"] == [
        "/", "/boot", "/etc", "/usr"
    ]
    assert len([
        event for event in get_infrastructure_changes()
        if event["component_type"] == "DISK"
    ]) == 1


def test_recreated_container_id_does_not_create_inventory_changes(
    isolated_database,
):
    inventory = sample_inventory()
    first_snapshot = {
        "available": True,
        "containers": [{
            "id": "old-docker-id",
            "name": "cloudpilot-api",
            "image": "cloudpilot-api:latest",
            "state": "running",
            "status": "Up 20 seconds",
        }],
    }
    sync_discovered_components(
        "server-1", inventory, first_snapshot
    )
    initial_events = len(get_infrastructure_changes())

    replacement_snapshot = {
        "available": True,
        "containers": [{
            "id": "new-docker-id",
            "name": "cloudpilot-api",
            "image": "cloudpilot-api:latest",
            "state": "running",
            "status": "Up 35 seconds",
        }],
    }
    sync_discovered_components(
        "server-1", inventory, replacement_snapshot
    )

    assert len(get_infrastructure_changes()) == initial_events
    containers = get_infrastructure_components(
        "server-1", "CONTAINER"
    )
    assert len(containers) == 1
    assert containers[0]["name"] == "cloudpilot-api"


def test_update_event_contains_before_and_after_values(isolated_database):
    inventory = sample_inventory()
    sync_discovered_components("server-1", inventory)

    inventory["network_interfaces"][0]["mtu"] = 9000
    sync_discovered_components("server-1", inventory)

    changes = get_infrastructure_changes()
    update = next(
        event for event in changes
        if event["component_type"] == "NETWORK_INTERFACE"
        and event["event_type"] == "UPDATED"
    )

    assert update["previous_details"]["mtu"] == 1500
    assert update["details"]["mtu"] == 9000


def test_first_seen_baseline_detects_configuration_drift(isolated_database):
    from src.api.infrastructure_manager import get_infrastructure_drift

    inventory = sample_inventory()
    sync_discovered_components("server-1", inventory)

    inventory["network_interfaces"][0]["mtu"] = 9000
    sync_discovered_components("server-1", inventory)

    drift = get_infrastructure_drift()
    interface = next(
        item for item in drift["components"]
        if item["component_type"] == "NETWORK_INTERFACE"
    )

    mtu_change = next(
        item for item in interface["changed_fields"]
        if item["field"] == "mtu"
    )
    assert mtu_change["baseline"] == 1500
    assert mtu_change["current"] == 9000


def test_container_image_change_is_detected_as_drift(isolated_database):
    from src.api.infrastructure_manager import get_infrastructure_drift

    inventory = sample_inventory()
    first = {
        "available": True,
        "containers": [{
            "id": "container-1",
            "name": "test-api",
            "image": "test:v1",
            "state": "running",
        }],
    }
    sync_discovered_components("server-1", inventory, first)

    second = {
        "available": True,
        "containers": [{
            "id": "container-2",
            "name": "test-api",
            "image": "test:v2",
            "state": "running",
        }],
    }
    sync_discovered_components("server-1", inventory, second)

    drift = get_infrastructure_drift()
    container = next(
        item for item in drift["components"]
        if item["component_type"] == "CONTAINER"
    )
    image_change = next(
        item for item in container["changed_fields"]
        if item["field"] == "image"
    )

    assert image_change["baseline"] == "test:v1"
    assert image_change["current"] == "test:v2"


def test_health_score_excludes_unknown_assets(isolated_database):
    from src.api.infrastructure_manager import get_infrastructure_health

    sync_discovered_components("server-1", sample_inventory())

    health = get_infrastructure_health()

    assert health["score"] == 100
    assert health["status"] == "HEALTHY"
    assert health["unknown"] == 0


def test_health_score_reports_unknown_when_no_known_assets(isolated_database):
    from src.api.infrastructure_manager import get_infrastructure_health

    with database.get_connection() as connection:
        connection.execute("""
            UPDATE servers
            SET status = 'UNKNOWN'
            WHERE server_id = 'server-1'
        """)
        connection.commit()

    health = get_infrastructure_health()

    assert health["score"] is None
    assert health["status"] == "UNKNOWN"
    assert health["unknown"] == 1


def test_change_impact_correlates_same_server_incident(isolated_database):
    from datetime import datetime, timezone
    from src.api.infrastructure_manager import get_infrastructure_change_impact

    inventory = sample_inventory()
    sync_discovered_components("server-1", inventory)

    inventory["network_interfaces"][0]["mtu"] = 9000
    sync_discovered_components("server-1", inventory)

    change = next(
        event for event in get_infrastructure_changes()
        if event["event_type"] == "UPDATED"
    )
    timestamp = change["created_at"]

    with database.get_connection() as connection:
        connection.execute("""
            INSERT INTO server_incidents (
                incident_id, server_id, component, severity,
                status, message, first_observed, last_observed,
                event_count
            )
            VALUES (
                'incident-1', 'server-1', 'Network', 'HIGH',
                'ACTIVE', 'Test network incident on eth0', ?, ?, 1
            )
        """, (timestamp, timestamp))
        connection.commit()

    impact = get_infrastructure_change_impact()

    assert impact["total_correlated_changes"] >= 1
    match = next(
        item for item in impact["impacts"]
        if item["event_id"] == change["event_id"]
    )
    assert match["related_incidents"][0]["incident_id"] == "incident-1"
    assert match["relationship"] == "TEMPORAL_CORRELATION_NOT_CAUSATION"

def test_health_counts_server_once_and_excludes_offline_server_assets(
    isolated_database,
):
    from src.api.infrastructure_manager import get_infrastructure_health

    sync_discovered_components("server-1", sample_inventory())

    with database.get_connection() as connection:
        connection.execute("""
            INSERT INTO servers (
                server_id, hostname, ip_address, platform,
                agent_version, registered_at, last_seen, status
            )
            VALUES (
                'server-2', 'offline-server', '127.0.0.2',
                'Linux', 'test', '2026-01-01', '2026-01-01', 'OFFLINE'
            )
        """)
        connection.commit()

    offline_inventory = sample_inventory()
    offline_inventory["hostname"] = "offline-server"
    sync_discovered_components("server-2", offline_inventory)

    health = get_infrastructure_health()

    # Online server + its disk and interface = 3 healthy.
    # Offline server = 1 unhealthy. Its stale child assets are excluded.
    assert health["healthy"] == 3
    assert health["unhealthy"] == 1
    assert health["unknown"] == 0
    assert health["total"] == 4
    assert health["score"] == 75


def test_down_docker_bridge_is_unknown_not_unhealthy(isolated_database):
    from src.api.infrastructure_manager import get_infrastructure_health

    inventory = sample_inventory()
    inventory["network_interfaces"].append({
        "name": "docker0",
        "mac_address": None,
        "ipv4_addresses": [],
        "ipv6_addresses": [],
        "is_up": False,
        "speed_mbps": None,
        "mtu": 1500,
    })
    sync_discovered_components("server-1", inventory)

    health = get_infrastructure_health()

    assert health["healthy"] == 3
    assert health["unhealthy"] == 0
    assert health["unknown"] == 1
    assert health["score"] == 100


def test_veth_interfaces_are_not_kept_in_stable_inventory(isolated_database):
    inventory = sample_inventory()
    inventory["network_interfaces"].append({
        "name": "vethabc123",
        "mac_address": "00:00:00:00:00:01",
        "ipv4_addresses": [],
        "ipv6_addresses": [],
        "is_up": True,
        "speed_mbps": None,
        "mtu": 1500,
    })

    sync_discovered_components("server-1", inventory)

    active = get_infrastructure_components(
        "server-1", "NETWORK_INTERFACE"
    )
    assert {item["name"] for item in active} == {"eth0"}
    assert not any(
        item["name"] == "vethabc123"
        for item in active
    )

    changes = get_infrastructure_changes()
    assert not any(
        item["component_type"] == "NETWORK_INTERFACE"
        and item["name"] == "vethabc123"
        for item in changes
    )

def test_change_impact_does_not_match_unrelated_container_change(
    isolated_database,
):
    from src.api.infrastructure_manager import get_infrastructure_change_impact

    inventory = sample_inventory()
    first_containers = {
        "available": True,
        "containers": [{
            "id": "container-old",
            "name": "test-api",
            "image": "test:v1",
            "state": "running",
        }],
    }
    sync_discovered_components(
        "server-1", inventory, first_containers
    )

    inventory["network_interfaces"][0]["mtu"] = 9000
    second_containers = {
        "available": True,
        "containers": [{
            "id": "container-new",
            "name": "test-api",
            "image": "test:v2",
            "state": "running",
        }],
    }
    sync_discovered_components(
        "server-1", inventory, second_containers
    )

    changes = get_infrastructure_changes()
    network_change = next(
        item for item in changes
        if item["component_type"] == "NETWORK_INTERFACE"
        and item["event_type"] == "UPDATED"
    )
    container_change = next(
        item for item in changes
        if item["component_type"] == "CONTAINER"
        and item["event_type"] == "UPDATED"
    )

    timestamp = network_change["created_at"]
    with database.get_connection() as connection:
        connection.execute("""
            INSERT INTO server_incidents (
                incident_id, server_id, component, severity,
                status, message, first_observed, last_observed,
                event_count
            )
            VALUES (
                'network-incident', 'server-1',
                'Network UPLOAD - eth0', 'HIGH',
                'ACTIVE', 'Network traffic issue on eth0',
                ?, ?, 1
            )
        """, (timestamp, timestamp))
        connection.commit()

    impact = get_infrastructure_change_impact()
    matched_ids = {
        item["event_id"] for item in impact["impacts"]
    }

    assert network_change["event_id"] in matched_ids
    assert container_change["event_id"] not in matched_ids



def test_network_interface_matching_requires_exact_identifier():
    from src.api.infrastructure_manager import _incident_matches_component

    loopback = {
        "component_type": "NETWORK_INTERFACE",
        "component_key": "lo",
        "name": "lo",
    }
    upload_incident = {
        "component": "Network UPLOAD - enp0s3",
        "message": "Network UPLOAD - enp0s3 traffic returned to normal.",
    }

    assert not _incident_matches_component(loopback, upload_incident)


def test_network_interface_matching_rejects_generic_network_incident():
    from src.api.infrastructure_manager import _incident_matches_component

    interface = {
        "component_type": "NETWORK_INTERFACE",
        "component_key": "eth0",
        "name": "eth0",
    }
    generic_incident = {
        "component": "Network",
        "message": "A network issue was detected.",
    }

    assert not _incident_matches_component(interface, generic_incident)


def test_network_interface_matching_accepts_exact_identifier():
    from src.api.infrastructure_manager import _incident_matches_component

    interface = {
        "component_type": "NETWORK_INTERFACE",
        "component_key": "enp0s3",
        "name": "enp0s3",
    }
    incident = {
        "component": "Network UPLOAD - enp0s3",
        "message": "Network traffic issue on enp0s3.",
    }

    assert _incident_matches_component(interface, incident)



def test_network_inventory_components_and_topology(isolated_database):
    inventory = sample_inventory()
    inventory.update({
        "default_gateways": [
            {
                "address": "10.0.0.1",
                "interface": "eth0",
                "family": "IPv4",
                "metric": 100,
            }
        ],
        "network_routes": [
            {
                "family": "IPv4",
                "destination": "default",
                "gateway": "10.0.0.1",
                "interface": "eth0",
                "metric": 100,
                "table": "main",
                "route_type": "unicast",
            }
        ],
        "dns_configuration": {
            "resolver_mode": "SYSTEMD_RESOLVED",
            "configured_nameservers": ["127.0.0.53"],
            "upstream_nameservers": ["192.0.2.53"],
            "search_domains": [],
        },
    })

    sync_discovered_components("server-1", inventory)

    components = get_infrastructure_components("server-1")
    types = {item["component_type"] for item in components}

    assert {
        "NETWORK_GATEWAY",
        "NETWORK_ROUTE",
        "DNS_CONFIGURATION",
        "DNS_SERVER",
    } <= types

    topology = get_infrastructure_topology()
    relationships = {edge["relationship"] for edge in topology["edges"]}

    assert "DEFAULT_GATEWAY" in relationships
    assert "HAS_ROUTE" in relationships
    assert "ROUTES_VIA" in relationships
    assert "USES_DNS" in relationships
    assert "CONFIGURES_DNS" in relationships

    dns_edge = next(
        edge for edge in topology["edges"]
        if edge["relationship"] == "CONFIGURES_DNS"
    )
    assert dns_edge["source"].startswith("dns_configuration:")
    assert dns_edge["target"].startswith("dns_server:")


def test_blast_radius_traverses_network_dependencies(isolated_database):
    from src.api.infrastructure_manager import get_infrastructure_blast_radius

    inventory = sample_inventory()
    inventory.update({
        "default_gateways": [{
            "address": "10.0.0.1",
            "interface": "eth0",
            "family": "IPv4",
            "metric": 100,
        }],
        "network_routes": [{
            "family": "IPv4",
            "destination": "default",
            "gateway": "10.0.0.1",
            "interface": "eth0",
            "metric": 100,
            "table": "main",
            "route_type": "unicast",
        }],
    })
    sync_discovered_components("server-1", inventory)

    interface = next(
        item for item in get_infrastructure_components("server-1")
        if item["component_type"] == "NETWORK_INTERFACE"
        and item["component_key"] == "eth0"
    )

    result = get_infrastructure_blast_radius(interface["component_id"])
    types = {item["type"] for item in result["affected_assets"]}

    assert result["status"] == "OK"
    assert "NETWORK_GATEWAY" in types
    assert "NETWORK_ROUTE" in types
    assert result["relationship"] == "POTENTIAL_DEPENDENCY_IMPACT_NOT_CAUSATION"


def test_blast_radius_does_not_cross_server_boundaries(isolated_database):
    from src.api.infrastructure_manager import get_infrastructure_blast_radius

    sync_discovered_components("server-1", sample_inventory())

    with database.get_connection() as connection:
        connection.execute("""
            INSERT INTO servers (
                server_id, hostname, ip_address, platform,
                agent_version, registered_at, last_seen, status
            )
            VALUES (
                'server-2', 'other-server', '127.0.0.2',
                'Linux', 'test', '2026-01-01', '2026-01-01', 'ONLINE'
            )
        """)
        connection.commit()

    other = sample_inventory()
    other["hostname"] = "other-server"
    sync_discovered_components("server-2", other)

    result = get_infrastructure_blast_radius("server:server-1")
    child_server_ids = {
        item["server_id"] for item in result["affected_assets"]
        if item.get("server_id")
    }

    assert result["status"] == "OK"
    assert child_server_ids == {"server-1"}
    assert result["affected_count"] == 2


def test_blast_radius_disconnected_disk_has_no_downstream_impact(
    isolated_database,
):
    from src.api.infrastructure_manager import get_infrastructure_blast_radius

    sync_discovered_components("server-1", sample_inventory())
    disk = next(
        item for item in get_infrastructure_components("server-1")
        if item["component_type"] == "DISK"
    )

    result = get_infrastructure_blast_radius(disk["component_id"])

    assert result["status"] == "OK"
    assert result["affected_count"] == 0
    assert result["potential_impact_level"] == "NONE"


def test_partial_network_inventory_does_not_remove_assets(isolated_database):
    inventory = sample_inventory()
    inventory.update({
        "default_gateways": [
            {
                "address": "10.0.0.1",
                "interface": "eth0",
                "family": "IPv4",
            }
        ],
        "network_routes": [
            {
                "family": "IPv4",
                "destination": "default",
                "gateway": "10.0.0.1",
                "interface": "eth0",
            }
        ],
        "dns_configuration": {
            "resolver_mode": "SYSTEMD_RESOLVED",
            "upstream_nameservers": ["192.0.2.53"],
        },
    })

    sync_discovered_components("server-1", inventory)

    sync_discovered_components(
        "server-1",
        {
            "hostname": "test-server",
            "default_gateways": [],
            "network_routes": [],
            "dns_configuration": {},
        },
    )

    components = get_infrastructure_components("server-1")
    types = {item["component_type"] for item in components}

    assert "NETWORK_GATEWAY" in types
    assert "NETWORK_ROUTE" in types
    assert "DNS_SERVER" in types


def test_dns_loopback_stub_is_not_created_as_dns_server(isolated_database):
    inventory = sample_inventory()
    inventory["dns_configuration"] = {
        "resolver_mode": "SYSTEMD_RESOLVED",
        "configured_nameservers": ["127.0.0.53"],
        "upstream_nameservers": [],
    }

    sync_discovered_components("server-1", inventory)

    components = get_infrastructure_components("server-1")

    assert any(
        item["component_type"] == "DNS_CONFIGURATION"
        for item in components
    )
    assert not any(
        item["component_type"] == "DNS_SERVER"
        for item in components
    )



def test_configuration_inventory_is_excluded_from_health_score(
    isolated_database,
):
    from src.api.infrastructure_manager import get_infrastructure_health

    inventory = sample_inventory()
    inventory.update({
        "default_gateways": [
            {
                "address": "10.0.0.1",
                "interface": "eth0",
                "family": "IPv4",
                "metric": 100,
            }
        ],
        "network_routes": [
            {
                "family": "IPv4",
                "destination": "default",
                "gateway": "10.0.0.1",
                "interface": "eth0",
                "table": "main",
            }
        ],
        "dns_configuration": {
            "resolver_mode": "SYSTEMD_RESOLVED",
            "configured_nameservers": ["127.0.0.53"],
            "upstream_nameservers": ["192.0.2.53"],
        },
    })

    sync_discovered_components("server-1", inventory)

    health = get_infrastructure_health()

    # Only the server, disk and network interface are operational
    # health states. Gateway, route and DNS inventory are not probes.
    assert health["healthy"] == 3
    assert health["unhealthy"] == 0
    assert health["unknown"] == 0
    assert health["total"] == 3
    assert health["score"] == 100
    assert "does not establish operational reachability" in health["scoring_note"]



def test_route_metric_change_updates_existing_route(isolated_database):
    inventory = sample_inventory()
    inventory["network_routes"] = [{
        "family": "IPv4",
        "destination": "default",
        "gateway": "10.0.0.1",
        "interface": "eth0",
        "metric": 100,
        "table": "main",
        "route_type": "unicast",
    }]

    sync_discovered_components("server-1", inventory)
    initial = get_infrastructure_components("server-1", "NETWORK_ROUTE")
    assert len(initial) == 1

    inventory["network_routes"][0]["metric"] = 200
    sync_discovered_components("server-1", inventory)

    routes = get_infrastructure_components("server-1", "NETWORK_ROUTE")
    assert len(routes) == 1
    assert routes[0]["details"]["metric"] == 200

    changes = get_infrastructure_changes()
    assert any(
        item["component_type"] == "NETWORK_ROUTE"
        and item["event_type"] == "UPDATED"
        for item in changes
    )


def test_gateway_topology_matches_address_family_and_interface(
    isolated_database,
):
    inventory = sample_inventory()
    inventory["network_interfaces"].append({
        "name": "eth1",
        "mac_address": "00:11:22:33:44:66",
        "ipv4_addresses": [],
        "ipv6_addresses": [{"address": "2001:db8::2"}],
        "is_up": True,
        "speed_mbps": 1000,
        "mtu": 1500,
    })
    inventory["default_gateways"] = [
        {
            "address": "10.0.0.1",
            "interface": "eth0",
            "family": "IPv4",
        },
        {
            "address": "10.0.0.1",
            "interface": "eth1",
            "family": "IPv6",
        },
    ]
    inventory["network_routes"] = [
        {
            "family": "IPv4",
            "destination": "default",
            "gateway": "10.0.0.1",
            "interface": "eth0",
            "route_type": "unicast",
        },
        {
            "family": "IPv6",
            "destination": "default",
            "gateway": "10.0.0.1",
            "interface": "eth1",
            "route_type": "unicast",
        },
    ]

    sync_discovered_components("server-1", inventory)
    topology = get_infrastructure_topology()

    nodes = {node["id"]: node for node in topology["nodes"]}
    routes = {
        node["id"]: node
        for node in topology["nodes"]
        if node["type"] == "NETWORK_ROUTE"
    }
    gateways = {
        node["id"]: node
        for node in topology["nodes"]
        if node["type"] == "NETWORK_GATEWAY"
    }

    route_edges = [
        edge for edge in topology["edges"]
        if edge["relationship"] == "ROUTES_VIA"
    ]

    assert len(routes) == 2
    assert len(gateways) == 2
    assert len(route_edges) == 2

    for edge in route_edges:
        route = nodes[edge["source"]]
        gateway = nodes[edge["target"]]
        assert route["details"]["family"] == gateway["details"]["family"]
        assert route["details"]["interface"] == gateway["details"]["interface"]


def test_container_image_id_detects_rebuild_not_restart(
    isolated_database,
):
    def snapshot(image_id, container_id, restart_count):
        return {
            "available": True,
            "containers": [{
                "id": container_id,
                "name": "test-api",
                "image": "test:latest",
                "image_id": image_id,
                "state": "running",
                "restart_count": restart_count,
            }],
        }

    inventory = sample_inventory()

    sync_discovered_components(
        "server-1", inventory,
        snapshot("sha256:first", "container-a", 0),
    )
    initial_events = len(get_infrastructure_changes())

    # Container recreation and restart must not look like an image rebuild.
    sync_discovered_components(
        "server-1", inventory,
        snapshot("sha256:first", "container-b", 5),
    )
    assert len(get_infrastructure_changes()) == initial_events

    # Same readable tag, different immutable image ID: actual rebuild.
    sync_discovered_components(
        "server-1", inventory,
        snapshot("sha256:second", "container-c", 0),
    )

    containers = get_infrastructure_components("server-1", "CONTAINER")
    assert len(containers) == 1
    assert containers[0]["details"]["image"] == "test:latest"
    assert containers[0]["details"]["image_id"] == "sha256:second"

    changes = get_infrastructure_changes()
    image_updates = [
        item for item in changes
        if item["component_type"] == "CONTAINER"
        and item["event_type"] == "UPDATED"
    ]
    assert len(image_updates) == 1
    assert image_updates[0]["previous_details"]["image_id"] == "sha256:first"
    assert image_updates[0]["details"]["image_id"] == "sha256:second"
