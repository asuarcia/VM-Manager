# VM Manager

Cross-machine VM management system: Windows GUI → SSH → Ubuntu Intel NUC running VMware Workstation.

```
Windows PC (GUI)  ──[SSH / Paramiko]──►  Ubuntu NUC  ──[vmrun]──►  VMware Workstation
```

---

## Prerequisites

### NUC (Ubuntu)
- VMware Workstation installed (`vmrun` available in PATH)
- Python 3.10+
- SSH server installed and running:
  ```bash
  sudo apt install openssh-server
  sudo systemctl enable --now ssh
  ```
- Your Windows PC's SSH **public key** in `~/.ssh/authorized_keys`

### Windows Host
- Python 3.10+
- SSH **private key** (RSA, Ed25519, or ECDSA) — the counterpart to the key on the NUC

---

## SSH Key Setup (do this first)

If you don't already have an SSH key pair, generate one on your **Windows PC**:

```powershell
ssh-keygen -t ed25519 -C "vm-manager"
# Accept the default path (C:\Users\you\.ssh\id_ed25519)
# Passphrase is optional but recommended
```

Then copy the public key to the NUC (do this once):

```powershell
# From Windows PowerShell:
type $env:USERPROFILE\.ssh\id_ed25519.pub | ssh YOUR_USERNAME@NUC_IP "mkdir -p ~/.ssh && cat >> ~/.ssh/authorized_keys && chmod 600 ~/.ssh/authorized_keys"
```

Or manually: open `C:\Users\you\.ssh\id_ed25519.pub`, copy the contents, paste them into `~/.ssh/authorized_keys` on the NUC.

Test it works before proceeding:
```powershell
ssh -i $env:USERPROFILE\.ssh\id_ed25519 YOUR_USERNAME@NUC_IP
# Should log in without a password prompt
```

---

## NUC Setup (run once)

```bash
# Copy the nuc/ folder to the NUC, then:
cd /path/to/nuc
sudo bash setup.sh
```

The setup script:
1. Verifies `vmrun` is present
2. Copies scripts to `/opt/vm_manager/`
3. Creates `/opt/vms/` (VM storage) and `/opt/vm_templates/` (templates)
4. Creates `/etc/vm_manager/config.json`
5. Creates/touches `/var/log/vm_manager.log`

### Adding VM Templates (required)

Templates are existing VMware VM directories that the system copies when creating new VMs.

```bash
# Ubuntu template
cp -r ~/vmware/Ubuntu22/  /opt/vm_templates/ubuntu/

# Fedora template
cp -r ~/vmware/Fedora39/  /opt/vm_templates/fedora/

# Windows template
cp -r ~/vmware/Windows11/ /opt/vm_templates/windows/
```

Each template directory must contain at least one `.vmx` file.  
**Tip:** Create a "base" VM in VMware, install the OS, shut it down cleanly, then copy it as a template.

### Test the CLI directly

```bash
python3 /opt/vm_manager/vm_manager.py list
python3 /opt/vm_manager/vm_manager.py create --name test --template ubuntu --cpu 2 --ram 4096 --disk 50 --network nat
python3 /opt/vm_manager/vm_manager.py start --name test
python3 /opt/vm_manager/vm_manager.py stop  --name test
python3 /opt/vm_manager/vm_manager.py delete --name test
python3 /opt/vm_manager/vm_manager.py logs --lines 20
```

All commands output JSON.

---

## Windows Host Setup

```powershell
cd host\
pip install -r requirements.txt
python main.py
```

### First run

1. In the **Connection** panel, fill in:
   - **Host**: NUC IP or hostname (e.g. `192.168.1.50`)
   - **Port**: `22`
   - **Username**: your Linux username on the NUC
   - **SSH Key**: path to your private key (e.g. `C:\Users\you\.ssh\id_rsa`)
   - **Script**: `/opt/vm_manager/vm_manager.py` (default)
2. Click **Save Profile**, then **Connect**.
3. The VM list refreshes automatically.

---

## VM Configuration Format

Each created VM is saved at `/opt/vms/<name>/vm_config.json`:

```json
{
  "name": "my-ubuntu-vm",
  "template": "ubuntu",
  "cpu": 2,
  "ram": 4096,
  "disk": 50,
  "network": "nat"
}
```

Fields:

| Field     | Description                                  |
|-----------|----------------------------------------------|
| `name`    | VM identifier (alphanumeric, `-`, `_`)       |
| `template`| Base OS: `ubuntu`, `fedora`, `windows`       |
| `cpu`     | vCPU count                                   |
| `ram`     | RAM in MB                                    |
| `disk`    | Disk size in GB — VMDK is resized to this value during creation |
| `network` | `nat` or `bridged`                           |

### Network modes

- **NAT** — VM shares the NUC's IP and outbound connection. Default; simplest.
- **Bridged** — VM appears as a separate device on the LAN with its own IP. Required for services that need to be reachable from other machines.

---

## Logging

Central log: `/var/log/vm_manager.log` on the NUC.

Events logged:
- VM create / start / stop / delete
- All errors
- SSH command execution results

The GUI fetches the last 20 entries over SSH via the **Refresh Logs** button (also auto-fetched after every operation).

---

## Project Structure

```
VM Manager/
├── host/
│   ├── main.py           # PyQt5 GUI (Windows)
│   ├── ssh_client.py     # Paramiko SSH — key-based auth only
│   ├── config.py         # Profile & favorites persistence (%APPDATA%/VMManager/)
│   └── requirements.txt
└── nuc/
    ├── vm_manager.py     # CLI entry point (argparse → JSON output)
    ├── vm_operations.py  # vmrun wrapper: create/start/stop/delete/list
    ├── logger.py         # File logger + log reader
    ├── config.py         # /etc/vm_manager/config.json loader
    ├── setup.sh          # One-time install script
    └── requirements.txt  # stdlib only — no pip packages needed on NUC
```

---

## Security Notes

- **Key-based SSH only** — no password auth used anywhere.
- VM names are validated (`[a-zA-Z0-9_-]+`) before being passed to any system call.
- All remote commands are built as argument lists; shell metacharacters are single-quoted. No `shell=True` subprocess calls.
- SSH host key policy is `AutoAddPolicy` for first connection. After connecting once, consider switching to `RejectPolicy` and pre-populating `~/.ssh/known_hosts`.

---

## Troubleshooting

| Symptom | Fix |
|---------|-----|
| `vmrun not found` | Install VMware Workstation; ensure it's in PATH |
| `Template 'ubuntu' not found` | Copy a VM directory into `/opt/vm_templates/ubuntu/` |
| `SSH connect failed: Authentication failed` | Confirm public key is in `~/.ssh/authorized_keys`; check key format (RSA/Ed25519) |
| `Failed to register VM` | Check VMware Workstation is licensed and running; check `/var/log/vm_manager.log` |
| GUI hangs on connect | Verify NUC IP, firewall allows port 22, SSH service is running |
