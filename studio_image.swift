// ImageIO applies EXIF orientation and Core Graphics converts embedded
// profiles into a single sRGB raster. Never forward the input's metadata.
import Foundation
import CoreGraphics
import ImageIO

func fail(_ reason: String) -> Never {
    FileHandle.standardError.write(Data((reason + "\n").utf8))
    exit(2)
}

let width = 3840, height = 2560
let srgb = CGColorSpace(name:CGColorSpace.sRGB)!
let stdout = FileHandle.standardOutput

func surface(_ w: Int, _ h: Int) -> CGContext {
    let info = CGBitmapInfo.byteOrder32Little.rawValue | CGImageAlphaInfo.premultipliedFirst.rawValue
    guard let ctx = CGContext(data:nil, width:w, height:h, bitsPerComponent:8,
        bytesPerRow:w*4, space:srgb, bitmapInfo:info) else { fail("无法创建图像。") }
    ctx.interpolationQuality = .high
    ctx.setFillColor(red:0, green:0, blue:0, alpha:1)
    ctx.fill(CGRect(x:0,y:0,width:w,height:h))
    return ctx
}

func load(_ data: Data, prepared: Bool) -> CGImage {
    guard data.count <= ((prepared ? 48 : 32) << 20),
        let src = CGImageSourceCreateWithData(data as CFData, nil),
        let type = CGImageSourceGetType(src) as String?,
        ["public.png","public.jpeg","public.heic","public.heif"].contains(type),
        let props = CGImageSourceCopyPropertiesAtIndex(src,0,nil) as? [CFString:Any],
        let w = props[kCGImagePropertyPixelWidth] as? Int,
        let h = props[kCGImagePropertyPixelHeight] as? Int,
        (1...16384).contains(w), (1...16384).contains(h), w*h <= 64_000_000 else {
        fail("请选择 6400 万像素以内的 PNG、JPEG 或 HEIC 图片。")
    }
    if prepared {
        guard type == "public.png", w == width, h == height,
              let image = CGImageSourceCreateImageAtIndex(src,0,nil) else { fail("拍摄画面无效。") }
        return image
    }
    let opts: [CFString:Any] = [
        kCGImageSourceCreateThumbnailFromImageAlways:true,
        kCGImageSourceCreateThumbnailWithTransform:true,
        kCGImageSourceThumbnailMaxPixelSize:width
    ]
    guard let thumb = CGImageSourceCreateThumbnailAtIndex(src,0,opts as CFDictionary),
          CGImageSourceGetStatusAtIndex(src,0) == .statusComplete else {
        fail("图片不完整或无法读取。")
    }
    return thumb
}

// Digital references in encoded sRGB. A 256-step ramp, near-black/white
// patches, skin and natural tones, saturated primaries and a line-pair sweep.
// Keep the target within the 16:9 center crop, clear of the stock LCD legends.
func chart(_ ctx: CGContext) {
    ctx.setShouldAntialias(false)
    func rect(_ x:Int, _ y:Int, _ w:Int, _ h:Int, _ rgb:Int) {
        ctx.setFillColor(red:CGFloat(rgb>>16)/255, green:CGFloat((rgb>>8)&255)/255,
                         blue:CGFloat(rgb&255)/255, alpha:1)
        ctx.fill(CGRect(x:x,y:height-y-h,width:w,height:h))
    }
    rect(0,0,width,height,0x191919)
    let patches = [
        0x734e40,0xc29682,0xeac2ab,0x627a9d,0x576c43,0x67bdaa,
        0xd67e2c,0xe7c71f,0x9dbc40,0x0085a1,0x505ba6,0xa0528d,
        0xff0000,0xffff00,0x00ff00,0x00ffff,0x0000ff,0xff00ff
    ]
    let left = 384, span = 3072
    for (i,rgb) in patches.enumerated() {
        rect(left+516*(i%6),430+344*(i/6),492,320,rgb)
    }
    for x in 0..<span {
        let i = x/512, t = (x%512)/2
        let hue = [0xff0000 | (t<<8), 0xffff00-(t<<16), 0x00ff00+t,
                   0x00ffff-(t<<8), 0x0000ff+(t<<16), 0xff00ff-t]
        rect(left+x,286,1,120,hue[i])
        rect(left+x,1694,1,122,(x/12)*0x010101)
    }
    for (i,value) in [0,4,8,16,32,48,64,96,128,160,192,224,235,247,251,255].enumerated() {
        rect(left+192*i,1480,192,190,value*0x010101)
    }
    for (i,bar) in [32,24,16,12,8,6,4,3].enumerated() {
        for x in stride(from:0,to:384,by:2*bar) {
            rect(left+384*i+x,1850,bar,120,0xf3f3f3)
        }
    }
    for x in [216,width-216] {
        for y in [346,934,1755] {
            rect(x-50,y-3,100,6,0x959595)
            rect(x-3,y-50,6,100,0x959595)
        }
    }
}

