import UIKit
import WebKit
import CoreLocation
import UserNotifications
import JavaScriptCore
import UniformTypeIdentifiers

typealias Object = [String: Any]

// A location launch can run before any window or web content exists.
@main
final class App: UIResponder, UIApplicationDelegate, CLLocationManagerDelegate {
    let manager = CLLocationManager()
    let reminders = Planner()
    weak var reader: Reader?
    private var wantsFix = false
    private var foreground = false
    private var watching = false
    private var config: Object = UserDefaults.standard.dictionary(forKey: "prayerConfig") ?? [:]
    private var mode: String { config["locMode"] as? String ?? "" }
    private var allowed: Bool {
        manager.authorizationStatus == .authorizedAlways || manager.authorizationStatus == .authorizedWhenInUse
    }

    func application(_ application: UIApplication,
                     didFinishLaunchingWithOptions options: [UIApplication.LaunchOptionsKey: Any]?) -> Bool {
        manager.desiredAccuracy = kCLLocationAccuracyHundredMeters
        manager.distanceFilter = 500
        manager.delegate = self
        monitor()
        return true
    }

    func monitor() {
        let enabled = mode == "live" && manager.authorizationStatus == .authorizedAlways
            && CLLocationManager.significantLocationChangeMonitoringAvailable()
        if enabled && !watching {
            manager.startMonitoringSignificantLocationChanges()
        } else if !enabled {
            manager.stopMonitoringSignificantLocationChanges()
        }
        watching = enabled
        if foreground && allowed && mode == "live" {
            manager.startUpdatingLocation()
        } else {
            manager.stopUpdatingLocation()
        }
        reader?.call("iosStatus", [enabled ? "Background travel updates enabled" :
            "For travel updates, select Always in iPhone Settings."])
    }

    func active(_ on: Bool) {
        foreground = on
        monitor()
        // A travel update can arrive while WebKit is suspended. Apply the
        // saved timetable immediately, even if a fresh fix is slow to arrive.
        if on && !config.isEmpty {
            if mode == "live", let loc = config["loc"] as? Object {
                reader?.call("iosRestore", [loc, config])
            }
            persist()
        }
        if on && (mode == "always" || mode == "live") { locate(manual: false) }
    }

    func configure(_ value: Object) {
        // JS null is not a property-list value. Keep the last timetable when
        // the reader first reconnects after a background location delivery.
        var next = value.filter { !($0.value is NSNull) }
        if mode == "live" && next["locMode"] as? String == "live" && reader?.firstConfig == true,
           let loc = config["loc"] as? Object {
            for field in ["loc", "method", "asr", "highLat", "ptOfficial", "ptSource"] {
                if let saved = config[field] { next[field] = saved }
            }
            reader?.call("iosRestore", [loc, config])
        }
        reader?.firstConfig = false
        if mode != (next["locMode"] as? String) { wantsFix = false }
        let changed = !NSDictionary(dictionary: config).isEqual(to: next)
        config = next
        if changed {
            monitor()
            persist()
        } else if reader?.hasRefilled == false {
            persist()
        }
        reader?.hasRefilled = true
    }

    func locate(manual: Bool) {
        if !manual && mode != "live" && mode != "always" { return }
        if mode == "off" || mode.isEmpty { return }
        wantsFix = true
        switch manager.authorizationStatus {
        case .notDetermined:
            if manual {
                if mode == "live" { manager.requestAlwaysAuthorization() }
                else { manager.requestWhenInUseAuthorization() }
            }
        case .authorizedWhenInUse, .authorizedAlways:
            if manual && mode == "live" && manager.authorizationStatus == .authorizedWhenInUse {
                manager.requestAlwaysAuthorization()
            }
            monitor()
            if mode != "live" { manager.requestLocation() }
        default:
            wantsFix = false
            reader?.call("iosNotice", ["Allow location in iPhone Settings to update prayer times."])
        }
    }

