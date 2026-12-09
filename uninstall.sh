#!/bin/sh
# Remove a per-user LinkBridge installation created by install.sh.

set -eu

DATA_DIR="${LINKBRIDGE_HOME:-$HOME/.local/share/linkbridge}"
BIN_DIR="${LINKBRIDGE_BIN:-$HOME/.local/bin}"
APPS_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
LAUNCHER="$BIN_DIR/linkbridge"

# Current installation.
if [ -f "$LAUNCHER" ] && grep -q "LinkBridge launcher" "$LAUNCHER" 2>/dev/null; then
    rm -f "$LAUNCHER"
    echo "Removed $LAUNCHER"
fi

if [ -f "$APPS_DIR/linkbridge.desktop" ]; then
    rm -f "$APPS_DIR/linkbridge.desktop"
    echo "Removed $APPS_DIR/linkbridge.desktop"
fi

if [ -d "$DATA_DIR" ]; then
    rm -rf "$DATA_DIR"
    echo "Removed $DATA_DIR"
fi

# Pre-rebrand installation, if present.
LEGACY_DATA="$HOME/.local/share/pda-replica"
LEGACY_BIN="$HOME/.local/bin/pdareplica"
if [ -f "$LEGACY_BIN" ] && grep -q "pda-replica launcher" "$LEGACY_BIN" 2>/dev/null; then
    rm -f "$LEGACY_BIN"
    echo "Removed legacy $LEGACY_BIN"
fi
if [ -d "$LEGACY_DATA" ]; then
    rm -rf "$LEGACY_DATA"
    echo "Removed legacy $LEGACY_DATA"
fi

if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database "$APPS_DIR" >/dev/null 2>&1 || true
fi

echo "LinkBridge uninstalled."
