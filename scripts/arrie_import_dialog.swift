import AppKit
import Foundation

struct Section: Decodable {
    let heading: String
    let detail: String
    let tone: String
}

struct Request: Decodable {
    let title: String
    let message: String
    let buttons: [String]
    let answer: String?
    let folders: [[String]]?
    let selection: [String]?
    let sections: [Section]?
    let defaultButton: String?
    let progressMarker: String?
    let stage: Int?
    let requestID: String?
    let groups: [TrackGroup]?
    let workDone: Int?
    let workTotal: Int?
}

struct TrackGroup: Decodable, Equatable {
    let id: String
    let title: String
    let items: [String]
    let green: Bool
    let expanded: Bool
}

final class TrackList: NSObject, NSTableViewDataSource, NSTableViewDelegate {
    let view = NSView()
    let sidebar = NSTableView()
    let detail = NSTableView()
    let detailScroll = NSScrollView()
    let heading = NSTextField(labelWithString: "")
    private var groups: [TrackGroup] = []
    private var selectedID: String?
    private var scrollPositions: [String: NSPoint] = [:]
    private var refreshing = false

    override init() {
        super.init()
        configure(sidebar, id: "Category", label: "Track categories")
        configure(detail, id: "Track", label: "Tracks in selected category")
        sidebar.rowHeight = 34
        sidebar.selectionHighlightStyle = .regular
        detail.rowHeight = 27
        detail.usesAlternatingRowBackgroundColors = true
        let sidebarScroll = NSScrollView()
        sidebarScroll.documentView = sidebar
        sidebarScroll.hasVerticalScroller = true
        detailScroll.documentView = detail
        detailScroll.hasVerticalScroller = true
        detailScroll.borderType = .bezelBorder
        heading.font = .systemFont(ofSize: 13, weight: .semibold)
        heading.lineBreakMode = .byTruncatingTail
        for child in [sidebarScroll, heading, detailScroll] {
            child.translatesAutoresizingMaskIntoConstraints = false
            view.addSubview(child)
        }
        NSLayoutConstraint.activate([
            sidebarScroll.leadingAnchor.constraint(equalTo: view.leadingAnchor),
            sidebarScroll.topAnchor.constraint(equalTo: view.topAnchor),
            sidebarScroll.bottomAnchor.constraint(equalTo: view.bottomAnchor),
            sidebarScroll.widthAnchor.constraint(equalToConstant: 230),
            heading.leadingAnchor.constraint(equalTo: sidebarScroll.trailingAnchor, constant: 16),
            heading.trailingAnchor.constraint(equalTo: view.trailingAnchor),
            heading.topAnchor.constraint(equalTo: view.topAnchor, constant: 3),
            detailScroll.leadingAnchor.constraint(equalTo: heading.leadingAnchor),
            detailScroll.trailingAnchor.constraint(equalTo: view.trailingAnchor),
            detailScroll.topAnchor.constraint(equalTo: heading.bottomAnchor, constant: 8),
            detailScroll.bottomAnchor.constraint(equalTo: view.bottomAnchor)
        ])
    }

    private func configure(_ table: NSTableView, id: String, label: String) {
        let column = NSTableColumn(identifier: NSUserInterfaceItemIdentifier(id))
        column.resizingMask = .autoresizingMask
        table.addTableColumn(column)
        table.columnAutoresizingStyle = .lastColumnOnlyAutoresizingStyle
        table.headerView = nil
        table.autoresizingMask = [.width]
        table.delegate = self
        table.dataSource = self
        table.allowsEmptySelection = false
        table.setAccessibilityLabel(label)
    }

    private var selectedGroup: TrackGroup? {
        groups.first { $0.id == selectedID }
    }

    func update(_ incoming: [TrackGroup], preferredID: String?) {
        let nextID = preferredID.flatMap { id in incoming.first { $0.id == id }?.id }
            ?? selectedID.flatMap { id in incoming.first { $0.id == id }?.id }
            ?? incoming.first?.id
        guard groups != incoming || nextID != selectedID else { return }
        let previousGroup = selectedGroup
        saveScroll()
        groups = incoming
        selectedID = nextID
        refreshing = true
        sidebar.reloadData()
        if let index = groups.firstIndex(where: { $0.id == selectedID }) {
            sidebar.selectRowIndexes(IndexSet(integer: index), byExtendingSelection: false)
        }
        refreshing = false
        if previousGroup != selectedGroup { reloadDetail() }
    }

