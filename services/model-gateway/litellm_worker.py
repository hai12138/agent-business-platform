"""One LiteLLM translation over stdio; the platform retains HTTP and credentials.

Run with the recorded immutable LiteLLM image. No socket, credential, database,
provider retry or independent billing authority belongs to this worker.
"""

import base64
import contextlib
import importlib.metadata
import json
import logging
import os
import signal
import sys

WIRE = sys.stdout
LIMIT = 2 * 1024 * 1024


def emit(value):
    WIRE.write(json.dumps(value, ensure_ascii=False, allow_nan=False) + "\n")
    WIRE.flush()


def receive():
    line = sys.stdin.buffer.readline(LIMIT + 1)
    if not line.endswith(b"\n") or len(line) > LIMIT:
        raise ValueError("gateway_frame_invalid")
    return json.loads(line)


def main():
    os.environ["LITELLM_LOCAL_MODEL_COST_MAP"] = "True"
    os.environ["LITELLM_LOG"] = "ERROR"
    logging.disable(logging.CRITICAL)
    # SDK diagnostics never share the result pipe and never enter retained logs.
    with open(os.devnull, "w") as sink, contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
        import httpx
        import litellm

        if importlib.metadata.version("litellm") != "1.106.6":
            raise ValueError("gateway_version_mismatch")
        emit({"type": "ready", "protocol": "litellm-platform-pipe/1", "version": "1.106.6"})
        command = receive()
        if set(command) != {"endpoint", "request", "timeout_seconds"}:
            raise ValueError("gateway_command_invalid")
        timeout = command["timeout_seconds"]
        if type(timeout) is not int or not 1 <= timeout <= 30:
            raise ValueError("gateway_deadline_invalid")
        signal.alarm(timeout)
        request = command["request"]
        expected = {"model", "messages", "thinking", "stream", "max_tokens", "response_format"}
        if set(request) != expected or request["stream"] is not False:
            raise ValueError("gateway_request_invalid")
        endpoint = command["endpoint"]
        if not endpoint.endswith("/chat/completions"):
            raise ValueError("gateway_endpoint_invalid")

        class Relay(httpx.BaseTransport):
            calls = 0

            def handle_request(self, outgoing):
                self.calls += 1
                if self.calls != 1:
                    raise ValueError("gateway_retry_forbidden")
                emit({"type": "request", "method": outgoing.method, "url": str(outgoing.url),
                      "body": json.loads(outgoing.content)})
                response = receive()
                if set(response) != {"status", "content_type", "body_base64"}:
                    raise ValueError("gateway_response_invalid")
                return httpx.Response(response["status"],
                                      headers={"content-type": response["content_type"]},
                                      content=base64.b64decode(response["body_base64"], validate=True),
                                      request=outgoing)

        relay = Relay()
        litellm.suppress_debug_info = True
        litellm.set_verbose = False
        litellm.telemetry = False
        litellm.num_retries = 0
        litellm.cache = None
        with httpx.Client(transport=relay, follow_redirects=False, trust_env=False) as client:
            litellm.client_session = client
            result = litellm.completion(
                model="openai/" + request["model"], messages=request["messages"],
                api_base=endpoint.removesuffix("/chat/completions"),
                api_key="platform-resolves-credential-outside-worker",
                stream=False, max_tokens=request["max_tokens"],
                response_format=request["response_format"], timeout=timeout, max_retries=0,
                num_retries=0, drop_params=False,
                extra_body={"stream": False, "thinking": request["thinking"]},
            )
        if relay.calls != 1:
            raise ValueError("gateway_dispatch_count_invalid")
        emit({"type": "result", "upstream_requests": relay.calls, "response": result.model_dump(mode="json")})
        signal.alarm(0)


if __name__ == "__main__":
    try:
        main()
    except BaseException:  # noqa: BLE001 — redact SDK exceptions at the process boundary.
        # Never render SDK exceptions: they may contain input, response or headers.
        emit({"type": "error", "code": "gateway_exchange_unproven"})
        sys.exit(1)
