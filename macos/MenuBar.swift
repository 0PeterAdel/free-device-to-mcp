import AppKit
import Foundation
import Darwin

// Source preview. The menu controls only the exact user LaunchAgent managed
// by macos_lifecycle.py. It cannot enable startup or alter any access grant.
enum LifecycleAction: String {
    case status, start, stop

    func arguments(root: String) -> [String] {
        [root + "/macos_lifecycle.py", rawValue]
    }
}

struct AgentState: Decodable {
    let configuredForLogin: Bool
    let loaded: Bool
    let running: Bool
    let lastExitCode: Int?

    static func parse(_ data: Data) -> AgentState? {
        guard data.count <= 16384, let first = data.split(separator: 10).first else { return nil }
        let decoder = JSONDecoder()
        decoder.keyDecodingStrategy = .convertFromSnakeCase
        guard let value = try? decoder.decode(AgentState.self, from: Data(first)),
              !value.loaded || value.configuredForLogin,
              !value.running || value.loaded else { return nil }
        return value
    }

    var canStart: Bool { configuredForLogin && !running }
    var canStop: Bool { configuredForLogin && loaded }
    var summary: String {
        if running { return "Bridge process running" }
        if !configuredForLogin { return "Sign-in agent not configured" }
        if let code = lastExitCode, code != 0 { return "Bridge stopped (exit \(code))" }
        return "Bridge stopped"
    }
}

