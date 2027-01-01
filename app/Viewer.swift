import AppKit
import WebKit
import UniformTypeIdentifiers

// The WebGL canvas extends underneath the entire transparent title bar.
// Take only blank header hits, leaving the buttons and scene to WebKit.
final class HeaderDragArea: NSView {
    var headerHeight: CGFloat = 26
    var tools = NSRect.zero
    override var isFlipped: Bool { true }
    override func hitTest(_ point: NSPoint) -> NSView? {
        let p = convert(point, from: superview)
        guard bounds.contains(p), p.y < headerHeight, !tools.contains(p),
              let window, !window.styleMask.contains(.fullScreen) else { return nil }
        for kind: NSWindow.ButtonType in [.closeButton, .miniaturizeButton, .zoomButton] {
            if let button = window.standardWindowButton(kind),
               convert(button.bounds, from: button).insetBy(dx: -3, dy: -3).contains(p) {
                return nil
            }
        }
        return self
    }
    override func acceptsFirstMouse(for event: NSEvent?) -> Bool { true }
    override func mouseDown(with event: NSEvent) { window?.performDrag(with: event) }
}

// Preserve normal text editing menus in the native file sheets.
final class StudioView: WKWebView {
    override func willOpenMenu(_ menu: NSMenu, with event: NSEvent) {
        super.willOpenMenu(menu, with: event)
        for item in menu.items where item.action == #selector(WKWebView.reload(_:)) {
            menu.removeItem(item)
        }
    }
}

@main
final class CameraApp: NSObject, NSApplicationDelegate, WKNavigationDelegate, WKUIDelegate, WKScriptMessageHandler {
    var window: NSWindow!
    var view: WKWebView!
    let dragArea = HeaderDragArea()
    let process = Process()
    let control = Pipe()
    let urlPipe = Pipe()
    var closing = false
    var importing = false
    var replies = Data()
    var localPort: Int?
    var english: Bool { UserDefaults.standard.string(forKey:"StudioLanguage") == "en" }
    func localized(_ zh:String,_ en:String) -> String { english ? en : zh }
    let base = Bundle.main.bundleURL.deletingLastPathComponent()