    private func saveScroll() {
        if let id = selectedID { scrollPositions[id] = detailScroll.contentView.bounds.origin }
    }

    private func reloadDetail() {
        if let group = selectedGroup {
            heading.stringValue = "\(group.title)  ·  \(group.items.count)"
        } else {
            heading.stringValue = ""
        }
        detail.reloadData()
        let origin = scrollPositions[selectedID ?? ""] ?? .zero
        detailScroll.contentView.scroll(to: detailScroll.contentView.constrainBoundsRect(
            NSRect(origin: origin, size: detailScroll.contentView.bounds.size)).origin)
        detailScroll.reflectScrolledClipView(detailScroll.contentView)
    }

    func numberOfRows(in tableView: NSTableView) -> Int {
        if tableView == sidebar { return groups.count }
        return selectedGroup?.items.count ?? 0
    }

    func tableViewSelectionDidChange(_ notification: Notification) {
        guard !refreshing, notification.object as? NSTableView == sidebar,
              groups.indices.contains(sidebar.selectedRow) else { return }
        saveScroll()
        selectedID = groups[sidebar.selectedRow].id
        reloadDetail()
    }

    func tableView(_ tableView: NSTableView, viewFor tableColumn: NSTableColumn?, row: Int) -> NSView? {
        let title: String
        let color: NSColor
        if tableView == sidebar {
            let group = groups[row]
            let shorterTitles = ["new": "PN / MIK files", "reuse": "In GIG_Music",
                                 "aliases": "Reused in Traktor", "source": "All source tracks"]
            title = "\(shorterTitles[group.id] ?? group.title)  ·  \(group.items.count)"
            color = group.green ? .systemGreen : .labelColor
        } else {
            guard let group = selectedGroup, group.items.indices.contains(row) else { return nil }
            title = group.items[row]
            color = .labelColor
        }
        let label = NSTextField(labelWithString: title)
        label.font = .systemFont(ofSize: 13, weight: tableView == sidebar ? .medium : .regular)
        label.textColor = color
        label.lineBreakMode = .byTruncatingTail
        label.toolTip = title
        return label
    }
}

struct Response: Encodable {
    let buttonReturned: String
    let textReturned: String?
    let folderReturned: [String]?
}

final class FolderItem: NSObject {
    let path: [String]
    var children: [FolderItem] = []

    init(path: [String]) {
        self.path = path
    }
}

final class FolderPicker: NSObject, NSOutlineViewDataSource, NSOutlineViewDelegate {
    let outline = NSOutlineView()
    let scroll = NSScrollView(frame: NSRect(x: 0, y: 0, width: 450, height: 265))
    let root = FolderItem(path: [])
    let stageButton: NSButton

    var selectedPath: [String]? {
        guard outline.selectedRow >= 0 else { return nil }
        return (outline.item(atRow: outline.selectedRow) as? FolderItem)?.path
    }

    init(paths: [[String]], selection: [String]?, stageButton: NSButton) {
        self.stageButton = stageButton
        super.init()
        var lookup: [[String]: FolderItem] = [[]: root]
        for path in paths where !path.isEmpty && lookup[path] == nil {
            guard let parent = lookup[Array(path.dropLast())] else { continue }
            let item = FolderItem(path: path)
            parent.children.append(item)
            lookup[path] = item
        }
        let column = NSTableColumn(identifier: NSUserInterfaceItemIdentifier("TraktorFolder"))
        column.title = "Playlist folders"
        column.width = 420
        outline.addTableColumn(column)
        outline.outlineTableColumn = column
        outline.headerView = nil
        outline.setAccessibilityLabel("Traktor playlist folders")
        outline.dataSource = self
        outline.delegate = self
        outline.allowsMultipleSelection = false
        outline.allowsEmptySelection = true
        outline.rowHeight = 24
        outline.usesAlternatingRowBackgroundColors = true
        outline.autoresizingMask = [.width]
        scroll.documentView = outline
        scroll.hasVerticalScroller = true
        scroll.borderType = .bezelBorder
        outline.reloadData()
        if let path = selection, let item = lookup[path] {
            for length in 1..<path.count {
                outline.expandItem(lookup[Array(path.prefix(length))])
            }
            let row = outline.row(forItem: item)
            if row >= 0 {
                outline.selectRowIndexes(IndexSet(integer: row), byExtendingSelection: false)
                outline.scrollRowToVisible(row)
            }
        }
        stageButton.isEnabled = selectedPath != nil
    }

