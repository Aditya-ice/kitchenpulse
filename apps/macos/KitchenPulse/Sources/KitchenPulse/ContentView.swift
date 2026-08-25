import SwiftUI

struct FloorView: View {
    let floor: FloorState?

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            if let floor {
                ForEach(floor.tables) { table in
                    HStack {
                        Circle()
                            .fill(table.status == "open" ? Color.green : Color.blue)
                            .frame(width: 8, height: 8)
                        VStack(alignment: .leading, spacing: 2) {
                            Text("\(table.tableId) · \(table.section) · seats \(table.capacity)")
                                .font(.headline)
                            if table.status == "occupied" {
                                Text("\(table.guestName ?? "Guest") · \(table.currentCourse ?? "—") · \(table.elapsedMinutes ?? 0, specifier: "%.0f") min")
                                    .font(.caption)
                                    .foregroundStyle(.secondary)
                            }
                        }
                        Spacer()
                        if table.pacingAlert {
                            Text("PACING")
                                .font(.caption2.bold())
                                .foregroundStyle(.red)
                        }
                    }
                    .padding(8)
                    .background(table.pacingAlert ? Color.red.opacity(0.08) : Color.gray.opacity(0.06))
                    .clipShape(RoundedRectangle(cornerRadius: 8))
                }
                if !floor.unavailableDishIds.isEmpty {
                    Text("86'd: \(floor.unavailableDishIds.joined(separator: ", "))")
                        .font(.caption)
                        .foregroundStyle(.orange)
                }
            } else {
                Text("Loading floor…").foregroundStyle(.secondary)
            }
        }
    }
}

struct AlertsView: View {
    @ObservedObject var client: APIClient

    var body: some View {
        List(client.alerts) { alert in
            VStack(alignment: .leading, spacing: 4) {
                HStack {
                    Text(alert.title).font(.headline)
                    Spacer()
                    Text(alert.severity.uppercased())
                        .font(.caption2.bold())
                        .foregroundStyle(alert.severity == "critical" ? .red : .secondary)
                }
                Text("\"\(alert.transcript)\"").italic().font(.subheadline)
                if alert.status == "open" {
                    Button("Resolve") {
                        Task { try? await client.resolve(alert.id) }
                    }
                    .buttonStyle(.bordered)
                }
            }
            .padding(.vertical, 4)
        }
    }
}

struct ContentView: View {
    @ObservedObject var client: APIClient
    @State private var memo = ""

    var body: some View {
        NavigationSplitView {
            VStack(alignment: .leading) {
                Text("Voice memo").font(.headline)
                TextField("Hold-to-talk or type a memo…", text: $memo, axis: .vertical)
                    .textFieldStyle(.roundedBorder)
                Button("Send memo") {
                    Task {
                        try? await client.sendMemo(memo)
                        memo = ""
                    }
                }
                .keyboardShortcut(.return, modifiers: .command)
                Divider()
                FloorView(floor: client.floor)
            }
            .padding()
            .navigationSplitViewColumnWidth(min: 260, ideal: 300)
        } detail: {
            AlertsView(client: client)
                .navigationTitle("Alerts")
        }
        .toolbar {
            ToolbarItem(placement: .automatic) {
                Text(client.connected ? "● live" : "○ reconnecting")
                    .font(.caption)
                    .foregroundStyle(client.connected ? .green : .orange)
            }
        }
    }
}
