"""Offline routing tests. All fixtures below are disposable protocol data, never Studio calls."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import tripo_flow as flow
import tripo_jobs as jobs
import tripo_sources as src

H = jobs.digest


def fake_glb(uri=False):
    desc = dict(asset={"version": "2.0"}, buffers=[{"byteLength": 36}], nodes=[{"mesh": 0}],
                meshes=[{"primitives": [{"attributes": {"POSITION": 0}}]}],
                bufferViews=[{"buffer": 0, "byteLength": 36}],
                accessors=[{"bufferView": 0, "componentType": 5126, "type": "VEC3", "count": 3}])
    if uri:
        desc["images"] = [{"uri": "external.png"}]
    body = json.dumps(desc).encode()
    body += b" " * (-len(body) % 4)
    binary = struct.pack("<9f", 0, 0, 0, 1, 0, 0, 0, 0, 1)
    return (struct.pack("<4sIII4s", b"glTF", 2, 28 + len(body) + len(binary), len(body), b"JSON")
            + body + struct.pack("<I4s", len(binary), b"BIN\0") + binary)


class Routes(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        for k, name, data in (("scene", "stage.blend", b"BLENDER test scene"),
                              ("master", "item.blend", b"BLENDER test asset"),
                              ("model", "mesh.glb", fake_glb()),
                              ("image", "input.txt", b"distinct original prop"),
                              ("approval", "approval.txt", b"test scope only")):
            path = self.root / name
            path.write_bytes(data)
            setattr(self, k, path)
        self.sheet = self.scene.with_suffix(".sources.json")
        self.ledger = self.root / "test.tripo-jobs.json"
        self.row = dict(id="prop", objects=["body"], route="reused", library_source=self.master.name,
                        source_sha256=H(self.master), blend=self.scene.name, rights="demo",
                        project_search="local list", primary_search="checked", backup_search="checked",
                        integration="contact check", review="pass")
        self.objects = [{"name": "body"}, {"name": "body"}]

    def verify(self, extra=None):
        sheet = dict(schema=src.SCHEMA, scene_sha256=H(self.scene), items=[self.row] + (extra or []))
        self.sheet.write_text(json.dumps(sheet), encoding="utf8")
        return src.verify(self.scene, self.objects)

    def call(self, cmd, *opts):
        sink = io.StringIO()
        with redirect_stdout(sink):
            code = jobs.main([cmd, str(self.ledger)] + [str(o) for o in opts])
        return code, json.loads(sink.getvalue())

    def reserve(self, step="generate", channel="mcp", cost=2, asset="prop", visibility="private"):
        opts = ["--asset", asset, "--step", step, "--channel", channel, "--quote", cost,
                "--approval", self.approval, "--visibility", visibility]
        if step == "generate":
            opts += ["--allow-upload", "--input", self.image]
            if channel == "mcp":
                opts += ["--tool", "tripo_text_to_model"]
        return self.call("begin", *opts)

    def init(self):
        self.call("init", "--approval", self.approval, "--budget", 3)

    def start_model(self, route):
        self.row.update(route=route, online_search="no exact match", missing_reason="custom silhouette",
                        model=self.model.name, input=self.image.name, mesh_sha256=H(self.model),
                        master=self.master.name, readback="readback.json")
        readback = dict(schema="cos-tripo-readback-1", reopened=True, blend_sha256=H(self.master),
                        mesh_sha256=H(self.model), faces=1, objects=1, height_m=0.4, images=0)
        (self.root / "readback.json").write_text(json.dumps(readback), encoding="utf8")

    def test_reuse_and_missing(self):
        report = self.verify()
        self.assertEqual(report["routes"], {"reused": 1})
        self.assertNotIn("item.blend", json.dumps(src.summary(report)))
        with self.assertRaises(ValueError):
            self.verify([dict(self.row, id="copy")])
        self.row["review"] = "pending"
        with self.assertRaises(ValueError):
            self.verify()
        self.row["review"] = "pass"
        self.objects.append({"name": "unlisted"})
        with self.assertRaises(ValueError):
            self.verify()
        self.objects.pop()
        self.master.write_bytes(b"BLENDER changed")
        with self.assertRaises(ValueError):
            self.verify()
        self.row.update(library_source=self.scene.name, source_sha256=H(self.scene))
        with self.assertRaises(ValueError):
            self.verify()

    def test_capture_lock_and_legacy_archive(self):
        report = self.verify()
        inv = dict(source_sha256=H(self.scene), objects=self.objects, sources=report)
        src.verify_capture(inv, self.scene)
        self.sheet.write_bytes(self.sheet.read_bytes() + b"\n")
        with self.assertRaises(ValueError):
            src.verify_capture(inv, self.scene)
        self.sheet.unlink()
        src.verify_capture(inv, self.scene, archive=True)
        src.verify_capture({}, archive=True)

    def test_missing_requires_exception(self):
        self.row.update(route="manual", missing_reason="custom", online_search="no fit")
        with self.assertRaises(ValueError):
            self.verify()
        self.row.update(exception_authorization="approved single asset", failure_record=self.image.name,
                        authorization_record=self.approval.name)
        self.verify()
        self.row["route"] = "unknown-provider"
        with self.assertRaises(ValueError):
            self.verify()
        self.row.update(route="structure", kind="hero", basis="handmade")
        with self.assertRaises(ValueError):
            self.verify()
        self.row.update(kind="interface", basis="measured bore and pin")
        self.verify()

    def test_local_receipt(self):
        self.start_model("TripoSG")
        proof = dict(schema="tripo-local-1", provider="TripoSG", mesh_sha256=H(self.model),
                     source_sha256=H(self.image))
        self.row["receipt"] = "local.tripo.json"
        (self.root / self.row["receipt"]).write_text(json.dumps(proof), encoding="utf8")
        self.verify()
        self.image.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            self.verify()

    def test_intake(self):
        src.inspect_glb(self.model)
        for invalid in (fake_glb()[:-4], fake_glb(uri=True), b"glTF"):
            self.model.write_bytes(invalid)
            with self.assertRaises(ValueError):
                src.inspect_glb(self.model)

    def test_budget_and_recovery(self):
        self.init()
        with self.assertRaises(ValueError):
            self.init()
        with self.assertRaises(ValueError):
            self.reserve(visibility="public")
        with self.assertRaises(ValueError):
            self.reserve(cost=-1)
        with self.assertRaises(ValueError):
            self.reserve("export")
        _, first = self.reserve()
        self.call("update", "--step", "generate", "--asset", "prop", "--state", "uncertain")
        code, again = self.reserve(channel="web")
        self.assertEqual((code, again["action"], again["key"]), (3, "RECOVER_ONLY", first["key"]))
        with self.assertRaises(ValueError):
            self.reserve(asset="second", cost=1)
        self.assertEqual(again["creation_tool"], "tripo_text_to_model")
        self.assertEqual(jobs.read(self.ledger)["reserved"], 2)
        self.call("update", "--step", "generate", "--asset", "prop", "--state", "failed")
        self.assertEqual(3, self.reserve()[0])
        with self.assertRaises(ValueError):
            self.reserve(asset="second", cost=2)
        with jobs.locked(self.ledger), self.assertRaises(ValueError):
            self.reserve(asset="third", cost=0)

    def test_studio_mcp(self):
        self.init()
        _, create = self.reserve()
        self.call("update", "--step", "generate", "--asset", "prop", "--state", "succeeded",
                  "--task", "gen", "--result", "model")
        with self.assertRaises(ValueError):
            self.reserve("export", cost=2)
        _, send = self.reserve("export", cost=1)
        self.assertNotEqual(create["key"], send["key"])
        self.assertEqual(send["source_model"], "model")
        self.assertEqual(send["creation_tool"], "tripo_export_model")
        self.call("update", "--step", "export", "--asset", "prop", "--state", "succeeded",
                  "--task", "ship", "--result", "export", "--glb", self.model)
        self.start_model("Tripo Studio")
        self.row.update(ledger=self.ledger.name, approval=self.approval.name, channel="mcp", task_id="gen",
                        model_id="model", export_task_id="ship", export_id="export")
        self.assertEqual(self.verify()["routes"], {"Tripo Studio": 1})
        self.row["export_id"] = "model"
        with self.assertRaises(ValueError):
            self.verify()

    def test_studio_web(self):
        self.init()
        gen, out = self.root / "creation.txt", self.root / "export.txt"
        gen.write_bytes(b"test generation proof")
        out.write_bytes(b"test export proof")
        self.reserve(channel="web")
        self.call("update", "--step", "generate", "--asset", "prop", "--state", "succeeded",
                  "--result", "workspace", "--evidence", gen)
        with self.assertRaises(ValueError):
            self.reserve("export", cost=1)
        self.reserve("export", "web", cost=1)
        self.call("update", "--step", "export", "--asset", "prop", "--state", "succeeded",
                  "--evidence", out, "--glb", self.model)
        self.start_model("Tripo Studio")
        self.row.update(ledger=self.ledger.name, approval=self.approval.name, channel="web",
                        workspace_id="workspace", creation_proof=gen.name, export_proof=out.name)
        self.verify()
        gen.write_bytes(b"other")
        with self.assertRaises(ValueError):
            self.verify()

    def test_link_existing(self):
        self.init()
        lookup = self.root / "lookup.txt"
        lookup.write_bytes(b"test lookup")
        self.call("attach", "--asset", "prop", "--model", "model", "--channel", "mcp",
                  "--visibility", "private", "--proof", lookup)
        self.assertEqual(self.reserve()[0], 3)
        self.assertEqual(jobs.read(self.ledger)["reserved"], 0)
        self.reserve("export", cost=1)
        self.call("update", "--step", "export", "--asset", "prop", "--state", "succeeded",
                  "--task", "outTask", "--result", "export", "--glb", self.model)
        self.start_model("Tripo Studio")
        self.row.pop("input")
        self.row.update(ledger=self.ledger.name, approval=self.approval.name, channel="mcp",
                        model_id="model", export_task_id="outTask", export_id="export", lookup_proof=lookup.name)
        self.verify()

    def test_archive_and_tag(self):
        from argparse import Namespace
        self.start_model("TripoSG")
        src_path = self.root / self.row["readback"]
        src_path.rename(self.master.with_suffix(".readback.json"))
        a = Namespace(model=self.model, master=self.master, title="teapot", tags=["brass"],
                      rights="fixture only", library=self.root / "library")
        self.assertEqual(flow.archive(a)["action"], "STORED")
        self.assertEqual(flow.archive(a)["action"], "FOUND")
        opts = Namespace(project=self.root, primary=[], backup=[a.library], catalog=[], index=[],
                         config=None, limit=10, terms=["brass"], verify=True)
        result = flow.find(opts)
        self.assertFalse(result["submitted"])
        self.assertEqual(len(result["candidates"]), 1)
        self.assertEqual(result["candidates"][0]["source_sha256"], H(self.master))
        opts.terms.append("prop")
        hits = flow.find(opts)["candidates"]
        self.assertEqual(len(hits), 1)
        self.assertEqual((hits[0]["title"], hits[0]["rights"]), ("teapot", "fixture only"))
        Path(hits[0]["path"]).write_bytes(b"BLENDER tampered fixture")
        self.assertEqual(flow.find(opts)["candidates"], [])
        self.assertTrue(any("Changed" in text for text in flow.find(opts)["warnings"]))


if __name__ == "__main__":
    unittest.main()