    func outlineView(_ outlineView: NSOutlineView, numberOfChildrenOfItem item: Any?) -> Int {
        ((item as? FolderItem) ?? root).children.count
    }

    func outlineView(_ outlineView: NSOutlineView, isItemExpandable item: Any) -> Bool {
        return (item as? FolderItem)?.children.isEmpty == false
    }

    func outlineView(_ outlineView: NSOutlineView, child index: Int, ofItem item: Any?) -> Any {
        ((item as? FolderItem) ?? root).children[index]
    }

    func outlineView(_ outlineView: NSOutlineView, viewFor column: NSTableColumn?, item: Any) -> NSView? {
        guard let item = item as? FolderItem else { return nil }
        let label = NSTextField(labelWithString: item.path.last ?? "")
        label.toolTip = item.path.joined(separator: " → ")
        return label
    }

    func outlineViewSelectionDidChange(_ notification: Notification) {
        stageButton.isEnabled = selectedPath != nil
    }
}

final class ReviewDocument: NSView {
    override var isFlipped: Bool { true }
}

final class ReviewPanel: NSScrollView {
    private let document = ReviewDocument()
    private var cards: [(NSView,NSTextField,NSTextField)] = []
    private var laidOutWidth: CGFloat = 0

    init(_ sections: [Section], width: CGFloat, height: CGFloat = 220) {
        super.init(frame: NSRect(x: 0,y: 0,width: width,height: height))
        documentView = document
        hasVerticalScroller = true
        autohidesScrollers = true
        drawsBackground = false
        for section in sections {
            let card = NSView()
            card.wantsLayer = true
            card.layer?.cornerRadius = 9
            card.layer?.backgroundColor = NSColor.controlBackgroundColor.withAlphaComponent(0.65).cgColor
            let heading = NSTextField(wrappingLabelWithString: section.heading)
            heading.font = .systemFont(ofSize: 14, weight: .semibold)
            if section.tone == "attention" { heading.textColor = .systemOrange }
            if section.tone == "ready" { heading.textColor = .systemGreen }
            let detail = NSTextField(wrappingLabelWithString: section.detail)
            detail.font = .systemFont(ofSize: 13)
            detail.textColor = .secondaryLabelColor
            card.addSubview(heading)
            card.addSubview(detail)
            document.addSubview(card)
            cards.append((card,heading,detail))
        }
    }

    required init?(coder: NSCoder) { nil }

    override func layout() {
        super.layout()
        let width = contentSize.width
        guard width > 40 && width != laidOutWidth else { return }
        laidOutWidth = width
        var y: CGFloat = 0
        for (card,heading,detail) in cards {
            let textWidth = width - 28
            func measuredHeight(_ label: NSTextField) -> CGFloat {
                ceil(label.cell?.cellSize(forBounds: NSRect(x: 0,y: 0,width: textWidth,height: 10000)).height ?? 20) + 4
            }
            let headingHeight = measuredHeight(heading)
            let detailHeight = measuredHeight(detail)
            let height = 12 + headingHeight + 3 + detailHeight + 12
            card.frame = NSRect(x: 0,y: y,width: width,height: height)
            heading.frame = NSRect(x: 14,y: height - 12 - headingHeight,width: textWidth,height: headingHeight)
            detail.frame = NSRect(x: 14,y: 12,width: textWidth,height: detailHeight)
            y += height + 8
        }
        document.frame = NSRect(x: 0,y: 0,width: width,height: y)
    }
}

