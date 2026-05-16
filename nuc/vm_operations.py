import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, Optional


def _run_vmrun(vmrun_path: str, *args) -> tuple[str, str, int]:
    cmd = [vmrun_path] + list(args)
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        return result.stdout, result.stderr, result.returncode
    except subprocess.TimeoutExpired:
        return "", "vmrun command timed out after 120s", 1
    except FileNotFoundError:
        return "", f"vmrun not found at: {vmrun_path}", 1


def _find_vmx(name: str, config: dict) -> Optional[str]:
    vm_dir = Path(config["vm_base_dir"]) / name
    if not vm_dir.exists():
        return None
    vmx_files = list(vm_dir.glob("*.vmx"))
    return str(vmx_files[0]) if vmx_files else None


def _update_vmx(vmx_path: Path, name: str, cpu: int, ram: int, network: str) -> None:
    with open(vmx_path) as f:
        content = f.read()

    net_type = "bridged" if network.lower() == "bridged" else "nat"

    updates = {
        "displayName": f'"{name}"',
        "numvcpus": f'"{cpu}"',
        "cpuid.coresPerSocket": f'"{cpu}"',
        "memsize": f'"{ram}"',
        "ethernet0.connectionType": f'"{net_type}"',
        "ethernet0.present": '"TRUE"',
    }

    for key, value in updates.items():
        pattern = rf"^{re.escape(key)}\s*=.*$"
        replacement = f"{key} = {value}"
        if re.search(pattern, content, re.MULTILINE):
            content = re.sub(pattern, replacement, content, flags=re.MULTILINE)
        else:
            content += f"\n{key} = {value}"

    with open(vmx_path, "w") as f:
        f.write(content)


def list_vms(config: dict) -> Dict[str, Any]:
    vmrun = config["vmrun_path"]
    vm_base_dir = Path(config["vm_base_dir"])

    stdout, _, rc = _run_vmrun(vmrun, "list")
    running_vmx: set[str] = set()
    if rc == 0:
        for line in stdout.strip().splitlines()[1:]:
            line = line.strip()
            if line.endswith(".vmx"):
                running_vmx.add(line)

    vms = []
    if vm_base_dir.exists():
        for vm_dir in sorted(vm_base_dir.iterdir()):
            if not vm_dir.is_dir():
                continue
            vmx_files = list(vm_dir.glob("*.vmx"))
            if not vmx_files:
                continue

            vmx_path = str(vmx_files[0])
            status = "running" if vmx_path in running_vmx else "stopped"

            vm_info: Dict[str, Any] = {
                "name": vm_dir.name,
                "vmx": vmx_path,
                "status": status,
                "template": "unknown",
                "cpu": "-",
                "ram": "-",
                "disk": "-",
                "network": "-",
            }

            config_file = vm_dir / "vm_config.json"
            if config_file.exists():
                with open(config_file) as f:
                    saved = json.load(f)
                vm_info.update(saved)
                vm_info["status"] = status  # runtime status overrides saved

            vms.append(vm_info)

    return {"vms": vms}


