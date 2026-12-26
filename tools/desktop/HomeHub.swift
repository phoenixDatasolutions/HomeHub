// The Mac app: a small window that says where the hub is, and the hub itself running behind it.
import AppKit

final class App: NSObject, NSApplicationDelegate {
    let hub = Process(), toHub = Pipe(), fromHub = Pipe()
    let title = NSTextField(labelWithString: "Home Hub is starting"), text = NSTextField(wrappingLabelWithString: "")
    lazy var open = NSButton(title: "Open Home Hub", target: self, action: #selector(show))
    var window: NSWindow!, said = "", ready = false, leaving = false, busy: NSObjectProtocol?, signals: [DispatchSourceSignal] = []
    let port = ProcessInfo.processInfo.environment["HOMEHUB_PORT"] ?? "8090"

    func applicationDidFinishLaunching(_ note: Notification) {
        menu()
        title.font = .systemFont(ofSize: 22, weight: .semibold)
        text.font = .systemFont(ofSize: 14); text.isSelectable = true; text.preferredMaxLayoutWidth = 400
        open.bezelStyle = .rounded; open.controlSize = .large; open.keyEquivalent = "\r"; open.isEnabled = false
        let all = NSStackView(views: [title, text, open])
        all.orientation = .vertical; all.alignment = .leading; all.spacing = 14
        all.edgeInsets = NSEdgeInsets(top: 24, left: 28, bottom: 26, right: 28)
        text.widthAnchor.constraint(equalToConstant: 400).isActive = true
        window = NSWindow(contentRect: .zero, styleMask: [.titled, .closable, .miniaturizable], backing: .buffered, defer: false)
        window.title = "Home Hub"; window.isReleasedWhenClosed = false; window.contentView = all
        window.setContentSize(all.fittingSize); window.center(); window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
        // Without this macOS slows the hub down when its window is out of sight, and timers ring late.
        busy = ProcessInfo.processInfo.beginActivity(options: .userInitiatedAllowingIdleSystemSleep, reason: "The hub answers other devices")
        for s in [SIGTERM, SIGINT] {
            signal(s, SIG_IGN)
            let source = DispatchSource.makeSignalSource(signal: s, queue: .main)
            // Not from here directly: quitting waits for the main queue, and this is the main queue.
            source.setEventHandler { NSApp.perform(#selector(NSApplication.terminate(_:)), with: nil, afterDelay: 0) }
            source.resume(); signals.append(source)
        }
        start()
    }

    func start() {
        let inside = Bundle.main.resourceURL!
        var env = ProcessInfo.processInfo.environment.filter { !$0.key.hasPrefix("PYTHON") }
        let data = env["HOMEHUB_DATA"] ?? FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0].appendingPathComponent("HomeHub").path
        env["PYTHONPATH"] = inside.appendingPathComponent("lib").path
        env["PYTHONUNBUFFERED"] = "1"
        hub.executableURL = inside.appendingPathComponent("python/bin/python3")
        hub.arguments = ["-B", "-s", inside.appendingPathComponent("run.py").path, "--follow", "--data", data, "--port", port]
        hub.environment = env
        hub.standardInput = toHub; hub.standardOutput = fromHub; hub.standardError = fromHub
        fromHub.fileHandleForReading.readabilityHandler = { [weak self] h in
            let d = h.availableData
            if d.isEmpty { h.readabilityHandler = nil; return }
            FileHandle.standardError.write(d)
            DispatchQueue.main.async { self?.heard(String(decoding: d, as: UTF8.self)) }
        }
        hub.terminationHandler = { [weak self] _ in DispatchQueue.main.async { self?.ended() } }
        do { try hub.run() } catch { say("Home Hub could not start", error.localizedDescription) }
    }

    func heard(_ more: String) {
        said = String((said + more).suffix(4000))
        guard !ready, let r = said.range(of: #"is running\. Open http://\S+"#, options: .regularExpression) else { return }
        ready = true
        let address = said[r].components(separatedBy: "Open ").last!
        say("Home Hub is running", "On your other devices, open\n\(address)\n\nYou can close this window. The hub goes on until you quit Home Hub, and it answers only while this Mac is awake.")
        open.isEnabled = true
        if ProcessInfo.processInfo.environment["HOMEHUB_QUIET"] == nil { show() }
    }

    func ended() {
        if leaving { NSApp.reply(toApplicationShouldTerminate: true); return }
        ready = false; open.isEnabled = false
        let last = said.split(separator: "\n").suffix(4).joined(separator: "\n")
        say("Home Hub has stopped", (last.isEmpty ? "" : last + "\n\n") + "Quit it and open it again.")
        window.makeKeyAndOrderFront(nil)
    }

    func say(_ head: String, _ more: String) { title.stringValue = head; text.stringValue = more; window.setContentSize(window.contentView!.fittingSize) }

    @objc func show() { NSWorkspace.shared.open(URL(string: "http://localhost:\(port)")!) }

    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows: Bool) -> Bool { window.makeKeyAndOrderFront(nil); return true }

    /// The hub gets a moment to put everything away.
    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        guard hub.isRunning else { return .terminateNow }
        leaving = true
        hub.interrupt()
        DispatchQueue.main.asyncAfter(deadline: .now() + 8) { [self] in if hub.isRunning { kill(hub.processIdentifier, SIGKILL) } }
        return .terminateLater
    }

    func menu() {
        let bar = NSMenu(), app = NSMenu(), edit = NSMenu(title: "Edit"), win = NSMenu(title: "Window")
        app.addItem(withTitle: "Open Home Hub", action: #selector(show), keyEquivalent: "o").target = self
        app.addItem(.separator())
        app.addItem(withTitle: "Hide Home Hub", action: #selector(NSApplication.hide(_:)), keyEquivalent: "h")
        app.addItem(withTitle: "Quit Home Hub", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        edit.addItem(withTitle: "Copy", action: #selector(NSText.copy(_:)), keyEquivalent: "c")
        win.addItem(withTitle: "Close", action: #selector(NSWindow.performClose(_:)), keyEquivalent: "w")
        for m in [app, edit, win] { let i = NSMenuItem(); i.submenu = m; bar.addItem(i) }
        NSApp.mainMenu = bar
    }
}

let app = NSApplication.shared, it = App()
app.setActivationPolicy(.regular)
app.delegate = it
app.run()
