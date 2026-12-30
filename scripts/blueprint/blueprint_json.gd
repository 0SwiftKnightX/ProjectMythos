class_name BlueprintJSON
extends RefCounted
## JSON codec preserving integer/float distinctions required by Blueprint hashes.
## Godot's standard JSON parser converts every JSON number to float.
var source := ""
var cursor := 0
var error_message := ""
var depth := 0

static func parse(text: String) -> Variant:
	var decoder := BlueprintJSON.new()
	decoder.source = text
	var value: Variant = decoder._value()
	decoder._whitespace()
	if decoder.cursor != text.length() and decoder.error_message.is_empty():
		decoder.error_message = "Trailing JSON content"
	if not decoder.error_message.is_empty():
		push_error("Blueprint JSON: %s at character %d" % [decoder.error_message, decoder.cursor])
		return null
	return value

static func stringify(value: Variant) -> String:
	match typeof(value):
		TYPE_NIL, TYPE_BOOL, TYPE_STRING:
			return JSON.stringify(value)
		TYPE_INT:
			return str(value)
		TYPE_FLOAT:
			if not is_finite(value):
				push_error("Blueprint JSON cannot encode a non-finite number")
				return ""
			return _exact_float_text(value)
		TYPE_ARRAY:
			var items := PackedStringArray()
			for item in value:
				var encoded := stringify(item)
				if encoded.is_empty(): return ""
				items.append(encoded)
			return "[" + ",".join(items) + "]"
		TYPE_DICTIONARY:
			var items := PackedStringArray()
			for key in value:
				if not key is String:
					push_error("Blueprint JSON object keys must be strings")
					return ""
				var encoded := stringify(value[key])
				if encoded.is_empty(): return ""
				items.append(JSON.stringify(key) + ":" + encoded)
			return "{" + ",".join(items) + "}"
		_:
			push_error("Unsupported Blueprint JSON value")
			return ""

func _fail(message: String) -> Variant:
	if error_message.is_empty(): error_message = message
	return null

func _whitespace() -> void:
	while cursor < source.length() and source[cursor] in [" ", "\t", "\r", "\n"]:
		cursor += 1

func _take(character: String) -> bool:
	_whitespace()
	if cursor < source.length() and source[cursor] == character:
		cursor += 1
		return true
	return false

func _value() -> Variant:
	_whitespace()
	if cursor >= source.length(): return _fail("Expected a JSON value")
	if depth >= 128: return _fail("JSON nesting exceeds 128 levels")
	depth += 1
	var value: Variant
	match source[cursor]:
		"{": value = _object()
		"[": value = _array()
		"\"": value = _string()
		"t": value = _literal("true", true)
		"f": value = _literal("false", false)
		"n": value = _literal("null", null)
		_: value = _number()
	depth -= 1
	return value

func _literal(token: String, value: Variant) -> Variant:
	if source.substr(cursor, token.length()) != token: return _fail("Invalid JSON literal")
	cursor += token.length()
	return value

func _object() -> Variant:
	cursor += 1
	var value := {}
	if _take("}"): return value
	while error_message.is_empty():
		_whitespace()
		if cursor >= source.length() or source[cursor] != "\"": return _fail("Expected an object key")
		var key: Variant = _string()
		if not error_message.is_empty(): return null
		if not _take(":"): return _fail("Expected ':' after object key")
		value[key] = _value()
		if not error_message.is_empty(): return null
		if _take("}"): return value
		if not _take(","): return _fail("Expected ',' or '}'")
	return null

func _array() -> Variant:
	cursor += 1
	var value: Array = []
	if _take("]"): return value
	while error_message.is_empty():
		value.append(_value())
		if not error_message.is_empty(): return null
		if _take("]"): return value
		if not _take(","): return _fail("Expected ',' or ']'")
	return null

func _string() -> Variant:
	var start := cursor
	cursor += 1
	while cursor < source.length():
		var character := source[cursor]
		cursor += 1
		if character == "\\":
			cursor += 1
		elif character == "\"":
			var parser := JSON.new()
			if parser.parse(source.substr(start, cursor - start)) != OK:
				return _fail(parser.get_error_message())
			return parser.data
	return _fail("Unterminated JSON string")

func _digit() -> bool:
	return cursor < source.length() and source[cursor] >= "0" and source[cursor] <= "9"

func _number() -> Variant:
	var start := cursor
	if source[cursor] == "-": cursor += 1
	if not _digit(): return _fail("Expected a JSON number")
	if source[cursor] == "0":
		cursor += 1
	else:
		while _digit(): cursor += 1
	var floating := false
	if cursor < source.length() and source[cursor] == ".":
		floating = true
		cursor += 1
		if not _digit(): return _fail("Expected fraction digits")
		while _digit(): cursor += 1
	if cursor < source.length() and source[cursor] in ["e", "E"]:
		floating = true
		cursor += 1
		if cursor < source.length() and source[cursor] in ["+", "-"]: cursor += 1
		if not _digit(): return _fail("Expected exponent digits")
		while _digit(): cursor += 1
	var token := source.substr(start, cursor - start)
	if floating:
		return _exact_float(token)
	var integer_digits := token.trim_prefix("-")
	var bound := "9223372036854775808" if token.begins_with("-") else "9223372036854775807"
	if integer_digits.length() > 19 or (integer_digits.length() == 19 and integer_digits > bound):
		return _fail("JSON integer exceeds signed 64-bit range")
	var value := token.to_int()
	if str(value) != token and token != "-0": return _fail("JSON integer exceeds signed 64-bit range")
	return value