    func locationManagerDidChangeAuthorization(_ manager: CLLocationManager) {
        monitor()
        if wantsFix && allowed && mode != "live" { manager.requestLocation() }
        if manager.authorizationStatus == .denied || manager.authorizationStatus == .restricted {
            wantsFix = false
            reader?.call("iosNotice", ["Location access is off in iPhone Settings."])
        }
    }

    func locationManager(_ manager: CLLocationManager, didFailWithError error: Error) {
        if wantsFix { reader?.call("iosNotice", ["Location unavailable. Keeping your saved city."]) }
    }

    func locationManager(_ manager: CLLocationManager, didUpdateLocations locations: [CLLocation]) {
        guard allowed, mode == "live" || (foreground && wantsFix),
              foreground || watching,
              let fix = locations.last, fix.horizontalAccuracy >= 0,
              abs(fix.timestamp.timeIntervalSinceNow) < (foreground ? 90 : 900) else { return }
        wantsFix = false
        let c = fix.coordinate
        persist(fix: ["lat": c.latitude, "lng": c.longitude])
        if foreground { reader?.call("iosFix", [c.latitude,c.longitude,mode]) }
    }

    func persist(fix: Object? = nil) {
        if let updated = reminders.update(config, fix: fix) { config = updated }
        UserDefaults.standard.set(config, forKey: "prayerConfig")
    }

    func notifications() {
        UNUserNotificationCenter.current().requestAuthorization(options: [.alert,.sound]) { ok, _ in
            DispatchQueue.main.async {
                if ok { self.persist() }
                self.reader?.call("iosNotice", [ok ? "iPhone notifications enabled." : "Allow notifications in iPhone Settings."])
            }
        }
    }
}

// Runs the same offline timetable code as the web reader without a WKWebView.
final class Planner {
    private lazy var js: JSContext? = {
        guard let js = JSContext(), let file = Bundle.main.url(forResource:"Prayer", withExtension:"js", subdirectory:"Reader"),
              let source = try? String(contentsOf:file, encoding:.utf8) else { return nil }
        js.evaluateScript(source)
        return js.exception == nil ? js : nil
    }()
    private let center = UNUserNotificationCenter.current()
    private var revision = 0
    func update(_ config: Object, fix: Object?) -> Object? {
        guard let context = js, let plan = context.objectForKeyedSubscript("plan") else { return nil }
        context.exception = nil
        let coords: Any = fix.map { $0 as Any } ?? NSNull()
        guard let result = plan.call(withArguments:[config,coords,Date().timeIntervalSince1970*1000])?.toDictionary(),
              let updated = result["config"] as? Object, let events = result["events"] as? [Object] else { return nil }
        revision += 1
        let ticket = revision
        var task = UIBackgroundTaskIdentifier.invalid
        func finish() {
            if task != .invalid { UIApplication.shared.endBackgroundTask(task); task = .invalid }
        }
        task = UIApplication.shared.beginBackgroundTask(withName:"Prayer alerts", expirationHandler:finish)
        center.getNotificationSettings { settings in
            DispatchQueue.main.async {
                guard ticket == self.revision else { finish(); return }
                if events.isEmpty { self.center.removeAllPendingNotificationRequests(); finish(); return }
                guard [.authorized,.provisional,.ephemeral].contains(settings.authorizationStatus) else { finish(); return }
                let group = DispatchGroup()
                var count = 0
                for event in events {
                    guard let epoch = event["at"] as? Double, let title = event["title"] as? String else { continue }
                    let when = Date(timeIntervalSince1970:epoch/1000)
                    guard when.timeIntervalSinceNow > 0 else { continue }
                    let content = UNMutableNotificationContent()
                    content.title = title
                    content.body = event["body"] as? String ?? "AlQuran"
                    if event["silent"] as? Bool != true { content.sound = .default }
                    let utc = TimeZone(secondsFromGMT:0)!
                    var calendar = Calendar(identifier:.gregorian)
                    calendar.timeZone = utc
                    var parts = calendar.dateComponents([.year,.month,.day,.hour,.minute,.second],from:when)
                    parts.timeZone = utc
                    parts.calendar = calendar
                    let trigger = UNCalendarNotificationTrigger(dateMatching:parts,repeats:false)
                    let request = UNNotificationRequest(identifier:"prayer-\(count)",content:content,trigger:trigger)
                    count += 1
                    group.enter()
                    self.center.add(request) { error in
                        if error != nil { NSLog("AlQuran could not schedule an alert") }
                        group.leave()
                    }
                }
                let retired = (count..<60).map { "prayer-\($0)" }
                self.center.removePendingNotificationRequests(withIdentifiers:retired)
                group.notify(queue:.main) { finish() }
            }
        }
        return updated
    }
}

