import UIKit
import WebKit
import CoreLocation
import CryptoKit

@main
class AppDelegate: UIResponder, UIApplicationDelegate {
    var window: UIWindow?

    func application(_ application: UIApplication,
                     didFinishLaunchingWithOptions launchOptions: [UIApplication.LaunchOptionsKey: Any]?) -> Bool {
        window = UIWindow(frame: UIScreen.main.bounds)
        window?.rootViewController = MainViewController()
        window?.makeKeyAndVisible()
        return true
    }
}

/// Same app as on Android: the map page (www/) in a web view, plus native GPS,
/// an offline map cache and external links (GPS apps, Street View, SharePoint…).
final class MainViewController: UIViewController, WKNavigationDelegate, WKUIDelegate,
                                WKScriptMessageHandler, CLLocationManagerDelegate {
    private var web: WKWebView!
    private let tiles = TileSchemeHandler()
    private let location = CLLocationManager()
    private var locWanted = false

    override var preferredStatusBarStyle: UIStatusBarStyle { .lightContent }

    override func viewDidLoad() {
        super.viewDidLoad()
        view.backgroundColor = UIColor(red: 0.05, green: 0.11, blue: 0.15, alpha: 1)

        let config = WKWebViewConfiguration()
        config.setURLSchemeHandler(tiles, forURLScheme: "pncache")
        config.allowsInlineMediaPlayback = true
        let ucc = WKUserContentController()
        ucc.addUserScript(WKUserScript(source: Self.bridgeJS, injectionTime: .atDocumentStart, forMainFrameOnly: true))
        ucc.add(self, name: "loc")
        ucc.add(self, name: "cache")
        config.userContentController = ucc

        web = WKWebView(frame: view.bounds, configuration: config)
        web.autoresizingMask = [.flexibleWidth, .flexibleHeight]
        web.isOpaque = false
        web.backgroundColor = view.backgroundColor
        web.scrollView.contentInsetAdjustmentBehavior = .never
        web.scrollView.bounces = false
        web.navigationDelegate = self
        web.uiDelegate = self
        view.addSubview(web)

        location.delegate = self
        location.desiredAccuracy = kCLLocationAccuracyBest
        location.distanceFilter = 3

        if let index = Bundle.main.url(forResource: "index", withExtension: "html", subdirectory: "www") {
            web.loadFileURL(index, allowingReadAccessTo: index.deletingLastPathComponent())
        }
    }

    // Shims so the page uses the same calls as on Android (window.PNLoc / window.PNCache)
    static let bridgeJS = """
    window.PN_PLATFORM = 'ios';
    window.PNLoc = { start: function(){ window.webkit.messageHandlers.loc.postMessage('start'); } };
    window.__pnSize = '0|0'; window.__pnSizeFresh = false;
    window.PNCache = {
      has: function(){ return false; },
      sizeMb: function(){ if(window.__pnSizeFresh){ window.__pnSizeFresh = false; return window.__pnSize; }
                          window.webkit.messageHandlers.cache.postMessage('size'); return window.__pnSize; },
      clear: function(){ window.webkit.messageHandlers.cache.postMessage('clear'); }
    };
    """

    private func js(_ code: String) {
        DispatchQueue.main.async { self.web.evaluateJavaScript(code, completionHandler: nil) }
    }

    // MARK: messages from the page
    func userContentController(_ ucc: WKUserContentController, didReceive message: WKScriptMessage) {
        let body = message.body as? String ?? ""
        switch (message.name, body) {
        case ("loc", _):
            locWanted = true
            startLocation()
        case ("cache", "clear"):
            tiles.clear()
            fallthrough
        case ("cache", _):
            DispatchQueue.global(qos: .utility).async {
                let (bytes, files) = self.tiles.size()
                self.js("window.__pnSize='\(Int(Double(bytes) / 1e6))|\(files)';window.__pnSizeFresh=true;window.showCacheSize&&window.showCacheSize();")
            }
        default: break
        }
    }

    // MARK: links → other apps
    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction,
                 decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        guard let url = action.request.url else { decisionHandler(.allow); return }
        if url.isFileURL || url.scheme == "about" { decisionHandler(.allow); return }
        decisionHandler(.cancel)
        openExternal(url)
    }

    func webView(_ webView: WKWebView, createWebViewWith configuration: WKWebViewConfiguration,
                 for action: WKNavigationAction, windowFeatures: WKWindowFeatures) -> WKWebView? {
        if let url = action.request.url { openExternal(url) }   // target=_blank links
        return nil
    }

    private func openExternal(_ url: URL) {
        UIApplication.shared.open(url, options: [:]) { ok in
            guard !ok else { return }
            // Google Maps app not installed: open Google Maps in Safari instead
            if url.scheme == "comgooglemaps",
               let dest = URLComponents(url: url, resolvingAgainstBaseURL: false)?.queryItems?.first(where: { $0.name == "daddr" })?.value,
               let web = URL(string: "https://www.google.com/maps/dir/?api=1&travelmode=driving&destination=" + dest) {
                UIApplication.shared.open(web)
            }
        }
    }

    // MARK: location
    private func startLocation() {
        let status: CLAuthorizationStatus
        if #available(iOS 14.0, *) { status = location.authorizationStatus } else { status = CLLocationManager.authorizationStatus() }
        switch status {
        case .notDetermined:
            location.requestWhenInUseAuthorization()
        case .denied, .restricted:
            js("window.onNativeLocErr&&window.onNativeLocErr('Autorise la localisation pour PN de France dans Réglages > Confidentialité > Service de localisation')")
        default:
            if let last = location.location { send(last) }
            location.startUpdatingLocation()
        }
    }

    func locationManagerDidChangeAuthorization(_ manager: CLLocationManager) {
        if locWanted { startLocation() }
    }

    func locationManager(_ manager: CLLocationManager, didChangeAuthorization status: CLAuthorizationStatus) {
        if locWanted { startLocation() }
    }

    func locationManager(_ manager: CLLocationManager, didUpdateLocations locations: [CLLocation]) {
        if let l = locations.last { send(l) }
    }

    func locationManager(_ manager: CLLocationManager, didFailWithError error: Error) {
        js("window.onNativeLocErr&&window.onNativeLocErr('Position indisponible')")
    }

    private func send(_ l: CLLocation) {
        js("window.onNativePos&&window.onNativePos(\(l.coordinate.latitude),\(l.coordinate.longitude),\(max(l.horizontalAccuracy, 5)))")
    }
}

