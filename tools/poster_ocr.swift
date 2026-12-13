// Optional macOS review aid: print spatially ordered text, never modify reference files.
import Foundation
import Vision
import ImageIO

let args = CommandLine.arguments
if args.count != 2 {
    FileHandle.standardError.write(Data("usage: swift tools/poster_ocr.swift poster.png\n".utf8))
    exit(2)
}
let url = URL(fileURLWithPath: args[1])
guard let source = CGImageSourceCreateWithURL(url as CFURL, nil),
      let image = CGImageSourceCreateImageAtIndex(source, 0, nil) else { exit(1) }
let request = VNRecognizeTextRequest()
request.recognitionLevel = .accurate
request.usesLanguageCorrection = false
request.recognitionLanguages = ["en-US"]
request.minimumTextHeight = 0.006
try VNImageRequestHandler(cgImage: image).perform([request])
let rows = (request.results ?? []).sorted { $0.boundingBox.midY > $1.boundingBox.midY }
if rows.isEmpty { exit(1) }
print("x\ty\tconfidence\ttext")
for row in rows {
    guard let text = row.topCandidates(1).first else { continue }
    let x = row.boundingBox.minX * CGFloat(image.width)
    let y = (1 - row.boundingBox.midY) * CGFloat(image.height)
    print("\(Int(x))\t\(Int(y))\t\(text.confidence)\t\(text.string)")
}
