import Foundation

struct Alert: Codable, Identifiable {
    let id: String
    let createdAt: String
    let status: String
    let type: String
    let title: String
    let severity: String
    let transcript: String
    let transcriptSource: String
    let details: [String: JSONValue]
    let suggestions: [Suggestion]
    let nearbyOptions: NearbyOptions?
    let resolution: String?

    enum CodingKeys: String, CodingKey {
        case id, status, type, title, severity, transcript, details, suggestions, resolution
        case createdAt = "created_at"
        case transcriptSource = "transcript_source"
        case nearbyOptions = "nearby_options"
    }
}

struct Suggestion: Codable {
    let label: String
    let detail: String?
    let source: String
}

struct NearbyOptions: Codable {
    let source: String
    let options: [NearbyOption]
}

struct NearbyOption: Codable {
    let name: String
    let distance: String?
    let note: String?
}

struct TableState: Codable, Identifiable {
    var id: String { tableId }
    let tableId: String
    let section: String
    let capacity: Int
    let status: String
    let guestName: String?
    let partySize: Int?
    let currentCourse: String?
    let elapsedMinutes: Double?
    let pacingAlert: Bool

    enum CodingKeys: String, CodingKey {
        case section, capacity, status
        case tableId = "table_id"
        case guestName = "guest_name"
        case partySize = "party_size"
        case currentCourse = "current_course"
        case elapsedMinutes = "elapsed_minutes"
        case pacingAlert = "pacing_alert"
    }
}

struct FloorState: Codable {
    let tables: [TableState]
    let unavailableDishIds: [String]
    let pacingThresholdMinutes: Double

    enum CodingKeys: String, CodingKey {
        case tables
        case unavailableDishIds = "unavailable_dish_ids"
        case pacingThresholdMinutes = "pacing_threshold_minutes"
    }
}

/// Lightweight JSON helper for dynamic alert details.
enum JSONValue: Codable {
    case string(String)
    case number(Double)
    case bool(Bool)
    case object([String: JSONValue])
    case array([JSONValue])
    case null

    init(from decoder: Decoder) throws {
        let c = try decoder.singleValueContainer()
        if c.decodeNil() { self = .null }
        else if let v = try? c.decode(Bool.self) { self = .bool(v) }
        else if let v = try? c.decode(Double.self) { self = .number(v) }
        else if let v = try? c.decode(String.self) { self = .string(v) }
        else if let v = try? c.decode([String: JSONValue].self) { self = .object(v) }
        else if let v = try? c.decode([JSONValue].self) { self = .array(v) }
        else { self = .null }
    }

    func encode(to encoder: Encoder) throws {
        var c = encoder.singleValueContainer()
        switch self {
        case .string(let v): try c.encode(v)
        case .number(let v): try c.encode(v)
        case .bool(let v): try c.encode(v)
        case .object(let v): try c.encode(v)
        case .array(let v): try c.encode(v)
        case .null: try c.encodeNil()
        }
    }
}