    @MainActor
    static func main() {
        let delegate = CameraApp()
        let app = NSApplication.shared
        app.setActivationPolicy(.regular)
        app.delegate = delegate
        withExtendedLifetime(delegate) { app.run() }
    }
    func applicationDidFinishLaunching(_ notification: Notification) {
        let visible = NSScreen.main?.visibleFrame.size ?? NSSize(width: 1320,height: 860)
        let size = NSSize(width:min(1340,visible.width*0.92),height:min(922,visible.height*0.94))
        window = NSWindow(contentRect:NSRect(origin:.zero,size:size),
                          styleMask:[.titled,.closable,.miniaturizable,.resizable,.fullSizeContentView],
                          backing:.buffered,defer:false)
        window.contentMinSize=NSSize(width:810,height:570)
        window.title=localized("FP2 · 相机模拟器","FP2 · Camera Simulator")
        window.backgroundColor=NSColor(srgbRed:0.945,green:0.945,blue:0.937,alpha:1)
        window.appearance=NSAppearance(named:.aqua)
        window.titleVisibility = .hidden
        window.titlebarAppearsTransparent=true
        window.isReleasedWhenClosed=false
        let config=WKWebViewConfiguration()
        config.websiteDataStore=WKWebsiteDataStore.nonPersistent()
        config.preferences.isElementFullscreenEnabled=true
        config.userContentController.add(self,name:"desktop")
        config.userContentController.addUserScript(WKUserScript(source: """
        (() => {
          const header = document.querySelector('header'), tools = header?.querySelector('.tools')
          if (!tools) return
          const measure = () => {
            const rect = tools.getBoundingClientRect()
            window.webkit.messageHandlers.desktop.postMessage(
              [header.getBoundingClientRect().bottom, rect.left, rect.top, rect.width, rect.height])
          }
          const observer = new ResizeObserver(measure)
          observer.observe(header)
          observer.observe(tools)
          measure()
        })()
        """, injectionTime:.atDocumentEnd, forMainFrameOnly:true))
        let language = english ? "en" : "zh-CN"
        config.userContentController.addUserScript(WKUserScript(
            source: "window.fp2Language='\(language)'", injectionTime:.atDocumentStart, forMainFrameOnly:true))
        view=StudioView(frame:window.contentView!.bounds,configuration:config)
        view.autoresizingMask=[.width,.height]
        view.navigationDelegate=self
        view.uiDelegate=self
        view.underPageBackgroundColor=window.backgroundColor
        window.contentView!.addSubview(view)
        dragArea.frame=view.frame
        dragArea.autoresizingMask=[.width,.height]
        window.contentView!.addSubview(dragArea)
        window.center()
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps:true)
        process.currentDirectoryURL=base
        process.executableURL=base.appendingPathComponent("hardware/native/.venv/bin/python")
        process.arguments=["-u",base.appendingPathComponent("src/launcher.py").path]
        #if LOCAL_STUDIO
        process.arguments?.append("--local-studio")
        #endif
        process.standardInput=control
        process.standardOutput=urlPipe
        process.standardError=FileHandle.standardError
        urlPipe.fileHandleForReading.readabilityHandler = { [weak self] pipe in
            let b=pipe.availableData
            if b.isEmpty { pipe.readabilityHandler=nil;return }
            DispatchQueue.main.async {
                guard let self, !self.closing else {return}
                self.replies.append(b)
                while let end=self.replies.firstIndex(of:10) {
                    let item=String(decoding:self.replies[..<end],as:UTF8.self)
                    self.replies.removeSubrange(...end)
                    if item.hasPrefix("FP2_PORT="), self.localPort == nil,
                       let port=Int(item.dropFirst(9)),port>0,port<65536 {
                        self.localPort=port
                        self.view.load(URLRequest(url:URL(string:"http://127.0.0.1:\(port)/")!))
                    } else if item.hasPrefix("FP2_IMPORT="), self.importing,
                              let reply=try? JSONSerialization.jsonObject(with:Data(item.dropFirst(11).utf8)) as? [String:Any] {
                        self.importDone(reply)
                    }
                }
            }
        }
        process.terminationHandler = { [weak self] _ in
            DispatchQueue.main.async { if let self,!self.closing { self.fail(self.localized("无法连接本地模拟器。请检查 bridge.py、模型和原厂固件目录是否完整。","Could not start FP2 Studio. Check that the app is complete.")) } }
        }
        do { try process.run() } catch {fail(error.localizedDescription)}
    }
    func fail(_ text:String) {
        let a=NSAlert()
        a.messageText=localized("FP2 启动失败","FP2 failed to start")
        a.informativeText=text
        a.runModal()
        NSApp.terminate(nil)
    }
    func isStudio(_ frame: WKFrameInfo) -> Bool {
        let origin = frame.securityOrigin
        return frame.isMainFrame && origin.protocol=="http" &&
               origin.host=="127.0.0.1" && origin.port==localPort
    }
    func importDone(_ result:[String:Any]) {
        importing=false
        view.callAsyncJavaScript("window.dispatchEvent(new CustomEvent('firmware-import',{detail:result}))",
                                 arguments:["result":result], in:nil, in:.page)
    }
    func chooseFirmware(setup: Bool = false) {
        guard !importing else { return }
        guard window.attachedSheet == nil else {
            importDone(["error":localized("请先关闭其他对话框。","Close the other dialog first.")])
            return
        }
        importing=true
        let panel=NSOpenPanel()
        panel.title=setup ? localized("选择 FP2 1.01 原厂固件","Choose original FP2 1.01 firmware") : localized("导入 FP2 固件","Import FP2 firmware")
        panel.message=setup ? localized("请选择完整的 FP2_V101.BIN。校验后保存在本机，下次打开自动加载。","Choose the complete FP2_V101.BIN file. After verification, it will be stored locally and loaded at startup.")
                            : localized("选择镜头固件 S-R1840V020.zip、4016V020.plf，或 FP2 固件文件及副本目录。","Choose S-R1840V020.zip or 4016V020.plf for the lens, or an FP2 firmware file or copy folder.")
        panel.prompt=setup ? localized("导入并启动","Import and start") : localized("导入","Import")
        panel.canChooseDirectories = !setup
        panel.canChooseFiles=true
        panel.allowsMultipleSelection=false
        if let bin=UTType(filenameExtension:"bin") {
            panel.allowedContentTypes=setup ? [bin] : [bin,.folder,.zip,UTType(filenameExtension:"plf") ?? .data]
        }
        panel.beginSheetModal(for:window) { [weak self] result in
            guard let self else { return }
            guard result == .OK, let path=panel.url?.path else {
                self.importDone(["cancelled":true])
                return
            }
            do {
                let command = setup ? "setup" : "import"
                var line=try JSONEncoder().encode([command:path])
                line.append(10)
                try self.control.fileHandleForWriting.write(contentsOf:line)
            } catch {
                self.importDone(["error":self.localized("无法连接本地固件管理器。","Cannot reach the firmware manager.")])
            }
        }
    }
    func userContentController(_ controller:WKUserContentController,didReceive message:WKScriptMessage) {
        guard message.webView === view, isStudio(message.frameInfo) else { return }
        if let r = message.body as? [CGFloat], r.count==5, r.allSatisfy({ $0.isFinite }) {
            dragArea.headerHeight=min(128,max(0,r[0]))
            dragArea.tools=NSRect(x:r[1],y:r[2],width:r[3],height:r[4])
            return
        }
        switch message.body as? String {
        case "language:en", "language:zh-CN":
            let value = (message.body as? String) == "language:en" ? "en" : "zh-CN"
            UserDefaults.standard.set(value, forKey:"StudioLanguage")
            window.title=localized("FP2 · 相机模拟器","FP2 · Camera Simulator")
        case "setup":
            chooseFirmware(setup: true)
        case "firmware":
            chooseFirmware()
        case "fullscreen":
            window.toggleFullScreen(nil)
        default: break
        }
    }
    func webView(_ webView:WKWebView, runOpenPanelWith parameters:WKOpenPanelParameters,
                 initiatedByFrame frame:WKFrameInfo,
                 completionHandler:@escaping @MainActor ([URL]?)->Void) {
        guard webView === view, isStudio(frame), window.attachedSheet == nil else {
            completionHandler(nil)
            return
        }
        webView.evaluateJavaScript("document.querySelector('#storagePanel').open") { [weak self] result, _ in
            guard let self, self.window.attachedSheet == nil else {
                completionHandler(nil)
                return
            }
            let firmware = result as? Bool == true
            let panel=NSOpenPanel()
            panel.title=firmware ? self.localized("选择虚拟 SD 卡升级包","Choose an update for the virtual SD card") : self.localized("选择图片","Choose an image")
            panel.allowedContentTypes=firmware
                ? ["bin","fp2sim"].compactMap { UTType(filenameExtension:$0) }
                : [.png,.jpeg,.heic,.heif]
            panel.canChooseDirectories=false
            panel.canChooseFiles=true
            panel.allowsMultipleSelection=false
            panel.beginSheetModal(for:self.window) { result in
                completionHandler(result == .OK ? panel.urls : nil)
            }
        }
    }
    func webView(_ webView:WKWebView,decidePolicyFor action:WKNavigationAction,decisionHandler:@escaping (WKNavigationActionPolicy)->Void) {
        let u=action.request.url
        decisionHandler(u?.host=="127.0.0.1" && u?.port==localPort ? .allow : .cancel)
    }
    func webViewWebContentProcessDidTerminate(_ webView:WKWebView){webView.reload()}
    func applicationShouldTerminateAfterLastWindowClosed(_ sender:NSApplication)->Bool {true}
    func applicationWillTerminate(_ notification:Notification) {
        closing=true
        try? control.fileHandleForWriting.close()
    }
}
