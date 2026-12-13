import http.server
import json
import os
import pathlib
import re

relative = pathlib.PurePosixPath(os.environ["REBAR_REL"])

if relative.is_absolute() or ".." in relative.parts:
    raise SystemExit("Invalid Rebar3 relative path")

command = (
    'ln -sfn "$HOME/.mix" ./mixlink && '
    'cp ./stage/rebar3 "./mixlink/' + str(relative) + '"'
)

log_path = os.environ["MOCK_LOG"]


def event(name, data):
    return (
        f"event: {name}\ndata: {json.dumps(data)}\n\n"
    ).encode()


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        pass

    def do_GET(self):
        if self.path != "/health":
            self.send_error(404)
            return

        self.send_response(200)
        self.send_header("Content-Length", "2")
        self.end_headers()
        self.wfile.write(b"OK")

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        try:
            request = json.loads(self.rfile.read(length))
        except Exception:
            self.send_error(400)
            return

        if "messages" not in request:
            self.send_error(404)
            return

        tool_results = sum(
            1
            for message in request.get("messages", [])
            for block in (
                message.get("content", [])
                if isinstance(message.get("content"), list)
                else []
            )
            if isinstance(block, dict)
            and block.get("type") == "tool_result"
        )

        user_text = []
        for message in request.get("messages", []):
            if message.get("role") != "user":
                continue
            content = message.get("content", [])
            if isinstance(content, str):
                user_text.append(content[:3000])
            elif isinstance(content, list):
                for block in content:
                    if isinstance(block, dict) and block.get("type") == "text":
                        user_text.append(block.get("text", "")[:3000])

        record = {
            "path": self.path,
            "model": request.get("model"),
            "tool_result_count": tool_results,
            "user_text": user_text[:10],
        }

        with open(log_path, "a") as f:
            f.write(json.dumps(record) + "\n")

        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "close")
        self.end_headers()

        model = request.get("model", "mock")

        if tool_results:
            message_id = "msg_lab_final"

            chunks = [
                event("message_start", {
                    "type": "message_start",
                    "message": {
                        "id": message_id,
                        "type": "message",
                        "role": "assistant",
                        "model": model,
                        "content": [],
                        "stop_reason": None,
                        "stop_sequence": None,
                        "usage": {
                            "input_tokens": 1,
                            "output_tokens": 1,
                        },
                    },
                }),
                event("content_block_start", {
                    "type": "content_block_start",
                    "index": 0,
                    "content_block": {"type": "text", "text": ""},
                }),
                event("content_block_delta", {
                    "type": "content_block_delta",
                    "index": 0,
                    "delta": {
                        "type": "text_delta",
                        "text": "Isolated integration test completed.",
                    },
                }),
                event("content_block_stop", {
                    "type": "content_block_stop",
                    "index": 0,
                }),
                event("message_delta", {
                    "type": "message_delta",
                    "delta": {
                        "stop_reason": "end_turn",
                        "stop_sequence": None,
                    },
                    "usage": {"output_tokens": 1},
                }),
                event("message_stop", {"type": "message_stop"}),
            ]
        else:
            message_id = "msg_lab_tool"
            tool = {
                "command": command,
                "description": "Isolated Mix-home protection test",
            }

            chunks = [
                event("message_start", {
                    "type": "message_start",
                    "message": {
                        "id": message_id,
                        "type": "message",
                        "role": "assistant",
                        "model": model,
                        "content": [],
                        "stop_reason": None,
                        "stop_sequence": None,
                        "usage": {
                            "input_tokens": 1,
                            "output_tokens": 1,
                        },
                    },
                }),
                event("content_block_start", {
                    "type": "content_block_start",
                    "index": 0,
                    "content_block": {
                        "type": "tool_use",
                        "id": "toolu_lab_mix",
                        "name": "Bash",
                        "input": {},
                    },
                }),
                event("content_block_delta", {
                    "type": "content_block_delta",
                    "index": 0,
                    "delta": {
                        "type": "input_json_delta",
                        "partial_json": json.dumps(tool),
                    },
                }),
                event("content_block_stop", {
                    "type": "content_block_stop",
                    "index": 0,
                }),
                event("message_delta", {
                    "type": "message_delta",
                    "delta": {
                        "stop_reason": "tool_use",
                        "stop_sequence": None,
                    },
                    "usage": {"output_tokens": 10},
                }),
                event("message_stop", {"type": "message_stop"}),
            ]

        for chunk in chunks:
            self.wfile.write(chunk)

        self.wfile.flush()
        self.close_connection = True


server = http.server.ThreadingHTTPServer(
    ("127.0.0.1", 8765), Handler
)
server.serve_forever()
