"""A stand-in for Claude's servers, so the real Claude program can be tested offline."""

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def say(text):
    return {"type": "text", "text": text}


def use(name, **arguments):
    return {"type": "tool_use", "name": name, "input": arguments}


class FakeClaude:
    """Answers each model request with the next scripted reply."""

    def __init__(self):
        self.replies = []
        self.requests = []
        self.error = None
        self.delay = 0.0
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_HEAD(self):
                self.send_response(200)
                self.end_headers()

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if not self.path.startswith("/v1/messages") or "count_tokens" in self.path:
                    self.send_response(404)
                    self.end_headers()
                    return
                if fake.error:
                    status, kind = fake.error
                    data = json.dumps(
                        {"type": "error", "error": {"type": kind, "message": kind}}
                    ).encode()
                    self.send_response(status)
                    self.send_header("content-type", "application/json")
                    self.send_header("content-length", str(len(data)))
                    self.send_header("x-should-retry", "false")
                    self.end_headers()
                    self.wfile.write(data)
                    return
                fake.requests.append(body)
                blocks = fake.replies.pop(0) if fake.replies else [say("(script ended)")]
                self.send_response(200)
                self.send_header("content-type", "text/event-stream")
                self.end_headers()
                try:
                    for event in fake.events(body["model"], blocks):
                        self.wfile.write(
                            f"event: {event['type']}\ndata: {json.dumps(event)}\n\n".encode()
                        )
                        self.wfile.flush()
                        if event["type"] == "content_block_delta":
                            time.sleep(fake.delay)
                except OSError:
                    pass  # The reply was stopped.

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_port}"

    def events(self, model, blocks):
        number = len(self.requests)
        usage = {"input_tokens": 1000, "output_tokens": 1}
        yield {
            "type": "message_start",
            "message": {
                "id": f"msg_{number}", "type": "message", "role": "assistant", "model": model,
                "content": [], "stop_reason": None, "stop_sequence": None, "usage": usage,
            },
        }  # fmt: skip
        tools = False
        for index, block in enumerate(blocks):
            if block["type"] == "text":
                start, words = {"type": "text", "text": ""}, block["text"].split(" ")
                deltas = [
                    {"type": "text_delta", "text": w if i == 0 else f" {w}"}
                    for i, w in enumerate(words)
                ]
            else:
                tools = True
                start = {**block, "id": f"toolu_{number}_{index}", "input": {}}
                deltas = [{"type": "input_json_delta", "partial_json": json.dumps(block["input"])}]
            yield {"type": "content_block_start", "index": index, "content_block": start}
            for delta in deltas:
                yield {"type": "content_block_delta", "index": index, "delta": delta}
            yield {"type": "content_block_stop", "index": index}
        yield {
            "type": "message_delta",
            "delta": {"stop_reason": "tool_use" if tools else "end_turn", "stop_sequence": None},
            "usage": {"output_tokens": 200},
        }
        yield {"type": "message_stop"}

    def close(self):
        self.server.shutdown()
        self.server.server_close()
