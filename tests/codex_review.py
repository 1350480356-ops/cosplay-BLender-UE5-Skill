"""Public client and service contract. No model, signing, network or installed service required."""
import copy
import hashlib
import io
import json
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "supervisor"))
sys.path.insert(0, str(ROOT / "scripts"))
import auto_blind as client
import blind_rules as rules
import codex_selection as selection
from review_identity import signed_run, MODE
from transport import Isolated


def refused(action):
    try:
        action()
    except (RuntimeError, KeyError, ValueError, TypeError):
        return
    raise AssertionError("Expected refusal")


def test_model():
    with tempfile.TemporaryDirectory() as td:
        with patch.object(client.blind, "host_paths", return_value=(Path(td)/"not-enrolled",None)), \
             patch.object(client, "dispatch", side_effect=AssertionError("No service call allowed")):
            refused(lambda: client.doctor())
    session = "12345678-1234-1234-1234-123456789abc"
    def lookup(method, body):
        assert method == "thread/read"
        assert body == dict(threadId=session, includeTurns=False)
        return dict(thread=dict(id=session, model="vision-test", modelProvider="openai",
                                preview="excluded-private-test", turns=[]))
    assert selection.selection(None, session, lookup) == ("vision-test", "thread")
    assert selection.selection("vision-standalone", None, None) == ("vision-standalone", "explicit")
    refused(lambda: selection.selection("other", session, lookup))
    refused(lambda: selection.selection(None, None, lookup))
    refused(lambda: selection.selection("latest", None, lookup))
    refused(lambda: selection.selection("vision\nbad", None, lookup))
    refused(lambda: selection.selection(None, session, lambda *_: dict(thread=dict(
        id=session, model="vision-test", modelProvider="openai", turns=[{}]))))


def fake_run(*, wrong=False, swap=False, tools=False, repeat=False, missing=False, nonvisual=False):
    pending = []
    called = []
    def handle(message):
        key = message["method"]
        p = message["params"]
        if key == "initialized":
            return
        result = {}
        more = []
        if key == "account/read":
            result = dict(account=dict(type="chatgpt"))
        elif key == "model/list":
            result = dict(data=[] if missing else [
                dict(model="vision-test", inputModalities=["text"] if nonvisual else ["image"],
                     supportedReasoningEfforts=[dict(reasoningEffort="medium")])])
        elif key == "thread/start":
            assert p["model"] == "vision-test" and not p["dynamicTools"] and not p["environments"]
            assert p["ephemeral"] and p["isolatedDynamicTools"] and p["sandbox"]=="read-only"
            assert "threadId" not in p and p["approvalPolicy"]=="never"
            tid = "session" if repeat else "session"+str(len(called))
            result = dict(thread=dict(id=tid, ephemeral=True, turns=[]),
                          isolatedDynamicTools=not tools, modelProvider="openai",
                          model="other" if wrong else p["model"],
                          sandbox={"type":"readOnly"}, approvalPolicy="never")
        elif key == "turn/start":
            assert p["model"] == "vision-test" and p["effort"] == "medium"
            called.append(p["threadId"])
            tid = p["threadId"]
            turn = "turn"+str(len(called))
            result = dict(turn=dict(id=turn))
            if swap:
                more.append(dict(method="model/rerouted",
                                 params=dict(threadId=tid,turnId=turn,toModel="other")))
            more.extend([dict(method="item/completed",params=dict(threadId=tid,turnId=turn,
                         item=dict(type="agentMessage",text='{"test":true}'))),
                         dict(method="turn/completed",params=dict(threadId=tid,
                         turn=dict(status="completed",id=turn)))])
        elif key not in ("initialize","thread/unsubscribe"):
            raise AssertionError(key)
        pending.extend([dict(id=message["id"],result=result), *more])
    api = Isolated(send=handle, receive=lambda:pending.pop(0), status=lambda _:None, model="vision-test")
    for label in ("read","confirm"):
        assert api.review(label,"isolated",[],{})=={"test":True}
    assert len(set(called))==2 and {e["model"] for e in api.audit}=={"vision-test"}


def test_records():
    case = "a"*64
    pair = dict(model="vision-test",approval_model="vision-test",rows=2,reader="read",
                checker="confirm",verified=True)
    answer = dict(case=case, run=signed_run(case,"vision-test",[pair],2))
    audit = dict(case=case, subjects=2, stage="detail", batches=1, reviews=[pair],
                 sha256=hashlib.sha256(rules.canonical(answer)).hexdigest())
    def check(record, expected="vision-test"):
        client.audit_model(record,answer,"detail",2,expected)
    check(audit)
    refused(lambda: check(audit,"other"))
    for k,v in (("verified",False),("model","other"),("approval_model","other"),
                ("rows",3),("reader","confirm"),("reader","changed-id")):
        changed=copy.deepcopy(audit)
        changed["reviews"][0][k]=v
        refused(lambda: check(changed))
    refused(lambda: signed_run(case,"vision-test",[pair,pair],4))
    refused(lambda: signed_run(case,"vision-test",[],2))
    refused(lambda: client.validate_service({},{"status":"ISSUER_READY","login":"chatgpt"}))


def test_transport_boundary():
    with tempfile.TemporaryDirectory() as td:
        root=Path(td).resolve()
        for name in ("observations.json","private-scene.blend","private.png","request.txt"):
            (root/name).write_bytes(b"excluded-private-test")
        for name in ("manifest.json","rubric.json","A1.png"):
            (root/name).write_bytes(b"fixture")
        mem=io.BytesIO()
        client.package(root,{"images":{"A1":{}}},"vision-test",mem)
        with zipfile.ZipFile(mem) as z:
            assert set(z.namelist())=={"manifest.json","rubric.json","selection.json","A1.png"}
            assert json.loads(z.read("selection.json"))==dict(model="vision-test",protocol=MODE)
            assert b"excluded-private-test" not in mem.getvalue()


if __name__ == "__main__":
    test_model()
    fake_run()
    for key in ("wrong","swap","tools","repeat","missing","nonvisual"):
        refused(lambda: fake_run(**{key:True}))
    test_records()
    test_transport_boundary()
    print("CODEX_REVIEW_OK  same model, isolated sessions, image support, reroute, evidence and audit")
