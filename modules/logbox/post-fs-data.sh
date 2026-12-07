#!/system/bin/sh
# Prepare LogBox directories early so the WebUI and CLI can write even before
# the first export.
mkdir -p /data/adb/logbox/backups /data/adb/logbox/exports
mkdir -p /sdcard/Download/LogBox 2>/dev/null
