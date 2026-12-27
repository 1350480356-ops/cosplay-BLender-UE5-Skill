"""Private, offline Studio credit reservations. Never calls a service or handles OAuth."""
import argparse
import contextlib
import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import uuid

SCHEMA = "cos-tripo-jobs-1"
CREATE = ("tripo_image_to_model", "tripo_text_to_model", "tripo_multiview_to_model")
STATES = ("reserved", "running", "uncertain", "succeeded", "failed")


def need(ok, why):
    if not ok:
        raise ValueError(why)


def digest(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def file_hash(path):
    need(path and Path(path).is_file() and Path(path).stat().st_size, "Nonempty file required")
    return digest(path)


def label(value):
    need(isinstance(value, str) and re.fullmatch(r"[\w.-]{1,160}", value)
         and value not in (".", ".."), "Use a short asset/operation ID, never a URL or token")
    return value


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     separators=(",", ":")).encode()).hexdigest()


def integer(n):
    need(type(n) is int and n >= 0, "Explicit nonnegative integer credit amount required")
    return n


def token_hash(s):
    need(isinstance(s, str) and re.fullmatch("[0-9a-f]{64}", s), "Missing or invalid SHA-256")
    return s


def read(ledger):
    data = json.loads(ledger.read_text(encoding="utf-8-sig"))
    need(data.get("schema") == SCHEMA and isinstance(data.get("jobs"), dict), "Wrong Studio ledger")
    token_hash(data["approval_sha256"])
    limit = integer(data["budget"])
    total = 0
    for asset, steps in data["jobs"].items():
        label(asset)
        need("generate" in steps and set(steps) <= {"generate", "export"}, "Bad Studio steps")
        for step, row in steps.items():
            need(row["channel"] in ("mcp", "web") and row["state"] in STATES, "Invalid Studio record")
            need(row["visibility"] in ("private", "public"), "Visibility not checked")
            need(row["visibility"] != "public" or row.get("public_ok") is True, "Publication not approved")
            label(row["key"])
            if row["channel"] == "mcp" and not row.get("existing"):
                need(row.get("creation_tool") in (CREATE if step == "generate" else ("tripo_export_model",)),
                     "Missing original MCP tool")
            total += integer(row["quote"])
            if step == "generate":
                if row.get("existing") is True:
                    token_hash(row["lookup_sha256"])
                    need(row["quote"] == 0 and row["state"] == "succeeded", "Invalid existing model")
                else:
                    token_hash(row["input_sha256"])
                    need(row["upload_ok"] is True, "Cloud input not approved")
            else:
                parent = steps["generate"]
                need(parent["state"] == "succeeded" and parent["result"] == row["source_model"]
                     and row["channel"] == parent["channel"]
                     and row["key"] != parent["key"], "Export has no matching model")
            if row["state"] == "succeeded" and row.get("existing") is not True:
                if row["channel"] == "mcp":
                    label(row["task"])
                    label(row["result"])
                elif step == "generate":
                    label(row["result"])
                if step == "export":
                    token_hash(row["mesh_sha256"])
                if row["channel"] == "web":
                    token_hash(row["evidence_sha256"])
    need(total <= limit and data["reserved"] == total, "Ledger totals inconsistent")
    return data


@contextlib.contextmanager
def locked(path):
    """An interrupted write leaves a lock. Recover by reading the existing operation first."""
    need(not path.is_symlink(), "Keep the project ledger in a regular local file")
    lock = path.with_name(path.name + ".lock")
    try:
        handle = lock.open("x", encoding="utf8")
    except FileExistsError as exc:
        raise ValueError("Ledger locked. Check for live writers and recover existing jobs first.") from exc
    try:
        with handle:
            handle.write(str(os.getpid()))
        yield
    finally:
        lock.unlink(missing_ok=True)


