#!/system/bin/sh
# Relabel /dev/ntsync so untrusted_app (Termux / Winlator / Wine) can use it.
# The kernel creates it as a misc device and ueventd has no matching rule, so
# it usually ends up as u:object_r:gpu_device:s0.

MODDIR=${0%/*}

for i in $(seq 1 20); do
    [ -e /dev/ntsync ] && break
    sleep 0.5
done

if [ ! -e /dev/ntsync ]; then
    echo "[ntsync] /dev/ntsync not found, skipping" >> /dev/kmsg
    exit 0
fi

chmod 0666 /dev/ntsync
chcon u:object_r:ntsync_device:s0 /dev/ntsync 2>/dev/null || true

echo "[ntsync] post-fs-data: $(ls -lZ /dev/ntsync 2>/dev/null)" >> /dev/kmsg
