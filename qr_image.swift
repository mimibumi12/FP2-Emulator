// Local image input to the virtual camera's QR reader. Never interpret or
// apply the code here. The stock camera decides compatibility and target.
import Foundation
import CoreGraphics
import CoreImage
import ImageIO
import Vision

func fail(_ reason: String) -> Never {
    FileHandle.standardError.write(Data((reason + "\n").utf8))
    exit(2)
}

let source = FileHandle.standardInput.readDataToEndOfFile()
guard source.count > 0 && source.count <= (16 << 20),
      let input = CGImageSourceCreateWithData(source as CFData, nil),
      let type = CGImageSourceGetType(input) as String?,
      ["public.jpeg","public.png","public.heic","public.heif"].contains(type),
      let props = CGImageSourceCopyPropertiesAtIndex(input, 0, nil) as? [CFString:Any],
      let sw = props[kCGImagePropertyPixelWidth] as? Int,
      let sh = props[kCGImagePropertyPixelHeight] as? Int,
      (32...16384).contains(sw), (32...16384).contains(sh),
      sw * sh <= 64000000 else {
    fail("请提供 6400 万像素以内的 PNG、JPEG 或 HEIC 图片。")
}
let opts: [CFString:Any] = [
    kCGImageSourceCreateThumbnailFromImageAlways:true,
    kCGImageSourceCreateThumbnailWithTransform:true,
    kCGImageSourceThumbnailMaxPixelSize:4096
]
guard let thumb = CGImageSourceCreateThumbnailAtIndex(input, 0, opts as CFDictionary)
    else { fail("无法读取图片，请换一张清晰的二维码图片。") }
let white = CIImage(color: CIColor.white)
let original = CIImage(cgImage:thumb)
let flat = original.composited(over:white).cropped(to:original.extent)
let detector = VNDetectBarcodesRequest()
detector.symbologies = [.qr]
do {
    try VNImageRequestHandler(ciImage:flat).perform([detector])
} catch {
    fail("本机无法识别这张图片，请使用正面、完整的二维码图片。")
}
let codes = detector.results ?? []
guard codes.count == 1, let code = codes.first else {
    fail(codes.isEmpty ? "没有识别到二维码，请保留完整的四周边界。" : "请上传只包含一个二维码的图片。")
}
// Vision and Core Image use bottom-left normalized and pixel coordinates.
func corner(_ point: CGPoint) -> CIVector {
    CIVector(x: point.x * flat.extent.width, y: point.y * flat.extent.height)
}
let rectified = flat.applyingFilter("CIPerspectiveCorrection", parameters: [
    "inputTopLeft":corner(code.topLeft), "inputTopRight":corner(code.topRight),
    "inputBottomLeft":corner(code.bottomLeft), "inputBottomRight":corner(code.bottomRight)
])
let rect = rectified.extent
guard rect.width.isFinite, rect.height.isFinite, rect.width >= 24, rect.height >= 24
    else { fail("二维码区域过小，请使用分辨率更高的图片。") }
// 1002 +0x3e0338 gives the scan dimensions. Center the whole code in
// a white quiet zone. Preserve the original modules, including binary data.
let w = 1600, h = 804
let edge = 614.0
let scaleX = edge / rect.width, scaleY = edge / rect.height
let image = rectified.transformed(by: CGAffineTransform(a:scaleX, b:0, c:0, d:scaleY,
    tx:(Double(w)-edge)/2 - rect.minX * scaleX,
    ty:(Double(h)-edge)/2 - rect.minY * scaleY))
    .composited(over:white).cropped(to:CGRect(x:0,y:0,width:w,height:h))
let ci = CIContext(options:[.cacheIntermediates:false])
guard let gray = ci.createCGImage(image, from:image.extent, format:.L8,
                                   colorSpace:CGColorSpaceCreateDeviceGray()) else {
    fail("无法转换二维码图像。")
}
var samples = Data(count: w*h)
samples.withUnsafeMutableBytes { (ptr:UnsafeMutableRawBufferPointer) in
    guard let cg=CGContext(data:ptr.baseAddress,width:w,height:h,bitsPerComponent:8,
        bytesPerRow:w,space:CGColorSpaceCreateDeviceGray(),bitmapInfo:CGImageAlphaInfo.none.rawValue)
        else { fail("无法分配二维码帧。") }
    cg.draw(gray, in:CGRect(x:0,y:0,width:w,height:h))
}
FileHandle.standardOutput.write(samples)
