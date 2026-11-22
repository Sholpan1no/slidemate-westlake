import Foundation
import Vision
import CryptoKit

struct Line: Codable {
    let text: String
    let confidence: Float
    let x: Double
    let y: Double
    let width: Double
    let height: Double
}
struct Capture: Codable {
    let path: String
    let sourceSHA256: String
    let lines: [Line]
}
let input = URL(fileURLWithPath: CommandLine.arguments[1])
let output = URL(fileURLWithPath: CommandLine.arguments[2])
let files = try FileManager.default.contentsOfDirectory(at: input, includingPropertiesForKeys: nil)
    .filter { $0.pathExtension.lowercased() == "png" }.sorted { $0.lastPathComponent < $1.lastPathComponent }
for file in files {
    let destination = output.appendingPathComponent(file.lastPathComponent + ".json")
    let sourceHash = SHA256.hash(data: try Data(contentsOf: file)).map { String(format: "%02x", $0) }.joined()
    if let saved = try? JSONDecoder().decode(Capture.self, from: Data(contentsOf: destination)), saved.sourceSHA256 == sourceHash { continue }
    if FileManager.default.fileExists(atPath: destination.path) {
        let previous = try Data(contentsOf: destination)
        let previousHash = SHA256.hash(data: previous).map { String(format: "%02x", $0) }.joined()
        let history = output.appendingPathComponent("history", isDirectory: true)
        try FileManager.default.createDirectory(at: history, withIntermediateDirectories: true)
        try previous.write(to: history.appendingPathComponent(file.lastPathComponent + "." + previousHash + ".json"), options: .atomic)
    }
    let request = VNRecognizeTextRequest()
    request.recognitionLevel = .accurate
    request.recognitionLanguages = ["en-US"]
    request.usesLanguageCorrection = false
    try VNImageRequestHandler(url: file).perform([request])
    let lines = (request.results ?? []).compactMap { observation -> Line? in
        guard let candidate = observation.topCandidates(1).first else { return nil }
        let box = observation.boundingBox
        return Line(text: candidate.string, confidence: candidate.confidence,
                    x: box.origin.x, y: box.origin.y, width: box.width, height: box.height)
    }
    let encoder = JSONEncoder()
    encoder.outputFormatting = [.prettyPrinted, .sortedKeys]
    try encoder.encode(Capture(path: file.path, sourceSHA256: sourceHash, lines: lines)).write(to: destination, options: .atomic)
    print(file.lastPathComponent)
}
