// Adva Recorder · call recorder for macOS
// (c) 2026 Adva Kedmi Damari. All rights reserved.
//
// Records what the computer plays (the other side of a WhatsApp desktop / Meet / Zoom call) and the microphone (Adva),
// with Apple's ScreenCaptureKit. No virtual audio driver, no change to sound settings, the speakers keep playing.
// Writes two files: <out>.system.m4a and <out>.mic.m4a. The Python launcher merges them into one stereo file
// (left = Adva, right = the other side) and drops it into the Drive inbox.
//
// Usage: adva-call-recorder <output path without extension>      stop with Ctrl+C or SIGTERM
// Needs (once): System Settings > Privacy & Security > Screen & System Audio Recording + Microphone.

import AVFoundation
import CoreMedia
import Foundation
import ScreenCaptureKit

final class Writer {
    let writer: AVAssetWriter
    let input: AVAssetWriterInput
    var started = false

    init(url: URL) throws {
        try? FileManager.default.removeItem(at: url)
        writer = try AVAssetWriter(outputURL: url, fileType: .m4a)
        input = AVAssetWriterInput(mediaType: .audio, outputSettings: [
            AVFormatIDKey: kAudioFormatMPEG4AAC,
            AVSampleRateKey: 48000,
            AVNumberOfChannelsKey: 1,
            AVEncoderBitRateKey: 96000,
        ])
        input.expectsMediaDataInRealTime = true
        writer.add(input)
    }

    func append(_ sb: CMSampleBuffer) {
        guard sb.isValid, CMSampleBufferGetNumSamples(sb) > 0 else { return }
        if !started {
            writer.startWriting()
            writer.startSession(atSourceTime: CMSampleBufferGetPresentationTimeStamp(sb))
            started = true
        }
        if input.isReadyForMoreMediaData { input.append(sb) }
    }

    func finish(_ done: @escaping () -> Void) {
        guard started else { done(); return }
        input.markAsFinished()
        writer.finishWriting(completionHandler: done)
    }
}

final class Recorder: NSObject, SCStreamOutput, SCStreamDelegate {
    let system: Writer
    let mic: Writer
    var stream: SCStream?
    let queue = DispatchQueue(label: "adva.recorder.audio")

    init(base: String) throws {
        system = try Writer(url: URL(fileURLWithPath: base + ".system.m4a"))
        mic = try Writer(url: URL(fileURLWithPath: base + ".mic.m4a"))
    }

    func start() async throws {
        let content = try await SCShareableContent.excludingDesktopWindows(false, onScreenWindowsOnly: false)
        guard let display = content.displays.first else { throw NSError(domain: "recorder", code: 1) }
        let filter = SCContentFilter(display: display, excludingWindows: [])
        let cfg = SCStreamConfiguration()
        cfg.capturesAudio = true
        cfg.excludesCurrentProcessAudio = true
        cfg.captureMicrophone = true
        cfg.sampleRate = 48000
        cfg.channelCount = 1
        // video is required by the API; keep it tiny and rare
        cfg.width = 2
        cfg.height = 2
        cfg.minimumFrameInterval = CMTime(value: 1, timescale: 1)
        let s = SCStream(filter: filter, configuration: cfg, delegate: self)
        try s.addStreamOutput(self, type: .audio, sampleHandlerQueue: queue)
        try s.addStreamOutput(self, type: .microphone, sampleHandlerQueue: queue)
        try await s.startCapture()
        stream = s
        print("RECORDING", terminator: "\n")
        fflush(stdout)
    }

    func stream(_ stream: SCStream, didOutputSampleBuffer sb: CMSampleBuffer, of type: SCStreamOutputType) {
        switch type {
        case .audio: system.append(sb)
        case .microphone: mic.append(sb)
        default: break
        }
    }

    func stream(_ stream: SCStream, didStopWithError error: Error) {
        FileHandle.standardError.write("stopped: \(error.localizedDescription)\n".data(using: .utf8)!)
        stop()
    }

    func stop() {
        let group = DispatchGroup()
        group.enter()
        if let s = stream {
            s.stopCapture { _ in group.leave() }
        } else { group.leave() }
        group.wait()
        queue.sync {}
        let g2 = DispatchGroup()
        g2.enter(); system.finish { g2.leave() }
        g2.enter(); mic.finish { g2.leave() }
        g2.wait()
        print("SAVED")
        fflush(stdout)
        exit(0)
    }
}

guard CommandLine.arguments.count > 1 else {
    FileHandle.standardError.write("usage: adva-call-recorder <output base path>\n".data(using: .utf8)!)
    exit(2)
}
let recorder: Recorder
do { recorder = try Recorder(base: CommandLine.arguments[1]) } catch {
    FileHandle.standardError.write("cannot create files: \(error)\n".data(using: .utf8)!)
    exit(1)
}
for sig in [SIGINT, SIGTERM] {
    signal(sig, SIG_IGN)
    let src = DispatchSource.makeSignalSource(signal: sig, queue: .global())
    src.setEventHandler { recorder.stop() }
    src.resume()
    objc_setAssociatedObject(recorder, "\(sig)", src, .OBJC_ASSOCIATION_RETAIN)
}
Task {
    do { try await recorder.start() } catch {
        FileHandle.standardError.write("PERMISSION_OR_START_ERROR: \(error.localizedDescription)\n".data(using: .utf8)!)
        exit(3)
    }
}
dispatchMain()
