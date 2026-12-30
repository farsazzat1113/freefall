//
//  FreeFallApp.swift
//  FreeFall for iPhone: our own build of the MIT FreeFall, as a phone agent.
//
//  It talks to a model over HTTPS (our own endpoint, no key on the phone),
//  speaks the answer, and can open what it points at. Everything else about
//  the phone stays private: nothing is recorded or sent unless you press send
//  or tap the microphone.
//

import AVFoundation
import Speech
import SwiftUI
import UIKit

// MARK: - Talking to the model

struct ChatMessage: Codable {
    let role: String
    let content: String
}

struct AskRequest: Codable {
    let messages: [ChatMessage]
}

struct AskReply: Codable {
    let reply: String?
    let error: String?
    let model: String?
}

@MainActor
final class Brain: ObservableObject {
    enum Phase: String {
        case idle = "ready"
        case listening = "listening"
        case thinking = "thinking"
        case speaking = "speaking"
    }

    struct Line: Identifiable {
        enum Kind { case me, bot, trouble }
        let id = UUID()
        let kind: Kind
        let text: String
    }

    @Published var lines: [Line] = []
    @Published var phase: Phase = .idle
    @Published var note: String = ""

    /// Our own endpoint, running on Cloudflare Workers with the model bound
    /// there, so the phone never holds a key. Change it in Settings if you
    /// ever point the app somewhere else.
    @AppStorage("endpoint") var endpoint: String = "https://freefall-phone.farsazzat13.workers.dev/api/ask"
    @AppStorage("speakAnswers") var speakAnswers: Bool = true

    private var history: [ChatMessage] = []
    private let speaker = Speaker()

    func send(_ text: String) {
        let clean = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !clean.isEmpty, phase != .thinking else { return }
        lines.append(Line(kind: .me, text: clean))
        history.append(ChatMessage(role: "user", content: clean))
        note = ""
        phase = .thinking
        Task { await ask() }
    }

    private func ask() async {
        defer { if phase == .thinking { phase = .idle } }
        guard let url = URL(string: endpoint) else {
            fail("the endpoint address is not a URL")
            return
        }
        var request = URLRequest(url: url)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "content-type")
        request.timeoutInterval = 45
        let body = AskRequest(messages: Array(history.suffix(12)))
        guard let data = try? JSONEncoder().encode(body) else {
            fail("could not prepare the request")
            return
        }
        request.httpBody = data
        do {
            let (replyData, response) = try await URLSession.shared.data(for: request)
            let code = (response as? HTTPURLResponse)?.statusCode ?? 0
            let decoded = try? JSONDecoder().decode(AskReply.self, from: replyData)
            if let reply = decoded?.reply, !reply.isEmpty {
                lines.append(Line(kind: .bot, text: reply))
                history.append(ChatMessage(role: "assistant", content: reply))
                phase = .speaking
                if speakAnswers { speaker.say(reply) { [weak self] in
                    Task { @MainActor in self?.phase = .idle }
                } } else { phase = .idle }
                return
            }
            let reason = decoded?.error ?? "the server answered \(code)"
            fail(reason)
        } catch {
            fail(error.localizedDescription)
        }
    }

    private func fail(_ reason: String) {
        lines.append(Line(kind: .trouble, text: "Could not answer: \(reason)"))
        phase = .idle
    }

    func stopSpeaking() {
        speaker.stop()
        if phase == .speaking { phase = .idle }
    }
}

// MARK: - The phone's own voice

final class Speaker {
    private let synth = AVSpeechSynthesizer()
    private var done: (() -> Void)?

    func say(_ text: String, then: @escaping () -> Void) {
        stop()
        done = then
        let utterance = AVSpeechUtterance(string: text)
        let arabic = text.range(of: "\\p{Arabic}", options: .regularExpression) != nil
        utterance.voice = AVSpeechSynthesisVoice(language: arabic ? "ar-EG" : "en-US")
        utterance.rate = AVSpeechUtteranceDefaultSpeechRate
        synth.speak(utterance)
        DispatchQueue.main.asyncAfter(deadline: .now() + max(2.0, Double(text.count) * 0.06)) { [weak self] in
            self?.finish()
        }
    }

    private func finish() {
        let callback = done
        done = nil
        callback?()
    }

    func stop() {
        synth.stopSpeaking(at: .immediate)
        done = nil
    }
}

// MARK: - Dictation

@MainActor
final class Dictation: NSObject, ObservableObject {
    @Published var isListening = false
    @Published var problem: String?

    private let recognizer = SFSpeechRecognizer(locale: Locale(identifier: "ar-EG"))
    private let engine = AVAudioEngine()
    private var request: SFSpeechAudioBufferRecognitionRequest?
    private var task: SFSpeechRecognitionTask?
    private var onText: ((String) -> Void)?

