import AppKit
let destination = URL(fileURLWithPath:CommandLine.arguments[1])
func icon(_ scale:Int)->Data {
    let rep=NSBitmapImageRep(bitmapDataPlanes:nil,pixelsWide:scale,pixelsHigh:scale,bitsPerSample:8,samplesPerPixel:4,hasAlpha:true,isPlanar:false,colorSpaceName:.deviceRGB,bytesPerRow:0,bitsPerPixel:0)!
    NSGraphicsContext.saveGraphicsState()
    NSGraphicsContext.current=NSGraphicsContext(bitmapImageRep:rep)
    let ctx=NSGraphicsContext.current!.cgContext
    ctx.scaleBy(x:Double(scale)/1024,y:Double(scale)/1024)
    func color(_ rgb:Int)->NSColor {
        NSColor(srgbRed:Double(rgb>>16)/255,green:Double((rgb>>8)&255)/255,blue:Double(rgb&255)/255,alpha:1)
    }
    func box(_ x:Double,_ y:Double,_ w:Double,_ h:Double,_ r:Double,_ a:Int,_ b:Int) {
        let path=NSBezierPath(roundedRect:NSRect(x:x,y:y,width:w,height:h),xRadius:r,yRadius:r)
        NSGradient(starting:color(a),ending:color(b))!.draw(in:path,angle:-90)
    }
    func disc(_ r:Double,_ a:Int,_ b:Int) {
        let path=NSBezierPath(ovalIn:NSRect(x:605-r,y:502-r,width:r*2,height:r*2))
        NSGradient(starting:color(a),ending:color(b))!.draw(in:path,angle:-68)
    }
    box(96,92,832,836,188,0x485059,0x101216)
    box(96,104,832,807,183,0x32383f,0x181a1e)
    box(96,301,832,408,0,0x191a1c,0x0e1012)
    box(111,307,71,395,10,0x111214,0x292a2e)
    disc(292,0x17191d,0x060709)
    disc(274,0x575960,0x0b0b0b)
    disc(260,0xfafaf8,0x93979b)
    disc(225,0x383b40,0x08090a)
    disc(206,0x07090c,0x282b2d)
    disc(184,0x131416,0x050606)
    box(455,401,300,202,7,0x4d0929,0xa74875)
    box(464,410,282,184,3,0x75164b,0x25132b)
    box(219,564,66,66,33,0xff5950,0xbc0916)
    NSGraphicsContext.restoreGraphicsState()
    return rep.representation(using:.png,properties:[:])!
}
for size in [16,32,128,256,512] {
    for mult in 1...2 {
        try icon(size*mult).write(to:destination.appendingPathComponent("icon_\(size)x\(size)"+(mult==2 ? "@2x":"")+".png"))
    }
}
