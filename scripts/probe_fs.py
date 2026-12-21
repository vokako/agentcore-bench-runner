#!/usr/bin/env python3
"""Probe a PRIVILEGED Instances runtime for in-session mounts (NFS/EFS, Lustre, FUSE).

    .venv/bin/python scripts/probe_fs.py <agent-runtime-name>
"""
import sys
import uuid

import boto3

sys.path.insert(0, "runner")
import bench  # noqa: E402

NAME = sys.argv[1]
cp = boto3.client("bedrock-agentcore-control", region_name="us-east-1")
arn = next(r["agentRuntimeArn"] for r in bench.list_all(cp, "instances") if r["agentRuntimeName"] == NAME)
data = boto3.client("bedrock-agentcore", region_name="us-east-1", config=bench.CTRL)
sid = "probe-fs-" + uuid.uuid4().hex
SCRIPT = r"""
echo "== kernel"; uname -r; cat /etc/os-release 2>/dev/null | head -2
grep -E 'CapEff|Seccomp' /proc/self/status
echo "== /proc/filesystems (nfs/lustre/fuse)"; grep -E 'nfs|lustre|fuse|overlay' /proc/filesystems
echo "== /lib/modules"; ls /lib/modules 2>&1 | head; ls /lib/modules/$(uname -r) 2>&1 | head -3
echo "== modprobe"; for m in nfs nfsv4 lustre lnet fuse; do modprobe $m 2>&1 | head -1; echo "$m exit $?"; done
grep -E 'nfs|lustre|fuse' /proc/filesystems
echo "== /proc/modules"; grep -E '^(nfs|nfsv4|lustre|lnet|fuse|sunrpc) ' /proc/modules
echo "== /dev/fuse"; ls -l /dev/fuse 2>&1
echo "== tmpfs mount test"; mkdir -p /mnt/t && mount -t tmpfs none /mnt/t && echo mount-ok && umount /mnt/t
echo "== host /"; ls /proc/1/root/ 2>&1 | head; nsenter --version 2>&1 | head -1
echo "== nfs mount attempt (no server, expect timeout or refused, not EPERM)"
mkdir -p /mnt/n; timeout 15 mount -t nfs4 -o nfsvers=4.1,soft,timeo=20,retrans=1 127.0.0.1:/ /mnt/n 2>&1 | head -3; echo "nfs exit $?"
"""
code, out = bench.run_command(data, arn, sid, SCRIPT, timeout=300)
print(out)
print("exit", code)
try:
    data.stop_runtime_session(agentRuntimeArn=arn, runtimeSessionId=sid, qualifier="DEFAULT")
except Exception as exc:  # noqa: BLE001
    print("stop:", exc)
