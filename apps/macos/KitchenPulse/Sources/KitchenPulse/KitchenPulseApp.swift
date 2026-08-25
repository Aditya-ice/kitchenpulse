import SwiftUI

@main
struct KitchenPulseApp: App {
    @StateObject private var client = APIClient()

    var body: some Scene {
        WindowGroup("KitchenPulse") {
            ContentView(client: client)
                .frame(minWidth: 720, minHeight: 480)
                .onAppear {
                    NotificationManager.shared.requestAuthorization()
                    client.start()
                }
                .onDisappear { client.stop() }
        }
        .commands {
            CommandGroup(replacing: .newItem) {}
        }

        MenuBarExtra("KitchenPulse", systemImage: "fork.knife") {
            MenuBarView(client: client)
        }
        .menuBarExtraStyle(.window)
    }
}

struct MenuBarView: View {
    @ObservedObject var client: APIClient
    @State private var quickMemo = ""

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text("KitchenPulse host stand").font(.headline)
            if let first = client.alerts.first {
                Text(first.title).font(.subheadline)
                Text(first.transcript).font(.caption).lineLimit(2)
            } else {
                Text("No alerts yet").foregroundStyle(.secondary)
            }
            TextField("Quick memo…", text: $quickMemo)
            Button("Send") {
                Task {
                    try? await client.sendMemo(quickMemo)
                    quickMemo = ""
                }
            }
            Divider()
            Button("Open dashboard") {
                NSWorkspace.shared.open(URL(string: "http://127.0.0.1:8000")!)
            }
        }
        .padding(12)
        .frame(width: 280)
    }
}
