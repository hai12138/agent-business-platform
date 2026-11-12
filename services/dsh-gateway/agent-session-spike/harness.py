"""D0 spike harness: drives the DSH agent child through two turns plus cancel, with scripted fake model replies.

The child is network-denied (sandbox-exec) with an empty environment; this parent answers every model HTTP
step (one callback per step) and every tool call. Nothing here talks to a real provider.
"""

import json
import queue
import socket
import subprocess
import sys
import threading
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
NODE = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("node")
BUNDLE = HERE / "out" / "agent-host.mjs"
PROFILE = HERE / "deny-network.sb"
SYSTEM = "你是业务助手。信息不足时先用一句话追问；用户明确要办理时调用工具生成提议，不要自行执行。"
TOOLS = [{
    "name": "offer_claim_interview",
    "description": "为当前用户生成「初试」认领的待确认提议（不会直接执行）。",
    "parameters": {"type": "object", "properties": {"step": {"type": "string"}}, "required": ["step"], "additionalProperties": False},
}]


def sse(*events: dict) -> list[str]:
    return ["data: " + json.dumps(e, ensure_ascii=False) + "\n\n" for e in events] + ["data: [DONE]\n\n"]


def chunk(delta: dict, finish: str | None = None) -> dict:
    return {"id": "fake", "object": "chat.completion.chunk", "created": 1, "model": "deepseek-chat",
            "choices": [{"index": 0, "delta": delta, "finish_reason": finish}]}


def usage(p: int, c: int) -> dict:
    return {"id": "fake", "object": "chat.completion.chunk", "created": 1, "model": "deepseek-chat", "choices": [],
            "usage": {"prompt_tokens": p, "completion_tokens": c, "total_tokens": p + c}}


def text_reply(text: str) -> list[str]:
    return sse(chunk({"role": "assistant", "content": ""}), chunk({"content": text}), chunk({}, "stop"), usage(50, len(text)))


def tool_reply(name: str, args: dict) -> list[str]:
    call = {"index": 0, "id": "call_1", "type": "function", "function": {"name": name, "arguments": json.dumps(args, ensure_ascii=False)}}
    return sse(chunk({"role": "assistant", "content": None, "tool_calls": [call]}), chunk({}, "tool_calls"), usage(60, 12))


