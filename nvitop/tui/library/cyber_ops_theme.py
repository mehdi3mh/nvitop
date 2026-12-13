# This file is part of nvitop, the interactive NVIDIA-GPU process viewer.
# License: GNU GPL version 3.

"""WORKSTATION GUARDIAN // CYBER-OPS EDITION theme system.

Provides cyber-security dark theme with tactical colors, threat level calculation,
and SOC-style visual language.
"""

from __future__ import annotations

import enum
from typing import TYPE_CHECKING, Literal


if TYPE_CHECKING:
    pass


__all__ = [
    'CyberOpsLoadingIntensity',
    'ThreatLevel',
    'CyberOpsTheme',
    'calculate_threat_level',
]


class CyberOpsLoadingIntensity(enum.IntEnum):
    """Tactical resource loading intensity with cyber-ops color mapping."""

    IDLE = 0
    MODERATE = 1
    HIGH = 2
    CRITICAL = 3

    def color(self) -> str:
        """Return the cyber-ops color for this loading intensity."""
        if self == CyberOpsLoadingIntensity.IDLE:
            return 'green'  # Tactical Matrix / Cyber Emerald
        if self == CyberOpsLoadingIntensity.MODERATE:
            return 'yellow'  # Tactical Amber - elevated caution
        if self == CyberOpsLoadingIntensity.HIGH:
            return 'light_red'  # Threat Crimson - high load warning
        return 'red'  # Threat Crimson - critical threat


class ThreatLevel(enum.IntEnum):
    """System threat level based on GPU/CPU/Memory saturation."""

    NOMINAL = 0
    ELEVATED = 1
    CRITICAL = 2

    def display_string(self) -> str:
        """Return the threat level display string."""
        if self == ThreatLevel.NOMINAL:
            return '✓ NOMINAL'
        if self == ThreatLevel.ELEVATED:
            return '⚠ ELEVATED'
        return '✗ CRITICAL'

    def color(self) -> str:
        """Return the color for this threat level."""
        if self == ThreatLevel.NOMINAL:
            return 'green'  # Cyber Emerald
        if self == ThreatLevel.ELEVATED:
            return 'yellow'  # Tactical Amber
        return 'red'  # Threat Crimson


class CyberOpsTheme:
    """WORKSTATION GUARDIAN cyber-ops theme configuration."""

    # Color Palette (True Dark Cyber-Ops)
    # pylint: disable=invalid-name
    VOID_BLACK = 'black'  # #05070A / Terminal Default Dark
    TACTICAL_MATRIX_EMERALD = 'green'  # #00FF41 / #00E676
    ELECTRIC_CYBER_CYAN = 'cyan'  # #00F0FF
    STEALTH_SLATE = 'dark_grey'  # #1E293B / #334155 (subtle dividers)
    TACTICAL_AMBER = 'yellow'  # #FFAB00
    THREAT_CRIMSON = 'red'  # #FF1744

    # Visual Elements
    HEADER_PREFIX = '[ 🛡️ WORKSTATION GUARDIAN // CYBER-OPS TELEMETRY ]'
    TACTICAL_DIVIDER = '━'
    TACTICAL_CORNER_TL = '┏'
    TACTICAL_CORNER_TR = '┓'
    TACTICAL_CORNER_BL = '┗'
    TACTICAL_CORNER_BR = '┛'
    TACTICAL_HORIZONTAL = '━'
    TACTICAL_VERTICAL = '┃'
    TACTICAL_T_DOWN = '┳'
    TACTICAL_T_UP = '┻'
    TACTICAL_T_RIGHT = '┫'
    TACTICAL_T_LEFT = '┣'
    TACTICAL_CROSS = '╋'

    # Sparkline glyphs for real-time oscilloscope feel
    SPARKLINE_GLYPHS = '█▇▆▅▄▃▂ '

    @staticmethod
    def get_header() -> str:
        """Get the cyber-ops tactical header string."""
        return CyberOpsTheme.HEADER_PREFIX

    @staticmethod
    def get_section_tag(section_num: int, name: str) -> str:
        """Get a formatted section tag with tactical numbering.

        Args:
            section_num: Section number (01, 02, 03, etc.)
            name: Section name

        Returns:
            Formatted section tag string.
        """
        return f'[ {section_num:02d} // {name.upper()} ]'

    @staticmethod
    def get_tactical_header(title: str, width: int = 75) -> str:
        """Generate a tactical header with title.

        Args:
            title: Header title
            width: Total width of the header

        Returns:
            Formatted tactical header string.
        """
        content = f' {CyberOpsTheme.HEADER_PREFIX} '
        if len(content) > width - 4:
            content = f' {title.upper()} '

        padding = width - len(content) - 4
        left_pad = padding // 2
        right_pad = padding - left_pad

        return (
            f'{CyberOpsTheme.TACTICAL_CORNER_TL}{CyberOpsTheme.TACTICAL_HORIZONTAL * (width - 2)}'
            f'{CyberOpsTheme.TACTICAL_CORNER_TR}\n'
            f'{CyberOpsTheme.TACTICAL_VERTICAL} {" " * left_pad}{content}{" " * right_pad} '
            f'{CyberOpsTheme.TACTICAL_VERTICAL}\n'
        )

    @staticmethod
    def format_process_badge(badge_type: Literal['HIGH-VRAM', 'COMPUTE-HEAVY', 'DAEMON']) -> str:
        """Format a process risk badge for the process sentinel table.

        Args:
            badge_type: Type of badge (HIGH-VRAM, COMPUTE-HEAVY, DAEMON)

        Returns:
            Formatted badge string.
        """
        badges = {
            'HIGH-VRAM': '[HIGH-VRAM]',
            'COMPUTE-HEAVY': '[COMPUTE-HEAVY]',
            'DAEMON': '[DAEMON]',
        }
        return badges.get(badge_type, '')


def calculate_threat_level(
    gpu_temp: float | None,
    gpu_utilization: float | None,
    memory_utilization: float | None,
) -> ThreatLevel:
    """Calculate system threat level based on GPU metrics.

    Args:
        gpu_temp: GPU temperature in Celsius (or None if N/A)
        gpu_utilization: GPU utilization percentage (0-100, or None if N/A)
        memory_utilization: Memory utilization percentage (0-100, or None if N/A)

    Returns:
        ThreatLevel enum indicating the threat status.
    """
    threat_indicators = 0

    # Temperature thresholds
    if gpu_temp is not None and gpu_temp > 0:
        if gpu_temp > 90:  # Critical thermal
            threat_indicators += 2
        elif gpu_temp > 75:  # Elevated thermal
            threat_indicators += 1

    # GPU utilization thresholds
    if gpu_utilization is not None:
        if gpu_utilization > 90:  # Critical compute load
            threat_indicators += 2
        elif gpu_utilization > 75:  # Elevated compute load
            threat_indicators += 1

    # Memory saturation thresholds
    if memory_utilization is not None:
        if memory_utilization > 95:  # Critical memory saturation
            threat_indicators += 2
        elif memory_utilization > 80:  # Elevated memory saturation
            threat_indicators += 1

    # Determine threat level based on accumulated indicators
    if threat_indicators >= 4:
        return ThreatLevel.CRITICAL
    if threat_indicators >= 2:
        return ThreatLevel.ELEVATED
    return ThreatLevel.NOMINAL
