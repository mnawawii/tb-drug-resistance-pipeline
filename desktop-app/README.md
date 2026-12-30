# TB-Guard

Cross-platform desktop workbench (English default, switchable to Bahasa Indonesia) for [`mnawawii/tb-drug-resistance-pipeline`](https://github.com/mnawawii/tb-drug-resistance-pipeline) (Nextflow DSL2 · Docker/Podman BioContainers · TB-Profiler 7.0.1 · WHO v3).

> **Research Use Only:** Built for bioinformatics research and evaluation; not a validated clinical diagnostic tool.

## Install & Run by OS

### Linux (Fedora)
```bash
sudo dnf install -y dist-desktop/tb-guard-1.0.0-1.fc45.x86_64.rpm
tb-guard
```

### Other Linux Distros (Ubuntu, Debian, Arch, openSUSE, Mint)
```bash
chmod +x dist-desktop/TB-Guard-1.0.0.AppImage
./dist-desktop/TB-Guard-1.0.0.AppImage
```
*(Debian/Ubuntu `.deb` can also be built via `npm run pack:deb`)*

### macOS
Build `.dmg` on macOS (or via GitHub Actions):
```bash
npm run pack:mac
```
Requires Docker Desktop for Mac (Apple Silicon uses Rosetta 2 automatically for `linux/amd64` BioContainers).

### Windows 10 / 11
Build `.exe` installer on Windows (or via GitHub Actions):
```bash
npm run pack:win
```
Requires **WSL2** + **Docker Desktop (WSL2 backend)**. TB-Guard automatically detects WSL2, converts Windows folder paths (`C:\...` → `/mnt/c/...`), and executes Nextflow transparently inside WSL2.

## Automated Multi-OS Releases (GitHub Actions)

Push a version tag (e.g. `git tag v1.0.0 && git push origin v1.0.0`) or trigger `.github/workflows/release.yml` manually to build all installers automatically:
- Linux Universal: `*.AppImage`
- Ubuntu / Debian: `*.deb`
- Fedora: `*.rpm`
- macOS: `*.dmg`
- Windows: `*.exe`
