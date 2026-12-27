"""Read one Codex model selection. There is no model inference or history export here."""
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import threading

import blind
from blind_rules import require
from review_identity import model_name, session_choice

_NO_UI = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_PACKAGE = r"""
$ErrorActionPreference = 'Stop'
$pkg = Get-AppxPackage -Name OpenAI.Codex | Sort-Object Version -Descending | Select-Object -First 1
$bin = Join-Path $pkg.InstallLocation 'app\resources\codex.exe'
$sig = Get-AuthenticodeSignature -LiteralPath $bin
if ($sig.Status -ne 'Valid' -or $sig.SignerCertificate.Subject -notmatch 'CN=.{0,2}OpenAI') {exit 23}
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
[Console]::WriteLine($bin)
"""


def executable():
    require(os.name == "nt", "自动送审需要 Windows 版 Codex 和独立签发端。其他环境见离线交接。")
    policy, ssh = blind.host_paths()
    ps = ssh.parents[1] / "WindowsPowerShell" / "v1.0"
    command = [str(ps / "powershell.exe"), "-NoLogo", "-NoProfile", "-NonInteractive",
               "-Command", _PACKAGE]
    reply = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, cwd=ps,
                           env=dict(os.environ, PSModulePath=str(ps / "Modules")),
                           timeout=35, creationflags=_NO_UI)
    require(reply.returncode == 0, "无法验证官方 Windows Codex 桌面程序，请检查安装")
    binpath = Path(reply.stdout.decode("utf-8-sig").strip())
    allowed = policy.parents[1] / "WindowsApps"
    require(binpath.is_absolute() and binpath.is_relative_to(allowed) and
            binpath.is_file() and not binpath.is_symlink() and
            re.fullmatch(r"OpenAI\.Codex_[0-9.]+_x64__2p2nqsd0c76g0/app/resources/codex\.exe",
                         binpath.relative_to(allowed).as_posix(), re.IGNORECASE),
            "Codex 桌面程序位置不符合预期")
    return binpath


def selection(requested, thread_id, read):
    if requested is not None:
        requested = model_name(requested)
    if thread_id:
        require(re.fullmatch(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}", thread_id, re.I),
                "当前会话标识无效，无法确认模型")
        chosen = session_choice(read("thread/read", dict(threadId=thread_id, includeTurns=False)), thread_id)
        require(requested is None or chosen == requested, "命令给定的模型与当前会话不同，请遵从用户选择")
        return chosen, "thread"
    require(requested is not None,
            "在目标 Codex 会话中运行，或由用户在独立终端显式指定 --model。未猜测账户默认模型。")
    return requested, "explicit"


def resolve_model(requested=None):
    """Metadata is local to this process. Neither review session receives the production thread ID."""
    thread_id = os.environ.get("CODEX_THREAD_ID")
    if not thread_id:
        return selection(requested, None, None)
    exe = executable()
    with tempfile.TemporaryDirectory(prefix="cos-select-") as tmp:
        env = dict(os.environ, TEMP=tmp, TMP=tmp, TMPDIR=tmp)
        for k in ("CODEX_THREAD_ID", "CODEX_TURN_ID", "RUST_LOG", "RUST_BACKTRACE"):
            env.pop(k, None)
        command = [str(exe), "app-server", "--listen", "stdio://", "--forced-login-method",
                   "chatgpt", "--log-dir", tmp]
        with subprocess.Popen(command, cwd=tmp, env=env, stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              creationflags=_NO_UI) as proc:
            timer = threading.Timer(45, lambda: proc.kill() if proc.poll() is None else None)
            timer.daemon = True
            timer.start()
            seq = 0

            def send(body):
                proc.stdin.write(json.dumps(body, ensure_ascii=True).encode() + b"\n")
                proc.stdin.flush()

            def rpc(method, params):
                nonlocal seq
                seq += 1
                send(dict(method=method, params=params, id=seq))
                while True:
                    line = proc.stdout.readline(4 * 1024**2)
                    require(line and line.endswith(b"\n"), "无法读取本次 Codex 会话的模型")
                    msg = json.loads(line)
                    if "id" not in msg:
                        continue
                    require(msg["id"] == seq and "method" not in msg and "error" not in msg,
                            "Codex 未提供本次选择的模型。请在原会话重试，禁止静默切换。")
                    return msg["result"]

            try:
                rpc("initialize", dict(clientInfo=dict(name="cos_model_choice", version="1.2.3"),
                                       capabilities=dict(experimentalApi=True)))
                send(dict(method="initialized", params={}))
                return selection(requested, thread_id, rpc)
            finally:
                timer.cancel()
                proc.stdin.close()
                try:
                    proc.wait(5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