def create_vm(
    name: str,
    template: str,
    cpu: int,
    ram: int,
    disk: int,
    network: str,
    config: dict,
) -> Dict[str, Any]:
    if not re.match(r"^[a-zA-Z0-9_-]+$", name):
        return {"error": "VM name must only contain letters, numbers, hyphens, and underscores"}

    template_dir = Path(config["template_dir"]) / template.lower()
    if not template_dir.exists():
        return {
            "error": (
                f"Template '{template}' not found at {template_dir}. "
                "Run setup.sh and add template VMs first."
            )
        }

    vm_base_dir = Path(config["vm_base_dir"])
    vm_base_dir.mkdir(parents=True, exist_ok=True)

    vm_dir = vm_base_dir / name
    if vm_dir.exists():
        return {"error": f"VM '{name}' already exists"}

    try:
        shutil.copytree(str(template_dir), str(vm_dir))
    except Exception as e:
        return {"error": f"Failed to copy template: {e}"}

    vmx_files = list(vm_dir.glob("*.vmx"))
    if not vmx_files:
        shutil.rmtree(str(vm_dir))
        return {"error": "Template has no .vmx file"}

    old_vmx = vmx_files[0]
    new_vmx = vm_dir / f"{name}.vmx"
    old_vmx.rename(new_vmx)

    for vmxf in vm_dir.glob("*.vmxf"):
        vmxf.rename(vm_dir / f"{name}.vmxf")

    try:
        _update_vmx(new_vmx, name, cpu, ram, network)
    except Exception as e:
        shutil.rmtree(str(vm_dir))
        return {"error": f"Failed to update VMX config: {e}"}

    # Resize the VMDK to the requested disk size
    vmdk_files = list(vm_dir.glob("*.vmdk"))
    # Flat/extent files contain the actual data; the descriptor is the small one
    descriptor_vmdks = [v for v in vmdk_files if not v.stem.endswith("-flat")]
    if descriptor_vmdks:
        vmdk_path = descriptor_vmdks[0]
        vdiskmanager = config.get("vdiskmanager_path", "vmware-vdiskmanager")
        try:
            result = subprocess.run(
                [vdiskmanager, "-x", f"{disk}GB", str(vmdk_path)],
                capture_output=True, text=True, timeout=300
            )
            if result.returncode != 0:
                shutil.rmtree(str(vm_dir))
                return {"error": f"Disk resize failed: {result.stderr.strip()}"}
        except FileNotFoundError:
            shutil.rmtree(str(vm_dir))
            return {"error": "vmware-vdiskmanager not found — ensure VMware Workstation is installed"}
        except subprocess.TimeoutExpired:
            shutil.rmtree(str(vm_dir))
            return {"error": "Disk resize timed out"}

    stdout, stderr, rc = _run_vmrun(config["vmrun_path"], "register", str(new_vmx))
    if rc != 0:
        shutil.rmtree(str(vm_dir))
        return {"error": f"VMware registration failed: {stderr.strip()}"}

    vm_config = {
        "name": name,
        "template": template,
        "cpu": cpu,
        "ram": ram,
        "disk": disk,
        "network": network,
        "vmx": str(new_vmx),
    }
    with open(vm_dir / "vm_config.json", "w") as f:
        json.dump(vm_config, f, indent=2)

    return {"success": f"VM '{name}' created", "vmx": str(new_vmx)}


def start_vm(name: str, config: dict) -> Dict[str, Any]:
    vmx = _find_vmx(name, config)
    if not vmx:
        return {"error": f"VM '{name}' not found"}
    _, stderr, rc = _run_vmrun(config["vmrun_path"], "start", vmx, "nogui")
    if rc != 0:
        return {"error": stderr.strip() or "vmrun start returned non-zero"}
    return {"success": f"VM '{name}' started"}


def stop_vm(name: str, config: dict, force: bool = False) -> Dict[str, Any]:
    vmx = _find_vmx(name, config)
    if not vmx:
        return {"error": f"VM '{name}' not found"}
    mode = "hard" if force else "soft"
    _, stderr, rc = _run_vmrun(config["vmrun_path"], "stop", vmx, mode)
    if rc != 0:
        return {"error": stderr.strip() or "vmrun stop returned non-zero"}
    return {"success": f"VM '{name}' stopped ({mode})"}


def delete_vm(name: str, config: dict) -> Dict[str, Any]:
    vmx = _find_vmx(name, config)
    vm_dir = Path(config["vm_base_dir"]) / name

    if not vmx and not vm_dir.exists():
        return {"error": f"VM '{name}' not found"}

    if vmx:
        _run_vmrun(config["vmrun_path"], "stop", vmx, "hard")
        _run_vmrun(config["vmrun_path"], "deleteVM", vmx)

    if vm_dir.exists():
        shutil.rmtree(str(vm_dir))

    return {"success": f"VM '{name}' deleted"}