def commit(path, data):
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=".tripo-", suffix=".json")
    tmp = Path(name)
    try:
        with os.fdopen(fd, "w", encoding="utf8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        read(tmp)
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def action(a):
    path = a.ledger
    if a.command == "status":
        data = read(path)
        return data if not a.asset else data["jobs"][label(a.asset)]
    with locked(path):
        if a.command == "init":
            need(not path.exists(), "Reuse the existing ledger for every project revision")
            data = dict(schema=SCHEMA, budget=integer(a.budget), reserved=0,
                        approval_sha256=file_hash(a.approval), jobs={})
            commit(path, data)
            return {"action": "LOCAL_ONLY", "budget": data["budget"]}
        data = read(path)
        jobs = data["jobs"]
        asset = label(a.asset)
        steps = jobs.setdefault(asset, {})
        if a.command == "attach":
            need(not steps, "This asset already has a job. Use status.")
            model = label(a.model)
            need(not any(v.get("generate", {}).get("result") == model for v in jobs.values()),
                 "This model is already registered. Reuse its export.")
            need(a.visibility != "public" or a.allow_public, "Check public visibility first")
            steps["generate"] = dict(channel=a.channel, state="succeeded", existing=True,
                                     key=uuid.uuid4().hex, quote=0, time=now(), result=model,
                                     lookup_sha256=file_hash(a.proof), public_ok=a.allow_public,
                                     visibility=a.visibility)
            commit(path, data)
            return {"action": "EXISTING_MODEL", "model": model}
        step = a.step
        if a.command == "begin":
            if step in steps:
                old = steps[step]
                return {"action": "RECOVER_ONLY", "state": old["state"], "key": old["key"],
                        "channel": old["channel"], "task": old.get("task"),
                        "creation_tool": old.get("creation_tool")}
            need(file_hash(a.approval) == data["approval_sha256"], "Approval record does not match")
            need(a.visibility != "public" or a.allow_public, "No explicit public consent")
            quote = integer(a.quote)
            need(data["reserved"] + quote <= data["budget"], "Project cap would be exceeded")
            rec = dict(channel=a.channel, state="reserved", key=uuid.uuid4().hex, quote=quote,
                       visibility=a.visibility, public_ok=a.allow_public, time=now())
            if a.channel == "mcp" and step == "generate":
                need(a.tool in CREATE, "Give the exact --tool for recovery")
                rec["creation_tool"] = a.tool
            else:
                need(not a.tool, "Specify --tool only for MCP generation")
                if a.channel == "mcp":
                    rec["creation_tool"] = "tripo_export_model"
            if step == "generate":
                need(a.allow_upload, "Cloud input requires explicit scope authorization")
                h = file_hash(a.input)
                for other in jobs.values():
                    prev = other.get("generate")
                    if prev and h == prev.get("input_sha256"):
                        need(prev["state"] == "succeeded" and a.variant_approval
                             and file_hash(a.variant_approval) != data["approval_sha256"],
                             "Input already reserved. Recover it or document a new approved variant.")
                        rec["variant_approval_sha256"] = file_hash(a.variant_approval)
                rec.update(input_sha256=h, upload_ok=True)
            else:
                prev = steps.get("generate", {})
                need(prev.get("state") == "succeeded" and a.channel == prev["channel"]
                     and a.visibility == prev["visibility"], "Use a confirmed model from this channel")
                need(not a.input and not a.allow_upload, "Export uses the recorded model only")
                rec["source_model"] = prev["result"]
            data["reserved"] += quote
            steps[step] = rec
            commit(path, data)
            return {"action": "RESERVED_ONCE", "key": rec["key"], "source_model": rec.get("source_model"),
                    "creation_tool": rec.get("creation_tool"),
                    "unreserved": data["budget"] - data["reserved"]}
        rec = steps[step]
        need(rec["state"] not in ("failed", "succeeded"), "Terminal result is immutable")
        if a.task:
            need(rec["channel"] == "mcp" and rec.get("task", a.task) == a.task, "Different task or channel")
            rec["task"] = label(a.task)
        if a.state == "succeeded":
            if rec["channel"] == "web":
                rec["evidence_sha256"] = file_hash(a.evidence)
            else:
                need(rec.get("task"), "Missing MCP task ID")
            if step == "generate" or rec["channel"] == "mcp":
                rec["result"] = label(a.result)
            if step == "export":
                if rec["channel"] == "mcp":
                    need(rec["task"] != steps["generate"].get("task")
                         and rec["result"] != rec["source_model"], "Separate export IDs required")
                from tripo_sources import inspect_glb
                need(a.glb, "Supply the completed GLB")
                inspect_glb(a.glb)
                rec["mesh_sha256"] = file_hash(a.glb)
        rec.update(state=a.state, updated=now())
        commit(path, data)
        return {"state": rec["state"], "reserved": data["reserved"]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(required=True, dest="command")
    for cmd in ("init", "attach", "begin", "update", "status"):
        p = sub.add_parser(cmd)
        p.add_argument("ledger", type=Path)
        if cmd in ("init", "begin"):
            p.add_argument("--approval", type=Path, required=True)
        if cmd == "init":
            p.add_argument("--budget", required=True, type=int)
            continue
        p.add_argument("--asset", required=cmd != "status")
        if cmd == "status":
            continue
        if cmd in ("attach", "begin"):
            p.add_argument("--channel", choices=("mcp", "web"), required=True)
            p.add_argument("--visibility", choices=("private", "public"), required=True)
            p.add_argument("--allow-public", action="store_true")
        if cmd == "attach":
            p.add_argument("--model", required=True)
            p.add_argument("--proof", type=Path, required=True)
            continue
        p.add_argument("--step", choices=("generate", "export"), required=True)
        if cmd == "begin":
            p.add_argument("--quote", required=True, type=int)
            p.add_argument("--tool", choices=CREATE)
            p.add_argument("--input", type=Path)
            p.add_argument("--variant-approval", type=Path)
            p.add_argument("--allow-upload", action="store_true")
        else:
            p.add_argument("--state", choices=STATES[1:], required=True)
            p.add_argument("--task")
            p.add_argument("--result")
            p.add_argument("--glb", type=Path)
            p.add_argument("--evidence", type=Path)
    args = parser.parse_args(argv)
    result = action(args)
    print(json.dumps(result, ensure_ascii=False))
    return 3 if result.get("action") == "RECOVER_ONLY" else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, KeyError, TypeError, ValueError, AttributeError) as error:
        sys.exit("TRIPO_STOP " + str(error))