// Partial R2Y model for the supplied test input, not a sensor/ISP calibration.
// 1002 writes CC1 in the 14-bit domain, then a 14→10-bit transfer curve.
// Linearize sRGB once on input. Gamma output is already display encoded.
func applyR2Y(_ ctx: CGContext, _ profile: String, _ w: Int, _ h: Int) {
    guard let raw = Data(base64Encoded:profile), raw.count == 410 || raw.count == 422 else { return }
    let values = stride(from:0,to:raw.count,by:2).map { Int(raw[$0]) | Int(raw[$0+1]) << 8 }
    let x = Array(values[9..<58])
    guard x.first == 0, x.last == 16383, zip(x,x.dropFirst()).allSatisfy({$0 < $1}),
          values.prefix(9).allSatisfy({$0 <= 4095}),
          values[58..<205].allSatisfy({$0 <= 1023}) else { return }
    // Measured neutral row sums 255..257. MONO writes [77,150,29]
    // to each row. Interpret the signed 12-bit words with 8 fraction bits.
    let m = values.prefix(9).map { $0 >= 2048 ? $0-4096 : $0 }
    let linear = (0...255).map { i -> Int in
        let v = Double(i)/255
        let l = v <= 0.04045 ? v/12.92 : pow((v+0.055)/1.055,2.4)
        return Int((l*16383).rounded())
    }
    // Piecewise linear interpolation between firmware-written nodes.
    func transfer(_ start: Int) -> [UInt8] {
        var lut = [UInt8](repeating:0,count:16384)
        for j in 0..<48 {
            let a = x[j], b = x[j+1]
            let lo = values[start+j], hi = values[start+j+1]
            for k in a...b {
                let y = (lo*(b-k) + hi*(k-a) + (b-a)/2)/(b-a)
                lut[k] = UInt8((y*255+511)/1023)
            }
        }
        return lut
    }
    let red = transfer(58), green = transfer(107), blue = transfer(156)
    let bytes = ctx.data!.assumingMemoryBound(to:UInt8.self)
    func index(_ sum: Int) -> Int { min(16383,max(0,(sum+128)>>8)) }
    // 1002 +0x35efa0 configures the same signed Q10 row three times
    // at full strength. Clip before mixing as in the offline developer.
    // The CC1 columns can then be summed because its inputs are equal.
    let rows = ((height-h)/2)..<((height-h)/2+h)
    if values.count == 211 {
        let f = values[205..<208].map { $0 >= 2048 ? $0-4096 : $0 }
        let clip = Array(values[208..<211])
        guard f.contains(where:{$0 != 0}), clip.allSatisfy({(1...16383).contains($0)}) else { return }
        let mr = m[0]+m[1]+m[2], mg = m[3]+m[4]+m[5], mb = m[6]+m[7]+m[8]
        let r = linear.map { min($0,clip[0])*f[0] }
        let g = linear.map { min($0,clip[1])*f[1] }
        let b = linear.map { min($0,clip[2])*f[2] }
        for row in rows {
            let start = ((height-1-row)*width+(width-w)/2)*4
            for i in stride(from:start,to:start+w*4,by:4) {
                let sum = r[Int(bytes[i+2])] + g[Int(bytes[i+1])] + b[Int(bytes[i])]
                let y = min(16383,max(0,(sum+512)>>10))
                bytes[i+2] = red[index(mr*y)]
                bytes[i+1] = green[index(mg*y)]
                bytes[i] = blue[index(mb*y)]
            }
        }
        return
    }
    for row in rows {
        let start = ((height-1-row)*width+(width-w)/2)*4
        for i in stride(from:start,to:start+w*4,by:4) {
            let r = linear[Int(bytes[i+2])], g = linear[Int(bytes[i+1])], b = linear[Int(bytes[i])]
            bytes[i+2] = red[index(m[0]*r+m[1]*g+m[2]*b)]
            bytes[i+1] = green[index(m[3]*r+m[4]*g+m[5]*b)]
            bytes[i] = blue[index(m[6]*r+m[7]*g+m[8]*b)]
        }
    }
}

