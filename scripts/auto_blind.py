"""Automatic Codex review client. Run from this package. No global skill import or local signing."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import zipfile

LOCAL = Path(__file__).resolve().parent
for module in ("blind", "blind_rules", "review_identity", "codex_selection", "detail_gate", "review_grid"):
    local_file = LOCAL / (module + ".py")
    if not local_file.is_file() or local_file.resolve()!=local_file:
        sys.exit("BLIND_PENDING 本包文件缺失或为外部链接，请完整解压当前 ZIP。")
sys.path.insert(0, str(LOCAL))
import blind
import blind_rules as rules
from codex_selection import resolve_model
from review_identity import MODE, model_name, signed_run

def configured():
    rules.require(os.name == "nt", "这台设备可用 blind.py 离线交接。自动签发要求 Windows x64")
    public, _ = blind.host_paths()
    rules.require(public.is_file(), "本机尚未配置签发端。由监督管理员首次部署或使用离线交接，无需另装同名 Skill")
    policy, _ = blind.policy()
    root = public.parent
    agent = root / 'Issuer' / 'CosBlindIssuer.exe'
    rules.require(os.name == "nt" and agent.is_file() and not agent.is_symlink()
                  and agent.resolve() == agent and root.resolve()==root,
                  "没有受保护的签发服务。请由监督管理员完成一次性安装或使用离线交接")
    return policy, agent


class IssuerBusy(ValueError):
    """The single local pipe did not accept a read-only CHECK in time."""


def dispatch(operation, archive=None, *, timeout=None):
    rules.require(operation in ("CHECK", "ISSUE") and (operation == "ISSUE") == bool(archive),
                  "不支持的操作")
    _, broker = configured()
    cmd = [str(broker), operation]
    if archive:
        cmd.append(str(archive))
    messages=[]
    with tempfile.TemporaryFile() as reply:
        with subprocess.Popen(cmd, stdout=reply, stderr=subprocess.PIPE,
                              stdin=subprocess.DEVNULL, cwd=str(broker.parent),
                              creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0)) as proc:
            if timeout is None:
                stream=proc.stderr
            else:
                try:
                    _,diagnostics=proc.communicate(timeout=timeout)
                except subprocess.TimeoutExpired as error:
                    # Only stop the local client that this call owns. The shared issuer is untouched.
                    proc.kill()
                    proc.wait(timeout=10)
                    raise ValueError('BALANCED_HOLD 本机等待已停止，核对签发端进度后再决定是否续接。已提交的批次可能仍在运行') from error
                stream=diagnostics.splitlines()
            for line in stream:
                v = line.decode("utf-8", "replace").strip()
                try:
                    v = json.loads(v)
                except ValueError:
                    pass
                if isinstance(v, str):
                    messages.append(v[:300])
                    print(v[:300], file=sys.stderr, flush=True)
        reply.seek(0)
        output = reply.read()
    if not output and operation=="CHECK" and any(
            token in msg.lower() for msg in messages for token in
            ("信号灯超时","所有管道实例都在使用中","semaphore timeout","all pipe instances are busy")):
        raise IssuerBusy("本机签发端繁忙，未送出图证")
    rules.require(output, "没有有效回件，请核查本机签发程序")
    body = json.loads(output)
    rules.require(proc.returncode == 0 and body["status"] != "HOLD",
                  "独立签发暂停 · " + str(body.get("reason", "请核查服务与 ChatGPT 登录")))
    return body


def validate_service(policy, report):
    rules.require(report.get("status") == "ISSUER_READY" and report.get("login") == "chatgpt" and
                  report.get("protocol") == MODE, "需升级到支持指定模型的 Windows 签发服务")
    user, reviewer = report["builder"], report["reviewer"]
    rules.require(user in policy["builders"] and reviewer in policy["reviewers"] and user != reviewer,
                  "制作和签发身份不匹配")
    key = policy["reviewers"][reviewer].split()[1]
    expected = "SHA256:" + base64.b64encode(hashlib.sha256(base64.b64decode(key)).digest()).decode().rstrip("=")
    docs = [ (blind.ROOT/'references'/f).read_text('utf-8') for f in ('visual-mandate.md','reviewer-brief.md') ]
    mandate = rules.fingerprint([*docs,rules.judge_guide()])
    rules.require(report["fingerprint"] == expected and report["minimum"] == policy["minimum"] and
                  report["photos"] == len(rules.catalog()) == 28 and report.get('mandate') == mandate,
                  "系统登记、照片库或判读要求不匹配")
    return user, reviewer


def available(wait_seconds):
    # Never retry ISSUE. Only the read-only CHECK may queue on a known busy signal.
    if not wait_seconds:
        return dispatch("CHECK")
    rules.require(0<wait_seconds<=900,"排队上限为 900 秒")
    cutoff=time.monotonic()+wait_seconds
    while True:
        left=cutoff-time.monotonic()
        if left<1:
            raise IssuerBusy("BALANCED_BUSY 签发端仍忙，保留本轮图证")
        try:
            return dispatch("CHECK",timeout=max(1,int(left)))
        except IssuerBusy:
            left=cutoff-time.monotonic()
            if left<=35:
                raise
            print("BALANCED_WAIT 签发端忙，只等待可用性自检，未发送图证",file=sys.stderr,flush=True)
            time.sleep(min(30,left-25))


def doctor(requested=None,wait_seconds=0):
    policy,_ = configured()
    report = available(wait_seconds)
    user, reviewer = validate_service(policy, report)
    model, origin = resolve_model(requested)
    return dict(status="ISSUER_READY", protocol=MODE, model=model, selected_by=origin,
                builder=user, reviewer=reviewer, minimum=report["minimum"], photos=report["photos"])


def locked_copy(path, raw):
    if path.exists():
        rules.require(path.is_file() and not path.is_symlink() and path.read_bytes() == raw,
                      "回件目录内容冲突，禁止覆盖")
        return
    with path.open("xb") as f:
        f.write(raw)


def package(packet, manifest, model, archive):
    """No scene, paths, author, observations, request text, prior scores or thread ID."""
    names = ["manifest.json", "rubric.json"] + [name + ".png" for name in manifest["images"]]
    with zipfile.ZipFile(archive, "x", compression=zipfile.ZIP_STORED) as z:
        z.writestr("selection.json", rules.canonical(dict(protocol=MODE, model=model_name(model))))
        for name in names:
            p = packet / name
            rules.require(p.is_file() and p.resolve()==p and p.parent==packet, "证据文件不可为链接")
            # Use anonymous entry names and no metadata from the original files.
            z.writestr(name, p.read_bytes())


def audit_model(audit, answer, stage, count, model):
    rules.require(audit["case"] == answer["case"] and
                  audit["sha256"] == hashlib.sha256(rules.canonical(answer)).hexdigest() and
                  audit["subjects"] == count and audit["stage"] == stage and
                  audit["batches"] == len(audit["reviews"]), "签发附件与当前证据不一致")
    expected = signed_run(answer["case"], model, audit["reviews"], count)
    rules.require(expected == answer["run"], "签发记录未绑定本轮模型或双会话证据")


def send_packet(packet, out, info, *, budget=None):
    manifest, photos = blind.review_packet(packet)
    case = rules.fingerprint(manifest)
    with tempfile.TemporaryDirectory(prefix="cos-review-") as directory:
        archive = Path(directory) / "evidence.zip"
        package(packet, manifest, info["model"], archive)
        if budget is not None:
            response = dispatch("ISSUE", archive,timeout=budget.timeout())
        else:
            response = dispatch("ISSUE", archive)
    rules.require(response.get("case") == case, "签发回件不属于本轮图证")
    out.mkdir(exist_ok=True)
    rules.require(out.resolve() == out, "回执目录不可使用链接")
    if response["status"] == "REVIEW_HOLD":
        locked_copy(out / "复核退回.json", rules.canonical(response["issues"]))
        return response
    rules.require(response["status"] == "SIGNED" and response["reviewer"] == info["reviewer"], "缺少独立签发")
    raw = base64.b64decode(response["decision"], validate=True)
    answer = json.loads(raw)
    signature = response["signature"]
    rules.require(raw == rules.canonical(answer) and answer["case"] == case and
                  answer["reviewer"] == info["reviewer"] and answer["run"] == response["run"], "签发内容不符")
    blind.authenticate(dict(builder=info["builder"]), answer, signature)
    rules.evaluate(manifest, answer, photos)
    audit = response["audit"]
    audit_model(audit, answer, manifest["stage"], len(manifest["subjects"]), info["model"])
    locked_copy(out / "decision.json", raw)
    locked_copy(out / "decision.json.sig", signature.encode("ascii"))
    locked_copy(out / "复核记录.json", rules.canonical(audit))
    return response


def run(a):
    record=rules.read(a.sheet)
    if 'balanced' not in record:
        rules.require(record.get('schema')!='cos-balanced-detail-1','中档分区缺少时间记录')
        for folder in a.sheet.resolve().parents:
            cfg=folder/'审片清单.json'
            if cfg.is_file():
                rules.require(rules.read(cfg).get('review_mode')!='balanced',
                              '本项目使用中档，请通过 review_flow.py submit 绑定本轮表单')
                break
        return _run(a)
    import review_budget
    with review_budget.Dispatch(a.sheet.resolve(strict=True),a.stage,a.role) as budget:
        result=_run(a,budget)
        budget.finish(result)
        result["budget"]=review_budget.snapshot(budget.data,live=True)
        return result


def _run(a,budget=None):
    sheet = a.sheet.resolve(strict=True)
    root = sheet.parent
    rules.require(not a.sheet.is_symlink() and not sheet.is_relative_to(blind.ROOT),
                  "只能提交实际项目内的正常记录")
    if a.stage == "detail":
        rules.require(a.scene and sheet.name == "review.json", "局部审片阶段必须指定原工程和 review.json")
        import detail_gate
        detail_gate.read_capture(root, a.scene.resolve(strict=True))
    else:
        rules.require(a.scene is None, "--scene 只用于局部审片")
    if a.stage == "frame":
        rules.require(a.role and a.root, "整幅检查需要 --root 和 --role")
    else:
        rules.require(not a.role and not a.root, "仅 frame 接受 --root 和 --role")
    original = rules.read(sheet)
    existed = "blind_receipt" in original
    marker = original.get("blind_ticket", {})
    if existed:
        info=None
    elif budget is None:
        info=doctor(a.model)
    else:
        if a.stage=='frame':
            rules.require(a.root.resolve()==budget.root,'整图应绑定本版中档交付目录')
        budget.preflight()
        allowance=budget.timeout()
        rules.require(allowance>60,"BALANCED_HOLD 当前阶段不足一分钟，不排队")
        info=doctor(a.model,min(900,allowance-30))
    selected = None if existed else info["model"]
    origin = "stored" if existed else info["selected_by"]
    if budget is not None and not existed:
        rules.require(origin=="thread","中档需由当前 Codex 会话确认用户选定的模型")
    if marker:
        rules.require(marker["stage"] == a.stage and marker["role"] == a.role and
                      (existed or marker["builder"] == info["builder"]), "请核对实际送审阶段与建模代号")
    if existed:
        summary = blind.inspect(original, root, a.stage, a.role)
        rules.require(summary.get("verified"), "已记录的签名无法复核。保留旧版并核查输入")
        cached = True
        archive = None
        answer = original["blind_receipt"]["answer"]
        if answer["run"].startswith("paired2_"):
            archive = root / "盲审回执" / (a.stage+"-"+summary["case"]) / "签发"
            rules.require(archive.resolve()==archive, "回执目录不可使用链接")
            audit = rules.read(archive/"复核记录.json")
            selected = audit["reviews"][0]["model"]
            audit_model(audit, answer, a.stage, len(answer["rows"]), selected)
            if a.model or os.environ.get("CODEX_THREAD_ID"):
                current,_=resolve_model(a.model)
                rules.require(current==selected, "已有记录由另一模型签发，已保留且未重抽")
        elif a.model:
            rules.require(False, "原有签发记录未声明模型，只能按原版离线验签")
    else:
        base = root / "盲审回执"
        base.mkdir(exist_ok=True)
        rules.require(base.resolve() == base, "请使用实际工程目录")
        holder = Path(tempfile.mkdtemp(dir=base, prefix=a.stage+"-"))
        packet = holder / "匿名图证"
        archive = None
        receipt = blind.export_packet(sheet, a.stage, info["builder"], packet, a.role, a.root)
        print("BLIND_EXPORTED", receipt["stage"], receipt["subjects"], "项", receipt["images"],
              "图", file=sys.stderr, flush=True)
        manifest,_ = blind.review_packet(packet)
        token = rules.fingerprint(manifest)
        receipt_dir = base / (a.stage + "-" + token)
        receipt_dir.mkdir(exist_ok=True)
        rules.require(receipt_dir.resolve() == receipt_dir, "回执目录异常")
        archive = receipt_dir / "签发"
        if budget is not None:
            budget.before(manifest,token,selected)
            response = send_packet(packet,archive,info,budget=budget)
        else:
            response = send_packet(packet, archive, info)
        if response["status"] == "REVIEW_HOLD":
            return dict(status="REVIEW_HOLD", signed=False, passed=False, issues=response["issues"],
                        evidence=str(archive), model=selected, cached=response.get("cached",False))
        if budget is not None:
            budget.timeout()
        # Reconstruct the case against the original files. apply records valid rejections as well.
        blind.apply(sheet, archive / "decision.json", archive / "decision.json.sig")
        summary = blind.inspect(rules.read(sheet), root, a.stage, a.role)
        rules.require(summary.get("verified"), "签发后本地复核失败")
        cached = response["cached"]
    review_passed = summary["passed"]
    technical = None
    if a.stage == "detail":
        proc = subprocess.run([sys.executable, "-B", "-X", "utf8", str(blind.HERE/"detail_gate.py"),
                               "check", str(root), "--scene", str(a.scene.resolve())],
                              env=os.environ.copy(),
                              stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
        log = proc.stdout.decode("utf-8", "replace")
        print(log.rstrip(),file=sys.stderr,flush=True)
        technical = proc.returncode == 0 and "DETAIL_OK" in log
    passed = review_passed and technical is not False
    return dict(status="DETAIL_OK" if passed and technical else
                       "BLIND_RECORDED" if passed else "REWORK",
                passed=passed,verified=True,technical=technical,stage=a.stage,role=a.role,
                model=selected, selected_by=origin, pairing_verified=bool(selected),
                case=summary["case"],minimum=summary["minimum"],threshold=summary["threshold"],
                issues=summary["errors"][:24],low=summary["below"][:24],
                reused=existed or cached,receipt=str(archive) if archive else "原表内已签发")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="action",required=True)
    check=sub.add_parser("doctor", help="Verify model, service, login and trust without model inference")
    check.add_argument("--wait-seconds",type=int,default=0,help="Bounded local availability checks only, up to 900 seconds")
    task=sub.add_parser("run", help="Export, independently inspect, countersign and verify this sheet")
    task.add_argument("stage", choices=blind.LEVELS)
    task.add_argument("sheet", type=Path)
    task.add_argument("--scene", type=Path)
    task.add_argument("--root", type=Path)
    task.add_argument("--role", choices=blind.FRAME_ROLES)
    for cmd in (check, task):
        cmd.add_argument("--model", help="User-selected ID for standalone use. Cannot override an active Codex thread.")
    a=p.parse_args()
    result=doctor(a.model,a.wait_seconds) if a.action=="doctor" else run(a)
    print(json.dumps(result,ensure_ascii=False,indent=2))
    return 2 if result.get("passed") is False else 0


if __name__=="__main__":
    try:
        sys.exit(main())
    except blind.EXCEPTIONS as exc:
        print("BLIND_PENDING",str(exc)[:420],"· references/auto-review.md",file=sys.stderr)
        sys.exit(2)
