// Disegna l'icona dell'app e quella generica dei programmi: icona.swift USCITA.icns | --generica USCITA.icns
import AppKit
import ImageIO
let generica = CommandLine.arguments[1] == "--generica", fuori = URL(fileURLWithPath: CommandLine.arguments.last!)
let d = CGImageDestinationCreateWithURL(fuori as CFURL, "com.apple.icns" as CFString, 6, nil)!
func colore(_ r: CGFloat, _ g: CGFloat, _ b: CGFloat, _ a: CGFloat = 1) -> CGColor { CGColor(srgbRed: r / 255, green: g / 255, blue: b / 255, alpha: a) }
for m in [16, 32, 128, 256, 512, 1024] {
    let c = CGContext(data: nil, width: m, height: m, bitsPerComponent: 8, bytesPerRow: 0, space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
    let u = CGFloat(m) / 1024; c.scaleBy(x: u, y: u)
    func ret(_ r: CGRect, _ g: CGFloat) -> CGPath { CGPath(roundedRect: r, cornerWidth: g, cornerHeight: g, transform: nil) }
    let base = ret(CGRect(x: 100, y: 100, width: 824, height: 824), 185)
    c.saveGState(); c.setShadow(offset: CGSize(width: 0, height: -10 * u), blur: 24 * u, color: colore(0, 0, 0, 0.3)); c.addPath(base); c.setFillColor(colore(20, 110, 120)); c.fillPath(); c.restoreGState()
    c.saveGState(); c.addPath(base); c.clip()
    let sfumatura = CGGradient(colorsSpace: nil, colors: (generica ? [colore(120, 130, 142), colore(72, 80, 92)] : [colore(28, 150, 150), colore(16, 78, 104)]) as CFArray, locations: [0, 1])!
    c.drawLinearGradient(sfumatura, start: CGPoint(x: 512, y: 924), end: CGPoint(x: 512, y: 100), options: []); c.restoreGState()
    if !generica { c.addPath(ret(CGRect(x: 330, y: 400, width: 440, height: 330), 40)); c.setFillColor(colore(255, 255, 255, 0.45)); c.fillPath() }   // l'altro ambiente, dietro
    let f = generica ? CGRect(x: 262, y: 312, width: 500, height: 400) : CGRect(x: 254, y: 294, width: 440, height: 330)
    c.addPath(ret(f, 40)); c.setFillColor(colore(255, 255, 255)); c.fillPath()
    c.saveGState(); c.addPath(ret(f, 40)); c.clip(); c.setFillColor(generica ? colore(150, 160, 172) : colore(245, 166, 35)); c.fill(CGRect(x: f.minX, y: f.maxY - 74, width: f.width, height: 74)); c.restoreGState()
    let t = CGMutablePath(), x = f.midX - 46, y = f.minY + (f.height - 74) / 2; t.move(to: CGPoint(x: x, y: y + 74)); t.addLine(to: CGPoint(x: x, y: y - 74)); t.addLine(to: CGPoint(x: x + 124, y: y)); t.closeSubpath()
    c.addPath(t); c.setFillColor(generica ? colore(96, 106, 120) : colore(18, 96, 116)); c.fillPath()
    CGImageDestinationAddImage(d, c.makeImage()!, nil)
}
exit(CGImageDestinationFinalize(d) ? 0 : 1)
