# Third-party components

This build pipeline downloads and/or integrates the following projects at build
time. They are not vendored in this repository unless noted.

| Component | Source | License |
| --- | --- | --- |
| APatch | https://github.com/bmax121/APatch | GPL-3.0 |
| KernelPatch | https://github.com/bmax121/KernelPatch | GPL-3.0 |
| Magisk (magiskboot only) | https://github.com/topjohnwu/Magisk | GPL-3.0 |
| SukiSU-Nova (root manager + KernelSU driver) | https://github.com/SukiSU-Nova/SukiSU-Nova | GPL-3.0 (manager) / GPL-2.0 (kernel driver) |
| SUSFS | https://gitlab.com/simonpunk/susfs4ksu | GPL-3.0-or-later |
| Droidspaces kernel patch | https://github.com/ravindu644/Droidspaces-OSS | GPL-2.0 |
| Droidspaces cgroup/NTsync/CVE patches | https://github.com/Goldzxcbug/Droidspaces_Kernel_patch | GPL-2.0 |
| NoMount | https://github.com/maxsteeel/nomount | GPL-2.0 |
| Baseband-guard | https://github.com/vc-teahouse/Baseband-guard | GPL-2.0 |
| OnePlus kernel source | https://github.com/OnePlusOSS/android_kernel_oneplus_sm8750 | GPL-2.0 |
| OnePlus vendor modules + devicetree | https://github.com/OnePlusOSS/android_kernel_modules_and_devicetree_oneplus_sm8750 | GPL-2.0 |
| OnePlus GKI common layer | https://github.com/OnePlusOSS/android_kernel_common_oneplus_sm8750 | GPL-2.0 |

The kernel source itself is fetched at build time from the repository named in
the device profile. Its license is the one declared by that repository
(normally GPL-2.0).
