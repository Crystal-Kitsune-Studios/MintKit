#!/usr/bin/env bash
# scripts/build-rootfs.sh — build minimal Debian rootfs for PocketMint
set -euo pipefail

SCRIPT_DIR="${SCRIPT_DIR:-$(cd "$(dirname "$0")/.." && pwd)}"
BUILD_DIR="$SCRIPT_DIR/.build"
ROOTFS="$BUILD_DIR/rootfs"
LAUNCHER_SRC="$SCRIPT_DIR/rootfs/launcher/mintos.py"
GAME_SRC="$SCRIPT_DIR/rootfs/apps"

mkdir -p "$ROOTFS"

echo "==> Bootstrapping Debian (bookworm) for arm64"
debootstrap --arch=arm64 --foreign \
  --components=main,contrib,non-free,non-free-firmware \
  bookworm "$ROOTFS" http://deb.debian.org/debian

cp /usr/bin/qemu-aarch64-static "$ROOTFS/usr/bin/"
chroot "$ROOTFS" /debootstrap/debootstrap --second-stage

# Write apt sources with non-free-firmware before installing packages
cat > "$ROOTFS/etc/apt/sources.list" <<'EOF'
deb http://deb.debian.org/debian bookworm main contrib non-free non-free-firmware
deb http://deb.debian.org/debian-security bookworm-security main contrib non-free non-free-firmware
deb http://deb.debian.org/debian bookworm-updates main contrib non-free non-free-firmware
deb http://archive.raspberrypi.com/debian/ bookworm main
EOF

echo "==> Adding Raspberry Pi apt repo"
# Import RPi apt repo signing key (must be dearmored — apt requires binary .gpg)
wget -qO- https://archive.raspberrypi.com/debian/raspberrypi.gpg.key \
  | gpg --dearmor > "$ROOTFS/etc/apt/trusted.gpg.d/raspberrypi-archive-stable.gpg"

# Add RPi repo to sources (after existing sources.list write below)

echo "==> Installing packages"
# --allow-unauthenticated on first update: keyring not fully set up yet post-debootstrap
chroot "$ROOTFS" apt-get update -qq --allow-unauthenticated
chroot "$ROOTFS" apt-get install -y --allow-unauthenticated --no-install-recommends debian-archive-keyring
# Now re-update with proper keyring in place
chroot "$ROOTFS" apt-get update -qq
chroot "$ROOTFS" apt-get install -y --no-install-recommends \
  python3 python3-pygame python3-pip \
  fbset psmisc openssh-server \
  firmware-brcm80211 wpasupplicant \
  sudo \
  alsa-utils \
  udev systemd-sysv \
  ca-certificates \
  ntp \
  raspberrypi-kernel \
  libegl1 libgles2 libgl1-mesa-dri \
  cloud-guest-utils \
  git \
  bluez bluez-tools \
  pi-bluetooth \
  nano \
  fake-hwclock \
  avahi-daemon libnss-mdns \
  python3-evdev python3-numpy
echo "==> Configuring git SSL cert path"
git config --global http.sslCAInfo /etc/ssl/certs/ca-certificates.crt 2>/dev/null || true

echo "==> Configuring hostname & users"
echo "pocketmint" > "$ROOTFS/etc/hostname"
# Fix 'unable to resolve host pocketmint' sudo warning
echo "127.0.1.1 pocketmint" >> "$ROOTFS/etc/hosts"
# gpio and spi must exist before useradd or 99-mintkit.rules silently
# discards its GROUP= lines on every boot ("Unknown group").
chroot "$ROOTFS" groupadd -f -r gpio
chroot "$ROOTFS" groupadd -f -r spi
chroot "$ROOTFS" useradd -m -s /bin/bash -G video,audio,input,render,gpio,spi,adm,systemd-journal mintkit
echo "mintkit:mintkit" | chroot "$ROOTFS" chpasswd
mkdir -p "$ROOTFS/etc/sudoers.d"
echo "mintkit ALL=(ALL) NOPASSWD:ALL" >> "$ROOTFS/etc/sudoers.d/mintkit"
chmod 440 "$ROOTFS/etc/sudoers.d/mintkit"

echo "==> Serial console (serial0 / ttyAMA0)"
chroot "$ROOTFS" systemctl enable serial-getty@ttyAMA0.service

echo "==> Copying launcher"
# Copy launcher package to /home/mintkit/launcher/
# mintos.py uses 'from launcher.X import ...' so WorkingDirectory must be /home/mintkit
cp -r "$SCRIPT_DIR/rootfs/launcher" "$ROOTFS/home/mintkit/launcher"
# Ensure package is importable
touch "$ROOTFS/home/mintkit/launcher/__init__.py"
# sleep_timer.py is imported as 'launcher.sleep' — add compat symlink
ln -sf sleep_timer.py "$ROOTFS/home/mintkit/launcher/sleep.py"
chown -R 1000:1000 "$ROOTFS/home/mintkit/"

echo "==> Copying games"
mkdir -p "$ROOTFS/home/mintkit/games"
cp -r "$GAME_SRC/." "$ROOTFS/home/mintkit/games/"
chown -R 1000:1000 "$ROOTFS/home/mintkit/games"

