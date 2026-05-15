#!/usr/bin/env python3
"""
VM Manager CLI — runs on the Ubuntu NUC, invoked remotely via SSH.
All output is JSON so the Windows host can parse it reliably.
"""
import argparse
import json
import sys
from pathlib import Path

# Allow imports from the same directory when invoked as a script
sys.path.insert(0, str(Path(__file__).parent))

from config import load_config
from logger import get_recent_logs, setup_logger
from vm_operations import create_vm, delete_vm, list_vms, start_vm, stop_vm


def _out(result: dict) -> None:
    print(json.dumps(result))


def main() -> None:
    parser = argparse.ArgumentParser(
        description="VM Manager — remote CLI for VMware Workstation on Ubuntu"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("list", help="List all VMs with status")

    cp = sub.add_parser("create", help="Create a VM from a template")
    cp.add_argument("--name", required=True, help="VM name (alphanumeric, -, _)")
    cp.add_argument(
        "--template",
        required=True,
        choices=["ubuntu", "fedora", "windows"],
        help="Base OS template",
    )
    cp.add_argument("--cpu", type=int, default=2, help="vCPU count")
    cp.add_argument("--ram", type=int, default=4096, help="RAM in MB")
    cp.add_argument("--disk", type=int, default=50, help="Disk size in GB (informational)")
    cp.add_argument(
        "--network",
        default="nat",
        choices=["nat", "bridged"],
        help="Network mode",
    )

    sp = sub.add_parser("start", help="Start a VM")
    sp.add_argument("--name", required=True)

    tp = sub.add_parser("stop", help="Stop a VM")
    tp.add_argument("--name", required=True)
    tp.add_argument("--force", action="store_true", help="Hard power-off")

    dp = sub.add_parser("delete", help="Delete a VM and its files")
    dp.add_argument("--name", required=True)

    lp = sub.add_parser("logs", help="Retrieve recent log entries")
    lp.add_argument("--lines", type=int, default=20)

    args = parser.parse_args()
    config = load_config()
    logger = setup_logger(config)

    result: dict

    if args.command == "list":
        result = list_vms(config)
        logger.info("VM list requested")

    elif args.command == "create":
        logger.info(
            f"Creating VM: name={args.name} template={args.template} "
            f"cpu={args.cpu} ram={args.ram} disk={args.disk} network={args.network}"
        )
        result = create_vm(
            args.name, args.template, args.cpu, args.ram,
            args.disk, args.network, config
        )
        if "error" in result:
            logger.error(f"Create failed for '{args.name}': {result['error']}")
        else:
            logger.info(f"VM created: {args.name}")

    elif args.command == "start":
        logger.info(f"Start requested: {args.name}")
        result = start_vm(args.name, config)
        if "error" in result:
            logger.error(f"Start failed for '{args.name}': {result['error']}")
        else:
            logger.info(f"VM started: {args.name}")

    elif args.command == "stop":
        logger.info(f"Stop requested: {args.name} force={args.force}")
        result = stop_vm(args.name, config, args.force)
        if "error" in result:
            logger.error(f"Stop failed for '{args.name}': {result['error']}")
        else:
            logger.info(f"VM stopped: {args.name}")

    elif args.command == "delete":
        logger.info(f"Delete requested: {args.name}")
        result = delete_vm(args.name, config)
        if "error" in result:
            logger.error(f"Delete failed for '{args.name}': {result['error']}")
        else:
            logger.info(f"VM deleted: {args.name}")

    elif args.command == "logs":
        lines = get_recent_logs(args.lines, config)
        result = {"logs": lines}

    else:
        result = {"error": f"Unknown command: {args.command}"}

    _out(result)
    sys.exit(1 if "error" in result else 0)


if __name__ == "__main__":
    main()