func encode(_ image: CGImage, jpeg: Bool) {
    let encoded = NSMutableData()
    guard let dest = CGImageDestinationCreateWithData(encoded,
        (jpeg ? "public.jpeg" : "public.png") as CFString, 1, nil) else { fail("编码器不可用。") }
    var properties: [CFString:Any] = [:]
    if jpeg {
        let clock = DateFormatter()
        clock.locale = Locale(identifier:"en_US_POSIX")
        clock.dateFormat = "yyyy:MM:dd HH:mm:ss"
        let now = clock.string(from:Date())
        properties = [
            kCGImageDestinationLossyCompressionQuality:0.95,
            kCGImageDestinationEmbedThumbnail:true, kCGImagePropertyOrientation:1,
            kCGImagePropertyTIFFDictionary:[
                kCGImagePropertyTIFFDateTime:now, kCGImagePropertyTIFFSoftware:"FP2 Studio"
            ],
            kCGImagePropertyExifDictionary:[
                kCGImagePropertyExifDateTimeOriginal:now, kCGImagePropertyExifDateTimeDigitized:now,
                kCGImagePropertyExifPixelXDimension:image.width, kCGImagePropertyExifPixelYDimension:image.height,
                kCGImagePropertyExifColorSpace:1
            ]
        ]
    }
    CGImageDestinationAddImage(dest,image,properties as CFDictionary)
    guard CGImageDestinationFinalize(dest) else { fail("图片编码失败。") }
    stdout.write(encoded as Data)
}

// The preview and the local file encoder use the same raster. Do not
// serialize a 3840x2560 PNG to disk and decode it again between stages.
func emitCapture(_ image: CGImage, action: String, parameter: String) {
    if action == "jpeg" {
        if parameter.isEmpty { return encode(image, jpeg:true) }
        guard let step = Int(parameter), (0x2000...0x8000).contains(step), step != 0x4000
            else { fail("反挤压倍率无效。") }
        // The experimental vertical mode retains every sensor row. Express
        // 1/step vertical expansion as horizontal downsampling so it needs
        // neither a centre crop nor interpolated extra rows. NV16 uses pairs.
        let vertical = step < 0x4000
        let columns = vertical ? 2*((width*step + 0x4000)/0x8000) : width
        let canvas = vertical ? height : 1620  // stock 21:9, FP2 manual p.193
        let rows = vertical ? CGFloat(height) : CGFloat(height*16384)/CGFloat(step)
        let ctx = surface(columns,canvas)
        ctx.draw(image,in:CGRect(x:0,y:(CGFloat(canvas)-rows)/2,width:CGFloat(columns),height:rows))
        guard let still = ctx.makeImage() else { fail("无法生成反挤压照片。") }
        return encode(still, jpeg:true)
    }
    let ctx = surface(1920,1080)
    ctx.draw(image,in:CGRect(x:0,y:-100,width:1920,height:1280))
    let p = ctx.data!.assumingMemoryBound(to:UInt8.self)
    var rgb = Data(count:1920*1080*3)
    rgb.withUnsafeMutableBytes { (buffer: UnsafeMutableRawBufferPointer) in
        for i in 0..<1920*1080 {
            buffer[3*i] = p[4*i+2]
            buffer[3*i+1] = p[4*i+1]
            buffer[3*i+2] = p[4*i]
        }
    }
    stdout.write(rgb)
    if action == "video-pair" {
        guard let cover = ctx.makeImage() else { fail("无法读取视频封面。") }
        encode(cover, jpeg:true)
    }
}

func run() {
    let action = CommandLine.arguments[1]
    let data = FileHandle.standardInput.readDataToEndOfFile()
    if action == "jpeg" || action == "video" || action == "video-pair" {
        let image = load(data, prepared:true)
        return emitCapture(image, action:action, parameter:CommandLine.arguments[2])
    }
    let ctx = surface(width,height)
    var w = width, h = height
    if action.hasSuffix("-chart") {
        chart(ctx)
    } else if action != "black" && !action.hasSuffix("-black") {
        let thumb = load(data, prepared:false)
        let factor = min(Double(width)/Double(thumb.width),Double(height)/Double(thumb.height))
        w = max(1,Int((Double(thumb.width)*factor).rounded()))
        h = max(1,Int((Double(thumb.height)*factor).rounded()))
        ctx.draw(thumb,in:CGRect(x:(width-w)/2,y:(height-h)/2,width:w,height:h))
    }
    applyR2Y(ctx,CommandLine.arguments[2],w,h)
    guard let scene = ctx.makeImage() else { fail("无法读取画面。") }
    if action.hasPrefix("capture-") {
        let mode = action.hasPrefix("capture-movie") ? "video-pair" : "jpeg"
        return emitCapture(scene, action:mode, parameter:CommandLine.arguments[3])
    }
    if action.hasPrefix("pair") || action.hasPrefix("preview") {
        let lcd = surface(1024,682)
        lcd.draw(scene,in:CGRect(x:0,y:0,width:1024,height:682))
        stdout.write(Data(bytes:lcd.data!,count:1024*682*4))
    }
    if !action.hasPrefix("preview") { encode(scene,jpeg:false) }
}

guard CommandLine.arguments.count == (CommandLine.arguments.dropFirst().first?.hasPrefix("capture-") == true ? 4 : 3) else { fail("参数错误。") }
run()