func stageView(_ stage: Int, width: CGFloat) -> NSView {
    let names = ["Prepare tracks", "Process audio", "Check library", "Import", "Complete"]
    let container = NSView(frame: NSRect(x: 0, y: 0, width: width, height: 50))
    let stages = NSStackView()
    stages.distribution = .fillEqually
    for (index, name) in names.enumerated() {
        let label = NSTextField(labelWithString: name)
        label.alignment = .center
        label.font = .systemFont(ofSize: 12, weight: index == stage - 1 ? .semibold : .regular)
        label.textColor = index == stage - 1 ? .labelColor : .secondaryLabelColor
        stages.addArrangedSubview(label)
    }
    stages.frame = NSRect(x: 0, y: 24, width: width, height: 22)
    stages.autoresizingMask = [.width]
    container.addSubview(stages)
    let bar = NSProgressIndicator(frame: NSRect(x: 0, y: 8, width: width, height: 12))
    bar.autoresizingMask = [.width]
    bar.isIndeterminate = false
    bar.maxValue = Double(names.count)
    bar.doubleValue = Double(max(0, min(stage - 1, names.count)))
    bar.setAccessibilityLabel(stage > names.count ? "All stages complete" :
                              "Current stage: \(names[max(1, stage) - 1])")
    container.addSubview(bar)
    return container
}

final class ResizeGrip: NSView {
    private var startPoint = NSPoint.zero
    private var startFrame = NSRect.zero

    override func draw(_ dirtyRect: NSRect) {
        NSColor.secondaryLabelColor.setStroke()
        let stripes = NSBezierPath()
        stripes.lineWidth = 1.25
        stripes.lineCapStyle = .round
        for length in [4.0, 8.0, 12.0] {
            stripes.move(to: NSPoint(x: bounds.maxX - 6 - length, y: 6))
            stripes.line(to: NSPoint(x: bounds.maxX - 6, y: 6 + length))
        }
        stripes.stroke()
    }

    override func resetCursorRects() {
        addCursorRect(bounds, cursor: .crosshair)
    }

    override func mouseDown(with event: NSEvent) {
        guard let window = window else { return }
        startFrame = window.frame
        startPoint = window.convertPoint(toScreen: event.locationInWindow)
    }

    override func mouseDragged(with event: NSEvent) {
        guard let window = window else { return }
        let pointer = window.convertPoint(toScreen: event.locationInWindow)
        let minimum = NSWindow.frameRect(
            forContentRect: NSRect(origin: .zero, size: window.contentMinSize),
            styleMask: window.styleMask).size
        let width = max(minimum.width, startFrame.width + pointer.x - startPoint.x)
        let height = max(minimum.height, startFrame.height + startPoint.y - pointer.y)
        let frame = NSRect(x: startFrame.minX, y: startFrame.maxY - height, width: width, height: height)
        window.setFrame(frame, display: true)
    }
}

final class ImportWindow: NSObject, NSWindowDelegate {
    let window: NSWindow
    let body = NSStackView()
    var buttons: [NSButton] = []
    let resizable: Bool
    var width: CGFloat { max(570, (window.contentView?.bounds.width ?? 618) - 48) }
    private var constraints: [NSLayoutConstraint] = []
    private var heights: [NSLayoutConstraint] = []
    private var wrappedLabels: [(NSTextField, NSLayoutConstraint)] = []
    var choice: String?
    var onChoice: ((String) -> Void)?
    var onClose: (() -> Void)?

