#!/usr/bin/env bash
# VM Manager NUC Setup Script
# Run once as root (or with sudo) on the Ubuntu Intel NUC.
set -euo pipefail

INSTALL_DIR="/opt/vm_manager"
VM_BASE_DIR="/opt/vms"
TEMPLATE_DIR="/opt/vm_templates"
LOG_FILE="/var/log/vm_manager.log"
CONFIG_DIR="/etc/vm_manager"

echo "=== VM Manager NUC Setup ==="

# ── Verify VMware is installed ───────────────────────────────────────────────
if ! command -v vmrun &>/dev/null; then
    echo "ERROR: vmrun not found. Install VMware Workstation first:"
    echo "  https://www.vmware.com/products/workstation-pro.html"
    exit 1
fi
echo "✓ vmrun found at: $(command -v vmrun)"

# ── Create directory structure ───────────────────────────────────────────────
mkdir -p "$INSTALL_DIR"
mkdir -p "$VM_BASE_DIR"
mkdir -p "$TEMPLATE_DIR/ubuntu"
mkdir -p "$TEMPLATE_DIR/fedora"
mkdir -p "$TEMPLATE_DIR/windows"
mkdir -p "$CONFIG_DIR"
mkdir -p "$(dirname "$LOG_FILE")"

# ── Copy scripts ─────────────────────────────────────────────────────────────
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cp "$SCRIPT_DIR/vm_manager.py"   "$INSTALL_DIR/"
cp "$SCRIPT_DIR/vm_operations.py" "$INSTALL_DIR/"
cp "$SCRIPT_DIR/logger.py"       "$INSTALL_DIR/"
cp "$SCRIPT_DIR/config.py"       "$INSTALL_DIR/"

chmod +x "$INSTALL_DIR/vm_manager.py"

# ── Default config ────────────────────────────────────────────────────────────
VMRUN_PATH="$(command -v vmrun)"
cat > "$CONFIG_DIR/config.json" <<EOF
{
  "vm_base_dir": "$VM_BASE_DIR",
  "template_dir": "$TEMPLATE_DIR",
  "vmrun_path": "$VMRUN_PATH",
  "log_file": "$LOG_FILE"
}
EOF

# ── Log file permissions ──────────────────────────────────────────────────────
touch "$LOG_FILE"
# Allow the SSH user to write logs (adjust username as needed)
if [[ -n "${SUDO_USER:-}" ]]; then
    chown "$SUDO_USER" "$LOG_FILE"
    chown -R "$SUDO_USER" "$VM_BASE_DIR" "$TEMPLATE_DIR" "$INSTALL_DIR"
fi

echo ""
echo "=== Setup complete ==="
echo ""
echo "Next steps:"
echo ""
echo "1. Add VM templates (required before creating VMs):"
echo "   Copy an existing VMware VM directory into the template folder."
echo "   Example:"
echo "     cp -r ~/vmware/Ubuntu22/ $TEMPLATE_DIR/ubuntu/"
echo "     cp -r ~/vmware/Fedora39/ $TEMPLATE_DIR/fedora/"
echo "     cp -r ~/vmware/Windows11/ $TEMPLATE_DIR/windows/"
echo ""
echo "2. Test the CLI:"
echo "   python3 $INSTALL_DIR/vm_manager.py list"
echo ""
echo "3. On the Windows host, set:"
echo "   Remote Script Path: $INSTALL_DIR/vm_manager.py"
echo "   SSH User: $USER"
echo ""
echo "4. Ensure your SSH public key is in ~/.ssh/authorized_keys on this machine."
