import Foundation

/// Doorman gate: declarative policy evaluation, mirroring the Python/Rust
/// reference so the same request yields the same decision in all three.
struct Rule {
    let requiredAuthority: String
    let sideEffect: Bool
    let humanApproval: String
    let evidenceRequirements: [String]
    let humanApprovalWhen: [String: Any]
    let requiredArguments: [String]
    let humanApprovalTimeout: Double?
    let autoExecuteWhen: [[String: [String: Any]]]
}

struct Policy {
    var rules: [String: Rule] = [:]
    var roles: [String: [String]] = [:]
}

enum Gate {
    static func hasAuthority(grants: [String], roleGrants: [String], required: String) -> Bool {
        grants.contains(required) || roleGrants.contains(required)
    }

    static func roleGrantsFor(_ policy: Policy, roles: [String]) -> [String] {
        var out: [String] = []
        for role in roles {
            if let grants = policy.roles[role] {
                for g in grants where !out.contains(g) { out.append(g) }
            }
        }
        return out
    }

    static func missingArguments(_ arguments: [String: Any], required: [String]) -> Bool {
        for name in required {
            guard let value = arguments[name] else { return true }
            if let s = value as? String, s.trimmingCharacters(in: .whitespaces).isEmpty { return true }
            if value is NSNull { return true }
        }
        return false
    }

    /// Same-value comparison via canonical form (robust across NSNumber/NSBoolean).
    static func equal(_ a: Any, _ b: Any) -> Bool {
        Canonical.stringify(a) == Canonical.stringify(b)
    }

    static func evaluate(
        policy: Policy,
        capabilityName: String,
        arguments: [String: Any],
        authority: [String],
        authorityRoles: [String],
        evidence: [String: Any],
        elapsedS: Double?
    ) -> String {
        guard let rule = policy.rules[capabilityName] else { return "DENIED" }

        let roleGrants = roleGrantsFor(policy, roles: authorityRoles)
        if !hasAuthority(grants: authority, roleGrants: roleGrants, required: rule.requiredAuthority) {
            return "DENIED"
        }

        if !rule.requiredArguments.isEmpty && missingArguments(arguments, required: rule.requiredArguments) {
            return "AMBIGUOUS"
        }

        for req in rule.evidenceRequirements {
            guard let item = evidence[req] as? [String: Any] else { return "NEEDS_EVIDENCE" }
            let status = item["status"] as? String ?? ""
            if status != "DEMONSTRATED" { return "NEEDS_EVIDENCE" }
            if let hash = item["hash"] as? String, !hash.isEmpty {
                let kind = item["kind"] as? String ?? "generic"
                let source = item["source"] as? String ?? ""
                let value = item["value"] ?? NSNull()
                if Canonical.evidenceHash(key: req, kind: kind, source: source, status: status, value: value) != hash {
                    return "NEEDS_EVIDENCE"
                }
            }
        }

        switch rule.humanApproval {
        case "ALWAYS":
            return timedOut(rule, elapsedS: elapsedS) ? "TIMEOUT_DENIED" : "HUMAN_REQUIRED"
        case "CONDITIONAL":
            for (key, expected) in rule.humanApprovalWhen {
                let actual: Any?
                if key.hasPrefix("evidence.") {
                    let stripped = String(key.dropFirst("evidence.".count))
                    actual = (evidence[stripped] as? [String: Any])?["value"]
                } else {
                    actual = arguments[key]
                }
                if let a = actual, equal(a, expected) {
                    return timedOut(rule, elapsedS: elapsedS) ? "TIMEOUT_DENIED" : "HUMAN_REQUIRED"
                }
            }
            return "AUTO_EXECUTE"
        default:
            break
        }

        if !rule.autoExecuteWhen.isEmpty && !autoExecuteConditions(arguments, rule: rule) {
            return "HUMAN_REQUIRED"
        }
        return "AUTO_EXECUTE"
    }

    static func timedOut(_ rule: Rule, elapsedS: Double?) -> Bool {
        guard let elapsed = elapsedS, let timeout = rule.humanApprovalTimeout else { return false }
        return elapsed >= timeout
    }

    static func compare(_ value: Any, op: String, expected: Any) -> Bool {
        switch op {
        case "eq": return equal(value, expected)
        case "ne": return !equal(value, expected)
        default:
            guard let v = (value as? NSNumber)?.doubleValue,
                  let e = (expected as? NSNumber)?.doubleValue else { return false }
            switch op {
            case "lt": return v < e
            case "le": return v <= e
            case "gt": return v > e
            case "ge": return v >= e
            default: return false
            }
        }
    }

    static func autoExecuteConditions(_ arguments: [String: Any], rule: Rule) -> Bool {
        for cond in rule.autoExecuteWhen {
            for (field, ops) in cond {
                guard let value = arguments[field] else { return false }
                for (op, expected) in ops {
                    if !compare(value, op: op, expected: expected) { return false }
                }
            }
        }
        return true
    }
}