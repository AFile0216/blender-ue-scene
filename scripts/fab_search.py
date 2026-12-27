"""Read-only Fab My Library lookup through an already running local Unreal MCP."""
import argparse
import json
import sys
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler


class LocalOnly(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise RuntimeError("Local MCP redirect refused")


class SignInRequired(Exception):
    pass


def search(port, filters, *, use_fab=False):
    if not use_fab:
        raise PermissionError("Fab access is disabled by default")
    url = f"http://127.0.0.1:{port}/mcp"
    http = build_opener(ProxyHandler({}), LocalOnly())
    headers = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}

    def rpc(method, params, seq=None):
        msg = {"jsonrpc": "2.0", "method": method, "params": params}
        if seq is not None:
            msg["id"] = seq
        req = Request(url, data=json.dumps(msg).encode(), headers=headers)
        with http.open(req, timeout=60) as response:
            if response.headers.get("Mcp-Session-Id"):
                headers["Mcp-Session-Id"] = response.headers["Mcp-Session-Id"]
            if seq is None:
                return
            if response.headers.get_content_type() == "text/event-stream":
                for line in response:
                    if line.startswith(b"data:"):
                        payload = json.loads(line[5:])
                        if payload.get("id") == seq:
                            break
                else:
                    raise RuntimeError("No MCP response for request")
            else:
                payload = json.load(response)
            if "error" in payload:
                raise RuntimeError(payload["error"].get("message", "MCP error"))
            return payload["result"]

    def call(name, args, seq):
        reply = rpc("tools/call", {"name": name, "arguments": args}, seq)
        raw = "\n".join(block["text"] for block in reply["content"] if block["type"] == "text")
        if reply.get("isError"):
            if "not signed in to fab" in raw.lower():
                raise SignInRequired()
            raise RuntimeError("Unreal MCP tool failed")
        try:
            data = json.loads(raw)
            if isinstance(data, dict) and "returnValue" in data:
                data = data["returnValue"]
            if isinstance(data, str):
                raw = data
                data = json.loads(data)
            return data
        except json.JSONDecodeError as exc:
            if "not signed in to fab" in raw.lower():
                raise SignInRequired() from None
            raise RuntimeError("Unexpected tool response") from exc

    try:
        init = rpc("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                   "clientInfo": {"name": "fab-library-search", "version": "1.0"}}, 1)
        headers["MCP-Protocol-Version"] = init["protocolVersion"]
        rpc("notifications/initialized", {})
        toolset = "FabToolset.FabToolset"
        name = "SearchFabMyLibrary"
        full = f"{toolset}.{name}"
        schema = call("describe_tools", {"tool_names": [full]}, 2)
        if full not in schema.get("tools", {}):
            raise RuntimeError("Expected Fab library tool missing. Inspect list_toolsets in Unreal MCP.")
        result = call("call_tool", {"toolset_name": toolset, "tool_name": name, "arguments": filters}, 3)
        fields = ("title", "listingId", "seller", "owned", "licenses", "targetPlatforms",
                  "installable", "notInstallableReason")
        options = ("assetFormat", "engineVersion", "distributionMethod")
        rows = []
        for item in result["results"]:
            row = {k: item[k] for k in fields if k in item}
            link = item.get("fabUrl") or ""
            if link.startswith(("https://www.fab.com/listings/", "https://fab.com/listings/")) and not any(c in link for c in "?#"):
                row["fabUrl"] = link
            row["installOptions"] = [{k: opt[k] for k in options if k in opt}
                                     for opt in item.get("installOptions") or []]
            rows.append(row)
        return {"results": rows, "nextCursor": result.get("nextCursor")}
    finally:
        if "Mcp-Session-Id" in headers:
            try:
                http.open(Request(url, method="DELETE", headers=headers), timeout=5).close()
            except OSError:
                pass


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--use-fab", action="store_true",
                        help="Confirm permission to read your own signed-in Fab library for this request")
    parser.add_argument("keywords", nargs="?")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--count", type=int, default=6)
    parser.add_argument("--type", dest="listingTypes", help="Example: 3d-model")
    parser.add_argument("--cursor")
    args = vars(parser.parse_args())
    if not args.pop("use_fab"):
        parser.exit(0, "Fab disabled. No connection made. Use --use-fab only with your own confirmed account.\n")
    port = args.pop("port")
    if not 1 <= port <= 65535 or not 1 <= args["count"] <= 24:
        parser.error("port must be 1..65535 and count must be 1..24")
    filters = {k: v for k, v in args.items() if v is not None}
    filters["sortBy"] = "newest"
    try:
        print(json.dumps(search(port, filters, use_fab=True), ensure_ascii=False, indent=2))
    except SignInRequired:
        sys.exit("Sign in to your own account in Unreal's Fab window or skip Fab.")
    except (OSError, RuntimeError, ValueError, KeyError, TypeError, AttributeError):
        sys.exit("Fab query failed. Check the local Unreal MCP port, Fab tools and sign-in status.")


if __name__ == "__main__":
    main()
