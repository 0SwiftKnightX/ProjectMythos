extends SceneTree

const Session = preload("res://app/local_session.gd")
var failures: Array[String] = []

func _initialize() -> void:
	var session = Session.new()
	_check(not session.is_authenticated(), "A new process must start signed out.")
	_check(not session.login("admin", "incorrect"), "Invalid credentials must be rejected.")
	_check(session.current_user().is_empty(), "Rejected credentials must not grant a role.")
	_check(session.login("admin", "admin"), "The requested offline login must work.")
	_check(session.current_user().get("role") == "administrator", "The local user must have the requested role.")
	_check(not session.current_user().has("password"), "Session data must not disclose a password.")
	_check(not session.login("ADMIN", "admin"), "Credentials must be exact.")
	_check(not session.is_authenticated(), "Rejected login must remove the previous session.")
	_check(session.login("admin", "admin"), "Valid login must recover after rejection.")
	session.logout()
	_check(session.current_user().is_empty(), "Logout must remove the active identity.")
	_check(not Session.new().is_authenticated(), "Session state must not persist.")
	if failures.is_empty():
		print("PASS: 11 local development session checks")
		quit(0)
	else:
		for failure in failures:
			push_error(failure)
		quit(1)

func _check(condition: bool, message: String) -> void:
	if not condition:
		failures.append(message)
