import Foundation

/// Doorman gate cross-language port (Swift).
/// Engine contract (Engine != Host != Bridge): ONE JSON line on stdin, ONE
/// JSON line on stdout. Same request => same decision as Python/Rust.

func readStdin() -> String {
    let data = FileHandle.standardInput.readDataToEndOfFile()
    return String(data: data, encoding: .utf8)?.trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
}

func emit(_ object: [String: Any]) {
    if let data = try? JSONSerialization.data(withJSONObject: object),
       let str = String(data: data, encoding: .utf8) {
        print(str)
    } else {
        print(#"{"protocol":"doorman.protocol/1","runtime":"swift","status":"FAIL","law_result":"FAIL","action":"error","message":"serialization error"}"#)
    }
}

func failJSON(_ message: String) -> [String: Any] {
    [
        "protocol": "doorman.protocol/1",
        "runtime": "swift",
        "status": "FAIL",
        "law_result": "FAIL",
        "action": "error",
        "message": message,
    ]
}

func buildPolicy(_ value: Any?) -> Policy {
    var policy = Policy()
    guard let pol = value as? [String: Any] else { return policy }
    if let roles = pol["roles"] as? [String: Any] {
        for (name, grants) in roles {
            if let list = grants as? [Any] {
                policy.roles[name] = list.compactMap { $0 as? String }
            }
        }
    }
    if let caps = pol["capabilities"] as? [String: Any] {
        for (name, rd) in caps {
            guard let ruleData = rd as? [String: Any] else { continue }
            let rule = Rule(
                requiredAuthority: ruleData["required_authority"] as? String ?? "",
                sideEffect: ruleData["side_effect"] as? Bool ?? false,
                humanApproval: (ruleData["human_approval"] as? String ?? "NEVER").uppercased(),
                evidenceRequirements: ruleData["evidence_requirements"] as? [String] ?? [],
                humanApprovalWhen: ruleData["human_approval_when"] as? [String: Any] ?? [:],
                requiredArguments: ruleData["required_arguments"] as? [String] ?? [],
                humanApprovalTimeout: (ruleData["human_approval_timeout"] as? NSNumber)?.doubleValue,
                autoExecuteWhen: (ruleData["auto_execute_when"] as? [[String: [String: Any]]]) ?? []
            )
            policy.rules[name] = rule
        }
    }
    return policy
}

func stringArray(_ value: Any?) -> [String] {
    guard let arr = value as? [Any] else { return [] }
    return arr.compactMap { $0 as? String }
}

func handleEvaluate(_ request: [String: Any]) -> [String: Any] {
    let policy = buildPolicy(request["policy"])
    let capabilityName = request["capability_name"] as? String ?? ""
    let arguments = request["arguments"] as? [String: Any] ?? [:]
    let authority = stringArray(request["authority"])
    let roles = stringArray(request["roles"])
    let evidence = request["evidence"] as? [String: Any] ?? [:]

    let elapsedS = (request["elapsed_s"] as? NSNumber)?.doubleValue

    let decision = Gate.evaluate(
        policy: policy,
        capabilityName: capabilityName,
        arguments: arguments,
        authority: authority,
        authorityRoles: roles,
        evidence: evidence,
        elapsedS: elapsedS
    )

    let rule = policy.rules[capabilityName]
    let action = decision == "AUTO_EXECUTE" ? "execute" : "blocked"
    return [
        "protocol": "doorman.protocol/1",
        "runtime": "swift",
        "status": "OK",
        "law_result": "PASS",
        "decision": decision,
        "action": action,
        "policy_rule": [
            "capability_name": capabilityName,
            "required_authority": rule?.requiredAuthority ?? "",
            "side_effect": rule?.sideEffect ?? false,
        ],
        "echo": [
            "operation": "gate.evaluate",
            "capability_name": capabilityName,
        ],
    ]
}

func verifyReceipt(_ payload: Any) -> Bool {
    guard let obj = payload as? [String: Any] else { return false }
    guard let integrity = obj["integrity_hash"] as? String, !integrity.isEmpty else { return false }
    var stripped: [String: Any] = [:]
    for (k, v) in obj where k != "integrity_hash" {
        stripped[k] = v
    }
    return Canonical.hashValue(stripped) == integrity
}

func handleVerify(_ request: [String: Any]) -> [String: Any] {
    let valid = verifyReceipt(request["receipt"] ?? NSNull())
    return [
        "protocol": "doorman.protocol/1",
        "runtime": "swift",
        "status": valid ? "OK" : "DENY",
        "law_result": valid ? "PASS" : "FAIL",
        "action": "verify",
        "valid": valid,
        "echo": ["operation": "receipt.verify"],
    ]
}

let input = readStdin()
guard let jsonData = input.data(using: .utf8),
      let requestObj = try? JSONSerialization.jsonObject(with: jsonData),
      let request = requestObj as? [String: Any] else {
    emit(failJSON("invalid JSON"))
    exit(1)
}

let operation = request["operation"] as? String ?? "gate.evaluate"
switch operation {
case "registry.discover":
    emit(Registry.discover())
case "gate.evaluate":
    emit(handleEvaluate(request))
case "receipt.verify":
    emit(handleVerify(request))
case "canonical.hash":
    emit([
        "protocol": "doorman.protocol/1",
        "runtime": "swift",
        "status": "OK",
        "law_result": "PASS",
        "action": "hash",
        "hash": Canonical.hashValue(request["value"] ?? NSNull()),
        "canonical": Canonical.stringify(request["value"] ?? NSNull()),
        "echo": ["operation": "canonical.hash"],
    ])
default:
    emit(failJSON("unknown operation: \(operation)"))
}