/// Offline map: requests made by the page as pncache://tiles.openfreemap.org/... are served
/// from disk when possible, otherwise downloaded over https and kept.
final class TileSchemeHandler: NSObject, WKURLSchemeHandler {
    private let dir: URL
    private let lock = NSLock()
    private var active = Set<ObjectIdentifier>()   // tasks still waiting for an answer
    private let immutable = try! NSRegularExpression(pattern: "(/\\d+/\\d+/\\d+\\.(pbf|png|jpg|webp)|/fonts/.*\\.pbf|/sprites/.*)$")
    private let session: URLSession = {
        let c = URLSessionConfiguration.default
        c.timeoutIntervalForRequest = 15
        c.httpAdditionalHeaders = ["User-Agent": "PN-de-France/1.0 (iOS)"]
        return URLSession(configuration: c)
    }()

    override init() {
        dir = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0].appendingPathComponent("mapcache")
        try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        super.init()
    }

    private func file(for url: String) -> URL {
        let h = Insecure.SHA1.hash(data: Data(url.utf8)).map { String(format: "%02x", $0) }.joined()
        return dir.appendingPathComponent(h)
    }

    private func mime(_ path: String) -> String {
        if path.hasSuffix(".pbf") { return "application/x-protobuf" }
        if path.hasSuffix(".png") { return "image/png" }
        if path.hasSuffix(".jpg") { return "image/jpeg" }
        if path.hasSuffix(".webp") { return "image/webp" }
        return "application/json"
    }

    /// true once per task, and only if WebKit has not cancelled it
    private func claim(_ t: WKURLSchemeTask) -> Bool {
        lock.lock(); defer { lock.unlock() }
        return active.remove(ObjectIdentifier(t)) != nil
    }

    private func finish(_ task: WKURLSchemeTask, data: Data?, error: Error?) {
        DispatchQueue.main.async {
            guard self.claim(task), let url = task.request.url else { return }
            if let data = data {
                let resp = HTTPURLResponse(url: url, statusCode: 200, httpVersion: "HTTP/1.1",
                                           headerFields: ["Content-Type": self.mime(url.path),
                                                          "Access-Control-Allow-Origin": "*",
                                                          "Content-Length": String(data.count)])!
                task.didReceive(resp)
                task.didReceive(data)
                task.didFinish()
            } else {
                task.didFailWithError(error ?? URLError(.notConnectedToInternet))
            }
        }
    }

    func webView(_ webView: WKWebView, start task: WKURLSchemeTask) {
        lock.lock(); active.insert(ObjectIdentifier(task)); lock.unlock()
        guard let u = task.request.url, var comps = URLComponents(url: u, resolvingAgainstBaseURL: false) else {
            finish(task, data: nil, error: URLError(.badURL)); return
        }
        comps.scheme = "https"
        guard let real = comps.url else { finish(task, data: nil, error: URLError(.badURL)); return }
        let key = real.absoluteString
        let f = file(for: key)
        let fixed = immutable.firstMatch(in: key, range: NSRange(key.startIndex..., in: key)) != nil
        if fixed, let d = try? Data(contentsOf: f) { finish(task, data: d, error: nil); return }
        session.dataTask(with: real) { data, resp, err in
            if let d = data, (resp as? HTTPURLResponse)?.statusCode == 200 {
                try? d.write(to: f, options: .atomic)
                self.finish(task, data: d, error: nil)
            } else if let d = try? Data(contentsOf: f) {
                self.finish(task, data: d, error: nil)      // offline: last saved copy
            } else {
                self.finish(task, data: nil, error: err)
            }
        }.resume()
    }

    func webView(_ webView: WKWebView, stop task: WKURLSchemeTask) {
        lock.lock(); active.remove(ObjectIdentifier(task)); lock.unlock()
    }

    func size() -> (Int64, Int) {
        let files = (try? FileManager.default.contentsOfDirectory(at: dir, includingPropertiesForKeys: [.fileSizeKey])) ?? []
        var total: Int64 = 0
        for f in files { total += Int64((try? f.resourceValues(forKeys: [.fileSizeKey]).fileSize) ?? 0) }
        return (total, files.count)
    }

    func clear() {
        try? FileManager.default.removeItem(at: dir)
        try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
    }
}
