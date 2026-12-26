"""UI theme tokens and helpers for StreamFetch (Dark & Light modes)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Palette:
    bg: str
    card: str
    card_alt: str
    border: str
    text: str
    text_muted: str
    accent: str
    accent_hover: str
    accent_text: str
    success: str
    success_bg: str
    warning: str
    warning_bg: str
    danger: str
    danger_hover: str
    danger_bg: str
    neutral_btn: str
    neutral_btn_hover: str
    input_bg: str
    badge_bg: str


DARK_PALETTE = Palette(
    bg="#0F1419",
    card="#18202A",
    card_alt="#1E2835",
    border="#2B3646",
    text="#F1F5F9",
    text_muted="#94A3B8",
    accent="#3B82F6",
    accent_hover="#2563EB",
    accent_text="#FFFFFF",
    success="#22C55E",
    success_bg="#143323",
    warning="#F59E0B",
    warning_bg="#3A280F",
    danger="#EF4444",
    danger_hover="#DC2626",
    danger_bg="#3A1619",
    neutral_btn="#263242",
    neutral_btn_hover="#334155",
    input_bg="#111821",
    badge_bg="#243040",
)

LIGHT_PALETTE = Palette(
    bg="#F3F6FA",
    card="#FFFFFF",
    card_alt="#F8FAFC",
    border="#DCE3EC",
    text="#0F172A",
    text_muted="#64748B",
    accent="#2563EB",
    accent_hover="#1D4ED8",
    accent_text="#FFFFFF",
    success="#16A34A",
    success_bg="#DCFCE7",
    warning="#D97706",
    warning_bg="#FEF3C7",
    danger="#DC2626",
    danger_hover="#B91C1C",
    danger_bg="#FEE2E2",
    neutral_btn="#E8EEF5",
    neutral_btn_hover="#DCE4EE",
    input_bg="#F8FAFC",
    badge_bg="#EEF2F7",
)


def get_palette(mode: str) -> Palette:
    return LIGHT_PALETTE if mode == "light" else DARK_PALETTE


FONT_FAMILY = "Segoe UI"
