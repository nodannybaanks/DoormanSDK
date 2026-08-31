//! Doorman gate cross-language port (Rust).
//!
//! Engine contract (Engine != Host != Bridge): ONE JSON line on stdin, ONE
//! JSON line on stdout. Decision depends only on policy, authority, evidence
//! and action, so the same request yields the same decision as Python/Swift.

mod canonical;
mod gate;
mod registry;

use serde_json::json;
use serde_json::{Map, Value};
use std::collections::BTreeMap;
use std::io::{self, Read};

fn main() {
    let mut input = String::new();
    io::stdin().read_to_string(&mut input).ok();
    let input = input.trim().to_string();

    let request: Value = match serde_json::from_str(&input) {
        Ok(v) => v,
        Err(_) => {
            println!("{}", fail_json("invalid JSON"));
            return;
        }
    };

    let operation = request
        .get("operation")
        .and_then(Value::as_str)
        .unwrap_or("gate.evaluate");

    let response = match operation {
        "registry.discover" => registry::discover(),
        "gate.evaluate" => handle_evaluate(&request),
        "receipt.verify" => handle_verify(&request),
        "canonical.hash" => {
            let value = request.get("value").cloned().unwrap_or(Value::Null);
            json!({
                "protocol": "doorman.protocol/1",
                "runtime": "rust",
                "status": "OK",
                "law_result": "PASS",
                "action": "hash",
                "hash": canonical::hash_value(&value),
                "canonical": canonical::canonical(&value),
                "echo": { "operation": "canonical.hash" },
            })
        }
        other => fail_json(&format!("unknown operation: {other}")),
    };
    println!("{}", serde_json::to_string(&response).unwrap());
}

fn handle_evaluate(request: &Value) -> Value {
    let policy = build_policy(request.get("policy"));
    let capability_name = request
        .get("capability_name")
        .and_then(Value::as_str)
        .unwrap_or("")
        .to_string();
    let arguments = request
        .get("arguments")
        .and_then(Value::as_object)
        .cloned()
        .unwrap_or_default();
    let authority: Vec<String> = request
        .get("authority")
        .and_then(Value::as_array)
        .map(|arr| {
            arr.iter()
                .filter_map(Value::as_str)
                .map(|s| s.to_string())
                .collect()
        })
        .unwrap_or_default();
    let roles: Vec<String> = request
        .get("roles")
        .and_then(Value::as_array)
        .map(|arr| {
            arr.iter()
                .filter_map(Value::as_str)
                .map(|s| s.to_string())
                .collect()
        })
        .unwrap_or_default();
    let evidence = request
        .get("evidence")
        .and_then(Value::as_object)
        .cloned()
        .unwrap_or_default();
    let elapsed_s = request.get("elapsed_s").and_then(Value::as_f64);

    let decision = gate::evaluate(
        &policy,
        &capability_name,
        &arguments,
        &authority,
        &roles,
        &evidence,
        elapsed_s,
    );

    let required_authority = policy
        .rules
        .get(&capability_name)
        .map(|r| r.required_authority.clone())
        .unwrap_or_default();
    let side_effect = policy
        .rules
        .get(&capability_name)
        .map(|r| r.side_effect)
        .unwrap_or(false);
    let action = if decision == "AUTO_EXECUTE" { "execute" } else { "blocked" };

    json!({
        "protocol": "doorman.protocol/1",
        "runtime": "rust",
        "status": "OK",
        "law_result": "PASS",
        "decision": decision,
        "action": action,
        "policy_rule": {
            "capability_name": capability_name,
            "required_authority": required_authority,
            "side_effect": side_effect,
        },
        "echo": {
            "operation": "gate.evaluate",
            "capability_name": capability_name,
        },
    })
}

fn handle_verify(request: &Value) -> Value {
    let payload = request.get("receipt").cloned().unwrap_or(Value::Null);
    let valid = verify_receipt(&payload);
    json!({
        "protocol": "doorman.protocol/1",
        "runtime": "rust",
        "status": if valid { "OK" } else { "DENY" },
        "law_result": if valid { "PASS" } else { "FAIL" },
        "action": "verify",
        "valid": valid,
        "echo": { "operation": "receipt.verify" },
    })
}

