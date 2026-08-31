import Foundation

enum Registry {
    static let operations = ["gate.evaluate", "registry.discover", "receipt.verify", "canonical.hash"]
    static let capabilities = ["doorman.gate"]

    static func discover() -> [String: Any] {
        [
            "protocol": "doorman.protocol/1",
            "runtime": "swift",
            "status": "OK",
            "law_result": "PASS",
            "action": "registry",
            "operations": operations,
            "capabilities": capabilities,
        ]
    }
}