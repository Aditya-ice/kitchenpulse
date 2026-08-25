import Foundation

@MainActor
final class APIClient: ObservableObject {
    @Published var alerts: [Alert] = []
    @Published var floor: FloorState?
    @Published var connected = false
    @Published var lastError: String?

    var baseURL: URL
    private var webSocketTask: URLSessionWebSocketTask?
    private let session = URLSession.shared

    init(baseURL: URL = URL(string: "http://127.0.0.1:8000")!) {
        self.baseURL = baseURL
    }

    func start() {
        connectWebSocket()
    }

    func stop() {
        webSocketTask?.cancel(with: .goingAway, reason: nil)
        webSocketTask = nil
        connected = false
    }

    private func wsURL() -> URL {
        var comps = URLComponents(url: baseURL, resolvingAgainstBaseURL: false)!
        comps.scheme = baseURL.scheme == "https" ? "wss" : "ws"
        comps.path = "/ws"
        return comps.url!
    }

    private func connectWebSocket() {
        webSocketTask?.cancel(with: .goingAway, reason: nil)
        let task = session.webSocketTask(with: wsURL())
        webSocketTask = task
        task.resume()
        connected = true
        receiveLoop()
    }

    private func receiveLoop() {
        webSocketTask?.receive { [weak self] result in
            Task { @MainActor in
                guard let self else { return }
                switch result {
                case .success(let message):
                    if case .string(let text) = message, let data = text.data(using: .utf8) {
                        self.handleMessage(data)
                    }
                    self.receiveLoop()
                case .failure(let err):
                    self.connected = false
                    self.lastError = err.localizedDescription
                    DispatchQueue.main.asyncAfter(deadline: .now() + 2) { [weak self] in
                        self?.connectWebSocket()
                    }
                }
            }
        }
    }

    private func handleMessage(_ data: Data) {
        guard
            let json = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
            let type = json["type"] as? String
        else { return }

        let decoder = JSONDecoder()
        if type == "snapshot" || type == "alert" || type == "resolved" {
            if let alertsData = try? JSONSerialization.data(withJSONObject: json["alerts"] ?? []),
               let parsed = try? decoder.decode([Alert].self, from: alertsData), type == "snapshot" {
                alerts = parsed
            }
            if let alertObj = json["alert"],
               let alertData = try? JSONSerialization.data(withJSONObject: alertObj),
               let alert = try? decoder.decode(Alert.self, from: alertData) {
                if type == "alert" {
                    alerts.removeAll { $0.id == alert.id }
                    alerts.insert(alert, at: 0)
                    NotificationManager.shared.notifyIfCritical(alert)
                } else if type == "resolved" {
                    if let idx = alerts.firstIndex(where: { $0.id == alert.id }) {
                        alerts[idx] = alert
                    }
                }
            }
            if let floorObj = json["floor"],
               let floorData = try? JSONSerialization.data(withJSONObject: floorObj),
               let parsedFloor = try? decoder.decode(FloorState.self, from: floorData) {
                floor = parsedFloor
            }
        }
    }

    func sendMemo(_ transcript: String) async throws {
        var req = URLRequest(url: baseURL.appendingPathComponent("voice-memo"))
        req.httpMethod = "POST"
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        req.httpBody = try JSONSerialization.data(withJSONObject: [
            "transcript": transcript,
            "channels": ["dashboard"],
        ])
        let (_, resp) = try await session.data(for: req)
        guard (resp as? HTTPURLResponse)?.statusCode ?? 500 < 300 else {
            throw URLError(.badServerResponse)
        }
    }

    func resolve(_ id: String) async throws {
        var req = URLRequest(url: baseURL.appendingPathComponent("alerts/\(id)/resolve"))
        req.httpMethod = "POST"
        req.setValue("application/json", forHTTPHeaderField: "Content-Type")
        req.httpBody = try JSONSerialization.data(withJSONObject: [
            "resolution": "Acknowledged from macOS app",
        ])
        let (_, resp) = try await session.data(for: req)
        guard (resp as? HTTPURLResponse)?.statusCode ?? 500 < 300 else {
            throw URLError(.badServerResponse)
        }
    }
}
