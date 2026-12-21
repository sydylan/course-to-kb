import Foundation
import PDFKit
import AppKit

// Render every page of a PDF to JPEG so an agent can look at it with the Read tool.
//   swiftc -O pdf_pages.swift -o pdf_pages        (once; needs Xcode command line tools)
//   ./pdf_pages "handout.pdf" "handout.pages" 1400
// Long pages (Google Docs exported as one tall page) are split into tiles of at most 1.4x the width
// so text stays legible. Output: page-NN.jpg or page-NN-part-NN.jpg.
let args = CommandLine.arguments
guard args.count >= 4, let doc = PDFDocument(url: URL(fileURLWithPath: args[1])), let maxWd = Double(args[3]) else {
    print("usage: pdf_pages <pdf> <outdir> <maxWidthPx>"); exit(1)
}
let outDir = URL(fileURLWithPath: args[2])
let maxW = CGFloat(maxWd)
try? FileManager.default.createDirectory(at: outDir, withIntermediateDirectories: true)
for i in 0..<doc.pageCount {
    guard let page = doc.page(at: i) else { continue }
    let box = page.bounds(for: .mediaBox)
    let turned = page.rotation % 180 != 0   // drawing applies the rotation, so size the image for it
    let scale = maxW / (turned ? box.height : box.width)
    let fullH = (turned ? box.width : box.height) * scale
    let tileH = min(fullH, maxW * 1.4)
    let tiles = Int(ceil(fullH / tileH))
    for t in 0..<tiles {
        let h = min(tileH, fullH - CGFloat(t) * tileH)
        let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: Int(maxW), pixelsHigh: Int(h), bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
        let ctx = NSGraphicsContext(bitmapImageRep: rep)!
        NSGraphicsContext.current = ctx
        let cg = ctx.cgContext
        cg.setFillColor(NSColor.white.cgColor)
        cg.fill(CGRect(x: 0, y: 0, width: maxW, height: h))
        // PDF origin is bottom-left; tile 0 is the top of the page.
        let yOffset = -(fullH - CGFloat(t) * tileH - h)
        cg.translateBy(x: 0, y: yOffset)
        cg.scaleBy(x: scale, y: scale)
        page.draw(with: .mediaBox, to: cg)
        ctx.flushGraphics()
        let data = rep.representation(using: .jpeg, properties: [.compressionFactor: 0.82])!
        let name = tiles > 1 ? String(format: "page-%02d-part-%02d.jpg", i + 1, t + 1) : String(format: "page-%02d.jpg", i + 1)
        try! data.write(to: outDir.appendingPathComponent(name))
    }
}
print("pages \(doc.pageCount)")