final class Scene: UIResponder, UIWindowSceneDelegate {
    var window: UIWindow?
    var app: App { UIApplication.shared.delegate as! App }
    func scene(_ scene: UIScene, willConnectTo session: UISceneSession, options: UIScene.ConnectionOptions) {
        guard let screen = scene as? UIWindowScene else { return }
        let w = UIWindow(windowScene:screen)
        let reader = Reader()
        app.reader = reader
        w.rootViewController = reader
        window = w
        w.makeKeyAndVisible()
    }
    func sceneDidBecomeActive(_ scene: UIScene) { app.active(true) }
    func sceneDidEnterBackground(_ scene: UIScene) { app.active(false) }
}

final class Reader: UIViewController, WKNavigationDelegate {
    var firstConfig = true
    var hasRefilled = false
    private var web: WKWebView!
    override func loadView() {
        let config = WKWebViewConfiguration()
        config.setURLSchemeHandler(OfflineFiles(),forURLScheme:"alquran")
        config.userContentController.add(Bridge(),name:"prayer")
        config.allowsInlineMediaPlayback = true
        web = WKWebView(frame:.zero,configuration:config)
        web.navigationDelegate = self
        web.scrollView.contentInsetAdjustmentBehavior = .never
        view = web
        web.load(URLRequest(url:URL(string:"alquran://local/index.html")!))
    }
    func call(_ name:String, _ args:[Any]) {
        guard isViewLoaded, let data = try? JSONSerialization.data(withJSONObject:args),
              let params = String(data:data,encoding:.utf8) else { return }
        web.evaluateJavaScript("window.\(name)?.(...\(params))",completionHandler:nil)
    }
    #if DEBUG && targetEnvironment(simulator)
    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        guard ProcessInfo.processInfo.arguments.contains("-ReaderSmokeTest") else { return }
        let result = FileManager.default.urls(for:.documentDirectory,in:.userDomainMask)[0].appendingPathComponent("check.txt")
        func finish(_ s: String) { try? s.write(to:result,atomically:true,encoding:.utf8) }
        let testJS = """
          await loadPT();
          const verses = await loadEdition(ARABIC);
          if (!verses[0] || !LS.ok || !OPT.data.byId[77359]) throw Error('offline content or local storage unavailable');
          S.locMode='once';
          await window.iosFix(36.19,44.01,'once');
          if (S.loc.fid !== 77359) throw Error('Erbil not selected');
          await window.iosFix(35.6748,44.0707,'once');
          if (S.loc.fid !== 900002) throw Error('Dibis not selected');
          S.locMode='live';
          window.iosRestore({fid:77359,lat:36.19,lng:44.01,tz:'Asia/Baghdad',name:'Erbil'},{ptSource:'kdev'});
          if (LS.get('settings',{}).loc.fid !== 77359) throw Error('Background city not restored');
          if (LS.get('settings',{}).ptSource !== 'kdev') throw Error('Background timetable not restored');
          S.ptSource='default';
          S.locMode='once';
          await window.iosFix(35.6748,44.0707,'once');
          return 'ok';
          """
        webView.callAsyncJavaScript(testJS,arguments:[:],in:nil,in:.page) { result in
            switch result {
            case .failure(let error): finish("FAIL WebKit \(error as NSError)")
            case .success:
                DispatchQueue.main.asyncAfter(deadline:.now()+0.5) {
                    guard let config = UserDefaults.standard.dictionary(forKey:"prayerConfig"),
                          let loc = config["loc"] as? Object, loc["fid"] as? Int == 900002 else {
                        finish("FAIL native settings bridge"); return
                    }
                    var sample = config
                    sample["alerts"] = [["anchor":"fajr","title":"Fajr"]]
                    guard let plan = Planner().update(sample,fix:["lat":36.19,"lng":44.01]),
                          let city = plan["loc"] as? Object, city["fid"] as? Int == 77359 else {
                        finish("FAIL JavaScriptCore timetable"); return
                    }
                    finish("PASS offline Quran, location bridge, background city restore, Erbil and Dibis timetables")
                }
            }
        }
    }
    #endif
    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) {
        firstConfig = true
        webView.reload()
    }
    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction,
                 decisionHandler: @escaping (WKNavigationActionPolicy)->Void) {
        guard let url = action.request.url else { decisionHandler(.cancel); return }
        if url.scheme == "alquran" && url.host == "local" && url.path == "/index.html" {
            decisionHandler(.allow)
        } else {
            if url.scheme == "https" && action.navigationType == .linkActivated { UIApplication.shared.open(url) }
            decisionHandler(.cancel)
        }
    }
}

