"""HTTPS via a single SSH-forwarded HTTP CONNECT proxy. No system proxy or DNS fallback."""
import http.client
import json
import socket
import ssl
import time

HOST = "api.anthropic.com"
TRACE = "www.cloudflare.com"


class ViaStorage(http.client.HTTPSConnection):
    def __init__(self, path, host):
        if host not in (HOST, TRACE):
            raise ValueError("Unapproved host")
        super().__init__("localhost", timeout=20, context=ssl.create_default_context())
        self.path = path
        self.stage = "connect"
        self.set_tunnel(host, 443)

    def connect(self):
        stream = socket.socket(socket.AF_UNIX)
        try:
            stream.settimeout(self.timeout)
            stream.connect(str(self.path))
            self.sock = stream
            self.stage = "proxy_connect"
            self._tunnel()
            self.stage = "tls"
            self.sock = self._context.wrap_socket(self.sock, server_hostname=self._tunnel_host)
            self.stage = "send"
        except BaseException:
            stream.close()
            raise


def preflight(path):
    conn = ViaStorage(path, TRACE)
    try:
        conn.request("GET", "/cdn-cgi/trace", headers={"Host": TRACE, "Cache-Control": "no-cache"})
        conn.stage = "read"
        res = conn.getresponse()
        lines = res.read(8193).splitlines()
        conn.stage = "parse"
        if res.status != 200 or [line for line in lines if line.startswith(b"loc=")] != [b"loc=SG"]:
            raise RuntimeError("Storage exit is not verified SG")
        return dict(loc="SG", time=time.time(), probe="https://" + TRACE + "/cdn-cgi/trace")
    except (OSError, http.client.HTTPException, RuntimeError) as exc:
        exc.probe_stage = conn.stage
        raise
    finally:
        conn.close()


def available(path, credential, model):
    """Trusted preflight only. No posted prompt, response bodies or headers in evidence."""
    result = dict(exit=preflight(path), model=model, method="GET",
                  endpoint=f"https://{HOST}/v1/models?limit=100", available=False)
    conn = ViaStorage(path, HOST)
    try:
        conn.request("GET", "/v1/models?limit=100", headers={
            "Host": HOST, "x-api-key": credential, "anthropic-version": "2023-06-01"})
        response = conn.getresponse()
        result["status"] = response.status
        if response.status == 200:
            body = json.loads(response.read(2_000_000))
            result["available"] = any(item["id"] == model for item in body["data"])
        return result
    finally:
        conn.close()
