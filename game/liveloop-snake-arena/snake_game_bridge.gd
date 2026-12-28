extends Node

const PROTOCOL_VERSION := 1
const PORT := 4765

var server := TCPServer.new()
var clients: Array[Dictionary] = []


func _ready() -> void:
	var error := server.listen(PORT, "127.0.0.1")
	if error != OK:
		push_error("LiveLoop Snake Bridge não iniciou em 127.0.0.1:%d (%s)" % [PORT, error_string(error)])
	else:
		print("LIVELOOP_SNAKE_BRIDGE_READY port=%d protocol=%d" % [PORT, PROTOCOL_VERSION])


func _process(_delta: float) -> void:
	while server.is_connection_available():
		clients.append({"peer": server.take_connection(), "buffer": ""})
	for index in range(clients.size() - 1, -1, -1):
		var client := clients[index]
		var peer: StreamPeerTCP = client["peer"]
		peer.poll()
		if peer.get_status() in [StreamPeerTCP.STATUS_ERROR, StreamPeerTCP.STATUS_NONE]:
			clients.remove_at(index)
			continue
		var available := peer.get_available_bytes()
		if available <= 0:
			continue
		var read_result := peer.get_data(available)
		if read_result[0] != OK:
			clients.remove_at(index)
			continue
		client["buffer"] += (read_result[1] as PackedByteArray).get_string_from_utf8()
		while "\n" in client["buffer"]:
			var newline: int = client["buffer"].find("\n")
			var line: String = client["buffer"].substr(0, newline).strip_edges()
			client["buffer"] = client["buffer"].substr(newline + 1)
			if not line.is_empty():
				_handle_line(peer, line)


func _handle_line(peer: StreamPeerTCP, line: String) -> void:
	var message = JSON.parse_string(line)
	if not message is Dictionary:
		_send(peer, {"ok": false, "error": "invalid_json"})
		return
	match str(message.get("type", "")):
		"hello":
			if int(message.get("protocol", 0)) != PROTOCOL_VERSION:
				_send(peer, {"ok": false, "error": "incompatible_protocol"})
			else:
				_send(peer, {"ok": true, "type": "hello", "protocol": PROTOCOL_VERSION, "game": "LiveLoop Snake Arena", "game_version": "0.5.0"})
		"ping":
			_send(peer, {"ok": true, "type": "pong"})
		"snapshot":
			_send(peer, {"ok": true, "state": get_parent().call("snapshot_for_bridge")})
		"command":
			var action := str(message.get("action", ""))
			var intensity := maxi(1, int(message.get("intensity", 1)))
			var source_event_id := str(message.get("source_event_id", ""))
			var accepted := bool(get_parent().call("apply_liveloop_action", action, intensity, source_event_id))
			_send(peer, {"ok": accepted, "action": action, "error": "" if accepted else "unsupported_action"})
		"control":
			var action := str(message.get("action", ""))
			match action:
				"pause": get_parent().call("set_external_paused", true)
				"resume": get_parent().call("set_external_paused", false)
				"start": get_parent().call("set_external_running", true)
				"stop": get_parent().call("set_external_running", false)
				"restart": get_parent().call("restart_arena")
				_:
					_send(peer, {"ok": false, "error": "unsupported_control", "action": action})
					return
			_send(peer, {"ok": true, "action": action})
		_:
			_send(peer, {"ok": false, "error": "unsupported_message"})


func _send(peer: StreamPeerTCP, payload: Dictionary) -> void:
	peer.put_data((JSON.stringify(payload) + "\n").to_utf8_buffer())


func _exit_tree() -> void:
	server.stop()
