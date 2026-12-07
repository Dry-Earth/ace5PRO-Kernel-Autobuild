#!/system/bin/sh
# Re-check the label after boot in case something reset it.

MODDIR=${0%/*}

for i in $(seq 1 30); do
    [ -e /dev/ntsync ] && break
    sleep 2
done

[ -e /dev/ntsync ] || exit 0

chmod 0666 /dev/ntsync
LABEL=$(ls -Z /dev/ntsync 2>/dev/null | awk '{print $1}')
if [ "$LABEL" != "u:object_r:ntsync_device:s0" ]; then
    chcon u:object_r:ntsync_device:s0 /dev/ntsync 2>/dev/null || true
fi

echo "[ntsync] service: $(ls -lZ /dev/ntsync 2>/dev/null)" >> /dev/kmsg
