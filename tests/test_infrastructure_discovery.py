import json
import subprocess

from src.agent.infrastructure_discovery import (
    discover_network_routes,
    discover_default_gateway,
)


def test_routes_parse_ipv4_and_ipv6(monkeypatch):
    responses = [
        json.dumps([
            {
                "dst": "default",
                "gateway": "10.0.2.2",
                "dev": "enp0s3",
                "metric": 100,
                "table": "main",
                "protocol": "dhcp",
            },
            {
                "dst": "10.0.2.0/24",
                "dev": "enp0s3",
                "protocol": "kernel",
            },
        ]),
        json.dumps([
            {
                "dst": "default",
                "gateway": "fe80::2",
                "dev": "enp0s3",
                "metric": 20100,
                "table": "main",
            }
        ]),
    ]

    def fake_run(*args, **kwargs):
        return subprocess.CompletedProcess(
            args=args[0],
            returncode=0,
            stdout=responses.pop(0),
            stderr="",
        )

    monkeypatch.setattr(subprocess, "run", fake_run)

    routes = discover_network_routes()

    assert len(routes) == 3
    assert routes[0]["gateway"] == "10.0.2.2"
    assert routes[2]["family"] == "IPv6"


def test_default_gateway_identifies_both_families():
    routes = [
        {
            "destination": "default",
            "gateway": "10.0.2.2",
            "interface": "enp0s3",
            "family": "IPv4",
            "route_type": "unicast",
        },
        {
            "destination": "default",
            "gateway": "fe80::2",
            "interface": "enp0s3",
            "family": "IPv6",
            "route_type": "unicast",
        },
    ]

    gateways = discover_default_gateway(routes)

    assert len(gateways) == 2
    assert {item["family"] for item in gateways} == {"IPv4", "IPv6"}


def test_routes_unavailable_returns_empty_list(monkeypatch):
    def fake_run(*args, **kwargs):
        raise FileNotFoundError("ip command unavailable")

    monkeypatch.setattr(subprocess, "run", fake_run)

    assert discover_network_routes() == []



def test_routes_exclude_veth_but_keep_docker_bridges(monkeypatch):
    responses = [
        json.dumps([
            {"dst": "10.0.0.0/24", "dev": "veth1234"},
            {"dst": "172.17.0.0/16", "dev": "docker0"},
            {"dst": "172.18.0.0/16", "dev": "br-abcd"},
            {"dst": "default", "gateway": "10.0.2.2", "dev": "enp0s3"},
        ]),
        "[]",
    ]

    def fake_run(*args, **kwargs):
        return subprocess.CompletedProcess(
            args=args[0], returncode=0,
            stdout=responses.pop(0), stderr="",
        )

    monkeypatch.setattr(subprocess, "run", fake_run)
    routes = discover_network_routes()

    interfaces = {route["interface"] for route in routes}
    assert "veth1234" not in interfaces
    assert {"docker0", "br-abcd", "enp0s3"} <= interfaces


def test_route_type_is_part_of_route_identity(monkeypatch):
    responses = [
        json.dumps([
            {"dst": "10.0.0.0/24", "dev": "eth0", "type": "unicast"},
            {"dst": "10.0.0.0/24", "dev": "eth0", "type": "blackhole"},
        ]),
        "[]",
    ]

    def fake_run(*args, **kwargs):
        return subprocess.CompletedProcess(
            args=args[0], returncode=0,
            stdout=responses.pop(0), stderr="",
        )

    monkeypatch.setattr(subprocess, "run", fake_run)
    routes = discover_network_routes()

    assert len(routes) == 2
    assert {route["route_type"] for route in routes} == {
        "unicast", "blackhole"
    }
