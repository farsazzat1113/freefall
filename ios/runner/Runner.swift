//
//  Runner.swift
//  FreeFall runner: a loopback HTTP server that lives inside a UI-test bundle.
//
//  iOS lets a UI-test bundle see the screen and touch it, and lets nothing else
//  do that. So the runner is an XCTest case that never finishes: it starts a
//  server on 127.0.0.1:8100 and serves until the test is killed.
//
//  Coordinates arrive in iPhone SE space (375 x 667) and are applied as
//  normalised offsets, so the same numbers work on any screen.
//

import Foundation
import Network
import XCTest

// MARK: - Server

final class FFServer {
    static let shared = FFServer()
    private var listener: NWListener?
    private let queue = DispatchQueue(label: "ff.server")

    func start() throws {
        let params = NWParameters.tcp
        params.requiredLocalEndpoint = NWEndpoint.hostPort(host: "127.0.0.1", port: 8100)
        let listener = try NWListener(using: params)
        listener.newConnectionHandler = { [weak self] connection in
            self?.handle(connection)
        }
        listener.start(queue: queue)
        self.listener = listener
    }

    private func handle(_ connection: NWConnection) {
        connection.start(queue: queue)
        read(connection, buffer: Data())
    }

    private func read(_ connection: NWConnection, buffer: Data) {
        connection.receive(minimumIncompleteLength: 1, maximumLength: 64 * 1024) { data, _, isComplete, error in
            var buffer = buffer
            if let data { buffer.append(data) }
            if error != nil { connection.cancel(); return }
            if let request = FFRequest(data: buffer) {
                self.answer(request, on: connection)
            } else if isComplete || buffer.count > 2_000_000 {
                connection.cancel()
            } else {
                self.read(connection, buffer: buffer)
            }
        }
    }

    private func answer(_ request: FFRequest, on connection: NWConnection) {
        let response: FFResponse
        do {
            response = try FFRouter.handle(request)
        } catch {
            response = .json(status: 500, body: ["error": "\(error)"])
        }
        let head = "HTTP/1.1 \(response.status) \(response.reason)\r\nContent-Type: \(response.type)\r\nContent-Length: \(response.body.count)\r\nConnection: close\r\n\r\n"
        var out = Data(head.utf8)
        out.append(response.body)
        connection.send(content: out, completion: .contentProcessed { _ in connection.cancel() })
    }
}

// MARK: - HTTP plumbing

struct FFRequest {
    let method: String
    let path: String
    let body: Data

    init?(data: Data) {
        guard let text = String(data: data, encoding: .utf8),
              let headerEnd = text.range(of: "\r\n\r\n") else { return nil }
        let head = text[..<headerEnd.lowerBound]
        let lines = head.components(separatedBy: "\r\n")
        guard let first = lines.first else { return nil }
        let parts = first.components(separatedBy: " ")
        guard parts.count >= 2 else { return nil }
        method = parts[0]
        path = parts[1].components(separatedBy: "?").first ?? parts[1]

        var length = 0
        for line in lines.dropFirst() where line.lowercased().hasPrefix("content-length:") {
            let value = line.components(separatedBy: ":").dropFirst().joined()
            length = Int(value.trimmingCharacters(in: .whitespaces)) ?? 0
        }
        let start = text.distance(from: text.startIndex, to: headerEnd.upperBound)
        guard data.count >= start + length else { return nil }
        body = data.subdata(in: start..<(start + length))
    }

    var json: [String: Any] {
        (try? JSONSerialization.jsonObject(with: body)) as? [String: Any] ?? [:]
    }
}

struct FFResponse {
    let status: Int
    let type: String
    let body: Data

    var reason: String {
        switch status {
        case 200: return "OK"
        case 400: return "Bad Request"
        case 404: return "Not Found"
        default: return "Internal Server Error"
        }
    }

    static func json(status: Int = 200, body: [String: Any]) -> FFResponse {
        let data = (try? JSONSerialization.data(withJSONObject: body)) ?? Data("{}".utf8)
        return FFResponse(status: status, type: "application/json", body: data)
    }

    static func text(_ string: String) -> FFResponse {
        FFResponse(status: 200, type: "text/plain; charset=utf-8", body: Data(string.utf8))
    }

    static func png(_ data: Data) -> FFResponse {
        FFResponse(status: 200, type: "image/png", body: data)
    }
}

// MARK: - Routes

enum FFRouter {
    /// The app the next action lands in. Springboard until /ff/activate says otherwise.
    static var target = "com.apple.springboard"

    static func app() -> XCUIApplication { XCUIApplication(bundleIdentifier: target) }

    static func handle(_ request: FFRequest) throws -> FFResponse {
        switch (request.method, request.path) {
        case ("GET", "/ff/status"):
            return .json(body: ["ready": true, "screen": "375x667", "note": "runner up"])

        case ("POST", "/ff/activate"):
            let id = request.json["bundleId"] as? String ?? "com.apple.springboard"
            target = id
            app().activate()
            return .json(body: ["ok": true])

        case ("POST", "/ff/tap"):
            let x = request.json["x"] as? Double ?? 0
            let y = request.json["y"] as? Double ?? 0
            app().coordinate(withNormalizedOffset: CGVector(dx: x / 375.0, dy: y / 667.0)).tap()
            return .json(body: ["ok": true])

        case ("POST", "/ff/swipe"):
            let j = request.json
            let from = app().coordinate(withNormalizedOffset: CGVector(dx: (j["x1"] as? Double ?? 0) / 375.0,
                                                                      dy: (j["y1"] as? Double ?? 0) / 667.0))
            let to = app().coordinate(withNormalizedOffset: CGVector(dx: (j["x2"] as? Double ?? 0) / 375.0,
                                                                    dy: (j["y2"] as? Double ?? 0) / 667.0))
            from.press(forDuration: j["duration"] as? Double ?? 0.1, thenDragTo: to)
            return .json(body: ["ok": true])

        case ("POST", "/ff/type"):
            app().typeText(request.json["text"] as? String ?? "")
            return .json(body: ["ok": true])

        case ("POST", "/ff/key"):
            let name = request.json["name"] as? String ?? ""
            let keys: [String: String] = [
                "return": XCUIKeyboardKey.return.rawValue,
                "delete": XCUIKeyboardKey.delete.rawValue,
                "escape": XCUIKeyboardKey.escape.rawValue,
                "space": XCUIKeyboardKey.space.rawValue,
                "tab": XCUIKeyboardKey.tab.rawValue,
            ]
            guard let key = keys[name] else { return .json(status: 400, body: ["error": "unknown key"]) }
            app().typeText(key)
            return .json(body: ["ok": true])

        case ("GET", "/screenshot"):
            return .png(XCUIScreen.main.screenshot().pngRepresentation)

        case ("GET", "/source"):
            return .text(app().debugDescription)

        default:
            return .json(status: 404, body: ["error": "no such route"])
        }
    }
}

// MARK: - The test that never ends

final class FreeFallRunner: XCTestCase {
    func testServe() throws {
        try FFServer.shared.start()
        while true {
            RunLoop.current.run(until: Date().addingTimeInterval(1))
        }
    }
}
