import UIKit
import Flutter
import GoogleMaps // 1. Add this import

@main
@objc class AppDelegate: FlutterAppDelegate {
  override func application(
    _ application: UIApplication,
    didFinishLaunchingWithOptions launchOptions: [UIApplication.LaunchOptionsKey: Any]?
  ) -> Bool {
    
    // 2. Add this line with your actual API key
    GMSServices.provideAPIKey("AIzaSyD8FCgwUrQq3s8ok3X4WjbpivRp-iqkXWA") 
    
    GeneratedPluginRegistrant.register(with: self)
    return super.application(application, didFinishLaunchingWithOptions: launchOptions)
  }
}