    init(title: String, resizable: Bool = false) {
        self.resizable = resizable
        let styles: NSWindow.StyleMask = resizable ? [.titled,.closable,.miniaturizable,.resizable] :
            [.titled,.closable,.miniaturizable]
        window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: resizable ? 840 : 618,
                                               height: resizable ? 620 : 230),
                          styleMask: styles,
                          backing: .buffered, defer: false)
        super.init()
        window.title = title
        window.isReleasedWhenClosed = false
        window.delegate = self
        body.orientation = .vertical
        body.alignment = .leading
        body.spacing = 13
        body.frame = (window.contentView?.bounds ?? .zero).insetBy(dx: 24, dy: 24)
        if resizable {
            body.autoresizingMask = [.width,.height]
            window.contentMinSize = NSSize(width: 630,height: 370)
        }
        window.contentView?.addSubview(body)
        if resizable, let content = window.contentView {
            let grip = ResizeGrip(frame: NSRect(x: content.bounds.maxX - 30, y: 0, width: 30, height: 24))
            grip.autoresizingMask = [.minXMargin,.maxYMargin]
            grip.toolTip = "Drag to resize the window"
            grip.setAccessibilityElement(true)
            grip.setAccessibilityLabel("Drag to resize the window")
            content.addSubview(grip)
        }
    }

    @discardableResult
    func add(_ view: NSView, height: CGFloat, flexible: Bool = false) -> NSLayoutConstraint {
        body.addArrangedSubview(view)
        let w = resizable ? view.widthAnchor.constraint(equalTo: body.widthAnchor) :
            view.widthAnchor.constraint(equalToConstant: width)
        let h = flexible ? view.heightAnchor.constraint(greaterThanOrEqualToConstant: height) :
            view.heightAnchor.constraint(equalToConstant: height)
        NSLayoutConstraint.activate([w,h])
        constraints.append(contentsOf: [w,h])
        heights.append(h)
        return h
    }

    func reset() {
        NSLayoutConstraint.deactivate(constraints)
        for view in body.arrangedSubviews {
            body.removeArrangedSubview(view)
            view.removeFromSuperview()
        }
        constraints.removeAll()
        heights.removeAll()
        wrappedLabels.removeAll()
        buttons.removeAll()
    }

    func label(_ text: String, size: CGFloat, weight: NSFont.Weight = .regular,
               color: NSColor = .labelColor) {
        let field = NSTextField(wrappingLabelWithString: text)
        field.font = .systemFont(ofSize: size, weight: weight)
        field.textColor = color
        let measure = add(field, height: labelHeight(field))
        if resizable { wrappedLabels.append((field,measure)) }
    }

    private func labelHeight(_ field: NSTextField) -> CGFloat {
        (field.cell?.cellSize(forBounds: NSRect(x: 0, y: 0, width: width, height: 1500)).height ?? 30) + 3
    }

    func windowDidResize(_ notification: Notification) {
        if resizable { layout() }
    }

    func makeFooter(_ titles: [String], primary: String?) -> NSView {
        let footer = NSStackView()
        footer.spacing = 10
        footer.addArrangedSubview(NSView())
        for title in titles {
            let button = NSButton(title: title, target: self, action: #selector(select(_:)))
            button.bezelStyle = .rounded
            if title == primary { button.keyEquivalent = "\r" }
            if title == titles.first && title != primary { button.keyEquivalent = "\u{1b}" }
            footer.addArrangedSubview(button)
            buttons.append(button)
        }
        return footer
    }

    func layout() {
        if resizable {
            for (label,height) in wrappedLabels { height.constant = labelHeight(label) }
            let requiredHeight = heights.reduce(CGFloat(48)) { $0 + $1.constant }
                + CGFloat(max(0,heights.count - 1)) * body.spacing
            window.contentMinSize = NSSize(width: 630, height: max(370,requiredHeight))
            if let content = window.contentView, content.bounds.height < requiredHeight {
                window.setContentSize(NSSize(width: content.bounds.width, height: requiredHeight))
            }
            return
        }
        let height = body.fittingSize.height
        window.setContentSize(NSSize(width: width + 48, height: height + 48))
        body.frame = NSRect(x: 24, y: 24, width: width, height: height)
    }

    func show() {
        layout()
        window.center()
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
    }

    @objc func select(_ sender: NSButton) {
        choice = sender.title
        if let onChoice = onChoice { onChoice(sender.title) } else { NSApp.stopModal() }
    }

    func windowWillClose(_ notification: Notification) {
        onClose?()
        if NSApp.modalWindow == window { NSApp.stopModal() }
    }
}

final class WorkflowSession: NSObject, NSApplicationDelegate {
    private let root: URL
    private let screen = ImportWindow(title: "Import to Traktor", resizable: true)
    private let tracks = TrackList()
    private var renderedID: String?
    private var renderedStage: Int?
    private var shown = false
    private var field: NSTextField?
    private var picker: FolderPicker?

