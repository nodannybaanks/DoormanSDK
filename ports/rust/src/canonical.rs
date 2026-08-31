//! Canonical JSON hashing that matches the Python reference implementation.
//!
//! Python's `hash_value` uses `json.dumps(v, sort_keys=True, separators=(",", ":"))`
//! then SHA-256. serde_json with a `BTreeMap` produces the same compact,
//! key-sorted representation for JSON primitives/objects/arrays, so the same
//! inputs yield the same SHA-256 across Python, Rust and Swift.

use serde_json::{Map, Value};
use sha2::{Digest, Sha256};

/// SHA-256 hex of the canonical (compact, key-sorted) serialization of `v`.
pub fn hash_value(v: &Value) -> String {
    let canonical = canonical(v);
    let mut hasher = Sha256::new();
    hasher.update(canonical.as_bytes());
    format!("{:x}", hasher.finalize())
}

/// Compact, key-sorted JSON string.
pub fn canonical(v: &Value) -> String {
    match v {
        Value::Object(m) => {
            let mut out = String::from("{");
            let mut sorted: Vec<(&String, &Value)> = m.iter().collect();
            sorted.sort_by(|a, b| a.0.cmp(b.0));
            for (i, (k, val)) in sorted.iter().enumerate() {
                if i > 0 {
                    out.push(',');
                }
                out.push('"');
                out.push_str(&escape(k));
                out.push('"');
                out.push(':');
                out.push_str(&canonical(val));
            }
            out.push('}');
            out
        }
        Value::Array(items) => {
            let mut out = String::from("[");
            for (i, item) in items.iter().enumerate() {
                if i > 0 {
                    out.push(',');
                }
                out.push_str(&canonical(item));
            }
            out.push(']');
            out
        }
        Value::String(s) => format!("\"{}\"", escape(s)),
        Value::Bool(b) => b.to_string(),
        Value::Number(n) => n.to_string(),
        Value::Null => String::from("null"),
    }
}

fn escape(s: &str) -> String {
    let mut out = String::new();
    for ch in s.chars() {
        match ch {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            c if (c as u32) < 0x20 => out.push_str(&format!("\\u{:04x}", c as u32)),
            c => out.push(c),
        }
    }
    out
}

/// Recompute the integrity hash for an evidence item the way Python's
/// `Evidence.seal` does: hash of `{key, kind, source, status, value}` (sorted).
pub fn evidence_hash(key: &str, kind: &str, source: &str, status: &str, value: &Value) -> String {
    let mut m = Map::new();
    m.insert("key".to_string(), Value::String(key.to_string()));
    m.insert("kind".to_string(), Value::String(kind.to_string()));
    m.insert("source".to_string(), Value::String(source.to_string()));
    m.insert("status".to_string(), Value::String(status.to_string()));
    m.insert("value".to_string(), value.clone());
    hash_value(&Value::Object(m))
}