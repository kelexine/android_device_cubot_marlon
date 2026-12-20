# Cubot P50 (marlon) Device Tree

Device tree for Cubot P50 (`P50` / `marlon` / `v956`, MediaTek MT6765 / MT6762).

## Hardware

| Component | Spec |
| :--- | :--- |
| SoC | MediaTek MT6765 / MT6762 |
| CPU | 4x Cortex-A53 @ 2.3 GHz + 4x Cortex-A53 @ 1.8 GHz |
| GPU | PowerVR Rogue GE8320 |
| RAM / Storage | 6 GB LPDDR4X / 128 GB eMMC 5.1 |
| Battery | 4200 mAh |
| Display | 720x1520, 6.21" IPS |
| TEE | TrustKernel (Keymaster 4.0, Gatekeeper 1.0) |
| Stock OS | Android 11 (RP1A.200720.011) |
| Kernel | Linux 7.3 (`android_kernel_cubot_mt6765-7.3`, branch `marlon-7.3`) |

## Build

```bash
source build/envsetup.sh
lunch lineage_marlon-userdebug
m bacon -j$(nproc)
```

## Branch

| Branch | Target | Android |
| :--- | :--- | :--- |
| `axion` | AxionOS / LineageOS | 16 |

## Commits

- Conventional Commits: `<type>(<scope>): <summary>`
- Sign off commits (`git commit -s`).

## License

SPDX-License-Identifier: Apache-2.0