    init(_ root: URL) {
        self.root = root
        super.init()
    }

    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool {
        screen.window.makeKeyAndOrderFront(nil)
        return true
    }

    func refresh() {
        guard FileManager.default.fileExists(atPath: root.path) else { NSApp.terminate(nil); return }
        let url = root.appendingPathComponent("request.json")
        guard let data = try? Data(contentsOf: url),
              let request = try? JSONDecoder().decode(Request.self, from: data),
              let id = request.requestID, id != renderedID else { return }
        let stageChanged = renderedStage != request.stage
        renderedID = id
        renderedStage = request.stage
        let busy = request.buttons.isEmpty
        screen.onChoice = { [weak self] title in self?.respond(id: id, title: title) }
        screen.onClose = { [weak self] in
            if let first = request.buttons.first { self?.respond(id: id, title: first) }
        }
        screen.reset()
        field = nil
        picker = nil
        if let stage = request.stage { screen.add(stageView(stage, width: screen.width), height: 50) }
        if request.title != "Import to Traktor" { screen.label(request.title, size: 22, weight: .semibold) }
        if !request.message.isEmpty { screen.label(request.message, size: 14) }
        if busy {
            let bar = NSProgressIndicator()
            if let total = request.workTotal, total > 0, let done = request.workDone {
                bar.isIndeterminate = false
                bar.maxValue = Double(total)
                bar.doubleValue = Double(done)
                bar.setAccessibilityLabel("\(done) of \(total) tracks checked")
            } else {
                bar.isIndeterminate = true
                bar.startAnimation(nil)
            }
            screen.add(bar, height: 14)
        } else if let sections = request.sections, !sections.isEmpty {
            let review = ReviewPanel(sections,width: screen.width)
            screen.add(review,height: 220,flexible:true)
        }
        let groups = request.groups ?? []
        let showsReview = !busy && !(request.sections ?? []).isEmpty
        let showTracks = request.folders == nil && !groups.isEmpty && !showsReview
        if showTracks {
            let preferred = stageChanged ? (request.stage == 2 ? "new" : "playlists") : nil
            tracks.update(groups,preferredID: preferred)
            screen.add(tracks.view,height: 170,flexible:true)
        }
        if !busy {
            let footer = screen.makeFooter(request.buttons, primary: request.defaultButton ?? request.buttons.last)
            if let folders = request.folders, let button = screen.buttons.last {
                let tree = FolderPicker(paths: folders, selection: request.selection, stageButton: button)
                picker = tree
                screen.add(tree.scroll,height: 180,flexible:true)
                screen.window.initialFirstResponder = tree.outline
            } else if let answer = request.answer {
                let text = NSTextField(string: answer)
                field = text
                screen.add(text, height: 28)
                screen.window.initialFirstResponder = text
            }
            if !showTracks && !showsReview && request.folders == nil { screen.add(NSView(),height: 0,flexible:true) }
            screen.add(footer,height: 36)
        } else if !showTracks {
            screen.add(NSView(),height: 0,flexible:true)
        }
        if !shown || (!busy && !screen.window.isVisible) {
            screen.show()
            shown = true
        } else {
            screen.layout()
            if stageChanged && !busy { screen.window.makeKeyAndOrderFront(nil) }
        }
    }

    private func respond(id: String, title: String) {
        let url = root.appendingPathComponent(id + ".json")
        guard !FileManager.default.fileExists(atPath: url.path) else { return }
        let response = Response(buttonReturned: title, textReturned: field?.stringValue,
                                folderReturned: picker?.selectedPath)
        do { try JSONEncoder().encode(response).write(to: url, options: .atomic) }
        catch { NSApp.presentError(error); return }
        for button in screen.buttons { button.isEnabled = false }
    }
}

