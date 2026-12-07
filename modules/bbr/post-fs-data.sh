#!/system/bin/sh
# Enable BBR + fq and a few conservative TCP tunables.
# Override defaults by creating /data/adb/bbr.conf, e.g.:
#   BBR_QDISC=fq
#   BBR_CC=bbr
#   BBR_FASTOPEN=3
#   BBR_MTU_PROBING=1
#   BBR_SLOW_START_AFTER_IDLE=0

MODDIR=${0%/*}
CFG=/data/adb/bbr.conf

BBR_QDISC=fq
BBR_CC=bbr
BBR_FASTOPEN=3
BBR_MTU_PROBING=1
BBR_SLOW_START_AFTER_IDLE=0

[ -f "$CFG" ] && . "$CFG"

set_sysctl() {
    [ -e "$1" ] || return 0
    echo "$2" > "$1" 2>/dev/null || true
}

if ! grep -qw bbr /proc/sys/net/ipv4/tcp_available_congestion_control 2>/dev/null; then
    echo "[bbr] bbr not available in this kernel, aborting" >> /dev/kmsg
    exit 0
fi

set_sysctl /proc/sys/net/core/default_qdisc "$BBR_QDISC"
set_sysctl /proc/sys/net/ipv4/tcp_congestion_control "$BBR_CC"
set_sysctl /proc/sys/net/ipv4/tcp_fastopen "$BBR_FASTOPEN"
set_sysctl /proc/sys/net/ipv4/tcp_mtu_probing "$BBR_MTU_PROBING"
set_sysctl /proc/sys/net/ipv4/tcp_slow_start_after_idle "$BBR_SLOW_START_AFTER_IDLE"

echo "[bbr] post-fs-data: qdisc=$(cat /proc/sys/net/core/default_qdisc 2>/dev/null) cc=$(cat /proc/sys/net/ipv4/tcp_congestion_control 2>/dev/null)" >> /dev/kmsg