    func start(onText: @escaping (String) -> Void) {
        self.onText = onText
        problem = nil
        SFSpeechRecognizer.requestAuthorization { status in
            Task { @MainActor in
                guard status == .authorized else {
                    self.problem = "Speech recognition is not allowed for FreeFall. Turn it on in Settings."
                    return
                }
                AVAudioSession.sharedInstance().requestRecordPermission { granted in
                    Task { @MainActor in
                        guard granted else {
                            self.problem = "The microphone is not allowed for FreeFall. Turn it on in Settings."
                            return
                        }
                        self.begin()
                    }
                }
            }
        }
    }

    private func begin() {
        task?.cancel()
        let session = AVAudioSession.sharedInstance()
        do {
            try session.setCategory(.record, mode: .measurement, options: .duckOthers)
            try session.setActive(true, options: .notifyOthersOnDeactivation)
        } catch {
            problem = "Could not start the microphone: \(error.localizedDescription)"
            return
        }
        let request = SFSpeechAudioBufferRecognitionRequest()
        request.shouldReportPartialResults = true
        self.request = request
        let input = engine.inputNode
        let format = input.outputFormat(forBus: 0)
        input.removeTap(onBus: 0)
        input.installTap(onBus: 0, bufferSize: 1024, format: format) { buffer, _ in
            request.append(buffer)
        }
        engine.prepare()
        do {
            try engine.start()
        } catch {
            problem = "Could not start listening: \(error.localizedDescription)"
            return
        }
        isListening = true
        task = recognizer?.recognitionTask(with: request) { result, error in
            Task { @MainActor in
                if let result, result.isFinal {
                    let text = result.bestTranscription.formattedString
                    self.stop()
                    if !text.isEmpty { self.onText?(text) }
                }
                if error != nil {
                    self.stop()
                }
            }
        }
    }

    func stop() {
        if engine.isRunning { engine.stop() }
        engine.inputNode.removeTap(onBus: 0)
        request?.endAudio()
        task?.cancel()
        request = nil
        task = nil
        isListening = false
        try? AVAudioSession.sharedInstance().setActive(false, options: .notifyOthersOnDeactivation)
    }
}

// MARK: - The screen

struct ContentView: View {
    @StateObject private var brain = Brain()
    @StateObject private var ears = Dictation()
    @State private var draft = ""
    @State private var showSettings = false
    @FocusState private var typing: Bool

    var body: some View {
        ZStack {
            LinearGradient(colors: [Color(red: 0.10, green: 0.07, blue: 0.19),
                                    Color(red: 0.04, green: 0.05, blue: 0.07)],
                           startPoint: .top, endPoint: .bottom)
                .ignoresSafeArea()

            VStack(spacing: 0) {
                header
                orb
                if !brain.note.isEmpty || ears.problem != nil {
                    Text(ears.problem ?? brain.note)
                        .font(.footnote)
                        .foregroundStyle(.secondary)
                        .multilineTextAlignment(.center)
                        .padding(.horizontal, 28)
                }
                transcript
                composer
            }
        }
        .preferredColorScheme(.dark)
        .sheet(isPresented: $showSettings) { SettingsView(brain: brain) }
        .onAppear {
            // The build's proof: launched with -demo, the app asks one question
            // by itself so a screenshot shows a real answer, not an empty screen.
            if ProcessInfo.processInfo.arguments.contains("-demo"), brain.lines.isEmpty {
                brain.send("Say hello and tell me in one sentence what you can do.")
            }
        }
        .onChange(of: ears.isListening) { _, listening in
            brain.phase = listening ? .listening : (brain.phase == .listening ? .idle : brain.phase)
        }
    }

    private var header: some View {
        HStack(spacing: 8) {
            Text("FreeFall").font(.headline)
            Text("phone").font(.subheadline).foregroundStyle(.secondary)
            Spacer()
            Text(brain.phase.rawValue)
                .font(.caption)
                .foregroundStyle(.secondary)
            Button {
                showSettings = true
            } label: {
                Image(systemName: "gearshape")
                    .font(.system(size: 17, weight: .medium))
                    .frame(width: 44, height: 44)
            }
        }
        .padding(.horizontal, 18)
        .padding(.top, 6)
    }

