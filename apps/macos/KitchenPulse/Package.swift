// swift-tools-version: 5.9
import PackageDescription

let package = Package(
    name: "KitchenPulse",
    platforms: [.macOS(.v14)],
    products: [
        .executable(name: "KitchenPulse", targets: ["KitchenPulse"]),
    ],
    targets: [
        .executableTarget(
            name: "KitchenPulse",
            path: "Sources/KitchenPulse"
        ),
    ]
)
