//
//  RunnerClient.swift
//  FreeFall for iPhone — the phone side of the two-process design.
//
//  The app is sandboxed: it cannot read another app's screen or touch its
//  controls. The runner (a signed XCTest bundle, installed next to this app)
//  can. This file is the only place that talks to it, over loopback, and the
//  only place that keeps the work on the phone: tasks, steps, memory and
//  settings live in SwiftData and survive being offline.
//

import Foundation
import SwiftData

// MARK: - Talking to the runner

/// A point in iPhone SE space (375 x 667). The runner scales it to its own
/// screen, so nothing in the app depends on the device it happens to run on.
struct FFPoint: Codable, Sendable {
    let x: Double
    let y: Double
}

struct FFStatus: Codable, Sendable {
    let ready: Bool
    let screen: String?
    let note: String?
}

enum RunnerError: LocalizedError {
    case notReachable
    case refused(String)
    case badAnswer

    var errorDescription: String? {
        switch self {
        case .notReachable: return "the runner is not answering on 127.0.0.1:8100"
        case .refused(let why): return why
        case .badAnswer: return "the runner answered something the app does not understand"
        }
    }
}

/// Loopback only. Nothing here ever leaves the phone.
@MainActor
final class RunnerClient {
    static let shared = RunnerClient()

    private let base = URL(string: "http://127.0.0.1:8100")!
    private let session: URLSession = {
        let config = URLSessionConfiguration.ephemeral
        config.timeoutIntervalForRequest = 6
        config.waitsForConnectivity = false
        return URLSession(configuration: config)
    }()

    func status() async -> FFStatus? {
        guard let url = URL(string: "/ff/status", relativeTo: base) else { return nil }
        guard let (data, _) = try? await session.data(from: url) else { return nil }
        return try? JSONDecoder().decode(FFStatus.self, from: data)
    }

    func screenshot() async throws -> Data {
        guard let url = URL(string: "/screenshot", relativeTo: base) else { throw RunnerError.badAnswer }
        guard let (data, _) = try? await session.data(from: url) else { throw RunnerError.notReachable }
        return data
    }

    func source() async throws -> String {
        guard let url = URL(string: "/source", relativeTo: base) else { throw RunnerError.badAnswer }
        guard let (data, _) = try? await session.data(from: url) else { throw RunnerError.notReachable }
        return String(decoding: data, as: UTF8.self)
    }

    func activate(_ bundleID: String) async throws {
        try await post("/ff/activate", body: ["bundle": bundleID])
    }

    func tap(_ point: FFPoint) async throws {
        try await post("/ff/tap", body: ["x": point.x, "y": point.y])
    }

    func swipe(from: FFPoint, to: FFPoint, ms: Int = 300) async throws {
        try await post("/ff/swipe", body: ["x1": from.x, "y1": from.y,
                                            "x2": to.x, "y2": to.y, "ms": ms])
    }

    func type(_ text: String) async throws {
        try await post("/ff/type", body: ["text": text])
    }

    func key(_ name: String) async throws {
        try await post("/ff/key", body: ["key": name])
    }

    private func post(_ path: String, body: [String: Any]) async throws {
        guard let url = URL(string: path, relativeTo: base) else { throw RunnerError.badAnswer }
        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "content-type")
        request.httpBody = try? JSONSerialization.data(withJSONObject: body)
        guard let (data, _) = try? await session.data(for: request) else {
            throw RunnerError.notReachable
        }
        if let object = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
           let ok = object["ok"] as? Bool, ok == false {
            throw RunnerError.refused(object["error"] as? String ?? "the runner refused the step")
        }
    }
}

// MARK: - What stays on the phone

@Model
final class FFTask {
    var id: UUID
    var title: String
    var createdAt: Date
    var finishedAt: Date?
    var state: String          // queued | running | done | failed | paused
    var lastNote: String

    @Relationship(deleteRule: .cascade, inverse: \FFStep.task)
    var steps: [FFStep] = []

    init(title: String, state: String = "queued") {
        self.id = UUID()
        self.title = title
        self.createdAt = .now
        self.state = state
        self.lastNote = ""
    }
}

@Model
final class FFStep {
    var id: UUID
    var index: Int
    var action: String         // activate | tap | swipe | type | key | answer
    var detail: String
    var createdAt: Date
    var ok: Bool
    var error: String
    /// One small JPEG per step, 750 px, and pruned: the SE has little memory.
    @Attribute(.externalStorage) var shot: Data?
    var task: FFTask?

    init(index: Int, action: String, detail: String, ok: Bool = false, error: String = "") {
        self.id = UUID()
        self.index = index
        self.action = action
        self.detail = detail
        self.createdAt = .now
        self.ok = ok
        self.error = error
    }
}

@Model
final class FFMemory {
    var id: UUID
    var kind: String           // note | appNote | fact | preference
    var key: String
    var text: String
    var updatedAt: Date

    init(kind: String, key: String, text: String) {
        self.id = UUID()
        self.kind = kind
        self.key = key
        self.text = text
        self.updatedAt = .now
    }
}

@Model
final class FFSetting {
    var key: String
    var value: String

    init(key: String, value: String) {
        self.key = key
        self.value = value
    }
}

/// Everything the app keeps, in one place, with the pruning rules the SE needs.
@MainActor
final class LocalStore {
    static let shared = LocalStore()

    let container: ModelContainer

    init() {
        let schema = Schema([FFTask.self, FFStep.self, FFMemory.self, FFSetting.self])
        let config = ModelConfiguration(schema: schema, isStoredInMemoryOnly: false)
        container = (try? ModelContainer(for: schema, configurations: [config]))
            ?? (try! ModelContainer(for: schema, configurations: [ModelConfiguration(isStoredInMemoryOnly: true)]))
    }

    var context: ModelContext { container.mainContext }

    func task(_ title: String) -> FFTask {
        let task = FFTask(title: title)
        context.insert(task)
        save()
        return task
    }

    func remember(_ kind: String, key: String, text: String) {
        let existing = try? context.fetch(FetchDescriptor<FFMemory>(
            predicate: #Predicate { $0.kind == kind && $0.key == key }))
        if let first = existing?.first {
            first.text = text
            first.updatedAt = .now
        } else {
            context.insert(FFMemory(kind: kind, key: key, text: text))
        }
        save()
    }

    func memories(matching needle: String) -> [FFMemory] {
        let all = (try? context.fetch(FetchDescriptor<FFMemory>(
            sortBy: [SortDescriptor(\.updatedAt, order: .reverse)]))) ?? []
        let clean = needle.trimmingCharacters(in: .whitespacesAndNewlines).lowercased()
        guard !clean.isEmpty else { return all }
        return all.filter { $0.text.lowercased().contains(clean) || $0.key.lowercased().contains(clean) }
    }

    /// At most 50 shots per task and 200 in total, oldest dropped first.
    func pruneScreenshots() {
        let steps = (try? context.fetch(FetchDescriptor<FFStep>(
            sortBy: [SortDescriptor(\.createdAt, order: .reverse)]))) ?? []
        var kept = 0
        var perTask: [UUID: Int] = [:]
        for step in steps where step.shot != nil {
            let taskID = step.task?.id ?? UUID()
            let count = perTask[taskID, default: 0]
            if kept >= 200 || count >= 50 {
                step.shot = nil
            } else {
                kept += 1
                perTask[taskID] = count + 1
            }
        }
        save()
    }

    func save() {
        try? context.save()
    }
}