    private var orb: some View {
        ZStack {
            Circle()
                .strokeBorder(
                    AngularGradient(colors: [Color(red: 0.49, green: 0.36, blue: 1.0),
                                             Color(red: 0.13, green: 0.83, blue: 0.93),
                                             Color(red: 0.49, green: 0.36, blue: 1.0)],
                                    center: .center),
                    lineWidth: 7)
                .frame(width: 122, height: 122)
                .rotationEffect(.degrees(brain.phase == .thinking ? 360 : 0))
                .animation(brain.phase == .thinking
                           ? .linear(duration: 1.3).repeatForever(autoreverses: false)
                           : .default, value: brain.phase)
                .scaleEffect(brain.phase == .listening || brain.phase == .speaking ? 1.06 : 1.0)
                .animation(.easeInOut(duration: 0.7).repeatForever(autoreverses: true),
                           value: brain.phase)
            Circle()
                .fill(RadialGradient(colors: [Color(red: 0.49, green: 0.36, blue: 1.0).opacity(0.55), .clear],
                                     center: .center, startRadius: 2, endRadius: 52))
                .frame(width: 96, height: 96)
            Image(systemName: "waveform")
                .font(.system(size: 26, weight: .semibold))
                .foregroundStyle(.white.opacity(0.9))
        }
        .frame(height: 150)
        .contentShape(Circle())
        .onTapGesture { tapMic() }
        .accessibilityLabel("Talk to FreeFall")
    }

    private var transcript: some View {
        ScrollViewReader { proxy in
            ScrollView {
                LazyVStack(alignment: .leading, spacing: 10) {
                    ForEach(brain.lines) { line in
                        bubble(line).id(line.id)
                    }
                }
                .padding(.horizontal, 16)
                .padding(.vertical, 8)
            }
            .onChange(of: brain.lines.count) { _, _ in
                if let last = brain.lines.last {
                    withAnimation { proxy.scrollTo(last.id, anchor: .bottom) }
                }
            }
        }
    }

    @ViewBuilder
    private func bubble(_ line: Brain.Line) -> some View {
        HStack {
            if line.kind == .me { Spacer(minLength: 40) }
            Text(line.text)
                .font(.system(size: 16))
                .foregroundStyle(line.kind == .trouble ? Color(red: 1.0, green: 0.85, blue: 0.87) : .white)
                .padding(.horizontal, 14)
                .padding(.vertical, 11)
                .background(
                    RoundedRectangle(cornerRadius: 16, style: .continuous)
                        .fill(background(for: line.kind))
                )
            if line.kind != .me { Spacer(minLength: 40) }
        }
    }

    private func background(for kind: Brain.Line.Kind) -> Color {
        switch kind {
        case .me: return Color(red: 0.42, green: 0.30, blue: 0.95)
        case .bot: return Color(red: 0.08, green: 0.09, blue: 0.12)
        case .trouble: return Color(red: 0.20, green: 0.08, blue: 0.10)
        }
    }

    private var composer: some View {
        HStack(alignment: .bottom, spacing: 8) {
            Button(action: tapMic) {
                Image(systemName: ears.isListening ? "mic.fill" : "mic")
                    .font(.system(size: 19, weight: .medium))
                    .frame(width: 44, height: 44)
                    .background(RoundedRectangle(cornerRadius: 14).fill(Color(red: 0.07, green: 0.09, blue: 0.12)))
            }
            .accessibilityLabel("Speak")

            TextField("Ask FreeFall anything", text: $draft, axis: .vertical)
                .lineLimit(1...5)
                .focused($typing)
                .padding(.horizontal, 14)
                .padding(.vertical, 12)
                .background(RoundedRectangle(cornerRadius: 14).fill(Color(red: 0.07, green: 0.09, blue: 0.12)))
                .onSubmit(sendDraft)

            Button(action: sendDraft) {
                Image(systemName: "arrow.up")
                    .font(.system(size: 19, weight: .semibold))
                    .frame(width: 44, height: 44)
                    .background(RoundedRectangle(cornerRadius: 14)
                        .fill(LinearGradient(colors: [Color(red: 0.49, green: 0.36, blue: 1.0),
                                                      Color(red: 0.36, green: 0.25, blue: 0.94)],
                                             startPoint: .topLeading, endPoint: .bottomTrailing)))
            }
            .accessibilityLabel("Send")
        }
        .padding(.horizontal, 12)
        .padding(.top, 10)
        .padding(.bottom, 8)
    }

    private func sendDraft() {
        let text = draft
        draft = ""
        typing = false
        brain.send(text)
    }

    private func tapMic() {
        if ears.isListening {
            ears.stop()
            return
        }
        if brain.phase == .speaking { brain.stopSpeaking() }
        ears.start { spoken in
            brain.send(spoken)
        }
    }
}

struct SettingsView: View {
    @ObservedObject var brain: Brain
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        NavigationStack {
            Form {
                Section("Model endpoint") {
                    TextField("https://…/api/ask", text: $brain.endpoint)
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                        .keyboardType(.URL)
                    Text("The phone sends your words to this address and nothing else. It holds no key.")
                        .font(.footnote)
                        .foregroundStyle(.secondary)
                }
                Section("Voice") {
                    Toggle("Speak the answer", isOn: $brain.speakAnswers)
                }
                Section {
                    Button("Done") { dismiss() }
                }
            }
            .navigationTitle("FreeFall")
        }
    }
}

@main
struct FreeFallApp: App {
    var body: some Scene {
        WindowGroup {
            ContentView()
        }
    }
}