final class Bridge: NSObject, WKScriptMessageHandler {
    func userContentController(_ controller: WKUserContentController, didReceive message: WKScriptMessage) {
        guard message.frameInfo.isMainFrame, let url = message.frameInfo.request.url,
              url.scheme == "alquran", url.host == "local", url.path == "/index.html",
              let body = message.body as? Object, let app = UIApplication.shared.delegate as? App else { return }
        switch body["action"] as? String {
        case "config":
            if let data = body["config"] as? Object { app.configure(data) }
        case "locate": app.locate(manual:body["manual"] as? Bool ?? false)
        case "notifications": app.notifications()
        case "settings": UIApplication.shared.open(URL(string:UIApplication.openSettingsURLString)!)
        default: break
        }
    }
}

final class OfflineFiles: NSObject, WKURLSchemeHandler {
    func webView(_ webView: WKWebView, start task: WKURLSchemeTask) {
        guard let url = task.request.url, url.host == "local",
              let root = Bundle.main.resourceURL?.appendingPathComponent("Reader") else {
            task.didFailWithError(URLError(.badURL)); return
        }
        let file = root.appendingPathComponent(url.path).standardizedFileURL
        guard file.path.hasPrefix(root.path+"/"), file.lastPathComponent != "Prayer.js",
              let bytes = try? Data(contentsOf:file,options:.mappedIfSafe) else {
            task.didFailWithError(URLError(.fileDoesNotExist)); return
        }
        let ext = file.pathExtension
        let mime = ["bin":"application/octet-stream","woff2":"font/woff2","woff":"font/woff",
                    "html":"text/html","webmanifest":"application/manifest+json"][ext]
            ?? UTType(filenameExtension:ext)?.preferredMIMEType ?? "application/octet-stream"
        // A plain URLResponse gets status zero in WebKit's Fetch API.
        let headers = ["Content-Type":mime + (ext == "html" ? "; charset=utf-8" : ""),
                       "Content-Length":String(bytes.count)]
        guard let response = HTTPURLResponse(url:url,statusCode:200,httpVersion:"HTTP/1.1",headerFields:headers) else {
            task.didFailWithError(URLError(.badServerResponse)); return
        }
        task.didReceive(response)
        task.didReceive(bytes)
        task.didFinish()
    }
    func webView(_ webView: WKWebView, stop task: WKURLSchemeTask) {}
}
