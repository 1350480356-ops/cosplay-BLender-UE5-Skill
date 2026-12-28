"""Read back one loaded CineCamera via the local Unreal MCP server.

No editor launch, file edits in UE, arbitrary calls, credentials or project uploads.
Use a dedicated editor process with an explicit private loopback port.
"""
import argparse
import http.client
import json
import math
from pathlib import Path

VERSION = "2025-11-25"
READS = ("LevelToolset.GetCurrentLevel", "LevelToolset.FindActors", "ActorToolset.GetActorTransform")


def need(ok, message):
    if not ok:
        raise ValueError(message)


class Local:
    def __init__(self, port):
        need(1024 <= port <= 65535, "Supply the isolated editor port")
        self.port, self.sid, self.serial = port, None, 0

    def exchange(self, message=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=45)
        headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
        if self.sid:
            headers.update({"Mcp-Session-Id": self.sid, "MCP-Protocol-Version": VERSION})
        try:
            body = None if message is None else json.dumps(message).encode("utf-8")
            conn.request("DELETE" if message is None else "POST", "/mcp", body, headers)
            res = conn.getresponse()
            need(200 <= res.status < 300, "Unexpected local MCP status %d" % res.status)
            if message is None:
                return
            if message["method"] == "initialize":
                self.sid = res.getheader("Mcp-Session-Id")
            if "id" not in message:
                return
            if "text/event-stream" in res.getheader("Content-Type", ""):
                for _ in range(100):
                    line = res.readline(2097152)
                    if not line:
                        break
                    if line.startswith(b"data:"):
                        value = json.loads(line[5:])
                        if value.get("id") == message["id"]:
                            return value
                raise ValueError("No matching MCP event")
            return json.loads(res.read(4194304))
        finally:
            conn.close()

    def call(self, method, params):
        self.serial += 1
        reply = self.exchange(dict(jsonrpc="2.0", id=self.serial, method=method, params=params))
        need(reply.get("id") == self.serial and "result" in reply and "error" not in reply, "MCP request failed: "+method)
        result = reply["result"]
        need(not result.get("isError"), "MCP tool rejected the request: "+str(result.get("content", ""))[:220])
        return result

    def query(self, op, args):
        need(op in READS, "This check only supports camera readback")
        group, tool = op.split(".")
        response = self.call("tools/call", dict(name="call_tool", arguments={
            "toolset_name": "EditorToolset."+group, "tool_name": tool, "arguments": args}))
        data = response.get("structuredContent")
        if data is None:
            data = json.loads(response["content"][0]["text"])
        return data["returnValue"]


def probe(port, project, pid, level, camera):
    project = Path(project).resolve(strict=True)
    need(project.suffix.lower() == ".uproject" and project.is_file(), "Expected a project file")
    need(level.startswith("/Game/") and ".." not in level and camera.strip(), "Expected a level and unique camera label")
    session = Local(port)
    try:
        reply = session.call("initialize", {"protocolVersion": VERSION, "capabilities": {},
                            "clientInfo": {"name": "cos-backplate-lab-check", "version": "1"}})
        need(reply.get("protocolVersion")==VERSION and reply.get("serverInfo",{}).get("name")=="unreal-mcp", "Not the expected Unreal MCP server")
        host = reply.get("_meta", {}).get("com.epicgames.unrealengine/instance", {})
        need(host.get("processId")==pid and pid>0 and host.get("projectFile") and
             Path(host["projectFile"]).resolve()==project, "Wrong editor process or project. No tools called")
        need(str(host.get("engineVersion","")).startswith("5.9."), "Use the verified UE 5.9 protocol")
        session.exchange({"jsonrpc":"2.0", "method":"notifications/initialized"})
        names = set()
        params = {}
        for _ in range(20):
            result = session.call("tools/list", params)
            names.update(t["name"] for t in result["tools"])
            if not result.get("nextCursor"):
                break
            params = {"cursor":result["nextCursor"]}
        need({"call_tool", "describe_tools"} <= names, "Unreal MCP tool search and EditorToolset required")
        spec = session.call("tools/call", {"name":"describe_tools",
                            "arguments":{"tool_names":["EditorToolset."+op for op in READS]}})
        details = (spec.get("structuredContent") or json.loads(spec["content"][0]["text"]))["tools"]
        for op in READS:
            meta = details["EditorToolset."+op].get("annotations", {})
            need(meta.get("readOnlyHint") is True and meta.get("accessMode")=="read", "Read-only tool declaration missing: "+op)
        need(session.query(READS[0], {})==level, "Loaded level mismatch")
        found = session.query(READS[1], {"filter":{"name":camera}})
        exact = [v for v in found if v.get("label")==camera and v.get("class",{}).get("refPath","").endswith(".CineCameraActor")]
        need(len(exact)==1, "Expected one exact CineCameraActor match")
        actor = exact[0]["actorPath"]
        need(actor.startswith(level+"."), "Camera outside expected level")
        tr = session.query(READS[2], {"actor":{"refPath":actor}})
        vals = [tr["translation"][key] for key in ("x","y","z")]+[tr["rotation"][key] for key in ("pitch","yaw","roll")]
        need(all(type(v) in (float,int) and math.isfinite(v) for v in vals), "Invalid transform")
        return {"schema":"cos-ue-mcp-1","engine":host["engineVersion"],"protocol":VERSION,
                "pid":pid,"project":project.name,"level":level,"camera":camera,"actor_path":actor,
                "position_cm":vals[:3],"pitch_yaw_roll_deg":vals[3:],"reads":list(READS),"passed":True}
    finally:
        if session.sid:
            try:
                session.exchange()
            except (OSError,http.client.HTTPException,ValueError):
                pass


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for arg,t in (("port",int),("project",Path),("pid",int),("level",str),("camera",str),("out",Path)):
        p.add_argument("--"+arg, type=t, required=True)
    args=vars(p.parse_args())
    out=args.pop("out")
    try:
        need(out.suffix.lower()==".json" and not out.exists(),"Choose a new JSON path")
        result=probe(**args)
        with out.open("x",encoding="utf8")as f:
            json.dump(result,f,ensure_ascii=False,indent=2)
    except (ValueError,KeyError,IndexError,TypeError,AttributeError,OSError,http.client.HTTPException)as exc:
        p.exit(2, "UE_MCP_FAILED "+str(exc)+"\n")
    print("UE_MCP_OK",result["engine"],result["level"],result["camera"])


if __name__=="__main__":
    main()
