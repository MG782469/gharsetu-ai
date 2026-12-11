from app.channel.whatsapp import build_outbound, parse_inbound


def _msg(m):
    return {"entry": [{"changes": [{"value": {"messages": [m]}}]}]}


def test_parse_whatsapp_text_audio_image_button():
    assert parse_inbound(_msg({"id": "a", "from": "91999", "timestamp": "1", "type": "text",
                               "text": {"body": "namaste"}}))[0].text == "namaste"
    au = parse_inbound(_msg({"id": "b", "from": "91999", "timestamp": "1", "type": "audio",
                             "audio": {"id": "M1", "mime_type": "audio/ogg"}}))[0]
    assert au.kind == "audio" and au.media_id == "M1" and au.mime == "audio/ogg"
    im = parse_inbound(_msg({"id": "c", "from": "91999", "timestamp": "1", "type": "image",
                             "image": {"id": "M2", "mime_type": "image/jpeg"}}))[0]
    assert im.kind == "image" and im.media_id == "M2"
    bt = parse_inbound(_msg({"id": "d", "from": "91999", "timestamp": "1", "type": "interactive",
                             "interactive": {"type": "button_reply", "button_reply": {"id": "consent:yes", "title": "Haan"}}}))[0]
    assert bt.kind == "button" and bt.button_id == "consent:yes"
    assert parse_inbound({"entry": [{"changes": [{"value": {"statuses": [{}]}}]}]}) == []


def test_build_outbound_buttons():
    out = build_outbound("91999", {"type": "approval_request", "text": "Jama karein?",
                                   "buttons": [{"id": "approve:submit_scheme_application:7", "title": "Haan"},
                                               {"id": "reject:submit_scheme_application:7", "title": "Nahi"}]})
    assert out["type"] == "interactive"
    ids = [b["reply"]["id"] for b in out["interactive"]["action"]["buttons"]]
    assert ids == ["approve:submit_scheme_application:7", "reject:submit_scheme_application:7"]
    assert build_outbound("91999", {"type": "text", "text": "hi"})["text"]["body"] == "hi"
    assert build_outbound("91999", {"type": "audio", "url": "https://x/a.ogg"})["audio"]["link"] == "https://x/a.ogg"
