# TB-Guard — Desktop Workbench

[![Status](https://img.shields.io/badge/Status-Under%20Active%20Development%20(Beta)-d97706)](#)

> [!WARNING]
> **Under Active Development (Beta / Work in Progress):** TB-Guard is actively being developed and refined alongside `tb-drug-resistance-pipeline`. Interfaces, parameters, and OS installers may change between releases.
>
> **Research Use Only:** Built for bioinformatics research and evaluation; not a validated clinical diagnostic tool.

Cross-platform desktop workbench (**English default**, switchable to **Bahasa Indonesia**) for [`mnawawii/tb-drug-resistance-pipeline`](https://github.com/mnawawii/tb-drug-resistance-pipeline) (Nextflow DSL2 · Docker/Podman BioContainers · TB-Profiler 7.0.1 · WHO v3).

## Key Features
- **Zero-CLI Onboarding & Setup:** Detects Docker/Podman, Java, Nextflow, and WSL2 (Windows), with one-click Nextflow + BioContainers setup.
- **WGS & tNGS (Deeplex / Amplicon) Modes:** Automatically pairs local `_R1`/`_R2` `.fastq.gz` files (including folder paths with spaces via clean staging symlinks) and configures appropriate QC thresholds (`wgs` vs `tngs_amplicon`).
- **Full 13-Drug WHO v3 Panel:** Displays `RIF, INH, EMB, PZA, LEV, MXF, BDQ, LZD, CFZ, DLM, AMI, STM, ETH` (`R` / `S` / `U` / `S*` heteroresistance) directly from schema-validated Results Manifest v1 JSON.
- **Monochrome A4 Print-to-PDF Reports:** Classic *booktabs* sample and batch reports ready for direct PDF export or laser printing.

## Application Preview

| Welcome & Environment Check | New Analysis (FASTQ Auto-Pairing) |
| :---: | :---: |
| ![Welcome Screen](docs/screenshots/01-welcome.png) | ![New Analysis](docs/screenshots/02-new-analysis.png) |

| Cohort Results & Sample Inspector | pDST Validation & Core-SNP Phylogeny |
| :---: | :---: |
| ![Results Matrix](docs/screenshots/03-results-matrix.png) | ![Validation & Phylogeny](docs/screenshots/04-validation-phylogeny.png) |

<p align="center">
  <img src="docs/screenshots/05-report-a4-sample.png" alt="Monochrome A4 Sample Report" width="460" />
</p>

## Install & Build by OS

### Linux (Fedora)
```bash
npm install && npm --prefix web install
npm run pack:rpm
sudo dnf install -y dist-desktop/tb-guard-*.rpm
tb-guard
```

### Other Linux Distros (Ubuntu, Debian, Arch, openSUSE, Mint)
```bash
npm run pack:linux   # builds dist-desktop/TB-Guard-*.AppImage
npm run pack:deb     # builds dist-desktop/tb-guard_*.deb (Ubuntu/Debian)
```

### macOS
```bash
npm run pack:mac     # builds dist-desktop/TB-Guard-*.dmg
```
Requires Docker Desktop for Mac (Apple Silicon uses Rosetta 2 automatically for `linux/amd64` BioContainers).

### Windows 10 / 11
```bash
npm run pack:win     # builds dist-desktop/TB-Guard Setup *.exe
```
Requires **WSL2** + **Docker Desktop (WSL2 backend)**. TB-Guard automatically detects WSL2, converts Windows paths (`C:\...` → `/mnt/c/...`), and runs Nextflow inside WSL2.

## Automated Multi-OS Releases (GitHub Actions)
Push a tag `desktop-v*` (e.g. `git tag desktop-v1.0.0-beta.1 && git push origin desktop-v1.0.0-beta.1`) or run **Actions → Desktop App Release** manually to build `.AppImage`, `.deb`, `.rpm`, `.dmg`, and `.exe` automatically.
