#!/usr/bin/env bash
# Builds a clean native Fedora x86_64 RPM directly using Fedora's rpmbuild
# (avoids electron-builder's bundled Ruby fpm libcrypt.so.1 incompatibility on Fedora 40+).
set -euo pipefail

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
UNPACKED="$APP_DIR/dist-desktop/linux-unpacked"
OUT_DIR="$APP_DIR/dist-desktop"
RPMTOP="$(mktemp -d /tmp/tb-guard-rpm.XXXXXX)"
trap 'rm -rf "$RPMTOP"' EXIT

if [ ! -d "$UNPACKED" ]; then
  echo "Building unpacked Electron app first..."
  npm --prefix "$APP_DIR" run build
  npx --prefix "$APP_DIR" electron-builder --linux dir
fi

mkdir -p "$RPMTOP"/{BUILD,RPMS,SOURCES,SPECS,SRPMS}

cat > "$RPMTOP/SPECS/tb-guard.spec" <<EOF
%define debug_package %{nil}
%define _build_id_links none

Name:           tb-guard
Version:        1.0.0
Release:        1%{?dist}
Summary:        Desktop workbench for mnawawii/tb-drug-resistance-pipeline (WHO v3 WGS)
License:        MIT
URL:            https://github.com/mnawawii/tb-drug-resistance-pipeline
AutoReqProv:    no
Requires:       gtk3, nss, libXScrnSaver, libXtst, xdg-utils, at-spi2-core

%description
Cross-platform local desktop workbench for running the Mycobacterium tuberculosis
whole-genome sequencing (WGS) drug resistance pipeline (Nextflow DSL2 + WHO v3)
without command-line setup. Research Use Only.

%install
mkdir -p %{buildroot}/opt/tb-guard
cp -a "$UNPACKED/." %{buildroot}/opt/tb-guard/
mkdir -p %{buildroot}/usr/bin
ln -sf /opt/tb-guard/tb-guard %{buildroot}/usr/bin/tb-guard
mkdir -p %{buildroot}/usr/share/icons/hicolor/512x512/apps
install -m 0644 "$APP_DIR/build/icon.png" %{buildroot}/usr/share/icons/hicolor/512x512/apps/tb-guard.png
mkdir -p %{buildroot}/usr/share/applications
cat > %{buildroot}/usr/share/applications/tb-guard.desktop <<'DESK'
[Desktop Entry]
Type=Application
Name=TB-Guard
Comment=TB Drug Resistance WGS Workbench (WHO v3 · Research Use Only)
Exec=/usr/bin/tb-guard %U
Icon=tb-guard
Terminal=false
Categories=Science;Biology;Education;
DESK

%files
/opt/tb-guard
/usr/bin/tb-guard
/usr/share/icons/hicolor/512x512/apps/tb-guard.png
/usr/share/applications/tb-guard.desktop
EOF

rpmbuild -bb --define "_topdir $RPMTOP" "$RPMTOP/SPECS/tb-guard.spec"
cp "$RPMTOP"/RPMS/x86_64/tb-guard-*.rpm "$OUT_DIR/"
ls -lh "$OUT_DIR"/tb-guard-*.rpm