# Correctly rounded binary64 conversion avoids String.to_float's exponent ULP loss.
func _exact_float(token: String) -> Variant:
	var negative := token.begins_with("-")
	var parts := token.trim_prefix("-").to_lower().split("e")
	var exponent10 := 0 if parts.size() == 1 else int(parts[1])
	var decimal: String = parts[0]
	var point := decimal.find(".")
	if point >= 0: exponent10 -= decimal.length() - point - 1
	var digits := decimal.replace(".", "")
	while digits.begins_with("0"): digits = digits.substr(1)
	if digits.is_empty(): return _pack_double(negative, 0, 0)
	var magnitude := digits.length() + exponent10
	if magnitude > 309: return _fail("Non-finite JSON number")
	if magnitude <= -324: return _pack_double(negative, 0, 0)
	while digits.ends_with("0"):
		digits = digits.left(-1)
		exponent10 += 1
	var numerator := _decimal_binary(digits + "0".repeat(maxi(exponent10, 0)))
	var denominator := _decimal_binary("1" + "0".repeat(maxi(-exponent10, 0)))
	var exponent2 := numerator.length() - denominator.length()
	if exponent2 >= 0:
		if _binary_compare(numerator, denominator + "0".repeat(exponent2)) < 0: exponent2 -= 1
	elif _binary_compare(numerator + "0".repeat(-exponent2), denominator) < 0:
		exponent2 -= 1
	var shift := 1074 if exponent2 < -1022 else 52 - exponent2
	if shift >= 0: numerator += "0".repeat(shift)
	else: denominator += "0".repeat(-shift)
	var divided := _binary_divide(numerator, denominator)
	var mantissa := 0
	for bit in divided[0]: mantissa = (mantissa << 1) | int(bit)
	var comparison := _binary_compare(_binary_trim(divided[1] + "0"), denominator)
	if comparison > 0 or (comparison == 0 and mantissa & 1): mantissa += 1
	if exponent2 < -1022:
		if mantissa == 4503599627370496: return _pack_double(negative, 1, 0)
		return _pack_double(negative, 0, mantissa)
	if mantissa == 9007199254740992:
		mantissa >>= 1
		exponent2 += 1
	if exponent2 > 1023: return _fail("Non-finite JSON number")
	return _pack_double(negative, exponent2 + 1023, mantissa - 4503599627370496)

static func _pack_double(negative: bool, exponent: int, fraction: int) -> float:
	var encoded := PackedByteArray()
	encoded.resize(8)
	var bits := (exponent << 52) | fraction
	if negative: bits |= -9223372036854775808
	encoded.encode_s64(0, bits)
	return encoded.decode_double(0)

static func _decimal_binary(decimal: String) -> String:
	var binary := ""
	while decimal != "0" and not decimal.is_empty():
		var quotient := ""
		var remainder := 0
		for character in decimal:
			var digit := remainder * 10 + int(character)
			var half := digit >> 1
			if half or not quotient.is_empty(): quotient += str(half)
			remainder = digit & 1
		binary = str(remainder) + binary
		decimal = quotient
	return "0" if binary.is_empty() else binary

static func _binary_trim(value: String) -> String:
	var index := 0
	while index < value.length() - 1 and value[index] == "0": index += 1
	return value.substr(index)

static func _binary_compare(left: String, right: String) -> int:
	if left.length() != right.length(): return -1 if left.length() < right.length() else 1
	if left == right: return 0
	return -1 if left < right else 1

static func _binary_subtract(left: String, right: String) -> String:
	var result := ""
	var borrow := 0
	var right_index := right.length() - 1
	for left_index in range(left.length() - 1, -1, -1):
		var bit := int(left[left_index]) - borrow - (int(right[right_index]) if right_index >= 0 else 0)
		borrow = 1 if bit < 0 else 0
		result = str(bit + 2 if bit < 0 else bit) + result
		right_index -= 1
	return _binary_trim(result)

static func _binary_divide(numerator: String, denominator: String) -> Array[String]:
	var quotient := ""
	var remainder := "0"
	for bit in numerator:
		remainder = _binary_trim(remainder + bit)
		if _binary_compare(remainder, denominator) >= 0:
			remainder = _binary_subtract(remainder, denominator)
			quotient += "1"
		else:
			quotient += "0"
	return [_binary_trim(quotient), remainder]


# Emit an exact finite decimal expansion; Godot 4.3's JSON float formatter
# rounds small values to zero even with full_precision enabled.
static func _exact_float_text(value: float) -> String:
	var bytes := PackedByteArray()
	bytes.resize(8)
	bytes.encode_double(0, value)
	var bits := bytes.decode_s64(0)
	var negative := bits < 0
	var exponent := (bits >> 52) & 2047
	var mantissa := bits & 4503599627370495
	if exponent == 0 and mantissa == 0: return "-0.0" if negative else "0.0"
	var shift := -1074
	if exponent > 0:
		mantissa |= 4503599627370496
		shift = exponent - 1023 - 52
	var digits := str(mantissa)
	for _i in range(absi(shift)):
		digits = _decimal_multiply(digits, 2 if shift >= 0 else 5)
	if shift < 0:
		var places := -shift
		if digits.length() <= places:
			digits = "0." + "0".repeat(places - digits.length()) + digits
		else:
			digits = digits.left(digits.length() - places) + "." + digits.right(places)
		while digits.ends_with("0"): digits = digits.left(-1)
		if digits.ends_with("."): digits += "0"
	else:
		digits += ".0"
	return ("-" if negative else "") + digits

static func _decimal_multiply(value: String, factor: int) -> String:
	var result := ""
	var carry := 0
	for index in range(value.length() - 1, -1, -1):
		var digit := int(value[index]) * factor + carry
		result = str(digit % 10) + result
		carry = digit / 10
	if carry: result = str(carry) + result
	return result