class Child:
    def __init__(self, probe_port: int) -> None:
        self.frames: "queue.Queue[dict]" = queue.Queue()
        self.process = subprocess.Popen(
            ["/usr/bin/sandbox-exec", "-f", str(PROFILE), str(NODE), str(BUNDLE)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env={}, text=True, bufsize=1)
        self.stderr: list[str] = []
        threading.Thread(target=self._read, daemon=True).start()
        threading.Thread(target=lambda: [self.stderr.append(line) for line in self.process.stderr], daemon=True).start()
        self.probe_port = probe_port

    def _read(self) -> None:
        for line in self.process.stdout:
            self.frames.put(json.loads(line))
        self.frames.put({"type": "eof"})

    def send(self, frame: dict) -> None:
        self.process.stdin.write(json.dumps(frame, ensure_ascii=False) + "\n")
        self.process.stdin.flush()

    def next(self, timeout: float = 30) -> dict:
        return self.frames.get(timeout=timeout)


def run_turn(text: str, seed: list, script: list, tool_results: dict | None = None, cancel_on: str | None = None, transcript: list | None = None,
             probe_port: int = 0) -> dict:
    child = Child(probe_port)
    child.send({"type": "start", "session_id": "spike-session", "model": "deepseek-chat", "system": SYSTEM, "tools": TOOLS,
                "seed": seed, "transcript": transcript or [], "text": text, "index_path": str(HERE / "out" / "upload-index.json"), "net_probe_port": probe_port})
    steps, tool_calls, events, ready = [], [], [], None
    script = list(script)
    while True:
        frame = child.next()
        kind = frame["type"]
        if kind == "ready":
            ready = frame
        elif kind == "event":
            events.append(frame["event"])
        elif kind == "http_request":
            body = json.loads(frame["body"])
            steps.append(body)
            reply = script.pop(0)
            if reply == "HANG":
                child.send({"type": "http_response", "id": frame["id"], "status": 200, "streaming": True, "chunks": text_reply("x")[:2]})
                if cancel_on == "model":
                    child.send({"type": "cancel"})
            else:
                child.send({"type": "http_response", "id": frame["id"], "status": 200, "chunks": reply})
        elif kind == "tool_request":
            tool_calls.append([frame["name"], frame["args"]])
            if cancel_on == "tool":
                child.send({"type": "cancel"})
            else:
                child.send({"type": "tool_result", "id": frame["id"], "result": tool_results[frame["name"]]})
        elif kind in ("turn_end", "eof"):
            child.process.wait(timeout=15)
            return {"steps": steps, "tool_calls": tool_calls, "events": events, "ready": ready, "end": frame,
                    "stderr": "".join(child.stderr)[-600:], "exit": child.process.returncode}


def roles(body: dict) -> list[str]:
    return [m["role"] for m in body["messages"]]


def main() -> int:
    (HERE / "out").mkdir(exist_ok=True)
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(1)
    port = listener.getsockname()[1]
    report: dict = {}
    offer = str(uuid.uuid4())

    t1 = run_turn("我来处理初试这一步", [], [text_reply("请问您是要认领「初试」还是批准？")], probe_port=port)
    report["turn1"] = {"http_steps": len(t1["steps"]), "roles": roles(t1["steps"][0]), "tools": [t["function"]["name"] for t in t1["steps"][0].get("tools", [])],
                       "system": t1["steps"][0]["messages"][0]["content"][:20], "events": len(t1["events"]), "end": t1["end"]["type"],
                       "net_probe": t1["ready"]["net_probe"], "env_keys": t1["ready"]["env_keys"]}
    seed = t1["events"]
    t2 = run_turn("认领", seed, [tool_reply("offer_claim_interview", {"step": "初试"}), text_reply("已为您生成「初试」认领提议，请确认。")],
                  {"offer_claim_interview": {"offer_ref": offer}}, probe_port=port)
    report["turn2"] = {"http_steps": len(t2["steps"]), "step1_roles": roles(t2["steps"][0]), "step2_roles": roles(t2["steps"][1]),
                       "step1_has_prior_assistant": any("认领「初试」" in str(m.get("content")) for m in t2["steps"][0]["messages"] if m["role"] == "assistant"),
                       "tool_calls": t2["tool_calls"], "tool_result_in_step2": offer in json.dumps(t2["steps"][1]["messages"]), "end": t2["end"]["type"]}
    neutral = [{"role": "user", "text": "我来处理初试这一步"}, {"role": "assistant", "text": "请问您是要认领「初试」还是批准？"}]
    n2 = run_turn("认领", [], [tool_reply("offer_claim_interview", {"step": "初试"}), text_reply("已生成提议。")],
                  {"offer_claim_interview": {"offer_ref": offer}}, transcript=neutral, probe_port=port)
    with_tools = neutral + [{"role": "user", "text": "认领"}, {"role": "tool_call", "call_id": "c1", "name": "offer_claim_interview", "input": {"step": "初试"}},
                            {"role": "tool_result", "call_id": "c1", "content": {"offer_ref": offer}}, {"role": "assistant", "text": "已生成提议，请确认。"}]
    n3 = run_turn("好的，批准呢？", [], [text_reply("可以，您是否也要批准？")], transcript=with_tools, probe_port=port)
    report["neutral_seed"] = {"turn2_steps": len(n2["steps"]), "turn2_step1_roles": roles(n2["steps"][0]), "turn2_tool_calls": n2["tool_calls"],
                              "step1_messages": [(m["role"], str(m.get("content"))[:24], [c["function"]["name"] for c in m.get("tool_calls", [])]) for m in n2["steps"][0]["messages"]],
                              "turn3_roles": roles(n3["steps"][0]), "turn3_messages": [(m["role"], str(m.get("content"))[:24], [c["function"]["name"] for c in m.get("tool_calls", [])], m.get("tool_call_id")) for m in n3["steps"][0]["messages"]],
                              "end": [n2["end"]["type"], n3["end"]["type"]], "stderr": (n2["stderr"] + n3["stderr"])[-300:]}
    t3 = run_turn("认领", seed, ["HANG"], cancel_on="model", probe_port=port)
    report["cancel_model"] = {"http_steps": len(t3["steps"]), "aborted": t3["end"].get("aborted"), "end": t3["end"]["type"],
                              "turn_end_events": [e["data"] for e in t3["events"] if e["type"] == "turn/end"] or [e["type"] for e in t3["events"]][-3:]}
    t4 = run_turn("认领", seed, [tool_reply("offer_claim_interview", {"step": "初试"})], cancel_on="tool", probe_port=port)
    report["cancel_tool"] = {"http_steps": len(t4["steps"]), "tool_calls": len(t4["tool_calls"]), "end": t4["end"]["type"], "aborted": t4["end"].get("aborted")}
    print(json.dumps(report, ensure_ascii=False, indent=1))
    ok = (report["turn1"]["http_steps"] == 1 and report["turn2"]["http_steps"] == 2 and report["turn2"]["tool_calls"] == [["offer_claim_interview", {"step": "初试"}]]
          and report["turn1"]["net_probe"]["connected"] is False and report["turn1"]["env_keys"] in ([], ["__CF_USER_TEXT_ENCODING"]))
    print("RESULT", "PASS" if ok else "CHECK")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
