//! Doorman gate: declarative policy evaluation (capability-agnostic).
//!
//! Mirrors the Python reference `Gate.evaluate_declarative` so the same request
//! yields the same decision in Python, Rust and Swift.

use serde_json::{Map, Value};
use std::collections::BTreeMap;

#[derive(Clone, Debug)]
pub struct Rule {
    pub required_authority: String,
    pub side_effect: bool,
    pub human_approval: String,
    pub evidence_requirements: Vec<String>,
    pub human_approval_when: Map<String, Value>,
    pub required_arguments: Vec<String>,
}

pub struct Policy {
    pub rules: BTreeMap<String, Rule>,
    pub roles: BTreeMap<String, Vec<String>>,
}

fn role_grants_for(policy: &Policy, roles: &[String]) -> Vec<String> {
    let mut out: Vec<String> = Vec::new();
    for role in roles {
        if let Some(grants) = policy.roles.get(role) {
            for g in grants {
                if !out.contains(g) {
                    out.push(g.clone());
                }
            }
        }
    }
    out
}

fn has_authority(grants: &[String], role_grants: &[String], required: &str) -> bool {
    grants.contains(&required.to_string()) || role_grants.contains(&required.to_string())
}

fn missing_arguments(arguments: &Map<String, Value>, required: &[String]) -> bool {
    for name in required {
        match arguments.get(name) {
            None => return true,
            Some(Value::Null) => return true,
            Some(Value::String(s)) if s.trim().is_empty() => return true,
            _ => {}
        }
    }
    false
}

fn value_equal(a: &Value, b: &Value) -> bool {
    a == b
}

/// Evaluate the gate for a capability-agnostic request.
/// Returns the decision string: AUTO_EXECUTE|HUMAN_REQUIRED|DENIED|NEEDS_EVIDENCE|AMBIGUOUS
pub fn evaluate(
    policy: &Policy,
    capability_name: &str,
    arguments: &Map<String, Value>,
    authority: &[String],
    authority_roles: &[String],
    evidence: &Map<String, Value>,
) -> String {
    let rule = match policy.rules.get(capability_name) {
        Some(r) => r,
        None => return "DENIED".to_string(), // default deny
    };

    let role_grants = role_grants_for(policy, authority_roles);
    if !has_authority(authority, &role_grants, &rule.required_authority) {
        return "DENIED".to_string();
    }

    if !rule.required_arguments.is_empty()
        && missing_arguments(arguments, &rule.required_arguments)
    {
        return "AMBIGUOUS".to_string();
    }

    for req in &rule.evidence_requirements {
        let item = match evidence.get(req) {
            Some(v) => v,
            None => return "NEEDS_EVIDENCE".to_string(),
        };
        let status = item
            .get("status")
            .and_then(Value::as_str)
            .unwrap_or("")
            .to_string();
        if status != "DEMONSTRATED" {
            return "NEEDS_EVIDENCE".to_string();
        }
        if let Some(hash) = item.get("hash").and_then(Value::as_str) {
            if !hash.is_empty() {
                let kind = item.get("kind").and_then(Value::as_str).unwrap_or("generic");
                let source = item.get("source").and_then(Value::as_str).unwrap_or("");
                let value = item.get("value").cloned().unwrap_or(Value::Null);
                let expected = crate::canonical::evidence_hash(req, kind, source, &status, &value);
                if expected != hash {
                    return "NEEDS_EVIDENCE".to_string();
                }
            }
        }
    }

    match rule.human_approval.as_str() {
        "ALWAYS" => return "HUMAN_REQUIRED".to_string(),
        "CONDITIONAL" => {
            for (key, expected) in rule.human_approval_when.iter() {
                let actual = if let Some(stripped) = key.strip_prefix("evidence.") {
                    evidence
                        .get(stripped)
                        .and_then(|e| e.get("value"))
                        .cloned()
                } else {
                    arguments.get(key).cloned()
                };
                if let Some(a) = actual {
                    if value_equal(&a, expected) {
                        return "HUMAN_REQUIRED".to_string();
                    }
                }
            }
            return "AUTO_EXECUTE".to_string();
        }
        _ => "AUTO_EXECUTE".to_string(),
    }
}