"""Run a map through the simulator and verify no capacity is exceeded."""

import sys
from collections import defaultdict

from algo import (
    Connection,
    Graph,
    PathNotFoundError,
    Pathfinder,
    Zone as AlgoZone,
)
from colorama import Fore, Style, init
from models import Zone
from parser import Parser


class MapValidator:
    """Validate all zone and connection capacities for one map."""

    def run(self, path: str) -> None:
        """Run the map at `path` and report any capacity violation."""
        zones, nb_drones = Parser().file_parser(path)
        start_zone = next(
            zone for zone in zones.values() if zone.role == "start_hub"
        )
        end_zone = next(
            zone for zone in zones.values() if zone.role == "end_hub"
        )

        graph = Graph()
        for zone in zones.values():
            graph.add_zone(
                AlgoZone(
                    zone.name,
                    zone.x,
                    zone.y,
                    zone.zone_type.value,
                    zone.max_drones,
                )
            )
        for zone in zones.values():
            for connection in zone.connections:
                graph.add_connection(
                    Connection(
                        connection.zone_a.name,
                        connection.zone_b.name,
                        connection.max_link_capacity,
                    )
                )

        pathfinder = Pathfinder(graph)
        agenda: dict[tuple[str, int], list[int]] = {}
        conn_agenda: dict[tuple[str, str, int], list[int]] = {}
        drones: list[tuple[int, list[tuple[Zone, int]]]] = []

        for drone_id in range(1, nb_drones + 1):
            try:
                timed_path = pathfinder.shortest_path(
                    start_zone.name,
                    end_zone.name,
                    agenda,
                    conn_agenda,
                )
            except PathNotFoundError as exc:
                print(f"UNSOLVABLE: drone {drone_id}: {exc}")
                sys.exit(1)

            route: list[tuple[Zone, int]] = [
                (zones[name], tick) for name, tick in timed_path
            ]
            for index, (zone, tick) in enumerate(route):
                agenda.setdefault((zone.name, tick), []).append(drone_id)
                if index > 0:
                    prev_zone, prev_tick = route[index - 1]
                    if prev_zone.name != zone.name:
                        z1, z2 = sorted([prev_zone.name, zone.name])
                        for route_tick in range(prev_tick, tick):
                            conn_agenda.setdefault(
                                (z1, z2, route_tick), []
                            ).append(drone_id)
            drones.append((drone_id, route))

        zone_cap: dict[str, int | float] = {
            zone.name: zone.max_drones for zone in zones.values()
        }
        conn_cap: dict[tuple[str, str], int] = {}
        for zone in zones.values():
            for connection in zone.connections:
                z1, z2 = sorted(
                    [connection.zone_a.name, connection.zone_b.name]
                )
                conn_cap[(z1, z2)] = connection.max_link_capacity

        zone_usage: defaultdict[tuple[str, int], int] = defaultdict(int)
        conn_usage: defaultdict[tuple[str, str, int], int] = defaultdict(int)
        max_tick = 0

        for _, route in drones:
            for index, (zone, tick) in enumerate(route):
                zone_usage[(zone.name, tick)] += 1
                max_tick = max(max_tick, tick)
                if index > 0:
                    prev_zone, prev_tick = route[index - 1]
                    if prev_zone.name != zone.name:
                        z1, z2 = sorted([prev_zone.name, zone.name])
                        for route_tick in range(prev_tick, tick):
                            conn_usage[(z1, z2, route_tick)] += 1

        violations: list[str] = []
        for (name, tick), used in zone_usage.items():
            capacity = zone_cap[name]
            if capacity != float("inf") and used > capacity:
                violations.append(
                    f"ZONE OVERFLOW {name}@{tick}: {used}/{capacity}"
                )
        for (z1, z2, tick), used in conn_usage.items():
            capacity = conn_cap[(z1, z2)]
            if used > capacity:
                violations.append(
                    f"LINK OVERFLOW {z1}-{z2}@{tick}: {used}/{capacity}"
                )

        init()
        status = "OK" if drones else ""
        print(
            f"{Style.BRIGHT}{Fore.GREEN}{status}{Fore.RESET} "
            f"drones={Fore.CYAN}{nb_drones}{Fore.RESET} "
            f"total_turns={Fore.CYAN}{max_tick}{Fore.RESET} "
            f"violations={Fore.RED}{len(violations)}{Fore.RESET}"
        )
        for violation in violations[:20]:
            print("  " + violation)


if __name__ == "__main__":
    MapValidator().run(sys.argv[1])