final class MenuController: NSObject, NSApplicationDelegate, NSMenuDelegate {
    private let python: String
    private let root: String
    private var item: NSStatusItem?
    private let status = NSMenuItem(title: "Checking bridge…", action: nil, keyEquivalent: "")
    private let startItem = NSMenuItem(title: "Start bridge", action: #selector(startBridge), keyEquivalent: "")
    private let stopItem = NSMenuItem(title: "Stop bridge", action: #selector(stopBridge), keyEquivalent: "")
    private let refreshItem = NSMenuItem(title: "Refresh status", action: #selector(refresh), keyEquivalent: "")
    private let quitItem = NSMenuItem(title: "Quit menu bar (leave bridge unchanged)", action: #selector(quitMenu), keyEquivalent: "")
    private var timer: Timer?
    private var busy = false
    private var state: AgentState?

    init(python: String, root: String) {
        self.python = python
        self.root = root
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        let menu = NSMenu()
        menu.autoenablesItems = false
        menu.delegate = self
        status.isEnabled = false
        let open = NSMenuItem(title: "Open local dashboard", action: #selector(openDashboard), keyEquivalent: "")
        let setup = NSMenuItem(title: "Sign-in setup instructions…", action: #selector(showSetup), keyEquivalent: "")
        for control in [open, startItem, stopItem, refreshItem, setup, quitItem] { control.target = self }
        for control in [status, .separator(), open, startItem, stopItem, refreshItem, .separator(), setup, .separator(), quitItem] {
            menu.addItem(control)
        }
        let statusItem = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
        statusItem.button?.title = "FreeMCP"
        statusItem.button?.toolTip = "FreeMCP · Local bridge controls"
        statusItem.menu = menu
        item = statusItem
        sync()
        perform(.status)
        timer = Timer.scheduledTimer(withTimeInterval: 15, repeats: true) { [weak self] _ in
            self?.perform(.status)
        }
    }

    func menuWillOpen(_ menu: NSMenu) { sync() }

    private func sync() {
        startItem.isEnabled = !busy && state?.canStart == true
        stopItem.isEnabled = !busy && state?.canStop == true
        refreshItem.isEnabled = !busy
        quitItem.isEnabled = !busy
        item?.button?.toolTip = "FreeMCP · " + status.title
    }

    private func perform(_ action: LifecycleAction) {
        guard !busy else { return }
        if action == .start && state?.canStart != true { return }
        if action == .stop && state?.canStop != true { return }
        busy = true
        status.title = action == .start ? "Requesting start…" : action == .stop ? "Requesting stop…" : "Checking bridge…"
        sync()
        let interpreter = python
        let checkout = root
        DispatchQueue.global(qos: .utility).async { [weak self] in
            let process = Process()
            process.executableURL = URL(fileURLWithPath: interpreter)
            process.arguments = action.arguments(root: checkout)
            process.currentDirectoryURL = URL(fileURLWithPath: checkout)
            process.standardInput = FileHandle.nullDevice
            process.standardError = FileHandle.nullDevice
            let output = Pipe()
            process.standardOutput = output
            var result: AgentState?
            do {
                try process.run()
                // The fixed helper uses bounded launchctl calls and emits one
                // small JSON object. Never display raw subprocess output.
                let data = output.fileHandleForReading.readDataToEndOfFile()
                process.waitUntilExit()
                if process.terminationStatus == 0 { result = AgentState.parse(data) }
            } catch { result = nil }
            let snapshot = result
            DispatchQueue.main.async { [weak self] in
                guard let self = self else { return }
                self.state = snapshot
                self.busy = false
                if let value = snapshot {
                    self.status.title = action == .start && !value.running ? "Start requested — refresh status" : value.summary
                } else {
                    self.status.title = "Status unavailable — check local setup"
                }
                self.sync()
            }
        }
    }

    @objc private func refresh() { perform(.status) }
    @objc private func startBridge() { perform(.start) }
    @objc private func stopBridge() { perform(.stop) }

    @objc private func openDashboard() {
        // Fixed loopback destination, never a remote-supplied URL.
        NSWorkspace.shared.open(URL(string: "http://127.0.0.1:8770/")!)
    }

    @objc private func showSetup() {
        NSApp.activate(ignoringOtherApps: true)
        let alert = NSAlert()
        alert.messageText = "FreeMCP sign-in startup"
        alert.informativeText = "From the same checkout and Python environment, run: python3 macos_lifecycle.py enable. Confirm locally in Terminal. To remove the sign-in registration, use disable. Stop here unloads the owned bridge for this login but keeps the sign-in preference. Process status is not proof of provider connectivity. No permissions are granted by this menu."
        alert.addButton(withTitle: "OK")
        alert.runModal()
    }

    @objc private func quitMenu() {
        guard !busy else { return }
        NSApp.terminate(nil)
    }

    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        // Do not interrupt an in-flight managed start/stop request.
        busy ? .terminateCancel : .terminateNow
    }

    func applicationWillTerminate(_ notification: Notification) {
        timer?.invalidate()
        if let item = item { NSStatusBar.system.removeStatusItem(item) }
    }
}

func selfTest() -> Bool {
    func parse(_ json: String) -> AgentState? { AgentState.parse(Data(json.utf8)) }
    let absent = parse("{\"configured_for_login\":false,\"loaded\":false,\"running\":false,\"last_exit_code\":null}")
    let stopped = parse("{\"configured_for_login\":true,\"loaded\":false,\"running\":false,\"last_exit_code\":null}")
    let active = parse("{\"configured_for_login\":true,\"loaded\":true,\"running\":true,\"last_exit_code\":0}")
    let failed = parse("{\"configured_for_login\":true,\"loaded\":true,\"running\":false,\"last_exit_code\":1}")
    return absent?.canStart == false && absent?.canStop == false &&
        stopped?.canStart == true && stopped?.canStop == false &&
        active?.canStart == false && active?.canStop == true &&
        failed?.canStart == true && failed?.canStop == true &&
        parse("{\"configured_for_login\":false,\"loaded\":true,\"running\":true}") == nil &&
        parse("not json") == nil && LifecycleAction(rawValue: "enable") == nil &&
        LifecycleAction(rawValue: "disable") == nil &&
        LifecycleAction.start.arguments(root: "/fixture checkout") == ["/fixture checkout/macos_lifecycle.py", "start"]
}

let arguments = CommandLine.arguments
if arguments == [arguments[0], "--self-test"] {
    if !selfTest() { fputs("Menu lifecycle self-test failed.\n", stderr); exit(1) }
    print("Menu lifecycle self-test passed.")
    exit(0)
}
guard arguments.count == 3, geteuid() != 0,
      arguments[1].hasPrefix("/"), arguments[2].hasPrefix("/"),
      FileManager.default.isExecutableFile(atPath: arguments[1]),
      FileManager.default.fileExists(atPath: arguments[2] + "/macos_lifecycle.py") else {
    fputs("Use macos/run-menu-bar.sh as a regular macOS user.\n", stderr)
    exit(2)
}
let app = NSApplication.shared
let controller = MenuController(python: arguments[1], root: arguments[2])
app.setActivationPolicy(.accessory)
app.delegate = controller
app.run()
