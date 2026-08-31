import Foundation

/// Canonical JSON serialization matching the Python/Rust reference:
/// compact (`:`,`,`) and key-sorted, then SHA-256. So the same input yields the
/// same hash across Python, Rust and Swift.
enum Canonical {
    static func escape(_ s: String) -> String {
        var out = ""
        for ch in s.unicodeScalars {
            switch ch.value {
            case 0x22: out += "\\\""
            case 0x5c: out += "\\\\"
            case 0x0a: out += "\\n"
            case 0x0d: out += "\\r"
            case 0x09: out += "\\t"
            case 0..<0x20: out += String(format: "\\u%04x", ch.value)
            default: out.unicodeScalars.append(ch)
            }
        }
        return out
    }

    static func stringify(_ value: Any) -> String {
        if let s = value as? String { return "\"" + escape(s) + "\"" }
        // Numbers first: on corelibs (Windows/Linux) the integer 1 (and 0) also
        // satisfy `as? Bool`, so we must rely on objCType ("c" = boolean).
        if let n = value as? NSNumber {
            if String(cString: n.objCType) == "c" { return n.boolValue ? "true" : "false" }
            return n.stringValue
        }
        if value is NSNull { return "null" }
        if let b = value as? Bool { return b ? "true" : "false" }
        if let dict = value as? [String: Any] {
            var out = "{"
            let keys = dict.keys.sorted()
            for (i, key) in keys.enumerated() {
                if i > 0 { out += "," }
                out += "\"" + escape(key) + "\":" + stringify(dict[key]!)
            }
            return out + "}"
        }
        if let arr = value as? [Any] {
            var out = "["
            for (i, item) in arr.enumerated() {
                if i > 0 { out += "," }
                out += stringify(item)
            }
            return out + "]"
        }
        return "null"
    }

    static func canonical(_ value: Any) -> String { stringify(value) }

    static func hashValue(_ value: Any) -> String {
        let bytes = Array(stringify(value).utf8)
        return SHA256.hex(SHA256.hash(data: bytes))
    }

    /// Recompute an evidence integrity hash exactly as Python's `Evidence.seal`.
    static func evidenceHash(key: String, kind: String, source: String, status: String, value: Any) -> String {
        let obj: [String: Any] = [
            "key": key, "kind": kind, "source": source, "status": status, "value": value,
        ]
        return hashValue(obj)
    }
}