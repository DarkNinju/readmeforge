// swift-tools-version: 5.9
import PackageDescription

let package = Package(
    name: "swiftool",
    dependencies: [
        .package(url: "https://github.com/apple/swift-argument-parser.git", from: "1.3.0"),
        .package(url: "https://github.com/example/Other", exact: "2.0.0"),
    ],
    targets: [
        .executableTarget(name: "swiftool"),
        .executable(name: "swiftool", targets: ["swiftool"]),
    ]
)
