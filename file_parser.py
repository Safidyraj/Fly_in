"""File parser and constraints for the Fly-in application."""
from __future__ import annotations

import re
import sys
from typing import Dict, Optional

from pygame import Color

from models import Connection, Zone, ZoneType
from terminal import Out_put


class FileParser:
    """Parse and validate Fly-in map files."""

    @staticmethod
    def parse_metadata(
        metadata_str: str,
        line_num: int,
        line: str,
    ) -> Dict[str, str]:
        """Parse a bracketed metadata block into a key/value dictionary."""
        zone_keys = {"color", "max_drones", "zone"}
        is_zone_line = line.startswith(("start_hub", "hub", "end_hub"))
        metadata: Dict[str, str] = {}

        strict_metadata = (
            r"^\[[ \t]*([a-zA-Z_]+[ \t]*=[ \t]*[a-zA-Z0-9_]+[ \t]*"
            r"([ \t]+[a-zA-Z_]+[ \t]*=[ \t]*[a-zA-Z0-9_]+[ \t]*)*)\]$"
        )
        if not re.fullmatch(strict_metadata, metadata_str):
            Out_put.error_print(
                f"Error line {line_num}: Invalid metadata format."
            )
            sys.exit(1)

        clean_str = metadata_str.strip().replace("[", "").replace("]", "")
        pairs = re.findall(
            r"([a-zA-Z_]+)[ \t]*=[ \t]*([a-zA-Z0-9_]+)",
            clean_str,
        )
        for key, value in pairs:
            key = key.lower()
            if is_zone_line and key not in zone_keys:
                Out_put.error_print(
                    f"Error line {line_num}: {key!r} not in metadata key"
                )
                sys.exit(1)
            if not is_zone_line and key != "max_link_capacity":
                Out_put.error_print(
                    f"Error line {line_num}: Wrong metadata key {key!r} in"
                    f" {metadata_str!r}"
                )
                sys.exit(1)

            if key == "color":
                color = value.lower()
                if color != "rainbow":
                    try:
                        Color(color)
                    except ValueError:
                        Out_put.error_print(
                            f"Error line {line_num}: Invalid color {value!r}"
                        )
                        sys.exit(1)
                metadata[key] = color
            else:
                metadata[key] = value.lower()
        return metadata

    def parse_zone_line(
        self,
        line: str,
        role: str,
        line_num: int,
    ) -> Optional[Zone]:
        """Parse one start-hub, end-hub or regular-hub line."""
        try:
            metadata: Dict[str, str] = {}
            if "[" in line or "]" in line:
                if "[" not in line or "]" not in line:
                    Out_put.error_print(
                        f"Error line {line_num}: malformed metadata block in"
                        f" '{line.strip()}'"
                    )
                    sys.exit(1)
                start_idx = line.find("[")
                end_idx = line.find("]")
                if start_idx > end_idx:
                    Out_put.error_print(
                        f"Error line {line_num}: inverted metadata brackets in"
                        f" '{line.strip()}'"
                    )
                    sys.exit(1)
                if line[start_idx - 1] in (" ", "\t"):
                    metadata = self.parse_metadata(
                        line[start_idx:end_idx + 1].strip(),
                        line_num,
                        line,
                    )
                else:
                    Out_put.error_print(
                        f"Error line {line_num}: Invalid metadata 1"
                    )
                    sys.exit(1)
                line = line[:start_idx] + line[end_idx + 1:]

            content = line.split(":", 1)[1].strip()
            parts = content.split()
            if len(parts) != 3:
                Out_put.error_print(
                    f"Error line {line_num}: Invalid metadata or too"
                    " more metadata"
                )
                sys.exit(1)

            name = parts[0]
            if "-" in name or " " in name:
                Out_put.error_print(
                    f"Error line {line_num}: Invalid zone name {name!r}"
                    " (dash and space forbidden)"
                )
                sys.exit(1)

            x = int(parts[1])
            y = int(parts[2])
            zone_type_str = metadata.get("zone", "normal").lower()
            valid_zone_types = [zone_type.value for zone_type in ZoneType]
            if zone_type_str not in valid_zone_types:
                Out_put.error_print(
                    f"Error line {line_num}: Invalid zone type"
                    f" {zone_type_str!r}"
                )
                sys.exit(1)

            zone_type = ZoneType(zone_type_str)
            color = metadata.get("color", "none").lower()
            try:
                if role in ("start_hub", "end_hub"):
                    max_drones: int | float = float("inf")
                else:
                    max_drones = int(metadata.get("max_drones", 1))
                if max_drones <= 0:
                    Out_put.error_print(
                        f"Error line {line_num}: max drones must be a positive"
                        f" number got {max_drones!r}"
                    )
                    sys.exit(1)
            except ValueError as exc:
                raise ValueError(str(exc)) from exc

            return Zone(
                name=name,
                x=x,
                y=y,
                role=role,
                zone_type=zone_type,
                color=color,
                max_drones=max_drones,
            )
        except Exception as exc:
            Out_put.error_print(f"Parsing error on line [{line!r}]: {exc}")
            sys.exit(1)

    def file_parser(self, path: str) -> tuple[dict[str, Zone], int]:
        """Parse a full map file into zones and the drone count."""
        zones: dict[str, Zone] = {}
        nb_drones = 0
        seen_connections: set[tuple[str, str]] = set()
        seen_coords: set[tuple[int, int]] = set()
        start_count = 0
        end_count = 0
        is_nb_drones = False
        first_line = True

        with open(path, "r", encoding="utf-8") as file:
            for line_num, raw_line in enumerate(file, 1):
                line = raw_line.strip()
                if "#" in line:
                    line = line[:line.find("#")].rstrip()
                if not line:
                    continue

                lower_line = line.lower()
                if first_line and not lower_line.startswith("nb_drones:"):
                    Out_put.error_print(
                        f"Error Line {line_num}: the first line must define"
                        " nb_drones"
                    )
                    sys.exit(1)
                first_line = False

                try:
                    if lower_line.startswith("nb_drones:"):
                        if is_nb_drones:
                            Out_put.error_print(
                                f"Error line {line_num}: Duplicate nb_drones"
                            )
                            sys.exit(1)
                        is_nb_drones = True
                        nb_drones = int(lower_line.split(":", 1)[1].strip())
                        if nb_drones <= 0:
                            Out_put.error_print(
                                f"Error line {line_num}: number of drones must"
                                f" be positive, got {nb_drones!r}"
                            )
                            sys.exit(1)

                    elif lower_line.startswith(
                        ("start_hub:", "hub:", "end_hub:")
                    ):
                        role = lower_line.split(":", 1)[0].strip()
                        zone = self.parse_zone_line(lower_line, role, line_num)
                        if zone is None:
                            continue
                        if (zone.x, zone.y) in seen_coords:
                            Out_put.error_print(
                                f"Error Line {line_num}: duplicate coordinates"
                                f" ({zone.x}, {zone.y})"
                            )
                            sys.exit(1)
                        seen_coords.add((zone.x, zone.y))
                        if zone.name in zones:
                            Out_put.error_print(
                                f"Error Line {line_num}: Duplicate zone name"
                                f" {zone.name!r}"
                            )
                            sys.exit(1)
                        if role == "start_hub":
                            start_count += 1
                        elif role == "end_hub":
                            end_count += 1
                        zones[zone.name] = zone

                    elif lower_line.startswith("connection:"):
                        metadata: Dict[str, str] = {}
                        if "[" in lower_line or "]" in lower_line:
                            if "[" not in lower_line or "]" not in lower_line:
                                Out_put.error_print(
                                    f"Error Line {line_num}: malformed"
                                    " metadata block"
                                )
                                sys.exit(1)
                            start_idx = lower_line.find("[")
                            end_idx = lower_line.find("]")
                            if start_idx > end_idx:
                                Out_put.error_print(
                                    f"Error line {line_num}: inverted metadata"
                                    f" brackets in {lower_line.strip()!r}"
                                )
                                sys.exit(1)
                            if lower_line[start_idx - 1] in (" ", "\t"):
                                metadata = self.parse_metadata(
                                    lower_line[start_idx:end_idx + 1].strip(),
                                    line_num,
                                    lower_line,
                                )
                            else:
                                Out_put.error_print(
                                    f"Error line {line_num}: Invalid metadata"
                                )
                                sys.exit(1)
                            lower_line = (
                                lower_line[:start_idx]
                                + lower_line[end_idx + 1:]
                            ).strip()

                        content = lower_line.split(":", 1)[1].strip()
                        if "-" not in content:
                            Out_put.error_print(
                                f"Error Line {line_num}: Invalid connection"
                                " format"
                            )
                            sys.exit(1)

                        name_a, name_b = content.split("-", 1)
                        name_a = name_a.strip()
                        name_b = name_b.strip()
                        zone_a = zones.get(name_a)
                        zone_b = zones.get(name_b)
                        if zone_a is None or zone_b is None:
                            Out_put.error_print(
                                f"Error Line {line_num} in {path!r}: Zone not"
                                f" found for connection {name_a}-{name_b}"
                            )
                            sys.exit(1)

                        sorted_names = sorted((name_a, name_b))
                        pair: tuple[str, str] = (
                            sorted_names[0], sorted_names[1]
                        )

                        if pair in seen_connections:
                            Out_put.error_print(
                                f"Error Line {line_num} in {path!r}: duplicate"
                                f" connection {name_a}-{name_b}"
                            )
                            sys.exit(1)
                        seen_connections.add(pair)

                        try:
                            max_link_capacity = int(
                                metadata.get("max_link_capacity", "1")
                            )
                            if max_link_capacity <= 0:
                                Out_put.error_print(
                                    f"Error line {line_num}: max link capacity"
                                    f" must be positive, got"
                                    f" {max_link_capacity!r}"
                                )
                                sys.exit(1)
                        except ValueError as exc:
                            raise ValueError(str(exc)) from exc

                        connection = Connection(
                            zone_a,
                            zone_b,
                            max_link_capacity,
                        )
                        zone_a.connections.append(connection)
                        zone_b.connections.append(connection)
                    else:
                        Out_put.error_print(
                            f"Error line {line_num}: Unrecognized line"
                            f" {lower_line!r}"
                        )
                        sys.exit(1)
                except Exception as exc:
                    Out_put.error_print(f"Error Line {line_num}: {exc}")
                    sys.exit(1)

        if not is_nb_drones:
            Out_put.error_print("Error line: nb_drones is required")
            sys.exit(1)
        if start_count != 1 or end_count != 1:
            Out_put.error_print(
                "Error line: Exactly one start_hub and one end_hub required."
                f" Found {start_count} start_hub, {end_count} end_hub."
            )
            sys.exit(1)
        return zones, nb_drones
