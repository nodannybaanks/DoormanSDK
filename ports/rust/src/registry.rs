use serde_json::Value;

pub const CAPABILITIES: &[&str] = &["doorman.gate"];
pub const OPERATIONS: &[&str] = &["gate.evaluate", "registry.discover", "receipt.verify", "canonical.hash"];

pub fn discover() -> Value {
    serde_json::json!({
        "protocol": "doorman.protocol/1",
        "runtime": "rust",
        "status": "OK",
        "law_result": "PASS",
        "action": "registry",
        "operations": OPERATIONS,
        "capabilities": CAPABILITIES,
    })
}