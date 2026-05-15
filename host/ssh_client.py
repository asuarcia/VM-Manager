"""
Paramiko-based SSH client.  Key-based auth only — no passwords.
Each public method runs the remote vm_manager.py CLI and returns a parsed dict.
"""
import json
from typing import Any, Dict, List, Optional

import paramiko


class SSHClient:
    def __init__(self) -> None:
        self._client: Optional[paramiko.SSHClient] = None
        self._profile: dict = {}

    # ── Connection ────────────────────────────────────────────────────────────

    def connect(self, host: str, port: int, username: str, key_path: str) -> None:
        """Open SSH connection using a private key file."""
        client = paramiko.SSHClient()
        client.set_missing_host_key_policy(paramiko.AutoAddPolicy())

        try:
            pkey = self._load_key(key_path)
            client.connect(
                hostname=host,
                port=port,
                username=username,
                pkey=pkey,
                timeout=10,
                allow_agent=False,
                look_for_keys=False,
            )
        except Exception as e:
            raise ConnectionError(f"SSH connect failed: {e}") from e

        self._client = client
        self._profile["host"] = host

    def disconnect(self) -> None:
        if self._client:
            self._client.close()
            self._client = None

    def is_connected(self) -> bool:
        if not self._client:
            return False
        transport = self._client.get_transport()
        return transport is not None and transport.is_active()

    # ── VM operations ─────────────────────────────────────────────────────────

    def list_vms(self, profile: dict) -> Dict[str, Any]:
        return self._run(profile, "list")

    def create_vm(
        self,
        profile: dict,
        name: str,
        template: str,
        cpu: int,
        ram: int,
        disk: int,
        network: str,
    ) -> Dict[str, Any]:
        return self._run(
            profile,
            "create",
            "--name", name,
            "--template", template.lower(),
            "--cpu", str(cpu),
            "--ram", str(ram),
            "--disk", str(disk),
            "--network", network.lower(),
        )

    def start_vm(self, profile: dict, name: str) -> Dict[str, Any]:
        return self._run(profile, "start", "--name", name)

    def stop_vm(self, profile: dict, name: str, force: bool = False) -> Dict[str, Any]:
        args = ["stop", "--name", name]
        if force:
            args.append("--force")
        return self._run(profile, *args)

    def delete_vm(self, profile: dict, name: str) -> Dict[str, Any]:
        return self._run(profile, "delete", "--name", name)

    def get_logs(self, profile: dict, lines: int = 20) -> Dict[str, Any]:
        return self._run(profile, "logs", "--lines", str(lines))

    # ── Internals ─────────────────────────────────────────────────────────────

    def _run(self, profile: dict, *args) -> Dict[str, Any]:
        if not self.is_connected():
            return {"error": "Not connected to NUC"}

        python = profile.get("python_path", "/usr/bin/python3")
        script = profile.get("remote_script", "/opt/vm_manager/vm_manager.py")

        # Build command list; shell=False equivalent via SSH exec_command with
        # no special shell metacharacters — args are already validated upstream.
        safe_args: List[str] = [python, script] + [str(a) for a in args]
        cmd = " ".join(self._quote(a) for a in safe_args)

        try:
            _, stdout, stderr = self._client.exec_command(cmd, timeout=90)  # type: ignore[union-attr]
            out = stdout.read().decode("utf-8", errors="replace").strip()
            err = stderr.read().decode("utf-8", errors="replace").strip()

            if out:
                try:
                    return json.loads(out)
                except json.JSONDecodeError:
                    return {"error": f"Non-JSON response: {out[:300]}"}
            if err:
                return {"error": err[:500]}
            return {"error": "Empty response from NUC"}
        except Exception as e:
            return {"error": f"SSH exec error: {e}"}

    @staticmethod
    def _quote(s: str) -> str:
        """Minimal shell quoting — wrap in single-quotes, escape any embedded ones."""
        return "'" + s.replace("'", "'\\''") + "'"

    @staticmethod
    def _load_key(path: str) -> paramiko.PKey:
        """Try RSA, then Ed25519, then ECDSA key formats."""
        for cls in (paramiko.RSAKey, paramiko.Ed25519Key, paramiko.ECDSAKey):
            try:
                return cls.from_private_key_file(path)
            except paramiko.SSHException:
                continue
            except Exception:
                continue
        raise ValueError(f"Could not load private key from {path} (tried RSA, Ed25519, ECDSA)")