func showProgress(_ request: Request, marker: String) {
    guard FileManager.default.fileExists(atPath: marker) else { return }
    let app = NSApplication.shared
    app.setActivationPolicy(.regular)
    let screen = ImportWindow(title: request.title)
    if let stage = request.stage { screen.add(stageView(stage, width: screen.width), height: 50) }
    screen.label(request.message, size: 20, weight: .semibold)
    let indicator = NSProgressIndicator()
    indicator.isIndeterminate = true
    indicator.style = .bar
    indicator.startAnimation(nil)
    screen.add(indicator, height: 15)
    screen.label("You can keep using Finder. Closing this window only hides progress.",
                 size: 13, color: .secondaryLabelColor)
    let timer = Timer.scheduledTimer(withTimeInterval: 0.35, repeats: true) { timer in
        if !FileManager.default.fileExists(atPath: marker) {
            timer.invalidate()
            app.terminate(nil)
        }
    }
    RunLoop.main.add(timer, forMode: .common)
    screen.show()
    app.run()
}

let arguments = CommandLine.arguments
guard arguments.count == 3 else { exit(2) }
if arguments[1] == "--trash-reviewed" {
    do {
        try FileManager.default.trashItem(at: URL(fileURLWithPath: arguments[2]), resultingItemURL: nil)
        exit(0)
    } catch {
        FileHandle.standardError.write(Data("\(error.localizedDescription)\n".utf8))
        exit(1)
    }
}
if arguments[1] == "--session" {
    let app = NSApplication.shared
    app.setActivationPolicy(.regular)
    if let path = Bundle.main.path(forResource: "ImportIcon", ofType: "icns"),
       let icon = NSImage(contentsOfFile: path) { app.applicationIconImage = icon }
    let session = WorkflowSession(URL(fileURLWithPath: arguments[2], isDirectory: true))
    app.delegate = session
    app.finishLaunching()
    session.refresh()
    let timer = Timer(timeInterval: 0.20, repeats: true) { _ in session.refresh() }
    RunLoop.main.add(timer, forMode: .common)
    app.run()
    exit(0)
}
let requestURL = URL(fileURLWithPath: arguments[1])
let responseURL = URL(fileURLWithPath: arguments[2])

do {
    let request = try JSONDecoder().decode(Request.self, from: Data(contentsOf: requestURL))
    if let marker = request.progressMarker {
        showProgress(request, marker: marker)
        exit(0)
    }
    guard !request.buttons.isEmpty else { exit(2) }
    let app = NSApplication.shared
    app.setActivationPolicy(.regular)
    let screen = ImportWindow(title: "Import to Traktor")
    if let path = Bundle.main.path(forResource: "ImportIcon", ofType: "icns"),
       let image = NSImage(contentsOfFile: path) {
        app.applicationIconImage = image
    }
    if let stage = request.stage { screen.add(stageView(stage, width: screen.width), height: 50) }
    if request.title != "Import to Traktor" { screen.label(request.title, size: 26, weight: .semibold) }
    screen.label(request.message, size: 14)
    let primary = request.defaultButton ?? request.buttons.last
    let footer = screen.makeFooter(request.buttons, primary: primary)
    var field: NSTextField?
    var picker: FolderPicker?
    if let paths = request.folders, let stage = screen.buttons.last {
        let tree = FolderPicker(paths: paths, selection: request.selection, stageButton: stage)
        screen.add(tree.scroll, height: tree.scroll.frame.height)
        screen.window.initialFirstResponder = tree.outline
        picker = tree
    } else if let sections = request.sections, !sections.isEmpty {
        let review = ReviewPanel(sections,width: screen.width)
        screen.add(review, height: review.frame.height)
    } else if let answer = request.answer {
        let input = NSTextField(string: answer)
        screen.add(input, height: 28)
        screen.window.initialFirstResponder = input
        field = input
    }
    screen.add(footer, height: 36)
    app.finishLaunching()
    screen.show()
    app.runModal(for: screen.window)
    let button = screen.choice ?? request.buttons[0]
    let data = try JSONEncoder().encode(Response(buttonReturned: button, textReturned: field?.stringValue,
                                                 folderReturned: picker?.selectedPath))
    try data.write(to: responseURL, options: .atomic)
} catch {
    FileHandle.standardError.write(Data("\(error)\n".utf8))
    exit(1)
}
