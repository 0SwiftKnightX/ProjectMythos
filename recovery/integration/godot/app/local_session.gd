class_name MythosLocalSession
extends RefCounted
## User-requested local development login. This is port infrastructure,
## not a reconstructed Quirk authentication service.

signal changed
const POLICY_PATH := "res://app/offline_policy.json"
var _policy: Dictionary = {}
var _authenticated := false
var last_error := ""

func _init() -> void:
	var file := FileAccess.open(POLICY_PATH, FileAccess.READ)
	if file == null:
		last_error = "The local development policy is missing."
		return
	var parsed: Variant = JSON.parse_string(file.get_as_text())
	if not parsed is Dictionary:
		last_error = "The local development policy is invalid."
		return
	var candidate: Dictionary = parsed
	var authentication: Dictionary = candidate.get("authentication", {})
	var network: Dictionary = candidate.get("network", {})
	if authentication.get("mode") != "local" or authentication.get("development_only") != true:
		last_error = "This build requires the local development policy."
		return
	for key in ["internet_required", "cloud_services", "telemetry"]:
		if network.get(key) != false:
			last_error = "This build requires an offline network policy."
			return
	_policy = candidate

func login(username: String, password: String) -> bool:
	_authenticated = false
	if _policy.is_empty():
		changed.emit()
		return false
	var authentication: Dictionary = _policy["authentication"]
	if username != str(authentication.get("username", "")) or password != str(authentication.get("password", "")):
		last_error = "Incorrect local username or password."
		changed.emit()
		return false
	_authenticated = true
	last_error = ""
	changed.emit()
	return true

func logout() -> void:
	_authenticated = false
	last_error = ""
	changed.emit()

func is_authenticated() -> bool:
	return _authenticated

func current_user() -> Dictionary:
	if not _authenticated:
		return {}
	var authentication: Dictionary = _policy["authentication"]
	return {"username": str(authentication["username"]), "role": str(authentication["role"]), "development_only": true, "mode": "local"}
