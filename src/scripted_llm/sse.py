"""Wiadomość Anthropic (JSON) -> strumień SSE w formacie Messages API."""
import json


def _ev(name: str, data: dict) -> str:
    return f"event: {name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


def message_to_sse(msg: dict) -> bytes:
    usage = msg.get("usage") or {}
    start = {**msg, "content": [], "stop_reason": None, "stop_sequence": None,
             "usage": {**usage, "output_tokens": 0}}
    out = [_ev("message_start", {"type": "message_start", "message": start})]
    for i, b in enumerate(msg.get("content", [])):
        t = b.get("type")
        if t == "text":
            first, deltas = {**b, "text": ""}, [{"type": "text_delta", "text": b.get("text", "")}]
        elif t == "thinking":
            first = {**b, "thinking": "", "signature": ""}
            deltas = [{"type": "thinking_delta", "thinking": b.get("thinking", "")},
                      {"type": "signature_delta", "signature": b.get("signature", "")}]
        elif t == "tool_use" or t == "server_tool_use":
            first = {**b, "input": {}}
            deltas = [{"type": "input_json_delta", "partial_json": json.dumps(b.get("input", {}), ensure_ascii=False)}]
        else:  # redacted_thinking i inne: bez delt
            first, deltas = b, []
        out.append(_ev("content_block_start", {"type": "content_block_start", "index": i, "content_block": first}))
        for d in deltas:
            out.append(_ev("content_block_delta", {"type": "content_block_delta", "index": i, "delta": d}))
        out.append(_ev("content_block_stop", {"type": "content_block_stop", "index": i}))
    out.append(_ev("message_delta", {"type": "message_delta",
                                     "delta": {"stop_reason": msg.get("stop_reason"),
                                               "stop_sequence": msg.get("stop_sequence")},
                                     "usage": {"output_tokens": usage.get("output_tokens", 0)}}))
    out.append(_ev("message_stop", {"type": "message_stop"}))
    return "".join(out).encode()
