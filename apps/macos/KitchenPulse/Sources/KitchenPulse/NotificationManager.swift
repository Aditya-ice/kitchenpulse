import Foundation
import UserNotifications

final class NotificationManager {
    static let shared = NotificationManager()

    func requestAuthorization() {
        UNUserNotificationCenter.current().requestAuthorization(options: [.alert, .sound]) { _, _ in }
    }

    func notifyIfCritical(_ alert: Alert) {
        guard alert.severity == "critical", alert.status == "open" else { return }
        let content = UNMutableNotificationContent()
        content.title = alert.title
        content.body = alert.transcript
        content.sound = .default
        let req = UNNotificationRequest(
            identifier: alert.id,
            content: content,
            trigger: nil
        )
        UNUserNotificationCenter.current().add(req)
    }
}
