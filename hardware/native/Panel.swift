import AppKit
import Darwin

// The image view receives only the guest's opaque BGRA scanout.
// Host controls and status live in a separate row below it.
@MainActor
final class Panel: NSObject, NSApplicationDelegate, NSWindowDelegate {
    private let frameFile: URL
    private let inputFile: URL
    private let screen = NSImageView()
    private let status = NSTextField(labelWithString: "等待原厂画面…")
    private var window: NSWindow!
    private var timer: Timer?
    private var monitor: Any?
    private var lastFile: NSNumber?
    private var lastTime: Date?
    private let shortcuts: [UInt16: String] = [
        123: "l", 124: "r", 125: "d", 126: "u",
        36: "o", 76: "o", 49: "o", 53: "m", 51: "m"
    ]

    init(directory: URL) {
        frameFile = directory.appendingPathComponent("panel.bgra")
        inputFile = directory.appendingPathComponent("input")
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        let visible = NSScreen.main?.visibleFrame.size ?? NSSize(width: 1100, height: 820)
        let scale = min(1, (visible.height - 125) / 682, (visible.width - 40) / 1024)
        let size = NSSize(width: max(690, 1024 * scale), height: 682 * scale + 60)
        window = NSWindow(contentRect: NSRect(origin: .zero, size: size),
                          styleMask: [.titled, .closable, .miniaturizable, .resizable],
                          backing: .buffered, defer: false)
        window.title = "FP2  ·  原厂显示"
        window.appearance = NSAppearance(named: .darkAqua)
        window.contentMinSize = NSSize(width: 690, height: 410)
        window.isReleasedWhenClosed = false
        window.delegate = self
        guard let root = window.contentView else { NSApp.terminate(nil); return }

        screen.imageScaling = .scaleProportionallyUpOrDown
        screen.imageAlignment = .alignCenter
        screen.setContentCompressionResistancePriority(.defaultLow, for: .horizontal)
        screen.setContentCompressionResistancePriority(.defaultLow, for: .vertical)
        screen.wantsLayer = true
        screen.layer?.backgroundColor = NSColor.black.cgColor
        screen.translatesAutoresizingMaskIntoConstraints = false
        root.addSubview(screen)

        let bar = NSStackView()
        bar.orientation = .horizontal
        bar.alignment = .centerY
        bar.spacing = 7
        bar.translatesAutoresizingMaskIntoConstraints = false
        root.addSubview(bar)
        status.font = .monospacedDigitSystemFont(ofSize: 12, weight: .medium)
        status.textColor = .secondaryLabelColor
        status.lineBreakMode = .byTruncatingTail
        status.setContentHuggingPriority(.defaultLow, for: .horizontal)
        status.setContentCompressionResistancePriority(.defaultLow, for: .horizontal)
        bar.addArrangedSubview(status)

        func button(_ label: String, _ key: String, _ hint: String, _ symbol: String? = nil) {
            let item = NSButton(title: label, target: self, action: #selector(pressed(_:)))
            item.identifier = NSUserInterfaceItemIdentifier(key)
            item.toolTip = hint
            item.bezelStyle = .rounded
            item.font = .systemFont(ofSize: 13, weight: .medium)
            if let symbol, let icon = NSImage(systemSymbolName: symbol,
                                               accessibilityDescription: label) {
                item.image = icon
                item.imagePosition = .imageOnly
            }
            item.widthAnchor.constraint(equalToConstant: symbol == nil ? 66 : 42).isActive = true
            bar.addArrangedSubview(item)
        }
        button("MENU", "m", "菜单  M")
        button("QS", "q", "快速设置  Q")
        bar.setCustomSpacing(18, after: bar.arrangedSubviews.last!)
        button("左", "l", "向左  ←", "chevron.left")
        button("上", "u", "向上  ↑", "chevron.up")
        button("下", "d", "向下  ↓", "chevron.down")
        button("右", "r", "向右  →", "chevron.right")
        bar.setCustomSpacing(18, after: bar.arrangedSubviews.last!)
        button("确认", "o", "确认  Return / 空格")
        button("返回", "m", "返回  Esc / 退格")
        NSLayoutConstraint.activate([
            screen.leadingAnchor.constraint(equalTo: root.leadingAnchor),
            screen.trailingAnchor.constraint(equalTo: root.trailingAnchor),
            screen.topAnchor.constraint(equalTo: root.topAnchor),
            screen.bottomAnchor.constraint(equalTo: root.bottomAnchor, constant: -60),
            bar.leadingAnchor.constraint(equalTo: root.leadingAnchor, constant: 20),
            bar.trailingAnchor.constraint(equalTo: root.trailingAnchor, constant: -20),
            bar.centerYAnchor.constraint(equalTo: root.bottomAnchor, constant: -30)
        ])

        monitor = NSEvent.addLocalMonitorForEvents(matching: .keyDown) { [weak self] event in
            guard let self, self.window.isKeyWindow,
                  event.modifierFlags.intersection([.command, .control, .option]).isEmpty
            else { return event }
            let key = self.shortcuts[event.keyCode] ?? event.charactersIgnoringModifiers?.lowercased()
            guard let key, ["m", "q", "u", "d", "l", "r", "o"].contains(key) else { return event }
            if !event.isARepeat { self.send(key) }
            return nil
        }
        window.center()
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
        let polling = Timer(timeInterval: 0.08, target: self, selector: #selector(refresh),
                            userInfo: nil, repeats: true)
        timer = polling
        RunLoop.main.add(polling, forMode: .common)
        refresh()
    }

    @objc private func pressed(_ sender: NSButton) {
        if let key = sender.identifier?.rawValue { send(key) }
    }

    private func send(_ key: String) {
        guard var byte = key.utf8.first else { return }
        let fd = Darwin.open(inputFile.path, O_WRONLY | O_CREAT | O_APPEND | O_CLOEXEC | O_NOFOLLOW, 0o600)
        guard fd >= 0 else { status.stringValue = "按键写入失败"; return }
        defer { Darwin.close(fd) }
        if Darwin.write(fd, &byte, 1) != 1 { status.stringValue = "按键写入失败" }
    }

    @objc private func refresh() {
        guard let info = try? FileManager.default.attributesOfItem(atPath: frameFile.path),
              let file = info[.systemFileNumber] as? NSNumber,
              let time = info[.modificationDate] as? Date,
              file != lastFile || time != lastTime,
              let bytes = try? Data(contentsOf: frameFile), bytes.count == 1024 * 682 * 4,
              let provider = CGDataProvider(data: bytes as CFData) else { return }
        let format = CGBitmapInfo.byteOrder32Little.union(
            CGBitmapInfo(rawValue: CGImageAlphaInfo.noneSkipFirst.rawValue))
        guard let image = CGImage(width: 1024, height: 682, bitsPerComponent: 8, bitsPerPixel: 32,
                                  bytesPerRow: 4096, space: CGColorSpaceCreateDeviceRGB(),
                                  bitmapInfo: format, provider: provider, decode: nil,
                                  shouldInterpolate: true, intent: .defaultIntent) else { return }
        screen.image = NSImage(cgImage: image, size: NSSize(width: 1024, height: 682))
        lastFile = file
        lastTime = time
        status.stringValue = "1024 × 682"
    }

    func windowWillClose(_ notification: Notification) {
        timer?.invalidate()
        if let monitor { NSEvent.removeMonitor(monitor) }
        NSApp.terminate(nil)
    }
}

guard CommandLine.arguments.count == 2 else { exit(64) }
MainActor.assumeIsolated {
    let app = NSApplication.shared
    let viewer = Panel(directory: URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true))
    app.setActivationPolicy(.regular)
    app.delegate = viewer
    withExtendedLifetime(viewer) { app.run() }
}