echo "==> Installing systemd service"
if [ ! -f "$SCRIPT_DIR/rootfs/etc/systemd/system/mintkit.service" ]; then
  echo "ERROR: rootfs/etc/systemd/system/mintkit.service not found in repo!"
  exit 1
fi
install -Dm644 "$SCRIPT_DIR/rootfs/etc/systemd/system/mintkit.service" \
  "$ROOTFS/etc/systemd/system/mintkit.service"
chroot "$ROOTFS" systemctl enable mintkit.service
echo "    mintkit.service installed and enabled."

echo "==> Installing udev rules"
install -Dm644 "$SCRIPT_DIR/rootfs/etc/udev/rules.d/99-mintkit.rules" \
  "$ROOTFS/etc/udev/rules.d/99-mintkit.rules"

echo "==> Writing wpa_supplicant.conf placeholder"
# Credentials are NOT baked in — launcher WiFi UI writes them on first use.
# This file must exist and be valid for wpa_supplicant to start without erroring.
mkdir -p "$ROOTFS/etc/wpa_supplicant"
cat > "$ROOTFS/etc/wpa_supplicant/wpa_supplicant.conf" <<'EOF'
ctrl_interface=DIR=/var/run/wpa_supplicant GROUP=netdev
update_config=1
country=US
EOF
chmod 600 "$ROOTFS/etc/wpa_supplicant/wpa_supplicant.conf"

echo "==> Network: ethernet via systemd-networkd, WiFi managed by launcher UI"
# USB ethernet (enx*) auto-configured by systemd-networkd.
# WiFi (wlan0) managed by the launcher WiFi/Network Settings UI — no baked-in creds.
mkdir -p "$ROOTFS/etc/systemd/network"
cat > "$ROOTFS/etc/systemd/network/10-eth-usb.network" <<'NETEOF'
[Match]
Name=enx*

[Network]
DHCP=yes
NETEOF
chroot "$ROOTFS" systemctl enable systemd-networkd
echo "    systemd-networkd enabled for ethernet (enx*)."

# wpa_supplicant.service is masked so systemd doesn't fight the launcher.
echo "==> Masking conflicting wpa_supplicant.service"
ln -sf /dev/null "$ROOTFS/etc/systemd/system/wpa_supplicant.service"

echo "==> Fetching Pi Zero 2W WiFi firmware (CYW43436S)"
# Try bookworm branch first, fall back to master
FWBASE_BOOKWORM="https://raw.githubusercontent.com/RPi-Distro/firmware-nonfree/refs/heads/bookworm/debian/config/brcm80211/brcm"
FWBASE_MASTER="https://raw.githubusercontent.com/RPi-Distro/firmware-nonfree/master/debian/config/brcm80211/brcm"
mkdir -p "$ROOTFS/lib/firmware/brcm"

for FW in \
    "brcmfmac43436s-sdio.bin" \
    "brcmfmac43436s-sdio.clm_blob" \
    "brcmfmac43436s-sdio.raspberrypi,model-zero-2-w.txt"; do
  OUT="$ROOTFS/lib/firmware/brcm/$FW"
  if wget -q --timeout=30 -O "$OUT" "$FWBASE_BOOKWORM/$FW" 2>/dev/null; then
    echo "  Fetched (bookworm): $FW"
  elif wget -q --timeout=30 -O "$OUT" "$FWBASE_MASTER/$FW" 2>/dev/null; then
    echo "  Fetched (master): $FW"
  else
    echo "  WARN: could not fetch $FW — WiFi firmware may be missing" >&2
    rm -f "$OUT"
  fi
done

echo "==> Adding first-boot partition expand service"
cat > "$ROOTFS/etc/systemd/system/mintkit-expand.service" <<'EOF'
[Unit]
Description=Expand root partition on first boot
ConditionPathExists=/etc/mintkit-expand-pending
After=local-fs.target
Before=mintkit.service

[Service]
Type=oneshot
ExecStart=-/usr/bin/growpart /dev/mmcblk0 2
ExecStart=/usr/sbin/resize2fs /dev/mmcblk0p2
ExecStartPost=/bin/rm -f /etc/mintkit-expand-pending
RemainAfterExit=yes

[Install]
WantedBy=multi-user.target
EOF
touch "$ROOTFS/etc/mintkit-expand-pending"
chroot "$ROOTFS" systemctl enable bluetooth.service
echo "    bluetooth.service enabled."
chroot "$ROOTFS" systemctl enable mintkit-expand.service
echo "    First-boot expand service installed."

echo "==> Writing /etc/fstab"
# errors=continue prevents the kernel from remounting ro on any fsck issue at boot
cat > "$ROOTFS/etc/fstab" <<'EOF'
/dev/mmcblk0p1  /boot  vfat  ro,defaults       0  2
/dev/mmcblk0p2  /      ext4  defaults,noatime,errors=continue  0  1
/swapfile        none   swap  sw                0  0
EOF
echo "    fstab written."

echo "==> Creating swapfile (256M) — prevents OOM kills + read-only fs on unclean shutdown"
dd if=/dev/zero of="$ROOTFS/swapfile" bs=1M count=256 status=none
chmod 600 "$ROOTFS/swapfile"
chroot "$ROOTFS" mkswap /swapfile
echo "    Swapfile created."

echo "==> Rootfs build complete: $ROOTFS"