/// Verify a sealed receipt by re-hashing the canonical payload (minus the
/// integrity_hash) and comparing. Matches Python's canonical hashing.
fn verify_receipt(payload: &Value) -> bool {
    let obj = match payload.as_object() {
        Some(o) => o,
        None => return false,
    };
    let integrity = match obj.get("integrity_hash").and_then(Value::as_str) {
        Some(h) => h,
        None => return false,
    };
    if integrity.is_empty() {
        return false;
    }
    // Rebuild the sealed fields (everything except integrity_hash) canonically.
    let mut m: Map<String, Value> = Map::new();
    for (k, v) in obj.iter() {
        if k == "integrity_hash" {
            continue;
        }
        m.insert(k.clone(), v.clone());
    }
    canonical::hash_value(&Value::Object(m)) == integrity
}

fn build_policy(value: Option<&Value>) -> gate::Policy {
    let mut rules: BTreeMap<String, gate::Rule> = BTreeMap::new();
    let mut roles: BTreeMap<String, Vec<String>> = BTreeMap::new();

    if let Some(pol) = value.and_then(Value::as_object) {
        if let Some(role_map) = pol.get("roles").and_then(Value::as_object) {
            for (name, grants) in role_map.iter() {
                let list = grants
                    .as_array()
                    .map(|a| {
                        a.iter()
                            .filter_map(Value::as_str)
                            .map(|s| s.to_string())
                            .collect()
                    })
                    .unwrap_or_default();
                roles.insert(name.clone(), list);
            }
        }
        if let Some(caps) = pol.get("capabilities").and_then(Value::as_object) {
            for (name, rd) in caps.iter() {
                let rule = gate::Rule {
                    required_authority: rd
                        .get("required_authority")
                        .and_then(Value::as_str)
                        .unwrap_or("")
                        .to_string(),
                    side_effect: rd
                        .get("side_effect")
                        .and_then(Value::as_bool)
                        .unwrap_or(false),
                    human_approval: rd
                        .get("human_approval")
                        .and_then(Value::as_str)
                        .unwrap_or("NEVER")
                        .to_uppercase(),
                    evidence_requirements: rd
                        .get("evidence_requirements")
                        .and_then(Value::as_array)
                        .map(|a| {
                            a.iter()
                                .filter_map(Value::as_str)
                                .map(|s| s.to_string())
                                .collect()
                        })
                        .unwrap_or_default(),
                    human_approval_when: rd
                        .get("human_approval_when")
                        .and_then(Value::as_object)
                        .cloned()
                        .unwrap_or_default(),
                    required_arguments: rd
                        .get("required_arguments")
                        .and_then(Value::as_array)
                        .map(|a| {
                            a.iter()
                                .filter_map(Value::as_str)
                                .map(|s| s.to_string())
                                .collect()
                        })
                        .unwrap_or_default(),
                    human_approval_timeout: rd
                        .get("human_approval_timeout")
                        .and_then(Value::as_f64),
                    auto_execute_when: rd
                        .get("auto_execute_when")
                        .and_then(Value::as_array)
                        .map(|arr| {
                            arr.iter()
                                .filter_map(|cond| {
                                    let obj = cond.as_object()?;
                                    let mut out: BTreeMap<String, BTreeMap<String, Value>> =
                                        BTreeMap::new();
                                    for (field, ops) in obj {
                                        let mut m: BTreeMap<String, Value> = BTreeMap::new();
                                        if let Some(om) = ops.as_object() {
                                            for (op, val) in om {
                                                m.insert(op.clone(), val.clone());
                                            }
                                        }
                                        out.insert(field.clone(), m);
                                    }
                                    Some(out)
                                })
                                .collect()
                        })
                        .unwrap_or_default(),
                };
                rules.insert(name.clone(), rule);
            }
        }
    }

    gate::Policy { rules, roles }
}

fn fail_json(message: &str) -> Value {
    json!({
        "protocol": "doorman.protocol/1",
        "runtime": "rust",
        "status": "FAIL",
        "law_result": "FAIL",
        "action": "error",
        "message": message,
    })
}